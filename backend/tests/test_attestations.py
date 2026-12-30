from datetime import timedelta

from sqlalchemy import func, select, update

from app.ledger import today
from app.models import Attestation, ProfileClaim, ShareGrant, now
from tests.conftest import code_of

V = "/api/v1"


def agreement(worker):
    day = today().isoformat()
    a = worker.post(f"{V}/worker/agreements", json={
        "employer_name": "Demo Builders", "daily_rate_paise": 70000, "starts_on": day}).json()
    worker.post(f"{V}/worker/agreements/{a['id']}/days", json={"worked_on": day, "halves": 2})
    return worker.post(f"{V}/worker/agreements/{a['id']}/payments",
                       json={"paid_on": day, "amount_paise": 30000}).json()


def share(worker, subject_type, subject_id):
    r = worker.post(f"{V}/worker/record-shares", json={"subject_type": subject_type, "subject_id": subject_id})
    assert r.status_code == 201, r.text
    return r.json()


def view(employer, code):
    return employer.post(f"{V}/employer/record", json={"code": code})


def decide(employer, code, decision="confirmed"):
    return employer.post(f"{V}/employer/record/decision", json={"code": code, "decision": decision})


def history(worker):
    return worker.get(f"{V}/worker/attestations").json()


def test_confirmed_agreement_reaches_the_worker_without_changing_it(worker, make_employer):
    before = agreement(worker)
    code = share(worker, "agreement", before["id"])["code"]
    boss = make_employer("employer-one")
    seen = view(boss, code).json()
    assert seen["record"]["difference_paise"] == 40000 and seen["label"] == "SELF_REPORTED"
    assert set(seen) == {"subject_type", "record", "expires_at", "decision", "label"}
    assert decide(boss, code).status_code == 201
    [a] = history(worker)["attestations"]
    assert (a["decision"], a["label"], a["current"], a["employer_name"]) == (
        "confirmed", "EMPLOYER_ATTESTED", True, "employer-one")
    assert worker.get(f"{V}/worker/agreements").json() == [before]


def test_claim_share_shows_only_that_claim_and_not_the_profile(worker, make_employer):
    claims = worker.with_profile().get(f"{V}/worker/me").json()["profile"]["self_reported"]
    code = share(worker, "claim", claims[0]["id"])["code"]
    boss = make_employer("employer-one")
    assert view(boss, code).json()["record"] == {"field": claims[0]["field"], "value": claims[0]["value"]}
    assert code_of(boss.post(f"{V}/employer/shared-profile", json={"code": code})) == (404, "not_found")


def test_profile_code_cannot_be_used_to_attest(worker, make_employer):
    code = worker.with_profile().post(f"{V}/worker/shares").json()["code"]
    assert code_of(decide(make_employer("employer-one"), code)) == (404, "not_found")


def test_one_answer_per_code_and_only_for_the_first_employer(worker, make_employer):
    code = share(worker, "agreement", agreement(worker)["id"])["code"]
    one, two = make_employer("employer-one"), make_employer("employer-two")
    view(one, code)
    assert code_of(view(two, code)) == (404, "not_found")
    assert code_of(decide(two, code)) == (404, "not_found")
    assert decide(one, code, "disputed").status_code == 201
    assert code_of(decide(one, code)) == (409, "already_decided")


def test_conflicting_answers_are_both_kept(worker, make_employer):
    record = agreement(worker)["id"]
    for name, decision in (("employer-one", "confirmed"), ("employer-two", "disputed")):
        assert decide(make_employer(name), share(worker, "agreement", record)["code"], decision).status_code == 201
    assert sorted(a["decision"] for a in history(worker)["attestations"]) == ["confirmed", "disputed"]


def test_expired_and_revoked_codes_stop_working(worker, make_employer, db):
    record = agreement(worker)["id"]
    boss = make_employer("employer-one")
    old = share(worker, "agreement", record)
    db.execute(update(ShareGrant).values(expires_at=now() - timedelta(seconds=1)))
    db.commit()
    assert code_of(decide(boss, old["code"])) == (404, "not_found")
    new = share(worker, "agreement", record)
    assert decide(boss, new["code"]).status_code == 201
    assert worker.delete(f"{V}/worker/shares/{new['id']}").status_code == 204
    assert code_of(view(boss, new["code"])) == (404, "not_found")
    assert len(history(worker)["attestations"]) == 1  # the worker keeps the history


def test_a_changed_wage_record_needs_a_new_code_and_answer(worker, make_employer):
    record = agreement(worker)["id"]
    boss = make_employer("employer-one")
    stale = share(worker, "agreement", record)["code"]
    answered = share(worker, "agreement", record)["code"]
    decide(boss, answered)
    worker.post(f"{V}/worker/agreements/{record}/payments",
                json={"paid_on": today().isoformat(), "amount_paise": 100})
    assert code_of(decide(boss, stale)) == (409, "record_changed")
    assert history(worker)["attestations"][0]["current"] is False
    assert decide(boss, share(worker, "agreement", record)["code"]).status_code == 201


def test_a_superseded_claim_cannot_be_attested(worker, make_employer, db):
    claim = worker.with_profile().get(f"{V}/worker/me").json()["profile"]["self_reported"][0]
    code = share(worker, "claim", claim["id"])["code"]
    db.execute(update(ProfileClaim).values(superseded_at=now()))
    db.commit()
    assert code_of(decide(make_employer("employer-one"), code)) == (409, "record_changed")


def test_no_sharing_another_workers_record(make_worker):
    a, b = make_worker(), make_worker()
    r = b.post(f"{V}/worker/record-shares", json={"subject_type": "agreement", "subject_id": agreement(a)["id"]})
    assert code_of(r) == (404, "not_found")
    assert history(b) == {"shares": [], "attestations": []}


def test_deleting_the_worker_removes_attestations(worker, make_employer, db):
    code = share(worker, "agreement", agreement(worker)["id"])["code"]
    decide(make_employer("employer-one"), code)
    assert worker.delete(f"{V}/worker/me").status_code == 204
    assert db.scalar(select(func.count()).select_from(Attestation)) == 0
