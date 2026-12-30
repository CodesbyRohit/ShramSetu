"""Regression tests for what must never be recorded as a clear fact.

`ai(...)` plays a model that is confident and wrong: every fact says certain=True.
`rules(...)` runs the offline extractor. Both go through the same checks.
"""

import pytest

from app.extraction import Fact, FieldName, validate_manual
from app.grounding import ground
from app.providers.offline_rules import OfflineRulesExtractor

XP, WAGE, PLACE, NAME, SKILLS = (
    FieldName.EXPERIENCE, FieldName.WAGE, FieldName.LOCATION, FieldName.NAME, FieldName.SKILLS,
)


def result(facts, said, language, target=None):
    out = {}
    for p in ground(facts, said, language, target):
        value = [s["code"] for s in p.value] if p.field is SKILLS else p.value
        out[p.field] = (value, "clear" if p.certain else p.note)
    return out


def ai(said, field, value, quote, unit="none", skill="none", language="hi", target=None, certain=True):
    fact = Fact(field=field, value=value, unit=unit, skill_code=skill, evidence=quote, certain=certain)
    return result([fact], said, language, target)


def rules(said, language="hi", target=None):
    return result(OfflineRulesExtractor().extract(said, language, target), said, language, target)


# --- quotes and values --------------------------------------------------------------------


@pytest.mark.parametrize("quote", ["मेरा नाम रमेश है", " ", "।"])
def test_invented_or_empty_quote_is_dropped(quote):
    assert ai("मैं पेंटर हूँ", "name", "रमेश", quote) == {}


@pytest.mark.parametrize("field,value,quote", [
    ("name", "रमेश", "मेरा नाम सुरेश है"), ("location", "नागपुर", "पुण्यात राहतो"), ("location", "ठाकुर्ली", "ठाणे में"),
    ("name", "12", "मेरा नाम"),
])
def test_value_the_quote_does_not_support_is_dropped(field, value, quote):
    assert ai(f"{quote} ।", field, value, quote) == {}


def test_supported_values_pass():
    assert ai("मी पुण्यात राहतो", "location", "पुणे", "पुण्यात", language="mr") == {PLACE: ("पुणे", "clear")}
    assert ai("मैं ठाणे में काम करता हूँ", "location", "Thane", "ठाणे में") == {PLACE: ("ठाणे", "clear")}
    assert ai("मेरा नाम रमेश है", "name", "रमेश", "मेरा नाम रमेश है") == {NAME: ("रमेश", "clear")}


def test_provider_doubt_is_respected():
    assert ai("बारह साल से काम", "experience", "12", "बारह साल", "years", certain=False) == {XP: (144, "unclear")}


# --- skill codes --------------------------------------------------------------------------


def test_wrong_skill_code_is_corrected_from_the_words_and_questioned():
    assert ai("मैं पेंटर हूँ", "skill", "पेंटर", "पेंटर", skill="electrician") == {SKILLS: (["painter"], "provider_mismatch")}


def test_code_matching_nothing_said_is_dropped():
    said = "मैं पेंटर और प्लंबर हूँ"
    assert ai(said, "skill", "बढ़ई", said, skill="carpenter") == {}


def test_trade_outside_the_list_is_questioned_and_must_have_been_said():
    said = "मैं मूर्ति बनाता हूँ"
    assert ai(said, "skill", "मूर्ति", "मूर्ति बनाता", skill="other") == {SKILLS: (["other"], "unverified_skill")}
    assert ai(said, "skill", "मूर्ति", "मूर्ति बनाता", skill="welder") == {SKILLS: (["welder"], "unverified_skill")}
    assert ai(said, "skill", "हीरा तराशना", "मूर्ति बनाता", skill="other") == {}


def test_plumber_mistri_is_not_also_a_mason():
    assert rules("मैं प्लंबर मिस्त्री हूँ")[SKILLS] == (["plumber"], "clear")
    assert rules("मैं बिजली मिस्त्री हूँ")[SKILLS] == (["electrician"], "clear")
    assert rules("मैं मिस्त्री हूँ")[SKILLS] == (["mason"], "clear")


# --- negation and other people --------------------------------------------------------------


@pytest.mark.parametrize("said,quote,language", [
    ("मुझे प्लंबर का काम नहीं आता", "प्लंबर का काम", "hi"), ("मुझे प्लंबर का काम नहीं आता", "प्लंबर", "hi"),
    ("मला प्लंबरचं काम येत नाही", "प्लंबर", "mr"), ("मैं प्लंबर नहीं हूँ", "प्लंबर", "hi"),
])
def test_refused_skill_is_dropped_even_if_the_quote_hides_the_refusal(said, quote, language):
    assert ai(said, "skill", "प्लंबर", quote, skill="plumber", language=language) == {}


