"""Text normalisation for Hindi/Marathi matching.

Speech recognisers spell the same word several ways (पाँच / पांच, बढ़ई / बढई).
Matching runs on a normalised copy; an index map lets us quote the worker's
original words back as evidence.
"""

import re
import unicodedata
from dataclasses import dataclass

NUKTA = "\u093c"
CANDRABINDU = "\u0901"
ANUSVARA = "\u0902"
ZERO_WIDTH = {"\u200b", "\u200c", "\u200d", "\ufeff"}
DEVANAGARI_DIGITS = {chr(0x0966 + i): str(i) for i in range(10)}

# Python's \w excludes Devanagari vowel signs, so define word characters explicitly.
WORD = r"A-Za-z0-9\u0900-\u0963\u0966-\u097f"
WORD_START = rf"(?<![{WORD}])"
WORD_END = rf"(?![{WORD}])"


@dataclass(frozen=True)
class Normalised:
    text: str
    index: tuple[int, ...]  # index[i] = position in the original of text[i]
    original: str

    def quote(self, start: int, end: int) -> str:
        """Original wording for a span of the normalised text."""
        if start >= end:
            return ""
        last = self.index[end - 1] + 1
        while last < len(self.original) and self.original[last] in ZERO_WIDTH | {NUKTA}:
            last += 1
        return self.original[self.index[start] : last].strip()


def normalise(original: str) -> Normalised:
    chars: list[str] = []
    index: list[int] = []
    for position, char in enumerate(original):
        for part in unicodedata.normalize("NFKD", char):
            if part == NUKTA or part in ZERO_WIDTH:
                continue
            if part == CANDRABINDU:
                part = ANUSVARA
            part = DEVANAGARI_DIGITS.get(part, part).lower()
            chars.append(part)
            index.append(position)
    return Normalised("".join(chars), tuple(index), original)


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", normalise(text).text).strip()


CLAUSE_BREAK = re.compile(
    r"[।;!?\n]|(?<!\d)[.,]|[.,](?!\d)"
    rf"|{WORD_START}(?:पर|लेकिन|मगर|पण|परंतु|but){WORD_END}"
)


def clauses(text: str) -> list[tuple[int, int]]:
    """(start, end) spans of clauses in normalised text."""
    spans, start = [], 0
    for match in CLAUSE_BREAK.finditer(text):
        if text[start : match.start()].strip():
            spans.append((start, match.start()))
        start = match.end()
    if text[start:].strip():
        spans.append((start, len(text)))
    return spans
