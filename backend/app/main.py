import logging
import secrets
import uuid
from datetime import timedelta

from fastapi import APIRouter, Cookie, Depends, FastAPI, File, Form, Request, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app import attestations, drafts, jobs, wages
from app.audio import sniff_audio
from app.config import get_settings
from app.db import get_db
from app.errors import AppError
from app.extraction import FieldName, validate_manual
from app.grounding import ground
from app.models import (
    AuditEvent,
    AuthSession,
    Consent,
    Draft,
    Employer,
    ProfileClaim,
    ShareGrant,
    VoiceNote,
    Worker,
    now,
)
from app.providers.base import AudioClip, FactExtractor, ProviderError, ProviderErrorKind, SpeechToText
from app.providers.fixture import SCENARIOS
from app.providers.registry import get_extractor, get_speech_to_text, recipients
from app.schemas import (
    ClaimOut,
    ConfirmIn,
    ConsentIn,
    DraftFieldOut,
    DraftOut,
    EmployerSignIn,
    ExtractOut,
    NoteOut,
    ProfileOut,
    RecoverIn,
    RecoveryCodeOut,
    RedeemIn,
    SettleIn,
    ShareOut,
    SourceOut,
    StartIn,
    TextNoteIn,
    WorkerOut,
)
from app.security import (
    COOKIE,
    Principal,
    audit,
    check_guess_limit,
    digest,
    new_recovery_code,
    record_wrong_code,
    require_employer,
    require_worker,
    start_session,
)

log = logging.getLogger("shramsetu")
CONSENT_TEXT_VERSION = "2026-12-31.1"
SHARE_LIFETIME = timedelta(days=7)

api = APIRouter(prefix="/api/v1")


# --- health and configuration -------------------------------------------------------------


@api.get("/health/live")
def live() -> dict:
    return {"status": "ok"}


@api.get("/health/ready")
def ready(db: Session = Depends(get_db)) -> dict:
    try:
        revision = db.execute(text("select version_num from alembic_version")).scalar_one()
    except SQLAlchemyError:
        raise AppError(503, "database_unavailable", "Database is unreachable or not migrated.") from None
    return {"status": "ok", "migration": revision}


@api.get("/config")
def config(
    asr: SpeechToText = Depends(get_speech_to_text), extractor: FactExtractor = Depends(get_extractor),
) -> dict:
    """What the interface must tell people about how this installation works."""
    return {
        "asr": {"provider": asr.name, "model": asr.model, "simulated": asr.simulated, "max_seconds": asr.max_seconds},
        "extraction": {"provider": extractor.name, "model": extractor.model},
        "recipients": recipients(asr, extractor),
        "consent_text_version": CONSENT_TEXT_VERSION,
        "scenarios": [
            {"id": key, "language": s["language"], "title": s["title"]} for key, s in SCENARIOS.items()
        ] if asr.simulated else [],
    }


# --- sign-in ------------------------------------------------------------------------------


def check_consent_is_current(given: ConsentIn, asr: SpeechToText, extractor: FactExtractor) -> list[str]:
    shown = recipients(asr, extractor)
    if given.text_version != CONSENT_TEXT_VERSION or sorted(given.recipients) != shown:
        raise AppError(409, "consent_outdated", "The consent text changed. Show it again.")
    return shown


@api.post("/auth/worker", status_code=201)
def start_worker(
    body: StartIn, response: Response, db: Session = Depends(get_db),
    asr: SpeechToText = Depends(get_speech_to_text), extractor: FactExtractor = Depends(get_extractor),
) -> WorkerOut:
    """Nothing is stored about a worker before this call, and it requires both consents."""
    shown = check_consent_is_current(body.consent, asr, extractor)
    recent = db.scalar(select(func.count()).select_from(Worker).where(Worker.created_at > now() - timedelta(hours=1)))
    if recent >= get_settings().max_new_workers_per_hour:
        raise AppError(429, "busy", "Too many new profiles this hour.")
    worker = Worker(id=uuid.uuid4(), language=body.language)
    db.add(worker)
    db.flush()
    for purpose in ("voice_processing", "profile_storage"):
        db.add(Consent(
            worker_id=worker.id, purpose=purpose, text_version=CONSENT_TEXT_VERSION, language=body.language,
            recipients=shown if purpose == "voice_processing" else [],
        ))
    audit(db, Principal("worker", worker.id), worker.id, "consent_granted", text_version=CONSENT_TEXT_VERSION)
    start_session(db, response, worker_id=worker.id)
    db.commit()
    return worker_out(db, worker, shown)


