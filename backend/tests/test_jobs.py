from datetime import timedelta

import pytest
from sqlalchemy import func, select, update

from app import jobs, matching
from app.demo_jobs import LISTINGS
from app.ledger import today
from app.models import AuditEvent, Employer, Job, JobInterest, ProfileClaim
from app.seed import seed
from tests.conftest import code_of

V = "/api/v1"
CONSENT = jobs.INTEREST_CONSENT_VERSION


def listing(**change):
    return {"skills": ["mason"], "locality": "अंधेरी", "daily_pay_paise": 90000,
            "starts_on": today().isoformat(), "duration_days": 5} | change


def post(employer, **change):
    r = employer.post(f"{V}/employer/jobs", json=listing(**change))
    assert r.status_code == 201, r.text
    return r.json()


def search(worker, **body):
    r = worker.post(f"{V}/worker/jobs/search", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def interest(worker, job, **change):
    body = {"share": True, "consent_version": CONSENT, "job_version": job["version"]} | change
    return worker.post(f"{V}/worker/jobs/{job['id']}/interest", json=body)


def withdraw(worker, job):
    return worker.delete(f"{V}/worker/jobs/{job['id']}/interest")


def seen(employer):
    return employer.get(f"{V}/employer/jobs").json()["jobs"][0]["interests"]


@pytest.fixture
def boss(make_employer):
    return make_employer("employer-one")


@pytest.fixture
def mason(make_worker):
    return make_worker().with_profile()  # confirmed: mason trades, ठाणे, Rs 850


def test_matching_uses_confirmed_trades_and_place_only(mason, boss):
    post(boss, locality="ठाणे", daily_pay_paise=50000)
    post(boss, skills=["cook"])
    result = search(mason)
    assert result["locality_used"] == "ठाणे" and result["missing"] == []
    [match] = result["results"]
    # offered pay is below what the worker earns now; that is not treated as their minimum
    assert (match["matched_skills"], match["locality_match"], match["job"]["daily_pay_paise"]) == (
        ["mason"], "same", 50000)


def test_name_pay_experience_and_attestations_do_not_change_results(mason, make_worker, boss, db):
    for place, pay in (("अंधेरी", 90000), ("ठाणे", 70000)):
        post(boss, locality=place, daily_pay_paise=pay)
    other = make_worker().with_profile()
    before = search(other)["results"]
    mine = db.scalars(select(ProfileClaim).where(ProfileClaim.field.in_(
        ("name", "daily_wage_paise", "experience_months")))).all()
    for claim in mine:
        claim.value = "someone else" if claim.field == "name" else 1
    db.commit()
    assert search(other)["results"] == before == search(mason)["results"]


def test_missing_facts_stay_unknown_and_an_explicit_choice_fills_them(worker, boss):
    post(boss)
    result = search(worker)  # no profile at all
    assert result["missing"] == ["skills", "locality"] and result["results"] == []
    [match] = search(worker, trade="mason")["results"]
    assert match["locality_match"] == "unknown"
    assert search(worker, trade="mason", locality="ठाणे")["results"] == []
    assert search(worker, trade="mason", min_daily_pay_paise=90001)["results"] == []
    assert search(worker) == result  # choices are not remembered


@pytest.mark.parametrize("body", [
    {"min_daily_pay_paise": 0}, {"min_daily_pay_paise": -1}, {"min_daily_pay_paise": 900.5},
    {"min_daily_pay_paise": "90000"}, {"trade": "other"}, {"locality": "रामपुर"}, {"gender": "f"},
])
def test_bad_search_choices_are_refused(worker, body):
    assert code_of(worker.post(f"{V}/worker/jobs/search", json=body)) == (422, "invalid_request")


@pytest.mark.parametrize("change", [
    {"daily_pay_paise": 0}, {"daily_pay_paise": -100}, {"daily_pay_paise": 90025}, {"daily_pay_paise": 100_000_000},
    {"daily_pay_paise": 900.0}, {"skills": []}, {"skills": ["astronaut"]}, {"locality": "मुंबई"},
    {"duration_days": 0}, {"title": "call 9999999999"},
    {"starts_on": (today() - timedelta(days=30)).isoformat()},
    {"starts_on": (today() + timedelta(days=91)).isoformat()},
])
def test_bad_listings_are_refused(boss, change):
    assert code_of(boss.post(f"{V}/employer/jobs", json=listing(**change))) == (422, "invalid_request")


def test_interest_shares_only_a_reference_and_matching_trades(mason, boss, db):
    job = post(boss, skills=["mason", "cook"])
    assert seen(boss) == []  # matching alone reveals nothing
    r = interest(mason, job)
    assert r.status_code == 201
    [row] = seen(boss)
    assert set(row) == {"reference", "shared_skills", "expressed_at"}
    assert row["reference"] == r.json()["reference"] and row["shared_skills"] == ["mason"]
    assert db.scalar(select(func.count()).select_from(AuditEvent).where(AuditEvent.action == "interest_viewed")) == 1


def test_interest_needs_an_explicit_current_yes(mason, boss, db):
    job = post(boss)
    assert interest(mason, job, share=False).status_code == 422
    assert code_of(interest(mason, job, consent_version="old")) == (409, "consent_outdated")
    assert code_of(interest(mason, job, job_version=2)) == (409, "job_changed")
    assert db.scalar(select(func.count()).select_from(JobInterest)) == 0


def test_saying_yes_twice_makes_one_interest(mason, boss, db):
    job = post(boss)
    first, second = interest(mason, job), interest(mason, job)
    assert (first.status_code, second.status_code) == (201, 200)
    assert first.json()["reference"] == second.json()["reference"] and len(seen(boss)) == 1
    assert db.scalar(select(func.count()).select_from(JobInterest)) == 1


def test_withdrawal_hides_it_and_the_worker_can_say_yes_again(mason, boss):
    job = post(boss)
    interest(mason, job)
    assert withdraw(mason, job).status_code == 204
    assert withdraw(mason, job).status_code == 204
    assert seen(boss) == [] and mason.get(f"{V}/worker/interests").json() == []
    assert interest(mason, job).status_code == 201
    assert len(seen(boss)) == 1


def test_a_changed_job_hides_interest_until_the_worker_says_yes_again(mason, boss):
    job = post(boss)
    interest(mason, job)
    assert boss.put(f"{V}/employer/jobs/{job['id']}", json=listing()).json()["version"] == 1  # no change
    assert len(seen(boss)) == 1
    changed = boss.put(f"{V}/employer/jobs/{job['id']}", json=listing(daily_pay_paise=60000)).json()
    assert changed["version"] == 2 and seen(boss) == []
    [mine] = mason.get(f"{V}/worker/interests").json()
    assert mine["visible_to_employer"] is False
    assert code_of(interest(mason, job)) == (409, "job_changed")
    assert interest(mason, changed).status_code == 201 and len(seen(boss)) == 1


def test_a_closed_job_leaves_the_list_but_can_still_be_withdrawn(mason, boss):
    job = post(boss)
    interest(mason, job)
    assert boss.post(f"{V}/employer/jobs/{job['id']}/close").json()["status"] == "closed"
    assert search(mason)["results"] == [] and seen(boss) == []
    assert code_of(interest(mason, job)) == (409, "job_closed")
    assert code_of(boss.put(f"{V}/employer/jobs/{job['id']}", json=listing())) == (409, "job_closed")
    [mine] = mason.get(f"{V}/worker/interests").json()
    assert mine["job"]["status"] == "closed"
    assert withdraw(mason, job).status_code == 204


def test_a_finished_job_takes_no_interest(mason, boss, db):
    job = post(boss)
    db.execute(update(Job).values(starts_on=today() - timedelta(days=30)))
    db.commit()
    assert search(mason)["results"] == []
    assert code_of(interest(mason, job)) == (409, "job_closed")


def test_one_employer_cannot_see_or_change_anothers_listing(mason, boss, make_employer):
    job = post(boss)
    interest(mason, job)
    other = make_employer("employer-two")
    assert other.get(f"{V}/employer/jobs").json()["jobs"] == []
    for r in (other.put(f"{V}/employer/jobs/{job['id']}", json=listing()),
              other.post(f"{V}/employer/jobs/{job['id']}/close")):
        assert code_of(r) == (404, "not_found")


def test_interest_does_not_open_the_profile(mason, boss):
    interest(mason, post(boss))
    claim = mason.get(f"{V}/worker/me").json()["profile"]["self_reported"][0]
    assert boss.get(f"{V}/worker/me").status_code == 403
    for path in ("employer/shared-profile", "employer/record"):
        assert boss.post(f"{V}/{path}", json={"code": claim["id"]}).status_code == 404


def test_a_worker_cannot_withdraw_anothers_interest(mason, make_worker, boss):
    job = post(boss)
    interest(mason, job)
    assert code_of(withdraw(make_worker(), job)) == (404, "not_found")
    assert len(seen(boss)) == 1


def test_deleting_the_worker_removes_interest(mason, boss, db):
    interest(mason, post(boss))
    assert mason.delete(f"{V}/worker/me").status_code == 204
    assert seen(boss) == [] and db.scalar(select(func.count()).select_from(JobInterest)) == 0


def test_voice_consent_and_job_interest_are_separate(mason, boss):
    interest(mason, post(boss))
    assert mason.delete(f"{V}/worker/consents/voice").status_code == 204
    assert len(seen(boss)) == 1 and len(search(mason)["results"]) == 1


def test_seed_is_synthetic_repeatable_and_keeps_edits(db):
    seed(db, "synthetic-demo-code-1")
    seed(db, "synthetic-demo-code-1")
    rows = db.scalars(select(Job)).all()
    assert 10 <= len(rows) == len(LISTINGS) <= 15
    assert all(e.is_demo and "synthetic" in e.name for e in db.scalars(select(Employer)))
    assert all(j.locality in matching.JOB_LOCALITIES and set(j.skills) <= set(matching.TRADES) for j in rows)
    db.execute(update(Job).values(starts_on=today() - timedelta(days=200), status="closed"))
    db.commit()
    seed(db, "synthetic-demo-code-1")
    db.expire_all()
    assert all(j.status == "closed" and j.starts_on > today() for j in db.scalars(select(Job)))
