"""Decide which proposed facts reach the worker, and which need their attention.

Providers only propose. For each proposal the worker's own words are read again by
rules (`app.language.readings`), and those readings win:

  dropped    quote not in the transcript; value not supported by the quote; negated;
             about someone else; an age; monthly, weekly, hourly or piece pay
  uncertain  ranges, approximations, contradictions, wishes, unclear pay period,
             trades outside the known list, or a provider that disagreed with the words
  clear      everything else, still subject to the worker's confirmation
"""

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from app.extraction import MAX_DAILY_WAGE_PAISE, MAX_EXPERIENCE_MONTHS, Fact, FieldName
from app.language import lexicon as lx
from app.language.lexicon import SkillCode
from app.language.numbers import parse_numbers
from app.language.readings import Statement, Verdict, canonical, places_in, skills_in
from app.language.text import WORD, norm

CONTRADICTION = "contradiction"
MULTIPLE = "multiple_values"
MISMATCH = "provider_mismatch"
UNSUPPORTED = "unverified_skill"
UNCLEAR = "unclear"
NO_UNIT = "unit_not_said"


@dataclass
class Proposal:
    field: FieldName
    value: Any
    evidence: str
    certain: bool
    note: str | None = None


def _occurrences(needle: str, text: str) -> list[int]:
    return [m.start() for m in re.finditer(re.escape(needle), text)] if needle else []


def _combine(results: list[tuple[Verdict, str | None]]) -> tuple[Verdict, str | None]:
    """The same words can appear twice, once affirmed and once not: then ask."""
    if len({v for v, _ in results}) > 1:
        return Verdict.DOUBT, next(n for v, n in results if n)
    return results[0]


def _tokens(text: str) -> list[str]:
    return re.findall(rf"[{WORD}]+", norm(text))