@api.post("/auth/employer")
def sign_in_employer(
    body: EmployerSignIn, response: Response, db: Session = Depends(get_db),
    token: str | None = Cookie(default=None, alias=COOKIE),
) -> dict:
    # One cookie per browser: signing in over a worker could lose a profile that has no recovery code.
    if token and db.scalar(select(AuthSession.id).where(
        AuthSession.token_hash == digest(token), AuthSession.worker_id.is_not(None), AuthSession.expires_at > now(),
    )):
        raise AppError(409, "worker_signed_in", "A worker is signed in on this browser.")
    check_guess_limit(db)
    employer = db.scalar(select(Employer).where(Employer.access_code_hash == digest(body.access_code)))
    if employer is None:
        record_wrong_code(db)
        raise AppError(401, "bad_access_code", "Access code not recognised.")
    start_session(db, response, employer_id=employer.id)
    db.commit()
    return {"name": employer.name, "is_demo": employer.is_demo}


@api.post("/auth/worker/recover")
def recover_worker(
    body: RecoverIn, response: Response, db: Session = Depends(get_db),
    asr: SpeechToText = Depends(get_speech_to_text), extractor: FactExtractor = Depends(get_extractor),
) -> WorkerOut:
    """New phone or lost phone: opens the profile here and signs out everywhere else."""
    check_guess_limit(db)
    digits = "".join(str(int(c)) for c in body.code if c.isdecimal())  # accepts Devanagari digits and spaces
    worker = db.scalar(select(Worker).where(Worker.recovery_hash == digest(digits)))
    if worker is None:
        record_wrong_code(db)
        raise AppError(401, "bad_recovery_code", "Recovery code not recognised.")
    db.execute(delete(AuthSession).where(AuthSession.worker_id == worker.id))
    audit(db, Principal("worker", worker.id), worker.id, "account_recovered")
    start_session(db, response, worker_id=worker.id)
    db.commit()
    return worker_out(db, worker, recipients(asr, extractor))


@api.post("/worker/recovery-code", status_code=201)
def make_recovery_code(who: Principal = Depends(require_worker), db: Session = Depends(get_db)) -> RecoveryCodeOut:
    """Making a new code cancels the old one."""
    code = new_recovery_code()
    db.get_one(Worker, who.id).recovery_hash = digest(code)
    audit(db, who, who.id, "recovery_code_created")
    db.commit()
    return RecoveryCodeOut(code=code)


# --- worker -------------------------------------------------------------------------------


def draft_out(draft: Draft) -> DraftOut:
    return DraftOut(
        id=draft.id, version=draft.version, language=draft.language, next_question=drafts.next_question(draft),
        fields=[
            DraftFieldOut(field=f.field, value=f.value, state=f.state, note=f.note, source=SourceOut.of(f))
            for f in draft.fields
        ],
        notes=[
            NoteOut(id=n.id, kind=n.kind, target_field=n.target_field, transcript=n.transcript,
                    simulated=n.simulated, extracted=n.extracted_at is not None)
            for n in draft.notes
        ],
    )


def profile_out(db: Session, worker_id: uuid.UUID) -> ProfileOut | None:
    claims = db.scalars(
        select(ProfileClaim).where(ProfileClaim.worker_id == worker_id, ProfileClaim.superseded_at.is_(None))
    ).all()
    order = list(FieldName)
    claims = sorted(claims, key=lambda c: order.index(FieldName(c.field)))
    return ProfileOut(self_reported=[
        ClaimOut(id=c.id, field=c.field, value=c.value, confirmed_at=c.confirmed_at, source=SourceOut.of(c))
        for c in claims
    ]) if claims else None


