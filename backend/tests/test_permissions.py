import pytest
from fastapi.routing import APIRoute
from sqlalchemy import select, text, update
from sqlalchemy.exc import DBAPIError

from app import attestations, jobs, wages
from app.main import api
from app.models import AuditEvent, AuthSession, Consent, ShareGrant, now
from app.providers.fixture import FixtureSpeechToText
from app.providers.registry import get_speech_to_text
from tests.conftest import code_of

ID = "00000000-0000-0000-0000-000000000000"
ROUTES = [
    (method, prefix + route.path.format(draft_id=ID, note_id=ID, share_id=ID, field="name", agreement_id=ID,
                                        entry_id=ID, job_id=ID,
                                        kind="days"))
    for prefix, routes in (
        ("", api.routes), ("/api/v1", wages.router.routes), ("/api/v1", attestations.router.routes),
        ("/api/v1", jobs.router.routes)) for route in routes
    if isinstance(route, APIRoute) for method in route.methods
]
WORKER_ROUTES = [r for r in ROUTES if r[1].startswith("/api/v1/worker/")]
EMPLOYER_ROUTES = [r for r in ROUTES if "/employer/" in r[1]]


def test_route_lists_are_not_empty():
    assert len(WORKER_ROUTES) >= 16 and len(EMPLOYER_ROUTES) >= 1


@pytest.mark.parametrize("method,path", WORKER_ROUTES + EMPLOYER_ROUTES)
def test_signed_out_is_refused_everywhere(anon, method, path):
    assert code_of(anon.request(method, path)) == (401, "not_signed_in")


@pytest.mark.parametrize("method,path", WORKER_ROUTES)
def test_employer_cannot_use_worker_routes(make_employer, method, path):
    assert code_of(make_employer("employer-one").request(method, path)) == (403, "wrong_role")


@pytest.mark.parametrize("method,path", EMPLOYER_ROUTES)
def test_worker_cannot_use_employer_routes(worker, method, path):
    assert code_of(worker.request(method, path)) == (403, "wrong_role")


def test_worker_cannot_touch_another_workers_draft(make_worker):
    a, b = make_worker(), make_worker()
    draft = a.say(a.new_draft())
    note = {"id": draft["notes"][0]["id"]}
    for r in (b.speak(draft), b.extract(draft, note), b.settle(draft, "name", "remove"), b.confirm(draft)):
        assert code_of(r) == (404, "not_found")


def test_no_worker_record_without_full_current_consent(anon, db):
    good = {"text_version": anon.get("/api/v1/config").json()["consent_text_version"], "recipients": [],
            "voice_processing": True, "profile_storage": True}
    for change, status in (({"voice_processing": False}, 422), ({"profile_storage": False}, 422),
                           ({"text_version": "old"}, 409), ({"recipients": ["Someone"]}, 409)):
        r = anon.post("/api/v1/auth/worker", json={"language": "hi", "consent": good | change})
        assert r.status_code == status
    assert db.execute(text("select count(*) from workers")).scalar() == 0


def test_consent_does_not_stretch_to_a_new_company(worker):
    class NewCompany(FixtureSpeechToText):
        sends_audio_to = "Google Gemini"

    draft = worker.new_draft()
    worker.app.dependency_overrides[get_speech_to_text] = NewCompany
    assert worker.get("/api/v1/worker/me").json()["voice_consent"] is False
    assert code_of(worker.speak(draft)) == (403, "consent_required")


def test_withdrawing_voice_consent(worker, db):
    worker.with_profile()
    worker.say(worker.new_draft())
    assert worker.delete("/api/v1/worker/consents/voice").status_code == 204
    assert code_of(worker.post("/api/v1/worker/drafts")) == (403, "consent_required")
    me = worker.get("/api/v1/worker/me").json()
    assert me["draft"] is None and me["profile"] and me["voice_consent"] is False
    voice = db.scalars(select(Consent).where(Consent.purpose == "voice_processing")).one()
    assert voice.withdrawn_at is not None  # the record of consent is kept

    config = worker.get("/api/v1/config").json()
    again = worker.post("/api/v1/worker/consents/voice", json={
        "text_version": config["consent_text_version"], "recipients": config["recipients"],
        "voice_processing": True, "profile_storage": True})
    assert again.json()["voice_consent"] is True
    assert worker.post("/api/v1/worker/drafts").status_code == 201


def view(employer, code):
    return employer.post("/api/v1/employer/shared-profile", json={"code": code})


def test_sharing_is_granted_bound_and_revocable(worker, make_employer, db):
    assert code_of(worker.post("/api/v1/worker/shares")) == (409, "no_profile")
    worker.with_profile()
    share = worker.post("/api/v1/worker/shares").json()
    one, two = make_employer("employer-one"), make_employer("employer-two")

    assert code_of(view(one, "wrong-code-123")) == (404, "not_found")
    assert view(one, share["code"]).json()["self_reported"]
    assert code_of(view(two, share["code"])) == (404, "not_found")  # bound to the first employer
    assert view(one, share["code"]).status_code == 200

    assert worker.delete(f"/api/v1/worker/shares/{share['id']}").status_code == 204
    assert code_of(view(one, share["code"])) == (404, "not_found")
    actions = db.scalars(select(AuditEvent.action).order_by(AuditEvent.id)).all()
    assert actions[-4:] == ["share_created", "profile_viewed", "profile_viewed", "share_revoked"]


def test_expired_share_and_expired_session(worker, make_employer, db):
    worker.with_profile()
    share = worker.post("/api/v1/worker/shares").json()
    db.execute(update(ShareGrant).values(expires_at=now()))
    db.commit()
    assert code_of(view(make_employer("employer-one"), share["code"])) == (404, "not_found")
    db.execute(update(AuthSession).values(expires_at=now()))
    db.commit()
    assert code_of(worker.get("/api/v1/worker/me")) == (401, "not_signed_in")


def test_sign_out_ends_the_session_on_the_server(worker):
    cookie = dict(worker.cookies)
    assert worker.post("/api/v1/auth/sign-out").status_code == 204
    worker.cookies.update(cookie)
    assert code_of(worker.get("/api/v1/worker/me")) == (401, "not_signed_in")


@pytest.mark.parametrize("change", ["update audit_events set action='x'", "delete from audit_events"])
def test_audit_cannot_be_rewritten(worker, db, change):
    with pytest.raises(DBAPIError, match="append-only"):
        db.execute(text(change))


def test_secrets_are_hashed_and_cookie_is_protected(anon, db):
    config = anon.get("/api/v1/config").json()
    r = anon.post("/api/v1/auth/worker", json={"language": "hi", "consent": {
        "text_version": config["consent_text_version"], "recipients": [],
        "voice_processing": True, "profile_storage": True}})
    header = r.headers["set-cookie"].lower()
    assert "httponly" in header and "samesite=lax" in header
    token = r.cookies["shramsetu_session"]
    assert token not in db.scalars(select(AuthSession.token_hash)).all()


def test_invalid_input_is_not_echoed_back(worker):
    r = worker.post(f"/api/v1/worker/drafts/{ID}/text-notes", json={"text": "रमेश", "extra": "रमेश"})
    assert r.status_code == 422 and "रमेश" not in r.text
