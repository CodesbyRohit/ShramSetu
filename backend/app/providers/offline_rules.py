"""Offline extractor: real pattern matching over a small vocabulary. No AI, no network."""

import re

from app.extraction import Fact, FieldName
from app.language import lexicon as lx
from app.language.numbers import parse_numbers, quantities_before
from app.language.text import WORD, Normalised, clauses, normalise


def _plain(value) -> str:
    text = format(value, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


class OfflineRulesExtractor:
    name = "offline_rules"
    model = "lexicon-v1"
    sends_text_to = None

    def extract(self, transcript: str, language: str, target: FieldName | None) -> list[Fact]:
        n = normalise(transcript)
        facts: list[Fact] = []
        for start, end in clauses(n.text):
            facts += self._clause(n, start, end, language)
        if target is not None and not any(_field_of(f) is target for f in facts):
            facts += self._bare_answer(n, language, target)
        return facts

    def _clause(self, n: Normalised, start: int, end: int, language: str) -> list[Fact]:
        clause = n.text[start:end]
        quote = n.quote(start, end)
        facts: list[Fact] = []

        if match := lx.NAME.search(clause):
            words = []
            for word in re.finditer(rf"[{WORD}]+", match.group(1)):
                if word.group() in lx.NAME_STOP or len(words) == 3:
                    break
                words.append((word.start(), word.end()))
            if words:
                base = start + match.start(1)
                value = n.quote(base + words[0][0], base + words[-1][1])
                facts.append(_fact("name", value, quote))

        if lx.NEGATION.search(clause):
            return facts  # "प्लंबर का काम नहीं आता" must not become a skill

        for code, pattern in lx.SKILL_PATTERNS.items():
            if match := pattern.search(clause):
                spoken = n.quote(start + match.start(), start + match.end())
                facts.append(_fact("skill", spoken, quote, skill=code))

        found = {}
        for place, pattern in lx.PLACE_PATTERNS.items():
            if match := pattern.search(clause):
                found[place] = match.span()
        # "नवी मुंबई" also contains "मुंबई": keep the longest overlapping match.
        for place, (a, b) in found.items():
            if not any(p != place and c <= a and b <= d for p, (c, d) in found.items()):
                facts.append(_fact("location", place, quote))

        if not lx.AGE.search(clause):
            for unit, pattern in (("years", lx.YEARS), ("months", lx.MONTHS)):
                for q in quantities_before(clause, pattern, language):
                    evidence = n.quote(start + q.start, start + q.end)
                    facts.append(_fact(
                        "experience", _plain(q.value), evidence, unit=unit,
                        certain=not (q.is_range or q.is_approximate),
                    ))

        for q in quantities_before(clause, lx.RUPEES, language):
            daily = bool(lx.DAILY.search(clause))
            if lx.MONTHLY.search(clause) and not daily:
                continue
            facts.append(_fact(
                "daily_wage", _plain(q.value), n.quote(start + q.start, start + q.end), unit="rupees",
                certain=daily and not (q.is_range or q.is_approximate),
            ))
        return facts

    def _bare_answer(self, n: Normalised, language: str, target: FieldName) -> list[Fact]:
        """A short reply to a direct question ("दस", "धुले"). Always marked uncertain."""
        whole = n.original.strip(" .,।")
        words = re.findall(rf"[{WORD}]+", n.text)
        if not words or lx.NEGATION.search(n.text):
            return []
        if target in (FieldName.EXPERIENCE, FieldName.WAGE):
            numbers = parse_numbers(n.text, language)
            if len(numbers) != 1 or lx.AGE.search(n.text):
                return []
            kind, unit = ("experience", "years") if target is FieldName.EXPERIENCE else ("daily_wage", "rupees")
            return [_fact(kind, _plain(numbers[0].value), whole, unit=unit, certain=False)]
        if len(words) > 3:
            return []
        if target is FieldName.SKILLS:
            return [_fact("skill", whole, whole, skill=lx.SkillCode.OTHER, certain=False)]
        return [_fact("name" if target is FieldName.NAME else "location", whole, whole, certain=False)]


def _field_of(fact: Fact) -> FieldName:
    return {
        "name": FieldName.NAME, "skill": FieldName.SKILLS, "experience": FieldName.EXPERIENCE,
        "location": FieldName.LOCATION, "daily_wage": FieldName.WAGE,
    }[fact.field]


def _fact(field, value, evidence, unit="none", skill="none", certain=True) -> Fact:
    return Fact(field=field, value=value[:120], unit=unit, skill_code=skill, evidence=evidence[:400], certain=certain)