def has_voice_consent(db: Session, worker_id: uuid.UUID, needed: list[str]) -> bool:
    """Consent given for one set of companies does not cover a new one."""
    consent = db.scalar(select(Consent).where(
        Consent.worker_id == worker_id, Consent.purpose == "voice_processing", Consent.withdrawn_at.is_(None),
    ))
    return consent is not None and set(needed) <= set(consent.recipients)


def worker_out(db: Session, worker: Worker, needed: list[str]) -> WorkerOut:
    draft = db.scalar(select(Draft).where(Draft.worker_id == worker.id, Draft.status == "open"))
    return WorkerOut(
        language=worker.language, has_recovery_code=worker.recovery_hash is not None,
        voice_consent=has_voice_consent(db, worker.id, needed),
        draft=draft_out(draft) if draft else None, profile=profile_out(db, worker.id),
    )


def voice_worker(
    who: Principal = Depends(require_worker), db: Session = Depends(get_db),
    asr: SpeechToText = Depends(get_speech_to_text), extractor: FactExtractor = Depends(get_extractor),
) -> Principal:
    if not has_voice_consent(db, who.id, recipients(asr, extractor)):
        raise AppError(403, "consent_required", "Voice processing consent is needed first.")
    return who


@api.get("/worker/me")
def me(
    who: Principal = Depends(require_worker), db: Session = Depends(get_db),
    asr: SpeechToText = Depends(get_speech_to_text), extractor: FactExtractor = Depends(get_extractor),
) -> WorkerOut:
    return worker_out(db, db.get_one(Worker, who.id), recipients(asr, extractor))


@api.delete("/worker/me", status_code=204)
def delete_me(response: Response, who: Principal = Depends(require_worker), db: Session = Depends(get_db)) -> None:
    """Hard delete. Only audit rows (random ID, action, time) remain."""
    db.execute(delete(Worker).where(Worker.id == who.id))
    audit(db, who, who.id, "worker_deleted")
    db.commit()
    response.delete_cookie(COOKIE, path="/")


def end_voice_consent(db: Session, who: Principal) -> None:
    db.execute(update(Consent).where(
        Consent.worker_id == who.id, Consent.purpose == "voice_processing", Consent.withdrawn_at.is_(None),
    ).values(withdrawn_at=now()))


@api.post("/worker/consents/voice", status_code=201)
def grant_voice(
    body: ConsentIn, who: Principal = Depends(require_worker), db: Session = Depends(get_db),
    asr: SpeechToText = Depends(get_speech_to_text), extractor: FactExtractor = Depends(get_extractor),
) -> WorkerOut:
    """Consent again after withdrawing, or because the companies involved changed."""
    shown = check_consent_is_current(body, asr, extractor)
    worker = db.get_one(Worker, who.id)
    end_voice_consent(db, who)
    db.add(Consent(
        worker_id=who.id, purpose="voice_processing", text_version=CONSENT_TEXT_VERSION, language=worker.language,
        recipients=shown,
    ))
    audit(db, who, who.id, "consent_granted", text_version=CONSENT_TEXT_VERSION)
    db.commit()
    return worker_out(db, worker, shown)


@api.delete("/worker/consents/voice", status_code=204)
def withdraw_voice(who: Principal = Depends(require_worker), db: Session = Depends(get_db)) -> None:
    """Stops processing and erases transcripts and the open draft. The confirmed profile stays."""
    end_voice_consent(db, who)
    db.execute(delete(Draft).where(Draft.worker_id == who.id, Draft.status == "open"))
    db.execute(update(VoiceNote).where(VoiceNote.worker_id == who.id).values(transcript=None))
    audit(db, who, who.id, "voice_consent_withdrawn")
    db.commit()


