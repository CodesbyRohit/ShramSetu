import random
from datetime import date, timedelta
from fractions import Fraction

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from app.ledger import Day, Payment, settle, today
from app.models import AuditEvent, WageAgreement, WorkDay
from tests.conftest import code_of

D = date(2026, 12, 1)
API = "/api/v1/worker/agreements"


def test_worked_example_by_hand():
    """Rs 850 a day. 2 full days + 1 half = 850 + 850 + 425 = 2125. Paid 500 + 1000. Due 625."""
    s = settle(85000, [Day("a", D, 2), Day("b", D + timedelta(1), 1), Day("c", D + timedelta(2), 2)],
               [Payment("p", D, 50000), Payment("q", D + timedelta(2), 100000)])
    assert (s.half_days, s.earned, s.paid, s.difference, s.status) == (5, 212500, 150000, 62500, "due")
    assert [(line.kind, line.paise, line.balance) for line in s.lines] == [
        ("work", 85000, 85000), ("payment", 50000, 35000), ("work", 42500, 77500), ("work", 85000, 162500),
        ("payment", 100000, 62500),
    ]


@pytest.mark.parametrize("paid,status,difference", [
    (0, "due", 80000), (80000, "settled", 0), (80001, "paid_ahead", -1), (79999, "due", 1),
])
def test_one_paisa_decides_the_status(paid, status, difference):
    s = settle(80000, [Day("a", D, 2)], [Payment("p", D, paid)] if paid else [])
    assert (s.status, s.difference) == (status, difference)


def test_nothing_recorded_is_settled():
    assert settle(80000, [], []).status == "settled"


def test_matches_exact_fractions_on_random_registers():
    rng = random.Random(2027)  # noqa: S311
    for _ in range(300):
        rate = rng.randrange(50, 1_000_050, 50)
        days = [Day(i, D + timedelta(i), rng.randint(1, 4)) for i in range(rng.randint(0, 40))]
        payments = [Payment(i, D + timedelta(rng.randint(-5, 40)), rng.randint(1, 500_000)) for i in range(rng.randint(0, 9))]  # noqa: E501
        exact = sum((Fraction(rate, 2) * d.halves for d in days), Fraction(0)) - sum(p.paise for p in payments)
        s = settle(rate, days, payments)
        assert s.difference == exact and type(s.difference) is int
        assert not s.lines or s.lines[-1].balance == s.difference


@pytest.mark.parametrize("rate,days,payments", [
    (0, [], []), (-50, [], []), (85025, [], []), (80000, [Day(1, D, 0)], []), (80000, [Day(1, D, 5)], []),
    (80000, [Day(1, D, 2), Day(2, D, 2)], []), (80000, [], [Payment(1, D, 0)]), (80000, [], [Payment(1, D, -5)]),
])
def test_impossible_registers_are_refused(rate, days, payments):
    with pytest.raises(ValueError):
        settle(rate, days, payments)


# --- through the API ------------------------------------------------------------------------


def ago(days):
    return str(today() - timedelta(days))


def agree(worker, rate=85000, start=10):
    r = worker.post(API, json={"employer_name": " डेमो  बिल्डर्स ", "daily_rate_paise": rate, "starts_on": ago(start)})
    assert r.status_code == 201, r.text
    return r.json()


def day(worker, a, on, halves=2):
    return worker.post(f"{API}/{a['id']}/days", json={"worked_on": ago(on), "halves": halves})


def pay(worker, a, on, paise):
    return worker.post(f"{API}/{a['id']}/payments", json={"paid_on": ago(on), "amount_paise": paise})


def test_register_shows_the_difference_with_its_working(worker):
    a = agree(worker)
    assert (a["employer_name"], a["label"]) == ("डेमो बिल्डर्स", "SELF_REPORTED")
    day(worker, a, 3), day(worker, a, 2, 1)
    s = pay(worker, a, 1, 100000).json()
    assert (s["earned_paise"], s["paid_paise"], s["difference_paise"], s["status"]) == (127500, 100000, 27500, "due")
    assert [line["balance"] for line in s["lines"]] == [85000, 127500, 27500]
    assert worker.get(API).json() == [s]


def test_same_day_twice_is_refused_until_struck_out(worker, db):
    a = agree(worker)
    first = day(worker, a, 3).json()
    assert code_of(day(worker, a, 3, 1)) == (409, "day_exists")
    entry = first["lines"][0]["id"]
    s = worker.post(f"{API}/{a['id']}/days/{entry}/strike").json()
    assert s["lines"] == [] and s["difference_paise"] == 0 and s["struck"][0]["id"] == entry
    again = worker.post(f"{API}/{a['id']}/days/{entry}/strike").json()
    assert len(again["struck"]) == 1 and again["lines"] == []  # repeating it changes nothing
    assert day(worker, a, 3, 1).json()["earned_paise"] == 42500
    assert db.scalar(select(func.count()).select_from(WorkDay)) == 2  # the correction stays on record


def test_struck_payment_is_not_counted(worker):
    a = agree(worker)
    day(worker, a, 1)
    s = pay(worker, a, 1, 85000).json()
    assert s["status"] == "settled"
    entry = next(line["id"] for line in s["lines"] if line["kind"] == "payment")
    s = worker.post(f"{API}/{a['id']}/payments/{entry}/strike").json()
    assert (s["status"], s["difference_paise"]) == ("due", 85000)


@pytest.mark.parametrize("change", [
    {"daily_rate_paise": 85025}, {"daily_rate_paise": 0}, {"daily_rate_paise": 850.0}, {"daily_rate_paise": "85000"},
    {"daily_rate_paise": 1_000_050}, {"employer_name": "  "}, {"starts_on": ago(-1)}, {"starts_on": "2001-01-01"},
    {"worker_id": "x"},
])
def test_agreement_validation(worker, change):
    body = {"employer_name": "x", "daily_rate_paise": 85000, "starts_on": ago(1)} | change
    assert worker.post(API, json=body).status_code == 422


def test_day_and_payment_validation(worker):
    a = agree(worker, start=5)
    assert code_of(day(worker, a, 6)) == (422, "before_start")
    assert pay(worker, a, 6, 20000).status_code == 201  # an advance before work starts is normal
    for bad in (day(worker, a, -1), day(worker, a, 1, 0), day(worker, a, 1, 5), pay(worker, a, -1, 100),
                pay(worker, a, 1, 0), pay(worker, a, 1, -5), pay(worker, a, 1, 10.5)):
        assert code_of(bad) == (422, "invalid_request")


def test_database_also_refuses_bad_rows(worker, db):
    a = agree(worker)
    db.add(WorkDay(agreement_id=a["id"], worked_on=today(), halves=9))
    with pytest.raises(IntegrityError):
        db.commit()


def test_registers_are_private_and_deleted_with_the_worker(make_worker, make_employer, db):
    owner, other = make_worker(), make_worker()
    a = agree(owner)
    entry = day(owner, a, 1).json()["lines"][0]["id"]
    for r in (day(other, a, 2), pay(other, a, 1, 100), other.post(f"{API}/{a['id']}/days/{entry}/strike")):
        assert code_of(r) == (404, "not_found")
    assert other.get(API).json() == []
    assert code_of(make_employer("employer-one-long-code").get(API)) == (403, "wrong_role")
    assert "बिल्डर्स" not in str(db.scalars(select(AuditEvent.detail)).all())
    owner.delete("/api/v1/worker/me")
    assert db.scalars(select(WageAgreement)).all() == []
    assert db.execute(text("select count(*) from work_days")).scalar() == 0
