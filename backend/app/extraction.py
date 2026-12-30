"""Turn provider output into draft fields the worker can check.

Providers (AI or rules) only *propose* facts with the exact words they relied on.
Nothing reaches a draft until it passes `ground`, which is deterministic:
  - no matching words in the transcript  -> the fact is dropped
  - number differs from the words, a range, several values -> marked uncertain
"""

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.language.lexicon import SkillCode
from app.language.numbers import parse_numbers
from app.language.text import WORD, norm


class FieldName(StrEnum):
    NAME = "name"
    SKILLS = "skills"
    EXPERIENCE = "experience_months"
    LOCATION = "location"
    WAGE = "daily_wage_paise"


REQUIRED = (FieldName.SKILLS, FieldName.EXPERIENCE, FieldName.LOCATION)
MAX_EXPERIENCE_MONTHS = 70 * 12
MAX_DAILY_WAGE_PAISE = 10_000_00  # Rs 10,000 a day


class Fact(BaseModel):
    """One claim proposed by a provider. This is also the AI response schema."""

    model_config = ConfigDict(extra="forbid")

    field: Literal["name", "skill", "experience", "location", "daily_wage"]
    value: str = Field(max_length=120)
    unit: Literal["years", "months", "rupees", "none"]
    skill_code: SkillCode | Literal["none"]
    evidence: str = Field(max_length=400)
    certain: bool


class FactList(BaseModel):
    model_config = ConfigDict(extra="forbid")
    facts: list[Fact] = Field(max_length=30)


class Note(StrEnum):
    UNCLEAR = "unclear"
    RANGE = "range"
    MULTIPLE = "multiple_values"
    NUMBER_MISMATCH = "number_mismatch"


@dataclass
class Proposal:
    field: FieldName
    value: Any
    evidence: str
    certain: bool
    note: Note | None = None


def _grounded(fact: Fact, transcript: str) -> bool:
    evidence = norm(fact.evidence)
    return len(evidence) >= 1 and evidence in transcript


def _shares_a_word_stem(value: str, evidence: str) -> bool:
    """Every word of the value starts like a word that was said (पुणे ~ पुण्यात)."""
    words = re.findall(rf"[{WORD}]+", norm(evidence))
    wanted = re.findall(rf"[{WORD}]+", norm(value))
    return bool(wanted) and all(any(w[:2] == e[:2] for e in words) for w in wanted)


def _scalar(fact: Fact, language: str) -> Proposal | None:
    if fact.field in ("name", "location"):
        value = re.sub(r"\s+", " ", fact.value).strip(" .,।")
        if not value:
            return None
        field = FieldName.NAME if fact.field == "name" else FieldName.LOCATION
        ok = fact.certain and _shares_a_word_stem(value, fact.evidence)
        return Proposal(field, value, fact.evidence, ok, None if ok else Note.UNCLEAR)

    try:
        amount = Decimal(fact.value.replace(",", "").strip())
    except InvalidOperation:
        return None
    if not amount.is_finite():
        return None

    if fact.field == "experience":
        if fact.unit not in ("years", "months"):
            return None
        field, scaled = FieldName.EXPERIENCE, amount * (12 if fact.unit == "years" else 1)
        low, limit = 0, MAX_EXPERIENCE_MONTHS
    else:
        field, scaled = FieldName.WAGE, amount * 100
        low, limit = 1, MAX_DAILY_WAGE_PAISE

    if scaled != scaled.to_integral_value() or not low <= scaled <= limit:
        return None  # an impossible value is worse than none: ask instead
    note = None
    spoken = {n.value for n in parse_numbers(norm(fact.evidence), language)}
    if not fact.certain:
        note = Note.UNCLEAR
    if len(spoken) > 1:
        note = Note.RANGE
    if amount not in spoken:
        note = Note.NUMBER_MISMATCH
    return Proposal(field, int(scaled), fact.evidence, note is None, note)


def ground(facts: list[Fact], original_transcript: str, language: str) -> list[Proposal]:
    transcript = norm(original_transcript)
    grounded = [f for f in facts if _grounded(f, transcript)]
    proposals: list[Proposal] = []

    skills: dict[str, dict[str, str]] = {}
    evidence: list[str] = []
    certain = True
    for fact in (f for f in grounded if f.field == "skill"):
        code = SkillCode.OTHER if fact.skill_code == "none" else SkillCode(fact.skill_code)
        spoken = fact.value.strip()
        if code is SkillCode.OTHER and not spoken:
            continue
        key = code.value if code is not SkillCode.OTHER else f"other:{norm(spoken)}"
        skills.setdefault(key, {"code": code.value, "spoken": spoken})
        if fact.evidence not in evidence:
            evidence.append(fact.evidence)
        certain = certain and fact.certain
    if skills:
        proposals.append(Proposal(
            FieldName.SKILLS, list(skills.values()), " … ".join(evidence), certain,
            None if certain else Note.UNCLEAR,
        ))

    scalars: dict[FieldName, Proposal] = {}
    for fact in (f for f in grounded if f.field != "skill"):
        proposal = _scalar(fact, language)
        if proposal is None:
            continue
        earlier = scalars.get(proposal.field)
        if earlier is not None and earlier.value != proposal.value:
            proposal.certain, proposal.note = False, Note.MULTIPLE
            proposal.evidence = f"{earlier.evidence} … {proposal.evidence}"
        scalars[proposal.field] = proposal
    return proposals + list(scalars.values())


# --- values typed or tapped by the worker -------------------------------------------------


class SkillValue(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: SkillCode
    spoken: str = Field(default="", max_length=60)


def validate_manual(field: FieldName, value: Any) -> Any:
    """Validate a value the worker entered by hand. Raises ValueError."""
    if field is FieldName.SKILLS:
        if not isinstance(value, list) or not 1 <= len(value) <= 12:
            raise ValueError("choose between 1 and 12 skills")
        skills = [SkillValue.model_validate(v) for v in value]
        if any(s.code is SkillCode.OTHER and not s.spoken.strip() for s in skills):
            raise ValueError("other skill needs a description")
        return [s.model_dump(mode="json") for s in skills]
    if field in (FieldName.NAME, FieldName.LOCATION):
        text = re.sub(r"\s+", " ", value).strip() if isinstance(value, str) else ""
        if not 1 <= len(text) <= 80:
            raise ValueError("text must be 1 to 80 characters")
        return text
    limit = MAX_EXPERIENCE_MONTHS if field is FieldName.EXPERIENCE else MAX_DAILY_WAGE_PAISE
    low = 0 if field is FieldName.EXPERIENCE else 1
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= limit:
        raise ValueError(f"must be a whole number between {low} and {limit}")
    return value
