"""Offline extractor: real pattern matching over a small vocabulary. No AI, no network.

It proposes generously; `app.grounding` applies the same checks to it as to an AI model.
"""

import re

from app.extraction import Fact, FieldName
from app.language import lexicon as lx
from app.language.numbers import parse_numbers
from app.language.readings import Statement, places_in, skills_in
from app.language.text import WORD, Normalised, clauses, normalise


def _plain(value) -> str:
    text = format(value, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


class OfflineRulesExtractor:
    name = "offline_rules"
    model = "lexicon-v2"
    sends_text_to = None

    def extract(self, transcript: str, language: str, target: FieldName | None) -> list[Fact]:
        n = normalise(transcript)
        facts: list[Fact] = []
        for start, end in clauses(n.text):
            facts += self._clause(n, start, end, language)
        if target is not None and not any(FIELD_OF[f.field] is target for f in facts):
            facts += self._bare_answer(n, language, target)
        return facts

    def _clause(self, n: Normalised, start: int, end: int, language: str) -> list[Fact]:
        clause, quote = n.text[start:end], n.quote(start, end)
        facts: list[Fact] = []
        if match := lx.NAME.search(clause):
            words = []
            for word in re.finditer(rf"[{WORD}]+", match.group(1)):
                if word.group() in lx.NAME_STOP or len(words) == 3:
                    break
                words.append((word.start(), word.end()))
            if words:
                base = start + match.start(1)
                facts.append(_fact("name", n.quote(base + words[0][0], base + words[-1][1]), quote))
        for code, match in skills_in(clause):
            facts.append(_fact("skill", n.quote(start + match.start(), start + match.end()), quote, skill=code))
        for place in places_in(clause):
            facts.append(_fact("location", place, quote))

        # The clause is read alone here only to find quotes; context is judged in grounding.
        alone = Statement(quote, language)
        for d in alone.durations:
            amount, unit = (d.months, "months") if len(d.parts) > 1 else d.parts[0]
            facts.append(_fact("experience", _plain(amount), _quote(quote, d), unit=unit))
        for p in alone.pays:
            facts.append(_fact("daily_wage", _plain(p.rupees), _quote(quote, p), unit="rupees"))
        return facts

    def _bare_answer(self, n: Normalised, language: str, target: FieldName) -> list[Fact]:
        """A short reply to a direct question ("दस", "धुले"). Always marked uncertain."""
        whole = n.original.strip(" .,।")
        words = re.findall(rf"[{WORD}]+", n.text)
        if not words or lx.NEGATION.search(n.text):
            return []
        if target in (FieldName.EXPERIENCE, FieldName.WAGE):
            numbers = parse_numbers(n.text, language)
            if len(numbers) != 1:
                return []
            kind, unit = ("experience", "years") if target is FieldName.EXPERIENCE else ("daily_wage", "rupees")
            return [_fact(kind, _plain(numbers[0].value), whole, unit=unit, certain=False)]
        if len(words) > 3:
            return []
        if target is FieldName.SKILLS:
            return [_fact("skill", whole, whole, skill=lx.SkillCode.OTHER, certain=False)]
        return [_fact("name" if target is FieldName.NAME else "location", whole, whole, certain=False)]


FIELD_OF = {
    "name": FieldName.NAME, "skill": FieldName.SKILLS, "experience": FieldName.EXPERIENCE,
    "location": FieldName.LOCATION, "daily_wage": FieldName.WAGE,
}


def _quote(clause: str, reading) -> str:
    """The reading's original spelling. Falls back to the clause if whitespace was collapsed."""
    n = normalise(clause)
    return n.quote(reading.start, reading.end) if len(n.text) >= reading.end else clause


def _fact(field, value, evidence, unit="none", skill="none", certain=True) -> Fact:
    return Fact(field=field, value=value[:120], unit=unit, skill_code=skill, evidence=evidence[:400], certain=certain)
