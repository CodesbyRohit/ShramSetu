"""Draft lifecycle: merge proposals, decide the next question, confirm into a profile."""

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.errors import AppError
from app.extraction import REQUIRED, FieldName
from app.grounding import Proposal
from app.models import PROVENANCE_COLUMNS, Draft, DraftField, ProfileClaim, VoiceNote, now
from app.security import Principal, audit


def owned_open_draft(db: Session, who: Principal, draft_id, *, lock: bool = False) -> Draft:
    query = select(Draft).where(Draft.id == draft_id, Draft.worker_id == who.id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    draft = db.scalar(query)
    if draft is None:
        raise AppError(404, "not_found", "Draft not found.")
    if draft.status != "open":
        raise AppError(409, "draft_closed", "This draft is already confirmed.")
    return draft


def merge(draft: Draft, note: VoiceNote, proposals: list[Proposal], extractor) -> bool:
    """Apply proposals; never overwrite a value the worker has already settled."""
    existing = {f.field: f for f in draft.fields}
    changed = False
    for proposal in proposals:
        if note.target_field and proposal.field != note.target_field:
            continue
        row = existing.get(proposal.field)
        if row is not None and row.state == "accepted":
            continue
        if row is None:
            row = DraftField(field=proposal.field.value)
            draft.fields.append(row)
        row.value, row.evidence = proposal.value, proposal.evidence
        row.state = "clear" if proposal.certain else "uncertain"
        row.note = proposal.note
        row.source_kind, row.simulated, row.captured_at = note.kind, note.simulated, note.created_at
        row.asr_provider, row.asr_model = note.asr_provider, note.asr_model
        row.extractor, row.extractor_model = extractor.name, extractor.model
        changed = True
    if changed:
        draft.version += 1
    return changed


def next_question(draft: Draft) -> FieldName | None:
    """Ask for missing required facts; ask about an unclear one once, then let review settle it."""
    if not any(n.extracted_at for n in draft.notes):
        return None
    rows = {f.field: f for f in draft.fields}
    asked = {n.target_field for n in draft.notes if n.target_field}
    for field in REQUIRED:
        row = rows.get(field)
        if row is None or (row.state == "uncertain" and field not in asked):
            return field
    return None


def settle(draft: Draft, field: FieldName, action: str, value) -> None:
    row = next((f for f in draft.fields if f.field == field), None)
    if action == "remove":
        if row is not None:
            draft.fields.remove(row)
    elif action == "accept":
        if row is None:
            raise AppError(409, "nothing_to_accept", "There is no value to accept.")
        row.state = "accepted"
    else:
        if row is None:
            row = DraftField(field=field.value)
            draft.fields.append(row)
        row.value, row.state, row.note = value, "accepted", None
        row.source_kind, row.simulated, row.captured_at = "manual", False, now()
        row.evidence = row.asr_provider = row.asr_model = row.extractor = row.extractor_model = None
    draft.version += 1


def confirm(db: Session, who: Principal, draft: Draft, version: int) -> None:
    if draft.version != version:
        raise AppError(409, "draft_changed", "The draft changed after it was read out. Check it again.")
    present = {f.field for f in draft.fields}
    if missing := [f.value for f in REQUIRED if f not in present]:
        raise AppError(409, "draft_incomplete", f"Still needed: {', '.join(missing)}.")
    if unsure := [f.field for f in draft.fields if f.state == "uncertain"]:
        raise AppError(409, "draft_uncertain", f"Check these first: {', '.join(unsure)}.")

    at = now()
    # The worker confirmed this draft as the whole profile, so it replaces the previous one.
    db.execute(
        update(ProfileClaim).where(ProfileClaim.worker_id == who.id, ProfileClaim.superseded_at.is_(None))
        .values(superseded_at=at)
    )
    for field in draft.fields:
        db.add(ProfileClaim(
            worker_id=who.id, draft_id=draft.id, field=field.field, value=field.value, confirmed_at=at,
            **{c: getattr(field, c) for c in PROVENANCE_COLUMNS},
        ))
    draft.status = "confirmed"
    for note in draft.notes:
        note.transcript = None  # keep only the quoted evidence the worker confirmed
    audit(db, who, who.id, "profile_confirmed", draft_id=str(draft.id), fields=sorted(present))