@api.post("/worker/drafts", status_code=201)
def create_draft(who: Principal = Depends(voice_worker), db: Session = Depends(get_db)) -> DraftOut:
    """Start again: any earlier unconfirmed draft is erased."""
    worker = db.scalars(select(Worker).where(Worker.id == who.id).with_for_update()).one()
    db.execute(delete(Draft).where(Draft.worker_id == who.id, Draft.status == "open"))
    draft = Draft(worker_id=who.id, language=worker.language)
    db.add(draft)
    db.commit()
    return draft_out(draft)


def check_daily_limit(db: Session, who: Principal) -> None:
    used = db.scalar(select(func.count()).select_from(VoiceNote).where(
        VoiceNote.worker_id == who.id, VoiceNote.created_at > now() - timedelta(days=1),
    ))
    if used >= get_settings().max_notes_per_day:
        raise AppError(429, "daily_limit", "Daily limit reached. Try again tomorrow.")
    everyone = db.scalar(select(func.count()).select_from(VoiceNote).where(
        VoiceNote.created_at > now() - timedelta(days=1), VoiceNote.simulated.is_(False),
    ))
    if everyone >= get_settings().max_notes_per_day_total:
        raise AppError(429, "daily_limit", "Daily limit reached. Try again tomorrow.")


def spend_provider_call(db: Session, who: Principal, stage: str) -> None:
    """Count the attempt before making it. Audit rows survive account deletion, so the total holds."""
    settings = get_settings()
    recent = select(func.count()).select_from(AuditEvent).where(
        AuditEvent.action == "provider_call", AuditEvent.at > now() - timedelta(days=1),
    )
    if (db.scalar(recent.where(AuditEvent.worker_id == who.id)) >= settings.max_provider_calls_per_day
            or db.scalar(recent) >= settings.max_provider_calls_per_day_total):
        raise AppError(429, "daily_limit", "Daily limit reached. Try again tomorrow.")
    audit(db, who, who.id, "provider_call", stage=stage)


def provider_failure(error: ProviderError, stage: str) -> AppError:
    log.warning("provider failure stage=%s kind=%s detail=%s", stage, error.kind, error)
    status = 503 if error.kind in (ProviderErrorKind.UNAVAILABLE, ProviderErrorKind.QUOTA) else 502
    return AppError(status, error.kind, "The speech service could not process this.")


@api.post("/worker/drafts/{draft_id}/voice-notes", status_code=201)
def add_voice_note(
    draft_id: uuid.UUID, audio: UploadFile = File(), target_field: FieldName | None = Form(default=None),
    scenario: str | None = Form(default=None, max_length=40),
    who: Principal = Depends(voice_worker), db: Session = Depends(get_db),
    asr: SpeechToText = Depends(get_speech_to_text),
) -> NoteOut:
    draft = drafts.owned_open_draft(db, who, draft_id)
    check_daily_limit(db, who)
    limit = get_settings().max_audio_bytes
    data = audio.file.read(limit + 1)
    if len(data) > limit:
        raise AppError(413, "audio_too_large", "The recording is too long.")
    clip = AudioClip(data, sniff_audio(data), draft.language)
    if not asr.simulated:
        spend_provider_call(db, who, "transcribe")
    db.commit()  # do not hold a transaction open while waiting for the provider
    try:
        result = asr.transcribe(clip, scenario, target_field)
    except ProviderError as error:
        raise provider_failure(error, "transcribe") from None
    if not result.text.strip():
        raise AppError(422, "no_speech", "No words were heard.")
    note = VoiceNote(
        worker_id=who.id, kind="voice", target_field=target_field, transcript=result.text[:4000],
        detected_language=(result.language or "")[:8] or None, asr_provider=asr.name, asr_model=asr.model,
        simulated=asr.simulated,
    )
    return save_note(db, who, draft_id, note)


