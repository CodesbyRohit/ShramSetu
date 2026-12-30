"""Worker's wage register: agreements, days, payments and the worked-out difference."""

import uuid
from datetime import date, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import AfterValidator, BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import ledger
from app.db import get_db
from app.errors import AppError
from app.extraction import MAX_DAILY_WAGE_PAISE
from app.models import WageAgreement, WagePayment, WorkDay, now
from app.security import Principal, audit, require_worker

router = APIRouter(prefix="/worker/agreements", tags=["wages"])
MAX_AGREEMENTS = 50
OLDEST = timedelta(days=3 * 365)


def _believable(day: date) -> date:
    if not ledger.today() - OLDEST <= day <= ledger.today():
        raise ValueError("date must be within the last three years and not in the future")
    return day


def _name(text: str) -> str:
    text = " ".join(text.split())
    if not text:
        raise ValueError("name is empty")
    return text


PastDate = Annotated[date, AfterValidator(_believable)]


class In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AgreementIn(In):
    employer_name: Annotated[str, Field(max_length=80), AfterValidator(_name)]
    daily_rate_paise: int = Field(strict=True, gt=0, le=MAX_DAILY_WAGE_PAISE, multiple_of=ledger.RATE_STEP_PAISE)
    starts_on: PastDate


class DayIn(In):
    worked_on: PastDate
    halves: int = Field(strict=True, ge=1, le=4)


class PaymentIn(In):
    paid_on: PastDate
    amount_paise: int = Field(strict=True, gt=0, le=100_000_000)


class LineOut(BaseModel):
    id: uuid.UUID
    on: date
    kind: Literal["work", "payment"]
    halves: int | None
    paise: int
    balance: int


class StruckOut(BaseModel):
    """A corrected entry stays visible but is not counted."""

    id: uuid.UUID
    on: date
    kind: Literal["work", "payment"]
    halves: int | None
    paise: int | None
    voided_at: datetime


class StatementOut(BaseModel):
    id: uuid.UUID
    employer_name: str
    daily_rate_paise: int
    starts_on: date
    half_days: int
    earned_paise: int
    paid_paise: int
    difference_paise: int
    status: Literal["due", "settled", "paid_ahead"]
    lines: list[LineOut]
    struck: list[StruckOut]
    label: Literal["SELF_REPORTED"] = "SELF_REPORTED"


def statement(a: WageAgreement) -> StatementOut:
    s = ledger.settle(
        a.daily_rate_paise,
        [ledger.Day(d.id, d.worked_on, d.halves) for d in a.days if d.voided_at is None],
        [ledger.Payment(p.id, p.paid_on, p.amount_paise) for p in a.payments if p.voided_at is None],
    )
    struck = [
        StruckOut(id=d.id, on=d.worked_on, kind="work", halves=d.halves, paise=None, voided_at=d.voided_at)
        for d in a.days if d.voided_at
    ] + [
        StruckOut(id=p.id, on=p.paid_on, kind="payment", halves=None, paise=p.amount_paise, voided_at=p.voided_at)
        for p in a.payments if p.voided_at
    ]
    return StatementOut(
        id=a.id, employer_name=a.employer_name, daily_rate_paise=a.daily_rate_paise, starts_on=a.starts_on,
        half_days=s.half_days, earned_paise=s.earned, paid_paise=s.paid, difference_paise=s.difference,
        status=s.status, lines=[LineOut(**vars(line)) for line in s.lines],
        struck=sorted(struck, key=lambda e: e.voided_at),
    )


def owned(db: Session, who: Principal, agreement_id: uuid.UUID) -> WageAgreement:
    agreement = db.scalar(select(WageAgreement).where(
        WageAgreement.id == agreement_id, WageAgreement.worker_id == who.id,
    ).with_for_update())
    if agreement is None:
        raise AppError(404, "not_found", "Agreement not found.")
    return agreement


@router.get("")
def list_agreements(who: Principal = Depends(require_worker), db: Session = Depends(get_db)) -> list[StatementOut]:
    rows = db.scalars(select(WageAgreement).where(WageAgreement.worker_id == who.id)
                      .order_by(WageAgreement.created_at.desc()))
    return [statement(a) for a in rows]


@router.post("", status_code=201)
def add_agreement(
    body: AgreementIn, who: Principal = Depends(require_worker), db: Session = Depends(get_db),
) -> StatementOut:
    if len(db.scalars(select(WageAgreement.id).where(WageAgreement.worker_id == who.id)).all()) >= MAX_AGREEMENTS:
        raise AppError(409, "too_many", "Too many agreements.")
    agreement = WageAgreement(id=uuid.uuid4(), worker_id=who.id, **body.model_dump())
    db.add(agreement)
    audit(db, who, who.id, "agreement_added", agreement_id=str(agreement.id))
    db.commit()
    return statement(agreement)


@router.post("/{agreement_id}/days", status_code=201)
def add_day(
    agreement_id: uuid.UUID, body: DayIn, who: Principal = Depends(require_worker), db: Session = Depends(get_db),
) -> StatementOut:
    agreement = owned(db, who, agreement_id)
    if body.worked_on < agreement.starts_on:
        raise AppError(422, "before_start", "This day is before the agreed start.")
    agreement.days.append(WorkDay(**body.model_dump()))
    audit(db, who, who.id, "work_day_added", agreement_id=str(agreement_id))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AppError(409, "day_exists", "This day is already recorded.") from None
    return statement(agreement)


@router.post("/{agreement_id}/payments", status_code=201)
def add_payment(
    agreement_id: uuid.UUID, body: PaymentIn, who: Principal = Depends(require_worker), db: Session = Depends(get_db),
) -> StatementOut:
    """An advance can be dated before work starts."""
    agreement = owned(db, who, agreement_id)
    agreement.payments.append(WagePayment(**body.model_dump()))
    audit(db, who, who.id, "payment_added", agreement_id=str(agreement_id))
    db.commit()
    return statement(agreement)


@router.post("/{agreement_id}/{kind}/{entry_id}/strike")
def strike_entry(
    agreement_id: uuid.UUID, kind: Literal["days", "payments"], entry_id: uuid.UUID,
    who: Principal = Depends(require_worker), db: Session = Depends(get_db),
) -> StatementOut:
    agreement = owned(db, who, agreement_id)
    entry = next((e for e in getattr(agreement, kind) if e.id == entry_id), None)
    if entry is None:
        raise AppError(404, "not_found", "Entry not found.")
    if entry.voided_at is None:
        entry.voided_at = now()
        audit(db, who, who.id, "entry_struck", agreement_id=str(agreement_id), kind=kind)
    db.commit()
    return statement(agreement)
