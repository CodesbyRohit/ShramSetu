import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.extraction import FieldName

Language = Literal["hi", "mr"]


class In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ConsentIn(In):
    text_version: str
    recipients: list[str]  # the companies the worker was actually shown
    voice_processing: Literal[True]
    profile_storage: Literal[True]


class StartIn(In):
    language: Language
    consent: ConsentIn


class EmployerSignIn(In):
    access_code: str = Field(min_length=8, max_length=128)


class RecoverIn(In):
    code: str = Field(min_length=16, max_length=40)


class RecoveryCodeOut(BaseModel):
    code: str  # shown once; only a hash is kept


class TextNoteIn(In):
    text: str = Field(min_length=1, max_length=2000)
    target_field: FieldName | None = None


class SettleIn(In):
    action: Literal["accept", "edit", "remove"]
    value: Any = None


class ConfirmIn(In):
    version: int


class RedeemIn(In):
    code: str = Field(min_length=8, max_length=64)


class SourceOut(BaseModel):
    kind: Literal["voice", "typed", "manual"]
    evidence: str | None
    asr_provider: str | None
    asr_model: str | None
    extractor: str | None
    extractor_model: str | None
    simulated: bool
    captured_at: datetime

    @classmethod
    def of(cls, row) -> "SourceOut":
        return cls(kind=row.source_kind, **{k: getattr(row, k) for k in cls.model_fields if k != "kind"})


class DraftFieldOut(BaseModel):
    field: FieldName
    value: Any
    state: Literal["clear", "uncertain", "accepted"]
    note: str | None
    source: SourceOut


class NoteOut(BaseModel):
    id: uuid.UUID
    kind: str
    target_field: str | None
    transcript: str | None
    simulated: bool
    extracted: bool


class DraftOut(BaseModel):
    id: uuid.UUID
    version: int
    language: Language
    fields: list[DraftFieldOut]
    next_question: FieldName | None
    notes: list[NoteOut]


class ExtractOut(BaseModel):
    understood: bool
    draft: DraftOut


class ClaimOut(BaseModel):
    id: uuid.UUID
    field: FieldName
    value: Any
    label: Literal["SELF_REPORTED"] = "SELF_REPORTED"
    confirmed_at: datetime
    source: SourceOut


class ProfileOut(BaseModel):
    self_reported: list[ClaimOut]
    # Always empty until attestations are built in M2; kept separate so the two can never be mixed.
    employer_attested: list[Any] = []
    disclaimer: str = (
        "Self-reported by the worker. Not legally verified and not proof of an employment contract."
    )


class WorkerOut(BaseModel):
    language: Language
    voice_consent: bool
    has_recovery_code: bool
    draft: DraftOut | None
    profile: ProfileOut | None


class ShareOut(BaseModel):
    id: uuid.UUID
    expires_at: datetime
    redeemed: bool
    code: str | None = None  # only returned once, on creation
