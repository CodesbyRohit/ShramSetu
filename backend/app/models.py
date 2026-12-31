import uuid
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, MetaData, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention={
        "ix": "ix_%(table_name)s_%(column_0_N_name)s", "uq": "uq_%(table_name)s_%(column_0_N_name)s",
        "ck": "ck_%(table_name)s_%(constraint_name)s", "fk": "fk_%(table_name)s_%(column_0_name)s",
        "pk": "pk_%(table_name)s",
    })
    type_annotation_map = {datetime: DateTime(timezone=True), dict[str, Any]: JSONB, Any: JSONB}


def pk() -> Mapped[uuid.UUID]:
    return mapped_column(primary_key=True, default=uuid.uuid4)


def worker_fk() -> Mapped[uuid.UUID]:
    return mapped_column(ForeignKey("workers.id", ondelete="CASCADE"), index=True)


class Worker(Base):
    """No phone number, address, ID number or biometric is stored."""

    __tablename__ = "workers"
    __table_args__ = (CheckConstraint("language in ('hi','mr')", name="language"),)
    id: Mapped[uuid.UUID] = pk()
    language: Mapped[str] = mapped_column(String(2))
    recovery_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(default=now)


class WrongCode(Base):
    """One row per failed code entry, to slow down guessing. Holds no code and no address."""

    __tablename__ = "wrong_codes"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(default=now, index=True)


class Employer(Base):
    __tablename__ = "employers"
    id: Mapped[uuid.UUID] = pk()
    name: Mapped[str] = mapped_column(String(120))
    access_code_hash: Mapped[str] = mapped_column(String(64), unique=True)
    is_demo: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(default=now)


class AuthSession(Base):
    __tablename__ = "auth_sessions"
    __table_args__ = (CheckConstraint("(worker_id is null) <> (employer_id is null)", name="one_role"),)
    id: Mapped[uuid.UUID] = pk()
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    worker_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("workers.id", ondelete="CASCADE"), index=True)
    employer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("employers.id", ondelete="CASCADE"))
    expires_at: Mapped[datetime]


class Consent(Base):
    __tablename__ = "consents"
    __table_args__ = (
        CheckConstraint("purpose in ('voice_processing','profile_storage')", name="purpose"),
        Index("uq_consents_active", "worker_id", "purpose", unique=True, postgresql_where=text("withdrawn_at is null")),
    )
    id: Mapped[uuid.UUID] = pk()
    worker_id: Mapped[uuid.UUID] = worker_fk()
    purpose: Mapped[str] = mapped_column(String(32))
    text_version: Mapped[str] = mapped_column(String(32))
    language: Mapped[str] = mapped_column(String(2))
    recipients: Mapped[Any]  # outside companies named to the worker at the time
    granted_at: Mapped[datetime] = mapped_column(default=now)
    withdrawn_at: Mapped[datetime | None]


class Draft(Base):
    __tablename__ = "drafts"
    __table_args__ = (
        CheckConstraint("status in ('open','confirmed')", name="status"),
        Index("uq_drafts_open", "worker_id", unique=True, postgresql_where=text("status = 'open'")),
    )
    id: Mapped[uuid.UUID] = pk()
    worker_id: Mapped[uuid.UUID] = worker_fk()
    language: Mapped[str] = mapped_column(String(2))
    status: Mapped[str] = mapped_column(String(16), default="open")
    version: Mapped[int] = mapped_column(default=1)
    created_at: Mapped[datetime] = mapped_column(default=now)
    fields: Mapped[list["DraftField"]] = relationship(cascade="all, delete-orphan", order_by="DraftField.created_at")
    notes: Mapped[list["VoiceNote"]] = relationship(cascade="all, delete-orphan", order_by="VoiceNote.created_at")


