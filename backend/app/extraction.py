"""Field names, the provider response schema, and validation of hand-entered values.

Checking proposals against the worker's words happens in `app.grounding`.
"""

import re
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.language.lexicon import SkillCode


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
