"""Wage arithmetic. Pure functions on whole numbers: no floats, no AI, no database.

Money is integer paise. Work is counted in half days. A daily rate is a multiple of
50 paise, so half a day's pay is always a whole number of paise and nothing is rounded.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Literal

IST = timezone(timedelta(hours=5, minutes=30))
RATE_STEP_PAISE = 50


def today() -> date:
    return datetime.now(IST).date()


@dataclass(frozen=True)
class Day:
    id: object
    on: date
    halves: int  # 1 = half day, 2 = full day, up to 4 = double shift


@dataclass(frozen=True)
class Payment:
    id: object
    on: date
    paise: int


@dataclass(frozen=True)
class Line:
    """One step of the working, so a person can check every number by hand."""

    id: object
    on: date
    kind: Literal["work", "payment"]
    halves: int | None
    paise: int  # added for work, subtracted for payment
    balance: int  # due so far; negative means paid ahead


@dataclass(frozen=True)
class Settlement:
    half_days: int
    earned: int
    paid: int
    difference: int  # earned - paid
    status: Literal["due", "settled", "paid_ahead"]
    lines: list[Line]


def settle(rate_paise: int, days: list[Day], payments: list[Payment]) -> Settlement:
    if rate_paise <= 0 or rate_paise % RATE_STEP_PAISE:
        raise ValueError("daily rate must be a positive multiple of 50 paise")
    if len({d.on for d in days}) != len(days):
        raise ValueError("a date can be counted only once")
    if any(not 1 <= d.halves <= 4 for d in days) or any(p.paise <= 0 for p in payments):
        raise ValueError("days must be 1 to 4 halves and payments must be positive")

    # On the same date, work comes before payment.
    entries = sorted([(d.on, 0, d) for d in days] + [(p.on, 1, p) for p in payments], key=lambda e: e[:2])
    lines, balance = [], 0
    for on, _, entry in entries:
        if isinstance(entry, Day):
            amount = rate_paise // 2 * entry.halves
            balance += amount
            lines.append(Line(entry.id, on, "work", entry.halves, amount, balance))
        else:
            balance -= entry.paise
            lines.append(Line(entry.id, on, "payment", None, entry.paise, balance))

    half_days = sum(d.halves for d in days)
    earned, paid = rate_paise // 2 * half_days, sum(p.paise for p in payments)
    if balance != earned - paid:
        raise ArithmeticError("running balance does not match the totals")
    status = "due" if balance > 0 else "paid_ahead" if balance < 0 else "settled"
    return Settlement(half_days, earned, paid, balance, status, lines)
