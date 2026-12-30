"""What the worker's words say, worked out by rules rather than by a model.

`grounding` compares every AI proposal with these readings. Each reading carries a
verdict: OK, DOUBT (ask the worker) or REJECT (the words say something else, such as
an age or a monthly salary).
"""

import re
from dataclasses import dataclass, field
from decimal import Decimal
from enum import IntEnum

from app.language import lexicon as lx
from app.language.numbers import APPROXIMATE, RANGE_GAP, Number, parse_numbers
from app.language.text import WORD, WORD_END, WORD_START, clauses, norm


class Verdict(IntEnum):
    OK = 0
    DOUBT = 1
    REJECT = 2


def _any(*words: str, whole: bool = True) -> re.Pattern[str]:
    end = WORD_END if whole else ""
    return re.compile(WORD_START + "(?:" + "|".join(re.escape(norm(w)) for w in words) + ")" + end)


FIRST_PERSON = _any("मैं", "मैंने", "मुझे", "मुझको", "हूँ", "मी", "मला", "मैने", "i", "i'm")
# Employers and contractors are left out on purpose: "ठेकेदार रोज़ आठ सौ देता है" is about the worker's pay.
_RELATIVES = _any(
    "भाई", "बहन", "पिता", "पापा", "पति", "पत्नी", "बेटा", "बेटे", "बेटी", "दोस्त", "चाचा", "ससुर", "भाऊ", "भावा", "बहीण",
    "बहिण", "वडील", "वडिल", "नवरा", "नवऱ्या", "बायको", "मुलगा", "मुलगी", "मुला", "मित्र", "brother", "father", "husband",
    "wife", "friend", whole=False,
)
_MOTHER = {"hi": _any("माँ", "मम्मी"), "mr": _any("आई", "आईला", "आईने", "आईचं", "आईची")}  # Hindi "आई" means "came"
WISH = _any(
    "सीखना", "सीख रहा", "सीख रही", "सीखूंगा", "सीखूंगी", "बनना", "चाहता", "चाहती", "चाहिए", "शिकायच", "शिकत", "शिकणार",
    "करायचं आहे", "पाहिजे", "हवं", "हवा", "want", "learn", whole=False,
)
JOINER = _any("और", "तथा", "आणि", "व", "and")
SENTENCE_END = re.compile(r"[।;!?\n]|(?<!\d)\.|\.(?!\d)")

EXPERIENCE_NOUN = r"(?:अनुभव|तजुर्ब|एक्सपीरियंस|experience|काम)"
AFTER_AGE = re.compile(rf"\s+(?:का|की|के)\s+(?!{EXPERIENCE_NOUN})|\s*old")
AFTER_AGO = re.compile(rf"\s+(?:पहले|पूर्वी|आधी|ago){WORD_END}")
AFTER_WITHIN = re.compile(rf"\s+(?:में|मे){WORD_END}")
MARATHI_GENITIVE = re.compile(r"(?:चा|ची|चे|च्या)$")
YEARLY_FRAME = re.compile(rf"(?:साल|वर्ष)\s+(?:में|मे)\s*$|{WORD_START}वर्षा(?:त|तून)\s*$")
DAY_WORD = _any("दिन", "दिवस", "दिवसा", "दिवसाला", "दिवसाचे", "day")
EVERY_DAY = _any("रोज", "दररोज", "रोजाना", "दिहाड़ी", "हजेरी", "हाजिरी", "प्रतिदिन", "daily", "per day", whole=False)
OTHER_PERIOD = _any(
    "महीन", "महिन", "मासिक", "तनख्वाह", "हफ्त", "हफ़्त", "सप्ताह", "आठवड", "घंट", "तास", "साल", "सालाना", "वर्ष",
    "फुट", "फूट", "ठेके पर", "ठेका", "ठेक्याने", "month", "week", "hour", "year", "sq", whole=False,
)
NOT_WAGES = _any(
    "उधार", "कर्ज", "एडवांस", "ॲडवान्स", "अॅडवान्स", "उचल", "काट", "कापल", "कापत", "बाकी", "किराया", "भाड", "जुर्माना", "दंड",
    "advance", "loan", whole=False,
)
WANTED_PAY = _any("चाहिए", "पाहिजे", "हवे", "हवेत", "मांगता", "मांगती", "want", whole=False)
ORIGIN = _any("गांव", "गाव", "गावी", "मूल", "मूळ", "से आया", "से आई", "से हूं", "हून आलो", "हून आले", "पहले", "आधी", whole=False)


@dataclass(frozen=True)
class Clause:
    start: int
    end: int
    text: str
    sentence: int


