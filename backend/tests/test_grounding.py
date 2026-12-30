"""An AI provider can be wrong. These facts are what a misbehaving model might return."""

import pytest

from app.extraction import Fact, FieldName, Note, ground, validate_manual

SAID = "मैं बारह साल से मिस्त्री हूँ, पुण्यात रहता हूँ, रोज़ आठ सौ रुपये"


def fact(field, value, evidence, unit="none", skill="none", certain=True):
    return Fact(field=field, value=value, unit=unit, skill_code=skill, evidence=evidence, certain=certain)


def one(*facts):
    return {p.field: p for p in ground(list(facts), SAID, "hi")}


def test_invented_evidence_is_dropped():
    assert one(fact("name", "रमेश", "मेरा नाम रमेश है"), fact("experience", "20", "बीस साल", "years")) == {}


def test_empty_evidence_is_dropped():
    assert one(fact("name", "रमेश", " ")) == {}


def test_number_that_differs_from_the_words_is_uncertain():
    p = one(fact("experience", "20", "बारह साल", "years"))[FieldName.EXPERIENCE]
    assert (p.certain, p.note) == (False, Note.NUMBER_MISMATCH)


def test_correct_facts_pass_and_money_is_integer_paise():
    got = one(fact("experience", "12", "बारह साल", "years"), fact("daily_wage", "800", "रोज़ आठ सौ रुपये", "rupees"),
              fact("location", "पुणे", "पुण्यात"))
    assert all(p.certain for p in got.values())
    assert got[FieldName.WAGE].value == 80000 and type(got[FieldName.WAGE].value) is int


def test_place_that_does_not_resemble_the_words_is_uncertain():
    assert not one(fact("location", "नागपुर", "पुण्यात"))[FieldName.LOCATION].certain


def test_model_doubt_is_respected():
    assert one(fact("experience", "12", "बारह साल", "years", certain=False))[FieldName.EXPERIENCE].note is Note.UNCLEAR


@pytest.mark.parametrize("value", ["NaN", "Infinity", "-5", "twelve", "", "1e999"])
def test_malformed_numbers_are_dropped(value):
    assert one(fact("experience", value, "बारह साल", "years")) == {}


@pytest.mark.parametrize("field,value", [
    ("skills", []), ("skills", [{"code": "astronaut"}]), ("skills", [{"code": "other", "spoken": " "}]),
    ("experience_months", -1), ("experience_months", 9999), ("experience_months", 1.5), ("experience_months", True),
    ("daily_wage_paise", 0), ("daily_wage_paise", 850.5), ("daily_wage_paise", "85000"), ("name", "  "),
    ("location", "x" * 81), ("name", None),
])
def test_manual_values_are_validated(field, value):
    with pytest.raises(ValueError):
        validate_manual(FieldName(field), value)