@api.post("/worker/drafts/{draft_id}/text-notes", status_code=201)
def add_text_note(
    draft_id: uuid.UUID, body: TextNoteIn, who: Principal = Depends(voice_worker), db: Session = Depends(get_db),
) -> NoteOut:
    """For a broken microphone or a helper typing on the worker's behalf."""
    check_daily_limit(db, who)
    if not body.text.strip():
        raise AppError(422, "no_speech", "No words were entered.")
    note = VoiceNote(
        worker_id=who.id, kind="typed", target_field=body.target_field, transcript=body.text.strip(), simulated=False,
    )
    return save_note(db, who, draft_id, note)


def save_note(db: Session, who: Principal, draft_id: uuid.UUID, note: VoiceNote) -> NoteOut:
    # Re-check under lock: the draft may have been confirmed or erased during transcription.
    draft = drafts.owned_open_draft(db, who, draft_id, lock=True)
    draft.notes.append(note)
    audit(db, who, who.id, "note_added", kind=note.kind, simulated=note.simulated)
    db.commit()
    return draft_out(draft).notes[-1]


@api.post("/worker/drafts/{draft_id}/notes/{note_id}/extract")
def extract_note(
    draft_id: uuid.UUID, note_id: uuid.UUID, who: Principal = Depends(voice_worker), db: Session = Depends(get_db),
    extractor: FactExtractor = Depends(get_extractor),
) -> ExtractOut:
    """Separate from upload so a failure here can be retried without recording again."""
    draft = drafts.owned_open_draft(db, who, draft_id)
    note = next((n for n in draft.notes if n.id == note_id), None)
    if note is None:
        raise AppError(404, "not_found", "Note not found.")
    if note.extracted_at:
        return ExtractOut(understood=True, draft=draft_out(draft))
    target = FieldName(note.target_field) if note.target_field else None
    transcript = note.transcript or ""
    if extractor.sends_text_to:
        spend_provider_call(db, who, "extract")
    db.commit()
    try:
        facts = extractor.extract(transcript, draft.language, target)
    except ProviderError as error:
        raise provider_failure(error, "extract") from None
    proposals = ground(facts, transcript, draft.language, target)

    draft = drafts.owned_open_draft(db, who, draft_id, lock=True)
    note = next(n for n in draft.notes if n.id == note_id)
    if note.extracted_at:
        return ExtractOut(understood=True, draft=draft_out(draft))
    understood = drafts.merge(draft, note, proposals, extractor)
    note.extracted_at = now()
    db.commit()
    return ExtractOut(understood=understood, draft=draft_out(draft))


@api.patch("/worker/drafts/{draft_id}/fields/{field}")
def settle_field(
    draft_id: uuid.UUID, field: FieldName, body: SettleIn,
    who: Principal = Depends(require_worker), db: Session = Depends(get_db),
) -> DraftOut:
    draft = drafts.owned_open_draft(db, who, draft_id, lock=True)
    value = None
    if body.action == "edit":
        try:
            value = validate_manual(field, body.value)
        except ValueError as error:
            raise AppError(422, "invalid_value", str(error).splitlines()[0]) from None
    drafts.settle(draft, field, body.action, value)
    db.commit()
    return draft_out(draft)


@api.post("/worker/drafts/{draft_id}/confirm")
def confirm_draft(
    draft_id: uuid.UUID, body: ConfirmIn, who: Principal = Depends(require_worker), db: Session = Depends(get_db),
) -> ProfileOut:
    draft = drafts.owned_open_draft(db, who, draft_id, lock=True)
    drafts.confirm(db, who, draft, body.version)
    db.commit()
    return profile_out(db, who.id)


# --- sharing: the worker grants, one employer reads ----------------------------------------


@api.post("/worker/shares", status_code=201)
def create_share(who: Principal = Depends(require_worker), db: Session = Depends(get_db)) -> ShareOut:
    if profile_out(db, who.id) is None:
        raise AppError(409, "no_profile", "Confirm a profile before sharing it.")
    code = secrets.token_urlsafe(12)
    grant = ShareGrant(id=uuid.uuid4(), worker_id=who.id, code_hash=digest(code), expires_at=now() + SHARE_LIFETIME)
    db.add(grant)
    audit(db, who, who.id, "share_created", share_id=str(grant.id))
    db.commit()
    return ShareOut(id=grant.id, expires_at=grant.expires_at, redeemed=False, code=code)