@dataclass
class Duration:
    """A spoken length of time, e.g. "दो साल छह महीने" is one reading of 30 months."""

    parts: list[tuple[Decimal, str]]  # (amount, "years" | "months")
    start: int
    end: int
    verdict: Verdict = Verdict.OK
    note: str | None = None
    number_spans: list[tuple[int, int]] = field(default_factory=list)

    @property
    def months(self) -> Decimal:
        return sum((a * (12 if u == "years" else 1) for a, u in self.parts), Decimal(0))


@dataclass
class Pay:
    rupees: Decimal
    start: int
    end: int
    verdict: Verdict
    note: str | None


class Statement:
    """A transcript with its clauses and readings. Offsets are into `text`."""

    def __init__(self, transcript: str, language: str):
        self.language = language
        self.text = canonical(transcript)
        self.clauses = [
            Clause(a, b, self.text[a:b], len(SENTENCE_END.findall(self.text[:a]))) for a, b in clauses(self.text)
        ]
        self.numbers = parse_numbers(self.text, language)
        self.durations = [d for c in self.clauses for d in self._durations(c)]
        self.pays = [p for c in self.clauses for p in self._pays(c)]

    # --- context ------------------------------------------------------------------

    def clause_at(self, position: int) -> Clause:
        return next((c for c in self.clauses if c.start <= position < c.end), Clause(0, 0, "", -1))

    def about_the_speaker(self, start: int, end: int) -> tuple[Verdict, str | None]:
        """Is the thing said at [start, end) affirmed, and is it about the speaker?"""
        clause = self.clause_at(start)
        after = self.text[end : clause.end]
        negation = lx.NEGATION.search(after)
        if negation:
            if JOINER.search(after[: negation.start()]):
                return Verdict.DOUBT, "negated"
            return Verdict.REJECT, "negated"
        if lx.NEGATION.search(self.text[clause.start : start]):
            return Verdict.DOUBT, "negated"

        if self._someone_else(clause):
            mine = FIRST_PERSON.search(clause.text)
            return (Verdict.DOUBT if mine else Verdict.REJECT), "someone_else"
        if not FIRST_PERSON.search(clause.text):
            before = [c for c in self.clauses if c.end <= clause.start and c.sentence == clause.sentence]
            for earlier in reversed(before):
                if FIRST_PERSON.search(earlier.text):
                    break
                if self._someone_else(earlier):
                    return Verdict.DOUBT, "someone_else"
        return Verdict.OK, None

    def _someone_else(self, clause: Clause) -> bool:
        return bool(_RELATIVES.search(clause.text) or _MOTHER[self.language].search(clause.text))

    # --- numbers ------------------------------------------------------------------

    def _numbers_in(self, c: Clause) -> list[Number]:
        return [n for n in self.numbers if c.start <= n.start < c.end]

    def _range_start(self, number: Number) -> int | None:
        i = self.numbers.index(number)
        if i == 0:
            return None
        previous = self.numbers[i - 1]
        gap = self.text[previous.end : number.start]
        return previous.start if previous.value < number.value and RANGE_GAP.match(gap) else None

    def _quality(self, number: Number) -> tuple[int, Verdict, str | None]:
        """Start of the whole expression, and whether it is a range or approximate."""
        first = self._range_start(number)
        if first is not None:
            return first, Verdict.DOUBT, "range"
        if APPROXIMATE.search(self.text[max(0, number.start - 14) : number.start]):
            return number.start, Verdict.DOUBT, "approximate"
        return number.start, Verdict.OK, None

    def _durations(self, c: Clause) -> list[Duration]:
        found: list[Duration] = []
        for number in self._numbers_in(c):
            for unit, pattern in (("years", lx.YEARS), ("months", lx.MONTHS)):
                gap = re.compile(r"\s*").match(self.text, number.end).end()
                hit = pattern.match(self.text, gap)
                if not hit:
                    continue
                end = re.compile(rf"[{WORD}]*").match(self.text, hit.end()).end()
                start, verdict, note = self._quality(number)
                last = found[-1] if found else None
                if last and unit == "months" and last.parts[-1][1] == "years" and re.fullmatch(
                    r"\s*(?:और|आणि|व)?\s*", self.text[last.end : start]
                ):
                    last.parts.append((number.value, unit))
                    last.number_spans.append((number.start, number.end))
                    last.end = end
                    self._classify(c, last)
                    continue
                duration = Duration([(number.value, unit)], start, end, verdict, note, [(number.start, number.end)])
                self._classify(c, duration)
                found.append(duration)
        return found

    def _classify(self, c: Clause, d: Duration) -> None:
        """Age, "ten years ago" and "in six months" are not experience."""
        word = re.search(rf"[{WORD}]+$", self.text[: d.end]).group()
        after = self.text[d.end : c.end]
        before = self.text[c.start : d.start]
        names_experience = re.match(rf"\s*(?:का|की|के)?\s*{EXPERIENCE_NOUN}", after)
        ages = list(lx.AGE_WORD.finditer(before))
        age_applies = ages and not any(ages[-1].end() + c.start <= n.start < d.start for n in self._numbers_in(c))
        is_age = age_applies or AFTER_AGE.match(after) or (MARATHI_GENITIVE.search(word))
        if YEARLY_FRAME.search(before) or AFTER_WITHIN.match(after):
            d.verdict, d.note = Verdict.REJECT, "not_experience"
        elif is_age and not names_experience:
            d.verdict, d.note = Verdict.REJECT, "age"
        elif AFTER_AGO.match(after) or "पूर्वी" in word:
            d.verdict, d.note = max(d.verdict, Verdict.DOUBT), "time_ago"

    def pay_periods(self, text: str, offset: int) -> tuple[bool, bool]:
        """(daily, other) pay periods named in the text. "बीस दिन" counts days; it is not a rate."""
        daily = bool(EVERY_DAY.search(text))
        for day in DAY_WORD.finditer(text):
            at = offset + day.start()
            counted = any(n.end <= at and not self.text[n.end : at].strip() and n.value != 1 for n in self.numbers)
            daily = daily or not counted
        since = re.compile(rf"[{WORD}]*(?:पासून|\s+(?:से|झाल))")  # "दस साल से" is how long, not how paid
        return daily, any(not since.match(text, m.end()) for m in OTHER_PERIOD.finditer(text))

    def _pays(self, c: Clause) -> list[Pay]:
        found = []
        for number in self._numbers_in(c):
            after = re.match(r"\s*", self.text[number.end :]).end() + number.end
            suffix = lx.RUPEES.match(self.text, after)
            prefix = re.search(r"(?:₹|rs\.?|रु\.?)\s*$", self.text[c.start : number.start])
            if not (suffix or prefix):
                continue
            end = re.compile(rf"[{WORD}]*").match(self.text, suffix.end()).end() if suffix else number.end
            start, verdict, note = self._quality(number)
            daily, other = self.pay_periods(c.text, c.start)
            if not daily and not other:
                neighbours = [n for n in self.clauses if n.sentence == c.sentence and n is not c and n.end <= c.start]
                if any(self.pay_periods(n.text, n.start)[1] for n in neighbours):
                    other = True
            if other and not daily:
                verdict, note = Verdict.REJECT, "not_daily"
            elif other or not daily:
                verdict, note = Verdict.DOUBT, "pay_period"
            if verdict is not Verdict.REJECT and (NOT_WAGES.search(c.text) or WANTED_PAY.search(c.text)):
                verdict, note = Verdict.DOUBT, "not_wages"
            found.append(Pay(number.value, start, end, verdict, note))
        return found

    # --- trades and places ----------------------------------------------------------

    def skill_mentions(self) -> list[tuple[lx.SkillCode, int, int]]:
        return [(code, m.start(), m.end()) for code, m in skills_in(self.text)]

    def skill_verdict(self, start: int, end: int) -> tuple[Verdict, str | None]:
        verdict, note = self.about_the_speaker(start, end)
        if verdict is Verdict.OK and WISH.search(self.clause_at(start).text):
            return Verdict.DOUBT, "wish"
        return verdict, note

    def place_verdict(self, start: int, end: int) -> tuple[Verdict, str | None]:
        verdict, note = self.about_the_speaker(start, end)
        if verdict is Verdict.OK and ORIGIN.search(self.clause_at(start).text):
            return Verdict.DOUBT, "origin"
        return verdict, note


