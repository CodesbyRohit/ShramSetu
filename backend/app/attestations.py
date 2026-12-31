"""Employer attestations of ONE record the worker chose to share.

An attestation is its own row with a copy of exactly what the employer saw. Nothing here
writes to a profile claim or to the wage register.
"""

import hashlib
import json
import secrets
import uuid
from datetime import datetime, timedelta
from typing import Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import AppError
from app.models import Attestation, Employer, ProfileClaim, ShareGrant, WageAgreement, now
from app.security import (
    Principal,
    audit,
    check_guess_limit,
    digest,
    record_wrong_code,
    require_employer,
    require_worker,
)
from app.wages import statement

router = APIRouter(tags=["attestations"])
LIFETIME = timedelta(days=2)
Subject = Literal["claim", "agreement"]
Decision = Literal["confirmed", "disputed", "declined"]


class In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RecordShareIn(In):
    subject_type: Subject
    subject_id: uuid.UUID


class CodeIn(In):
    code: str = Field(min_length=8, max_length=64)


class DecisionIn(CodeIn):
    decision: Decision


class RecordShareOut(BaseModel):
    id: uuid.UUID
    subject_type: Subject
    subject_id: uuid.UUID
    expires_at: datetime
    opened: bool
    record: dict[str, Any] | None = None  # so the worker knows which code is which
    code: str | None = None  # returned once, when created


class SharedRecordOut(BaseModel):
    """What one employer may see: the chosen record, and no identity, transcript or other data."""

    subject_type: Subject
    record: dict[str, Any]
    expires_at: datetime
    decision: Decision | None
    label: Literal["SELF_REPORTED"] = "SELF_REPORTED"


class AttestationOut(BaseModel):
    id: uuid.UUID
    subject_type: Subject
    subject_id: uuid.UUID
    record: dict[str, Any]
    decision: Decision
    employer_name: str
    demo_employer: bool
    decided_at: datetime
    current: bool  # False once the record has changed since this decision
    label: Literal["EMPLOYER_ATTESTED"] = "EMPLOYER_ATTESTED"


class HistoryOut(BaseModel):
    shares: list[RecordShareOut]
    attestations: list[AttestationOut]


def current_record(
    db: Session, worker_id: uuid.UUID, subject_type: str, subject_id: uuid.UUID, *, lock: bool = False,
) -> tuple[dict[str, Any], str] | None:
    """The record as it stands now, with a version that changes whenever it does."""
    model = ProfileClaim if subject_type == "claim" else WageAgreement
    query = select(model).where(model.id == subject_id, model.worker_id == worker_id)
    row = db.scalar(query.with_for_update() if lock else query)
    if row is None:
        return None
    if subject_type == "claim":
        if row.superseded_at is not None:
            return None
        record: dict[str, Any] = {"field": row.field, "value": row.value}
    else:
        record = statement(row).model_dump(mode="json", exclude={"id", "struck", "label"})
    canonical = json.dumps([str(subject_id), record], sort_keys=True, ensure_ascii=False)
    return record, hashlib.sha256(canonical.encode()).hexdigest()


def share_out(grant: ShareGrant, code: str | None = None, record: dict | None = None) -> RecordShareOut:
    return RecordShareOut(
        id=grant.id, subject_type=grant.subject_type, subject_id=grant.subject_id,
        expires_at=grant.expires_at, opened=grant.employer_id is not None, code=code, record=record,
    )


@router.post("/worker/record-shares", status_code=201)
def share_record(
    body: RecordShareIn, who: Principal = Depends(require_worker), db: Session = Depends(get_db),
) -> RecordShareOut:
    found = current_record(db, who.id, body.subject_type, body.subject_id)
    if found is None:
        raise AppError(404, "not_found", "Record not found.")
    code = secrets.token_urlsafe(12)
    grant = ShareGrant(
        id=uuid.uuid4(), worker_id=who.id, code_hash=digest(code), expires_at=now() + LIFETIME,
        subject_type=body.subject_type, subject_id=body.subject_id, subject_version=found[1],
    )
    db.add(grant)
    audit(db, who, who.id, "record_share_created", share_id=str(grant.id), subject=body.subject_type)
    db.commit()
    return share_out(grant, code)


