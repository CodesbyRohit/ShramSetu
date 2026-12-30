"""Deterministic Hindi/Marathi number parsing.

Used by the offline extractor and, more importantly, to cross-check every number
an AI model returns against the words the worker actually said. Decimal only.

The word lists need review by a native Hindi and a native Marathi speaker
(see docs/IMPLEMENTATION_PLAN.md, "Interfaces for teammates").
"""

import re
from dataclasses import dataclass
from decimal import Decimal

from app.language.text import WORD, norm

_HINDI = """
एक दो तीन चार पांच छह सात आठ नौ दस
ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस बीस
इक्कीस बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस तीस
इकतीस बत्तीस तैंतीस चौंतीस पैंतीस छत्तीस सैंतीस अड़तीस उनतालीस चालीस
इकतालीस बयालीस तैंतालीस चौवालीस पैंतालीस छियालीस सैंतालीस अड़तालीस उनचास पचास
इक्यावन बावन तिरपन चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ साठ
इकसठ बासठ तिरसठ चौंसठ पैंसठ छियासठ सड़सठ अड़सठ उनहत्तर सत्तर
इकहत्तर बहत्तर तिहत्तर चौहत्तर पचहत्तर छिहत्तर सतहत्तर अठहत्तर उनासी अस्सी
इक्यासी बयासी तिरासी चौरासी पचासी छियासी सत्तासी अट्ठासी नवासी नब्बे
इक्यानवे बानवे तिरानवे चौरानवे पचानवे छियानवे सत्तानवे अट्ठानवे निन्यानवे
""".split()

_MARATHI = """
एक दोन तीन चार पाच सहा सात आठ नऊ दहा
अकरा बारा तेरा चौदा पंधरा सोळा सतरा अठरा एकोणीस वीस
एकवीस बावीस तेवीस चोवीस पंचवीस सव्वीस सत्तावीस अठ्ठावीस एकोणतीस तीस
एकतीस बत्तीस तेहतीस चौतीस पस्तीस छत्तीस सदतीस अडतीस एकोणचाळीस चाळीस
एक्केचाळीस बेचाळीस त्रेचाळीस चव्वेचाळीस पंचेचाळीस सेहेचाळीस सत्तेचाळीस अठ्ठेचाळीस एकोणपन्नास पन्नास
एक्कावन्न बावन्न त्रेपन्न चोपन्न पंचावन्न छप्पन्न सत्तावन्न अठ्ठावन्न एकोणसाठ साठ
एकसष्ट बासष्ट त्रेसष्ट चौसष्ट पासष्ट सहासष्ट सदुसष्ट अडुसष्ट एकोणसत्तर सत्तर
एक्काहत्तर बाहत्तर त्र्याहत्तर चौऱ्याहत्तर पंच्याहत्तर शहात्तर सत्याहत्तर अठ्ठ्याहत्तर एकोणऐंशी ऐंशी
एक्याऐंशी ब्याऐंशी त्र्याऐंशी चौऱ्याऐंशी पंच्याऐंशी शहाऐंशी सत्याऐंशी अठ्ठ्याऐंशी एकोणनव्वद नव्वद
एक्याण्णव ब्याण्णव त्र्याण्णव चौऱ्याण्णव पंच्याण्णव शहाण्णव सत्याण्णव अठ्ठ्याण्णव नव्व्याण्णव
""".split()

_VARIANTS = {
    "छः": 6, "छे": 6, "छ": 6, "पन्द्रह": 15, "पंद्रा": 15, "अट्ठारह": 18, "सतरह": 17,
    "अठाईस": 28, "अठ्ठाईस": 28, "पच्चिस": 25, "नऊं": 9, "अठठावीस": 28, "अट्ठावीस": 28,
}

assert len(_HINDI) == len(_MARATHI) == 99

UNITS: dict[str, dict[str, int]] = {}
_hi = {norm(w): i for i, w in enumerate(_HINDI, 1)}
_mr = {norm(w): i for i, w in enumerate(_MARATHI, 1)}
_var = {norm(w): n for w, n in _VARIANTS.items()}
# Same-language words win; the other language is a fallback for code-mixing.
UNITS["hi"] = {**_mr, **_var, **_hi}
UNITS["mr"] = {**_hi, **_var, **_mr}
UNITS["hi"].pop(norm("तेरा"), None)  # Hindi "yours", not Marathi 13