def canonical(text: str) -> str:
    """Normalised text on one line; line breaks still end a sentence."""
    return norm(text.replace("\r", "").replace("\n", " । "))


GENERIC_CRAFTSMAN = norm("मिस्त्री")


def skills_in(text: str) -> list[tuple[lx.SkillCode, re.Match[str]]]:
    """Known trades in normalised text. "प्लंबर मिस्त्री" is a plumber, not also a mason."""
    hits = [(code, m) for code, pattern in lx.SKILL_PATTERNS.items() for m in pattern.finditer(text)]
    ends = {m.end(): code for code, m in hits if code is not lx.SkillCode.MASON}
    kept = []
    for code, m in hits:
        if code is lx.SkillCode.MASON and m.group() == GENERIC_CRAFTSMAN:
            before = text[: m.start()].rstrip()
            word_start = max(before.rfind(" "), -1) + 1
            if any(word_start < end <= len(before) for end in ends):
                continue
        kept.append((code, m))
    return sorted(kept, key=lambda hit: hit[1].start())


def places_in(text: str) -> dict[str, tuple[int, int]]:
    found = {place: m.span() for place, pattern in lx.PLACE_PATTERNS.items() if (m := pattern.search(text))}
    # "नवी मुंबई" also contains "मुंबई": keep the longest overlapping match.
    return {
        place: (a, b) for place, (a, b) in found.items()
        if not any(p != place and c <= a and b <= d for p, (c, d) in found.items())
    }
