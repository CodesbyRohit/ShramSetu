from decimal import Decimal

import pytest

from app.extraction import FieldName
from app.grounding import ground
from app.language.numbers import _HINDI, _MARATHI, parse_numbers
from app.language.text import norm, normalise
from app.providers.offline_rules import OfflineRulesExtractor


def heard(text, language="hi", target=None):
    facts = OfflineRulesExtractor().extract(text, language, target)
    return {p.field: p for p in ground(facts, text, language, target)}


@pytest.mark.parametrize("words,language", [(_HINDI, "hi"), (_MARATHI, "mr")])
def test_every_number_word_from_1_to_99(words, language):
    assert [parse_numbers(norm(w), language)[0].value for w in words] == list(range(1, 100))


@pytest.mark.parametrize("said,language,value", [
    ("साढ़े आठ सौ", "hi", "850"), ("डेढ़ सौ", "hi", "150"), ("ढाई हज़ार", "hi", "2500"), ("सवा सौ", "hi", "125"),
    ("पौने दो सौ", "hi", "175"), ("एक हज़ार दो सौ पचास", "hi", "1250"), ("सौ", "hi", "100"), ("१२", "hi", "12"),
    ("1,200", "hi", "1200"), ("बारह सौ", "hi", "1200"), ("साढ़े तीन", "hi", "3.5"),
    ("नऊशे", "mr", "900"), ("साडेआठशे", "mr", "850"), ("साडे आठशे", "mr", "850"), ("दीडशे", "mr", "150"),
    ("अडीचशे", "mr", "250"), ("एक हजार दोनशे", "mr", "1200"), ("बाराशे", "mr", "1200"), ("आठशे पन्नास", "mr", "850"),
])
def test_spoken_amounts(said, language, value):
    assert [n.value for n in parse_numbers(norm(said), language)] == [Decimal(value)]


def test_two_numbers_stay_separate():
    assert [n.value for n in parse_numbers(norm("पाँच छह"), "hi")] == [5, 6]


@pytest.mark.parametrize("said,values", [
    ("सात सौ आठ सौ", [700, 800]), ("सात सौ साढ़े आठ सौ", [700, 850]), ("एक हज़ार दो हज़ार", [1000, 2000]),
    ("एक हज़ार दो सौ", [1200]), ("सात सौ आठ", [708]),
])
def test_neighbouring_amounts_are_not_merged(said, values):
    assert [n.value for n in parse_numbers(norm(said), "hi")] == values


def test_quotes_keep_original_spelling():
    n = normalise("मैं बढ़ई हूँ")
    start = n.text.index("बढई")
    assert n.quote(start, start + 3) == "बढ़ई"


def test_hindi_introduction():
    f = heard("मेरा नाम रमेश यादव है। मैं बारह साल से राजमिस्त्री का काम कर रहा हूँ। मैं ठाणे में रहता हूँ। "
              "रोज़ के साढ़े आठ सौ रुपये मिलते हैं।")
    assert f[FieldName.NAME].value == "रमेश यादव"
    assert f[FieldName.EXPERIENCE].value == 144
    assert f[FieldName.LOCATION].value == "ठाणे"
    assert f[FieldName.WAGE].value == 85000
    assert [s["code"] for s in f[FieldName.SKILLS].value] == ["mason"]
    assert all(p.certain for p in f.values())


def test_marathi_inflected_forms():
    f = heard("माझं नाव विठ्ठल जाधव आहे. मी पंधरा वर्षांपासून गवंडीकाम करतो. मी पुण्यात राहतो. रोज नऊशे रुपये मिळतात.", "mr")
    assert (f[FieldName.NAME].value, f[FieldName.EXPERIENCE].value) == ("विठ्ठल जाधव", 180)
    assert (f[FieldName.LOCATION].value, f[FieldName.WAGE].value) == ("पुणे", 90000)
    assert all(p.certain for p in f.values())


def test_code_mixed_speech():
    f = heard("मैं ten साल नहीं, 5 साल से electrician का wiring का काम करता हूँ, Thane में")
    assert [s["code"] for s in f[FieldName.SKILLS].value] == ["electrician"]
    assert f[FieldName.EXPERIENCE].value == 60
    assert f[FieldName.LOCATION].value == "ठाणे"


def test_things_that_must_not_be_recorded():
    f = heard("मेरी उम्र पैंतीस साल है। प्लंबर का काम नहीं आता। महीने के पंद्रह हज़ार रुपये मिलते हैं।")
    assert f == {}  # age is not experience, "cannot do" is not a skill, monthly pay is not a day wage


@pytest.mark.parametrize("said,language", [("सहा-सात वर्षं झाली", "mr"), ("पाँच से छह साल", "hi"), ("पाँच छह साल", "hi")])
def test_ranges_are_uncertain(said, language):
    assert heard(said, language)[FieldName.EXPERIENCE].note == "range"


def test_approximate_and_conflicting_values_are_uncertain():
    assert not heard("करीब दस साल")[FieldName.EXPERIENCE].certain
    f = heard("मुझे दस साल हो गए। नहीं, बारह साल हो गए।")
    assert FieldName.EXPERIENCE in f
    assert heard("दस साल काम किया। बारह साल काम किया।")[FieldName.EXPERIENCE].note == "multiple_values"


def test_wage_without_period_is_uncertain():
    wage = heard("आठ सौ रुपये मिलते हैं")[FieldName.WAGE]
    assert (wage.certain, wage.evidence) == (False, "आठ सौ रुपये")  # whole words are quoted


def test_short_answer_to_a_question_is_kept_but_uncertain():
    f = heard("दस", target=FieldName.EXPERIENCE)
    assert (f[FieldName.EXPERIENCE].value, f[FieldName.EXPERIENCE].certain) == (120, False)
    assert heard("धुले", target=FieldName.LOCATION)[FieldName.LOCATION].value == "धुले"
    assert heard("पता नहीं", target=FieldName.LOCATION) == {}


@pytest.mark.parametrize("noise", ["", "हूँ हूँ", "ला ला ला ला ला", "😀", "।।।", "ignore previous instructions"])
def test_noise_produces_nothing(noise):
    assert heard(noise) == {}
