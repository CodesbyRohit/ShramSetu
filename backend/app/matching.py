"""Rule-based job matching. Pure functions: no database, no AI, no score about a person.

Inputs are trades and a locality the worker confirmed, or chose on screen. Nothing else
about the worker can reach this module.
"""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

from app.language.lexicon import PLACE_PATTERNS, SkillCode
from app.language.text import norm

CITY = "मुंबई"
NEIGHBOURHOODS = ("अंधेरी", "घाटकोपर", "कुर्ला", "धारावी", "दादर", "बांद्रा", "मालाड", "बोरीवली")
TOWNS = ("ठाणे", "नवी मुंबई", "कल्याण", "डोंबिवली", "पनवेल", "वसई", "विरार", "भिवंडी")
JOB_LOCALITIES = NEIGHBOURHOODS + TOWNS  # where a listing may be
TRADES = tuple(code.value for code in SkillCode if code is not SkillCode.OTHER)

LocalityMatch = Literal["same", "within", "city", "other", "unknown"]
_CLOSENESS = {"same": 3, "within": 2, "city": 1, "other": 0, "unknown": 0}


def canonical_locality(text: str | None) -> str | None:
    """The one known place in what the worker said, or None. Two different places is None."""
    if not text:
        return None
    said = norm(text)
    spans = [(m.start(), m.end(), place) for place, p in PLACE_PATTERNS.items() for m in p.finditer(said)]
    places = {
        place for start, end, place in spans
        if not any(s <= start and end <= e and (e - s) > (end - start) for s, e, _ in spans)
    }
    if len(places) > 1 and CITY in places:
        places.discard(CITY)  # "अंधेरी, मुंबई" means अंधेरी
    return places.pop() if len(places) == 1 else None


def locality_match(worker: str | None, job: str) -> LocalityMatch:
    if worker is None:
        return "unknown"
    if worker == job:
        return "same"
    if worker == CITY and job in NEIGHBOURHOODS:
        return "within"
    if worker in NEIGHBOURHOODS and job in NEIGHBOURHOODS:
        return "city"  # same city, different area. No distance is claimed.
    return "other"


@dataclass(frozen=True)
class Listing:
    id: uuid.UUID
    skills: tuple[str, ...]
    locality: str
    daily_pay_paise: int
    starts_on: date
    duration_days: int
    open: bool = True

    def ends_on(self) -> date:
        return self.starts_on + timedelta(days=self.duration_days - 1)


@dataclass(frozen=True)
class Match:
    listing: Listing
    matched_skills: tuple[str, ...]
    locality: LocalityMatch


def find(
    listings: Iterable[Listing], *, skills: set[str], locality: str | None, today: date,
    only_locality: bool = False, min_daily_pay_paise: int | None = None,
) -> list[Match]:
    """Open, unfinished listings sharing a trade. Order: more matching trades, closer area,
    higher offered pay, earlier start, then listing id so equal jobs never swap places."""
    found = []
    for job in listings:
        matched = tuple(s for s in job.skills if s in skills)
        if not job.open or job.ends_on() < today or not matched:
            continue
        where = locality_match(locality, job.locality)
        if only_locality and where not in ("same", "within"):
            continue
        if min_daily_pay_paise is not None and job.daily_pay_paise < min_daily_pay_paise:
            continue
        found.append(Match(job, matched, where))
    return sorted(found, key=lambda m: (
        -len(m.matched_skills), -_CLOSENESS[m.locality], -m.listing.daily_pay_paise, m.listing.starts_on,
        m.listing.id.hex,
    ))