FIXED = {norm(k): Decimal(v) for k, v in {
    "डेढ़": "1.5", "ढाई": "2.5", "दीड": "1.5", "अडीच": "2.5",
}.items()}
FRACTIONS = {norm(k): Decimal(v) for k, v in {
    "साढ़े": "0.5", "साडे": "0.5", "सवा": "0.25", "सव्वा": "0.25",
    "पौने": "-0.25", "पावणे": "-0.25", "पाउणे": "-0.25",
}.items()}
MULTIPLIERS = {norm(k): v for k, v in {
    "सौ": 100, "शंभर": 100, "हज़ार": 1000, "लाख": 100000, "hundred": 100, "thousand": 1000,
}.items()}

WORD_REST = re.compile(rf"[{WORD}]*")
TOKEN = re.compile(rf"\d[\d,]*(?:\.\d+)?|[{WORD}]+")
RANGE_GAP = re.compile(r"^\s*(?:[-–—/]|से|ते|या|किंवा|to|or)?\s*$")
APPROXIMATE = re.compile("|".join(norm(w) for w in (
    "करीब", "क़रीब", "लगभग", "तकरीबन", "अंदाज", "अंदाजे", "साधारण", "जवळपास", "जवळजवळ", "शायद", "around", "about",
)))


@dataclass(frozen=True)
class Number:
    value: Decimal
    start: int
    end: int


def _marathi_hundreds(token: str, units: dict[str, int]) -> Decimal | None:
    """नऊशे = 900, साडेआठशे = 850, दीडशे = 150."""
    if not token.endswith("शे") or len(token) < 4:
        return None
    stem = token[:-2]
    if stem in FIXED:
        return FIXED[stem] * 100
    for fraction, delta in FRACTIONS.items():
        if stem.startswith(fraction) and stem[len(fraction):] in units:
            return (units[stem[len(fraction):]] + delta) * 100
    return Decimal(units[stem] * 100) if stem in units else None


def parse_numbers(text: str, language: str = "hi") -> list[Number]:
    """Every number in *normalised* text, in order."""
    units = UNITS.get(language, UNITS["hi"])
    found: list[Number] = []
    total, current, fraction = Decimal(0), None, None
    start = end = -1
    last_multiplier = None

    def flush() -> None:
        nonlocal total, current, fraction, start, end, last_multiplier
        if start >= 0 and (current is not None or last_multiplier is not None):
            found.append(Number(total + (current or 0), start, end))
        total, current, fraction, start, end, last_multiplier = Decimal(0), None, None, -1, -1, None

    for match in TOKEN.finditer(text):
        token = match.group()
        if start >= 0 and text[end : match.start()].strip():
            flush()  # punctuation or a hyphen separates numbers

        value = None
        if token[0].isdigit():
            value = Decimal(token.replace(",", ""))
        elif token in FIXED:
            value = FIXED[token]
        elif token in units:
            value = Decimal(units[token])
        hundreds = _marathi_hundreds(token, units)

        if token in FRACTIONS:
            if current is not None or fraction is not None:
                flush()
            fraction = FRACTIONS[token]
        elif value is not None:
            if current is not None:
                flush()
            current = value + (fraction or 0)
            fraction = None
        elif hundreds is not None:
            if fraction is not None:  # "साडे आठशे" written as two words
                hundreds, fraction = hundreds + fraction * 100, None
            if current is not None or (last_multiplier or 1001) <= 100:
                flush()
            total += hundreds
            last_multiplier = 100
        elif token in MULTIPLIERS:
            size = MULTIPLIERS[token]
            if last_multiplier is not None and last_multiplier <= size:
                flush()
            if current is None:
                current = Decimal(1) + (fraction or 0)
                fraction = None
            total += current * size
            current, last_multiplier = None, size
        else:
            flush()
            continue
        if start < 0:
            start = match.start()
        end = match.end()
    flush()
    return found


@dataclass(frozen=True)
class Quantity:
    value: Decimal
    start: int
    end: int
    is_range: bool
    is_approximate: bool


def quantities_before(text: str, unit: re.Pattern[str], language: str) -> list[Quantity]:
    """Numbers directly followed by a unit word, flagging ranges ("छह-सात साल")."""
    numbers = parse_numbers(text, language)
    result = []
    for match in unit.finditer(text):
        unit_end = WORD_REST.match(text, match.end()).end()  # quote the whole word, not its stem
        for i, number in enumerate(numbers):
            if number.end <= match.start() and not text[number.end : match.start()].strip():
                previous = numbers[i - 1] if i else None
                is_range = bool(
                    previous
                    and previous.value < number.value
                    and RANGE_GAP.match(text[previous.end : number.start])
                )
                first = previous.start if is_range and previous else number.start
                lead = text[max(0, first - 14) : first]
                result.append(Quantity(
                    number.value, first, unit_end, is_range, bool(APPROXIMATE.search(lead)),
                ))
    return result