class VoiceNote(Base):
    """What was said. The audio itself is never written to disk or database."""

    __tablename__ = "voice_notes"
    __table_args__ = (CheckConstraint("kind in ('voice','typed')", name="kind"),)
    id: Mapped[uuid.UUID] = pk()
    worker_id: Mapped[uuid.UUID] = worker_fk()
    draft_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("drafts.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(8))
    target_field: Mapped[str | None] = mapped_column(String(32))
    transcript: Mapped[str | None] = mapped_column(Text)  # cleared once the draft is confirmed
    detected_language: Mapped[str | None] = mapped_column(String(8))
    asr_provider: Mapped[str | None] = mapped_column(String(32))
    asr_model: Mapped[str | None] = mapped_column(String(64))
    simulated: Mapped[bool]
    extracted_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(default=now)


class Provenance:
    """Where a value came from; copied from draft field to profile claim."""

    source_kind: Mapped[str] = mapped_column(String(8))  # voice | typed | manual
    evidence: Mapped[str | None] = mapped_column(Text)  # the worker's own words
    asr_provider: Mapped[str | None] = mapped_column(String(32))
    asr_model: Mapped[str | None] = mapped_column(String(64))
    extractor: Mapped[str | None] = mapped_column(String(32))
    extractor_model: Mapped[str | None] = mapped_column(String(64))
    simulated: Mapped[bool]
    captured_at: Mapped[datetime]


PROVENANCE_COLUMNS = (
    "source_kind", "evidence", "asr_provider", "asr_model", "extractor", "extractor_model", "simulated", "captured_at",
)


class DraftField(Provenance, Base):
    __tablename__ = "draft_fields"
    __table_args__ = (
        UniqueConstraint("draft_id", "field"),
        CheckConstraint("state in ('clear','uncertain','accepted')", name="state"),
        CheckConstraint("source_kind in ('voice','typed','manual')", name="source_kind"),
    )
    id: Mapped[uuid.UUID] = pk()
    draft_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("drafts.id", ondelete="CASCADE"))
    field: Mapped[str] = mapped_column(String(32))
    value: Mapped[Any]
    state: Mapped[str] = mapped_column(String(16))
    note: Mapped[str | None] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(default=now)


class ProfileClaim(Provenance, Base):
    """A SELF-REPORTED statement the worker confirmed. Rows are superseded, never edited.

    Employer attestations (M2) will live in their own table and point here.
    """

    __tablename__ = "profile_claims"
    __table_args__ = (
        Index("uq_profile_claims_current", "worker_id", "field", unique=True,
              postgresql_where=text("superseded_at is null")),
        CheckConstraint("source_kind in ('voice','typed','manual')", name="source_kind"),
    )
    id: Mapped[uuid.UUID] = pk()
    worker_id: Mapped[uuid.UUID] = worker_fk()
    draft_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("drafts.id", ondelete="SET NULL"))
    field: Mapped[str] = mapped_column(String(32))
    value: Mapped[Any]
    confirmed_at: Mapped[datetime]
    superseded_at: Mapped[datetime | None]


class ShareGrant(Base):
    """The worker's permission for one employer to read the profile, until revoked or expired."""

    __tablename__ = "share_grants"
    id: Mapped[uuid.UUID] = pk()
    worker_id: Mapped[uuid.UUID] = worker_fk()
    code_hash: Mapped[str] = mapped_column(String(64), unique=True)
    employer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("employers.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(default=now)
    expires_at: Mapped[datetime]
    revoked_at: Mapped[datetime | None]
    # All null: the whole confirmed profile, read-only. Set: one record, which may be attested.
    subject_type: Mapped[str | None] = mapped_column(String(16))
    subject_id: Mapped[uuid.UUID | None]
    subject_version: Mapped[str | None] = mapped_column(String(64))


class Attestation(Base):
    """One employer's answer about one version of one record. Never edited."""

    __tablename__ = "attestations"
    __table_args__ = (CheckConstraint("decision in ('confirmed','disputed','declined')", name="decision"),)
    id: Mapped[uuid.UUID] = pk()
    worker_id: Mapped[uuid.UUID] = worker_fk()
    share_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("share_grants.id", ondelete="CASCADE"), unique=True)
    employer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("employers.id", ondelete="SET NULL"))
    employer_name: Mapped[str] = mapped_column(String(120))
    demo_employer: Mapped[bool]
    subject_type: Mapped[str] = mapped_column(String(16))
    subject_id: Mapped[uuid.UUID]
    subject_version: Mapped[str] = mapped_column(String(64))
    record: Mapped[dict[str, Any]]
    decision: Mapped[str] = mapped_column(String(16))
    decided_at: Mapped[datetime] = mapped_column(default=now)