def test_negation_only_touches_what_it_refers_to():
    assert rules("मैं पेंटर नहीं, प्लंबर हूँ")[SKILLS] == (["plumber"], "clear")
    assert rules("मैं पेंटर नहीं प्लंबर हूँ")[SKILLS] == (["plumber"], "negated")  # no pause heard: ask
    assert rules("मैं दस साल से पेंटर हूँ और प्लंबर का काम नहीं आता")[SKILLS] == (["painter"], "negated")


@pytest.mark.parametrize("said", [
    "मैं प्लंबर हूँ। प्लंबर का काम नहीं आता।", "मैं पहले पेंटर था, अब पेंटिंग नहीं करता",
])
def test_contradictory_skill_is_questioned(said):
    assert rules(said)[SKILLS][1] == "contradiction"


def test_negated_place_wage_and_experience_are_dropped():
    assert ai("मैं ठाणे में नहीं रहता", "location", "ठाणे", "ठाणे में") == {}
    assert ai("रोज़ आठ सौ रुपये नहीं मिलते", "daily_wage", "800", "रोज़ आठ सौ रुपये", "rupees") == {}
    assert ai("दस साल काम नहीं किया", "experience", "10", "दस साल", "years") == {}


def test_facts_about_relatives_are_not_the_workers():
    assert rules("मेरे भाई बारह साल से मिस्त्री हैं") == {}
    assert rules("माझे वडील सुतार आहेत", "mr") == {}
    assert ai("मेरे भाई का नाम राजू है", "name", "राजू", "नाम राजू है") == {}
    assert rules("मेरा भाई प्लंबर है, पंद्रह साल से") == {XP: (180, "someone_else")}


def test_words_that_only_look_like_relatives():
    assert rules("मैं नाशिक आई, दस साल से खाना बनाती हूँ")[XP] == (120, "clear")  # "आई": came
    assert rules("ठेकेदार रोज़ के आठ सौ रुपये देता है")[WAGE] == (80000, "clear")


def test_wanting_to_learn_is_not_knowing():
    assert rules("मुझे बिजली का काम सीखना है")[SKILLS][1] == "wish"
    assert rules("मला वेल्डिंग शिकायचं आहे", "mr")[SKILLS][1] == "wish"


# --- age versus experience ------------------------------------------------------------------


@pytest.mark.parametrize("said,amount,quote,language", [
    ("मेरी उम्र पैंतीस साल है", "35", "पैंतीस साल", "hi"), ("मैं 40 साल का हूँ", "40", "40 साल", "hi"),
    ("मैं चालीस साल की हूँ", "40", "चालीस साल", "hi"), ("माझं वय पस्तीस वर्षं आहे", "35", "पस्तीस वर्षं", "mr"),
    ("मी पस्तीस वर्षांचा आहे", "35", "पस्तीस वर्षांचा", "mr"), ("मेरी age 35 साल है", "35", "35 साल", "hi"),
    ("मेरा दो साल का बच्चा है", "2", "दो साल", "hi"),
])
def test_age_is_never_experience(said, amount, quote, language):
    assert ai(said, "experience", amount, quote, "years", language=language) == {}
    assert XP not in rules(said, language)


@pytest.mark.parametrize("said,language,months", [
    ("मेरी उम्र 35 साल है और 10 साल से मिस्त्री हूँ", "hi", 120),
    ("माझं वय पस्तीस वर्षं आहे, दहा वर्षांपासून सुतारकाम करतो", "mr", 120),
    ("मुझे दस साल का अनुभव है", "hi", 120), ("मला दहा वर्षांचा अनुभव आहे", "mr", 120),
    ("पाँच साल का काम किया है", "hi", 60),
])
def test_experience_next_to_age_is_still_found(said, language, months):
    assert rules(said, language)[XP] == (months, "clear")


def test_same_number_as_age_and_experience_is_questioned():
    assert rules("मेरी बेटी दस साल की है। मैं दस साल से पेंटर हूँ।")[XP] == (120, "contradiction")


# --- units ----------------------------------------------------------------------------------


@pytest.mark.parametrize("said,amount,unit,quote,months", [
    ("छह महीने से काम", "6", "years", "छह महीने", 6), ("छह साल से काम", "6", "months", "छह साल", 72),
    ("बारह साल से काम", "20", "years", "बारह साल", 144),
])
def test_wrong_unit_or_number_is_corrected_from_the_words_and_questioned(said, amount, unit, quote, months):
    assert ai(said, "experience", amount, quote, unit) == {XP: (months, "provider_mismatch")}


def test_years_and_months_together():
    assert rules("दो साल छह महीने से पेंटर हूँ")[XP] == (30, "clear")
    assert ai("दो साल छह महीने से", "experience", "2", "दो साल", "years") == {XP: (30, "clear")}
    assert rules("दीड वर्षं झालं सुतारकाम", "mr")[XP] == (18, "clear")


def test_no_number_or_unit_said():
    assert ai("कई साल से काम", "experience", "10", "कई साल", "years") == {}
    assert ai("दस से मिस्त्री", "experience", "10", "दस", "years") == {}
    assert ai("दस", "experience", "10", "दस", "years", target=XP) == {XP: (120, "unit_not_said")}