def _said(value: str, evidence: str) -> bool:
    """Each word of the value was said, allowing for case endings (पुणे ~ पुण्यात)."""
    words, wanted = _tokens(evidence), _tokens(value)
    return bool(wanted) and all(any(w.startswith(v[: max(2, -(-len(v) * 6 // 10))]) for w in words) for v in wanted)


def _amount(text: str) -> Decimal | None:
    try:
        amount = Decimal(text.replace(",", "").strip())
    except InvalidOperation:
        return None
    return amount if amount.is_finite() and amount >= 0 else None


class _Grounder:
    def __init__(self, transcript: str, language: str, target: FieldName | None):
        self.s = Statement(transcript, language)
        self.language = language
        self.target = target

    def ground(self, facts: list[Fact]) -> list[Proposal]:
        facts = [f for f in facts if canonical(f.evidence) and canonical(f.evidence) in self.s.text]
        proposals = []
        if skills := self._skills([f for f in facts if f.field == "skill"]):
            proposals.append(skills)
        readers = {
            "name": self._name, "location": self._location, "experience": self._experience, "daily_wage": self._wage,
        }
        for kind, read in readers.items():
            found = [p for f in facts if f.field == kind and (p := read(f))]
            if found:
                proposals.append(self._merge(found))
        return proposals

    @staticmethod
    def _merge(found: list[Proposal]) -> Proposal:
        last = found[-1]
        if any(p.value != last.value for p in found):
            quotes = list(dict.fromkeys(p.evidence for p in found))
            return Proposal(last.field, last.value, " … ".join(quotes), False, MULTIPLE)
        return next((p for p in found if not p.certain), last)

    @staticmethod
    def _proposal(field: FieldName, value: Any, fact: Fact, verdict: Verdict, note: str | None) -> Proposal | None:
        if verdict is Verdict.REJECT:
            return None
        certain = verdict is Verdict.OK and fact.certain
        return Proposal(field, value, fact.evidence, certain, None if certain else note or UNCLEAR)

    # --- skills ---------------------------------------------------------------------

    def _skills(self, facts: list[Fact]) -> Proposal | None:
        kept: dict[str, dict[str, str]] = {}
        quotes: list[str] = []
        doubt: str | None = None
        for fact in facts:
            result = self._skill(fact)
            if result is None:
                continue
            code, verdict, note = result
            spoken = fact.value.strip()
            kept.setdefault(code.value if code is not SkillCode.OTHER else f"other:{norm(spoken)}",
                            {"code": code.value, "spoken": spoken})
            if fact.evidence not in quotes:
                quotes.append(fact.evidence)
            if verdict is not Verdict.OK or not fact.certain:
                doubt = doubt or note or UNCLEAR
        if not kept:
            return None
        return Proposal(FieldName.SKILLS, list(kept.values()), " … ".join(quotes), doubt is None, doubt)

    def _skill(self, fact: Fact) -> tuple[SkillCode, Verdict, str | None] | None:
        evidence, value = canonical(fact.evidence), canonical(fact.value)
        claimed = None if fact.skill_code == "none" else SkillCode(fact.skill_code)
        # The trade must be in the words themselves, not only in the model's code.
        anchor = value if value and value in evidence else None
        in_value = {code for code, _ in skills_in(anchor or "")}
        in_quote = {code for code, _ in skills_in(evidence)}
        known = in_value or in_quote
        note = None
        if known:
            if claimed in known:
                code = claimed
            elif len(known) == 1:
                code = next(iter(known))  # trust the words, but let the worker check
                note = None if claimed in (None, SkillCode.OTHER) else MISMATCH
            else:
                return None
            spans = [(a, b) for c, a, b in self.s.skill_mentions() if c is code]
        else:
            if anchor is None or len(anchor) < 2:
                return None  # nothing in the quote supports this value
            code, note = claimed or SkillCode.OTHER, UNSUPPORTED
            spans = [(a, a + len(anchor)) for a in _occurrences(anchor, self.s.text)]
        if not spans:
            return None
        verdicts = [self.s.skill_verdict(a, b) for a, b in spans]
        verdict, why = _combine(verdicts)
        if verdict is Verdict.REJECT:
            return None
        if len({v for v, _ in verdicts}) > 1 and any(v is Verdict.REJECT for v, _ in verdicts):
            why = CONTRADICTION
        return code, max(verdict, Verdict.DOUBT if note else Verdict.OK), why or note

    # --- name and place ---------------------------------------------------------------

    def _anchor(self, evidence: str, inner: tuple[int, int]) -> list[tuple[int, int]]:
        return [(at + inner[0], at + inner[1]) for at in _occurrences(evidence, self.s.text)]

    def _name(self, fact: Fact) -> Proposal | None:
        value = re.sub(r"\s+", " ", fact.value).strip(" .,।")
        if not _said(value, fact.evidence) or any(parse_numbers(t, self.language) for t in _tokens(value)):
            return None
        spans = self._anchor(canonical(fact.evidence), (0, len(canonical(fact.evidence))))
        verdict, note = _combine([self.s.about_the_speaker(a, b) for a, b in spans])
        return self._proposal(FieldName.NAME, value, fact, verdict, note)

    def _location(self, fact: Fact) -> Proposal | None:
        evidence = canonical(fact.evidence)
        value = re.sub(r"\s+", " ", fact.value).strip(" .,।")
        listed = places_in(norm(value))
        said = places_in(evidence)
        if listed:
            place = next(iter(listed))
            if place not in said:
                return None
            value, inner = place, said[place]
        else:
            if not _said(value, fact.evidence):
                return None
            stem = _tokens(value)[0][:2]
            at = re.search(rf"(?<![{WORD}]){re.escape(stem)}[{WORD}]*", evidence)
            inner = at.span() if at else (0, len(evidence))
        verdict, note = _combine([self.s.place_verdict(a, b) for a, b in self._anchor(evidence, inner)])
        return self._proposal(FieldName.LOCATION, value, fact, verdict, note)

    # --- numbers ----------------------------------------------------------------------

    def _overlapping(self, fact: Fact, readings: list) -> list:
        evidence = canonical(fact.evidence)
        spans = [(a, a + len(evidence)) for a in _occurrences(evidence, self.s.text)]
        return [r for r in readings if any(a < r.end and r.start < b for a, b in spans)]

    def _bare_number(self, fact: Fact, amount: Decimal) -> bool:
        """A reply like "दस" to a direct question: the number was said, the unit was not."""
        numbers = parse_numbers(canonical(fact.evidence), self.language)
        return [n.value for n in numbers] == [amount]

    def _experience(self, fact: Fact) -> Proposal | None:
        amount = _amount(fact.value)
        if amount is None or fact.unit not in ("years", "months"):
            return None
        claimed = amount * (12 if fact.unit == "years" else 1)
        readings = self._overlapping(fact, self.s.durations)
        if not readings:
            asked = self.target is FieldName.EXPERIENCE and not lx.AGE_WORD.search(self.s.text)
            if asked and self._bare_number(fact, amount):
                return self._experience_value(fact, claimed, Verdict.DOUBT, NO_UNIT)
            return None
        usable = [r for r in readings if r.verdict is not Verdict.REJECT]
        if not usable:
            return None
        agrees = [r for r in usable if claimed == r.months or (amount, fact.unit) in r.parts]
        if not agrees and len(usable) > 1:
            return None
        reading = (agrees or usable)[0]
        verdict, note = reading.verdict, reading.note
        same_words = canonical(fact.evidence) == self.s.text[reading.start : reading.end]
        if len(usable) < len(readings) and same_words:  # e.g. "दस साल" said once as age, once as experience
            verdict, note = max(verdict, Verdict.DOUBT), note or CONTRADICTION
        if not agrees:
            verdict, note = max(verdict, Verdict.DOUBT), note or MISMATCH
        about, why = self.s.about_the_speaker(reading.start, reading.end)
        if about is not Verdict.OK:
            verdict, note = max(verdict, about), why
        return self._experience_value(fact, reading.months, verdict, note)

    def _experience_value(self, fact: Fact, months: Decimal, verdict: Verdict, note: str | None) -> Proposal | None:
        if months != months.to_integral_value() or not 0 <= months <= MAX_EXPERIENCE_MONTHS:
            return None
        return self._proposal(FieldName.EXPERIENCE, int(months), fact, verdict, note)

    def _wage(self, fact: Fact) -> Proposal | None:
        amount = _amount(fact.value)
        if amount is None or fact.unit != "rupees":
            return None
        readings = self._overlapping(fact, self.s.pays)
        if not readings:
            durations = self._overlapping(fact, self.s.durations)
            clause = self.s.clause_at(self.s.text.index(canonical(fact.evidence)))
            daily, other = self.s.pay_periods(clause.text, clause.start)
            asked = self.target is FieldName.WAGE or daily
            if asked and not other and not durations and self._bare_number(fact, amount):
                about, why = self.s.about_the_speaker(clause.start, clause.start)
                return self._wage_value(fact, amount, max(Verdict.DOUBT, about), why or NO_UNIT)
            return None
        usable = [r for r in readings if r.verdict is not Verdict.REJECT]
        agrees = [r for r in usable if r.rupees == amount]
        if not usable or (not agrees and len(usable) > 1):
            return None
        reading = (agrees or usable)[0]
        verdict, note = reading.verdict, reading.note
        if not agrees:
            verdict, note = max(verdict, Verdict.DOUBT), note or MISMATCH
        about, why = self.s.about_the_speaker(reading.start, reading.end)
        if about is not Verdict.OK:
            verdict, note = max(verdict, about), why
        return self._wage_value(fact, reading.rupees, verdict, note)

    def _wage_value(self, fact: Fact, rupees: Decimal, verdict: Verdict, note: str | None) -> Proposal | None:
        paise = rupees * 100
        if paise != paise.to_integral_value() or not 1 <= paise <= MAX_DAILY_WAGE_PAISE:
            return None  # an impossible value is worse than none: ask instead
        return self._proposal(FieldName.WAGE, int(paise), fact, verdict, note)


def ground(facts: list[Fact], transcript: str, language: str, target: FieldName | None = None) -> list[Proposal]:
    return _Grounder(transcript, language, target).ground(facts)