@router.get("/worker/attestations")
def history(who: Principal = Depends(require_worker), db: Session = Depends(get_db)) -> HistoryOut:
    shares = db.scalars(select(ShareGrant).where(
        ShareGrant.worker_id == who.id, ShareGrant.subject_type.is_not(None),
        ShareGrant.revoked_at.is_(None), ShareGrant.expires_at > now(),
    ).order_by(ShareGrant.created_at.desc())).all()
    rows = db.scalars(select(Attestation).where(Attestation.worker_id == who.id)
                      .order_by(Attestation.decided_at.desc())).all()
    out = []
    for a in rows:
        found = current_record(db, who.id, a.subject_type, a.subject_id)
        out.append(AttestationOut(
            id=a.id, subject_type=a.subject_type, subject_id=a.subject_id, record=a.record,
            decision=a.decision, employer_name=a.employer_name, demo_employer=a.demo_employer,
            decided_at=a.decided_at, current=found is not None and found[1] == a.subject_version,
        ))
    active = []
    for g in shares:
        found = current_record(db, who.id, g.subject_type, g.subject_id)
        active.append(share_out(g, record=found[0] if found else None))
    return HistoryOut(shares=active, attestations=out)


def open_grant(db: Session, who: Principal, code: str) -> tuple[ShareGrant, dict[str, Any]]:
    """The only way an employer reaches a record: a live code, first opened by this employer."""
    check_guess_limit(db)
    grant = db.scalar(select(ShareGrant).where(
        ShareGrant.code_hash == digest(code), ShareGrant.subject_type.is_not(None),
        ShareGrant.revoked_at.is_(None), ShareGrant.expires_at > now(),
    ).with_for_update())
    if grant is None or grant.employer_id not in (None, who.id):
        record_wrong_code(db)
        raise AppError(404, "not_found", "This code is not valid.")
    found = current_record(db, grant.worker_id, grant.subject_type, grant.subject_id, lock=True)
    if found is None or found[1] != grant.subject_version:
        raise AppError(409, "record_changed", "The record changed. Ask the worker for a new code.")
    grant.employer_id = who.id
    return grant, found[0]


def shared_out(grant: ShareGrant, record: dict[str, Any], decision: str | None) -> SharedRecordOut:
    return SharedRecordOut(
        subject_type=grant.subject_type, record=record, expires_at=grant.expires_at, decision=decision,
    )


@router.post("/employer/record")
def view_record(
    body: CodeIn, who: Principal = Depends(require_employer), db: Session = Depends(get_db),
) -> SharedRecordOut:
    grant, record = open_grant(db, who, body.code)
    decided = db.scalar(select(Attestation.decision).where(Attestation.share_id == grant.id))
    audit(db, who, grant.worker_id, "record_viewed", share_id=str(grant.id))
    db.commit()
    return shared_out(grant, record, decided)


@router.post("/employer/record/decision", status_code=201)
def decide(
    body: DecisionIn, who: Principal = Depends(require_employer), db: Session = Depends(get_db),
) -> SharedRecordOut:
    """One decision per code. A different answer needs a new code from the worker."""
    grant, record = open_grant(db, who, body.code)
    if db.scalar(select(Attestation.id).where(Attestation.share_id == grant.id)):
        raise AppError(409, "already_decided", "This code has already been answered.")
    employer = db.get_one(Employer, who.id)
    db.add(Attestation(
        worker_id=grant.worker_id, share_id=grant.id, employer_id=who.id, employer_name=employer.name,
        demo_employer=employer.is_demo, subject_type=grant.subject_type, subject_id=grant.subject_id,
        subject_version=grant.subject_version, record=record, decision=body.decision,
    ))
    audit(db, who, grant.worker_id, "record_attested", share_id=str(grant.id), decision=body.decision)
    db.commit()
    return shared_out(grant, record, body.decision)