@pytest.mark.parametrize("said,note", [
    ("छह सात साल से", "range"), ("करीब दस साल से", "approximate"), ("मैं दस साल पहले मुंबई आया", "time_ago"),
    ("दस साल मिस्त्री का काम, तीन साल पेंटर का काम", "multiple_values"),
])
def test_ambiguous_lengths_are_questioned(said, note):
    assert rules(said)[XP][1] == note


def test_time_that_is_not_experience():
    assert XP not in rules("एक महीने में दस हज़ार रुपये")
    assert XP not in rules("साल में दस महीने काम मिलता है")


@pytest.mark.parametrize("value", ["NaN", "Infinity", "-5", "twelve", "", "1e999"])
def test_malformed_numbers_are_dropped(value):
    assert ai("मैं पेंटर हूँ", "experience", value, "पेंटर", "years") == {}


# --- daily versus other pay -----------------------------------------------------------------


@pytest.mark.parametrize("said,amount,quote,language", [
    ("महीने के नौ हज़ार रुपये मिलते हैं", "9000", "नौ हज़ार रुपये", "hi"),
    ("महिन्याला नऊ हजार रुपये मिळतात", "9000", "नऊ हजार रुपये", "mr"),
    ("हफ्ते के तीन हज़ार रुपये", "3000", "तीन हज़ार रुपये", "hi"), ("आठवड्याला तीन हजार रुपये", "3000", "तीन हजार रुपये", "mr"),
    ("एक घंटे के सौ रुपये", "100", "सौ रुपये", "hi"), ("महीने में बीस दिन काम, नौ हज़ार रुपये", "9000", "नौ हज़ार रुपये", "hi"),
    ("एक फुट के बीस रुपये", "20", "बीस रुपये", "hi"),
])
def test_pay_for_another_period_is_never_a_daily_wage(said, amount, quote, language):
    assert ai(said, "daily_wage", amount, quote, "rupees", language=language) == {}
    assert WAGE not in rules(said, language)


@pytest.mark.parametrize("said,language,paise", [
    ("रोज़ के साढ़े आठ सौ रुपये", "hi", 85000), ("एक दिन के 800 रुपये", "hi", 80000), ("दिवसाला नऊशे रुपये", "mr", 90000),
    ("रोजचा पगार आठशे रुपये", "mr", 80000), ("रोज़ ₹1,200 मिलते हैं", "hi", 120000),
    ("दस साल से रोज़ आठ सौ रुपये", "hi", 80000),
])
def test_daily_pay_is_integer_paise(said, language, paise):
    value, state = rules(said, language)[WAGE]
    assert (value, state) == (paise, "clear") and type(value) is int


def test_daily_and_monthly_in_one_breath_keeps_only_daily():
    assert rules("रोज़ आठ सौ रुपये, महीने के बीस हज़ार रुपये")[WAGE] == (80000, "clear")


@pytest.mark.parametrize("said,note", [
    ("आठ सौ रुपये मिलते हैं", "pay_period"), ("आठ घंटे के रोज़ पाँच सौ रुपये", "pay_period"),
    ("रोज़ सात सौ आठ सौ रुपये", "range"), ("रोज़ सौ रुपये काट लेते हैं", "not_wages"),
    ("मुझे रोज़ हज़ार रुपये चाहिए", "not_wages"), ("रोज़ सात सौ रुपये। रोज़ नौ सौ रुपये।", "multiple_values"),
])
def test_unclear_pay_is_questioned(said, note):
    assert rules(said)[WAGE][1] == note


def test_wrong_wage_number_is_corrected_from_the_words_and_questioned():
    assert ai("रोज़ आठ सौ रुपये", "daily_wage", "8000", "रोज़ आठ सौ रुपये", "rupees") == {WAGE: (80000, "provider_mismatch")}


def test_wage_without_the_word_rupees():
    assert ai("रोज़ आठ सौ मिलते हैं", "daily_wage", "800", "आठ सौ", "rupees") == {WAGE: (80000, "unit_not_said")}
    assert ai("आठ सौ ईंटें", "daily_wage", "800", "आठ सौ", "rupees") == {}


# --- values entered by hand -----------------------------------------------------------------


@pytest.mark.parametrize("field,value", [
    ("skills", []), ("skills", [{"code": "astronaut"}]), ("skills", [{"code": "other", "spoken": " "}]),
    ("experience_months", -1), ("experience_months", 9999), ("experience_months", 1.5), ("experience_months", True),
    ("daily_wage_paise", 0), ("daily_wage_paise", 850.5), ("daily_wage_paise", "85000"), ("name", "  "),
    ("location", "x" * 81), ("name", None),
])
def test_manual_values_are_validated(field, value):
    with pytest.raises(ValueError):
        validate_manual(FieldName(field), value)