class Job(Base):
    """A fictional listing. Trades, place, pay and dates only: no free text."""

    __tablename__ = "jobs"
    __table_args__ = (
        CheckConstraint("daily_pay_paise > 0 and mod(daily_pay_paise, 50) = 0", name="pay"),
        CheckConstraint("duration_days between 1 and 180", name="duration"),
        CheckConstraint("status in ('open','closed')", name="status"),
    )
    id: Mapped[uuid.UUID] = pk()
    employer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("employers.id", ondelete="CASCADE"), index=True)
    skills: Mapped[Any]
    locality: Mapped[str] = mapped_column(String(32))
    daily_pay_paise: Mapped[int]
    starts_on: Mapped[date]
    duration_days: Mapped[int]
    status: Mapped[str] = mapped_column(String(8), default="open")
    version: Mapped[int] = mapped_column(default=1)
    created_at: Mapped[datetime] = mapped_column(default=now)


class JobInterest(Base):
    """The worker's own yes to one version of one job. Withdrawn, the employer no longer sees it."""

    __tablename__ = "job_interests"
    __table_args__ = (UniqueConstraint("job_id", "worker_id"),)
    id: Mapped[uuid.UUID] = pk()
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    worker_id: Mapped[uuid.UUID] = worker_fk()
    reference: Mapped[str] = mapped_column(String(8))
    shared_skills: Mapped[Any]
    job_version: Mapped[int]
    consent_version: Mapped[str] = mapped_column(String(32))
    consented_at: Mapped[datetime]
    withdrawn_at: Mapped[datetime | None]


class AuditEvent(Base):
    """Append-only (enforced by a database trigger). Holds IDs and codes, never worker content."""

    __tablename__ = "audit_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(default=now)
    actor_role: Mapped[str] = mapped_column(String(16))
    actor_id: Mapped[uuid.UUID]
    worker_id: Mapped[uuid.UUID] = mapped_column(index=True)  # deliberately not a foreign key: survives deletion
    action: Mapped[str] = mapped_column(String(48))
    detail: Mapped[dict[str, Any]] = mapped_column(default=dict)


class WageAgreement(Base):
    """What the worker says was agreed. Never edited: a new rate is a new agreement."""

    __tablename__ = "wage_agreements"
    __table_args__ = (CheckConstraint("daily_rate_paise > 0 and mod(daily_rate_paise, 50) = 0", name="rate"),)
    id: Mapped[uuid.UUID] = pk()
    worker_id: Mapped[uuid.UUID] = worker_fk()
    employer_name: Mapped[str] = mapped_column(String(80))
    daily_rate_paise: Mapped[int]
    starts_on: Mapped[date]
    created_at: Mapped[datetime] = mapped_column(default=now)
    days: Mapped[list["WorkDay"]] = relationship(cascade="all, delete-orphan")
    payments: Mapped[list["WagePayment"]] = relationship(cascade="all, delete-orphan")


class WorkDay(Base):
    """Mistakes are struck out (voided), like in a paper register, not erased."""

    __tablename__ = "work_days"
    __table_args__ = (
        CheckConstraint("halves between 1 and 4", name="halves"),
        Index("uq_work_days_active", "agreement_id", "worked_on", unique=True,
              postgresql_where=text("voided_at is null")),
    )
    id: Mapped[uuid.UUID] = pk()
    agreement_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("wage_agreements.id", ondelete="CASCADE"), index=True)
    worked_on: Mapped[date]
    halves: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(default=now)
    voided_at: Mapped[datetime | None]


class WagePayment(Base):
    __tablename__ = "wage_payments"
    __table_args__ = (CheckConstraint("amount_paise > 0", name="amount"),)
    id: Mapped[uuid.UUID] = pk()
    agreement_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("wage_agreements.id", ondelete="CASCADE"), index=True)
    paid_on: Mapped[date]
    amount_paise: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(default=now)
    voided_at: Mapped[datetime | None]