@api.delete("/worker/shares/{share_id}", status_code=204)
def revoke_share(share_id: uuid.UUID, who: Principal = Depends(require_worker), db: Session = Depends(get_db)) -> None:
    grant = db.scalar(select(ShareGrant).where(ShareGrant.id == share_id, ShareGrant.worker_id == who.id))
    if grant is None:
        raise AppError(404, "not_found", "Share not found.")
    if grant.revoked_at is None:
        grant.revoked_at = now()
        audit(db, who, who.id, "share_revoked", share_id=str(grant.id))
    db.commit()


@api.post("/employer/shared-profile")
def read_shared_profile(
    body: RedeemIn, who: Principal = Depends(require_employer), db: Session = Depends(get_db),
) -> ProfileOut:
    """Read-only. The first employer to use a code is the only one who can use it again."""
    check_guess_limit(db)
    grant = db.scalar(select(ShareGrant).where(
        ShareGrant.code_hash == digest(body.code), ShareGrant.revoked_at.is_(None), ShareGrant.expires_at > now(),
        ShareGrant.subject_type.is_(None),  # a one-record code never opens the whole profile
    ).with_for_update())
    if grant is None or grant.employer_id not in (None, who.id):
        record_wrong_code(db)
        raise AppError(404, "not_found", "This code is not valid.")
    grant.employer_id = who.id
    audit(db, who, grant.worker_id, "profile_viewed", share_id=str(grant.id))
    db.commit()
    return profile_out(db, grant.worker_id)


@api.post("/auth/sign-out", status_code=204)
def sign_out(
    response: Response, db: Session = Depends(get_db), token: str | None = Cookie(default=None, alias=COOKIE),
) -> None:
    if token:
        db.execute(delete(AuthSession).where(AuthSession.token_hash == digest(token)))
        db.commit()
    response.delete_cookie(COOKIE, path="/")


api.include_router(wages.router)
api.include_router(attestations.router)
api.include_router(jobs.router)


# --- application --------------------------------------------------------------------------


def create_app() -> FastAPI:
    get_speech_to_text()  # fail at start-up, not on the first worker, if a key is missing
    get_extractor()
    production = get_settings().app_env == "production"
    app = FastAPI(
        title="ShramSetu API", version="0.1.1",
        **({"docs_url": None, "redoc_url": None, "openapi_url": None} if production else {}),
    )
    app.include_router(api)

    def body(code: str, message: str) -> dict:
        return {"error": {"code": code, "message": message}}

    @app.exception_handler(AppError)
    def app_error(_: Request, error: AppError):
        return JSONResponse(body(error.code, error.message), error.status)

    @app.exception_handler(RequestValidationError)
    def invalid(_: Request, error: RequestValidationError):
        places = ", ".join(".".join(map(str, e["loc"])) for e in error.errors())
        return JSONResponse(body("invalid_request", f"Check: {places}"), 422)  # never echo the input

    @app.exception_handler(IntegrityError)
    def conflict(_: Request, error: IntegrityError):
        return JSONResponse(body("conflict", "Another change happened first. Try again."), 409)

    @app.middleware("http")
    async def limits(request: Request, call_next):
        # A chunked body has no declared size, so it could not be checked before being read.
        if "transfer-encoding" in request.headers:
            return JSONResponse(body("length_required", "Send the length of the request."), 411)
        size = request.headers.get("content-length", "0")
        if not size.isdigit() or int(size) > get_settings().max_audio_bytes + 100_000:
            return JSONResponse(body("audio_too_large", "The request is too large."), 413)
        response = await call_next(request)
        response.headers["cache-control"] = "no-store"
        return response

    return app


app = create_app()
