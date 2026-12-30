import json

import httpx
import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app import check_live, evaluate
from app.config import Settings, get_settings
from app.extraction import FieldName
from app.grounding import Proposal
from app.main import app, create_app
from app.models import Worker
from tests.conftest import WorkerClient, code_of

RECOVER = "/api/v1/auth/worker/recover"


def test_recovery_opens_the_profile_on_a_new_phone_and_signs_out_the_old_one(worker, db):
    worker.with_profile()
    assert worker.get("/api/v1/worker/me").json()["has_recovery_code"] is False
    code = worker.post("/api/v1/worker/recovery-code").json()["code"]
    assert len(code) == 16 and db.scalar(select(Worker.recovery_hash)) not in (None, code)

    new_phone = WorkerClient(app)
    typed = f"{code[:4]} {code[4:8]} " + "".join(chr(0x0966 + int(d)) for d in code[8:])  # spaces, Devanagari digits
    me = new_phone.post(RECOVER, json={"code": typed})
    assert me.status_code == 200 and me.json()["profile"] and me.json()["has_recovery_code"]
    assert code_of(worker.get("/api/v1/worker/me")) == (401, "not_signed_in")


def test_new_code_cancels_the_old_one(worker, anon):
    old = worker.post("/api/v1/worker/recovery-code").json()["code"]
    worker.post("/api/v1/worker/recovery-code")
    assert code_of(anon.post(RECOVER, json={"code": old})) == (401, "bad_recovery_code")


def test_guessing_is_slowed_for_every_kind_of_code(worker, anon, make_employer, monkeypatch):
    worker.with_profile()
    share = worker.post("/api/v1/worker/shares").json()["code"]
    code = worker.post("/api/v1/worker/recovery-code").json()["code"]
    employer = make_employer("employer-one-long-code")
    monkeypatch.setattr(get_settings(), "max_wrong_codes_per_15_min", 3)
    assert anon.post(RECOVER, json={"code": "0" * 16}).status_code == 401
    assert anon.post("/api/v1/auth/employer", json={"access_code": "wrong-wrong"}).status_code == 401
    assert employer.post("/api/v1/employer/shared-profile", json={"code": "wrong-wrong"}).status_code == 404
    # Now even correct codes wait.
    assert code_of(anon.post(RECOVER, json={"code": code})) == (429, "too_many_attempts")
    assert code_of(employer.post("/api/v1/employer/shared-profile", json={"code": share})) == (429, "too_many_attempts")


def test_limits_on_new_profiles_and_total_provider_use(worker, anon, monkeypatch):
    monkeypatch.setattr(get_settings(), "max_notes_per_day_total", 0)
    draft = worker.new_draft()
    r = worker.post(f"/api/v1/worker/drafts/{draft['id']}/text-notes", json={"text": "मैं पेंटर हूँ"})
    assert code_of(r) == (429, "daily_limit")
    monkeypatch.setattr(get_settings(), "max_new_workers_per_hour", 1)
    config = anon.get("/api/v1/config").json()
    r = anon.post("/api/v1/auth/worker", json={"language": "hi", "consent": {
        "text_version": config["consent_text_version"], "recipients": [], "voice_processing": True,
        "profile_storage": True}})
    assert code_of(r) == (429, "busy")


SAFE = {
    "app_env": "production", "app_secret": "x" * 40, "cookie_secure": True,
    "database_url": "postgresql+psycopg://app:long-random@db/shramsetu",
}


def test_production_starts_only_when_safe():
    Settings(_env_file=None, **SAFE)


@pytest.mark.parametrize("change,message", [
    ({"app_secret": "short"}, "APP_SECRET"), ({"cookie_secure": False}, "COOKIE_SECURE"),
    ({"database_url": "postgresql+psycopg://shramsetu:shramsetu@db/x"}, "DATABASE_URL"),
    ({"asr_provider": "gemini", "gemini_api_key": "k"}, "LIVE_VOICE_VALIDATED"),
    ({"extraction_provider": "gemini", "gemini_api_key": "k"}, "LIVE_VOICE_VALIDATED"),
    ({"asr_provider": "sarvam", "sarvam_api_key": "k"}, "LIVE_VOICE_VALIDATED"),
    ({"gemini_base_url": "http://elsewhere"}, "GEMINI_BASE_URL"),
])
def test_production_refuses_insecure_settings(change, message):
    with pytest.raises(ValidationError, match=message):
        Settings(_env_file=None, **SAFE | change)


def test_settings_errors_do_not_show_secrets():
    with pytest.raises(ValidationError) as caught:
        Settings(_env_file=None, **SAFE | {"cookie_secure": False, "gemini_api_key": "very-secret-key"})
    assert "very-secret-key" not in str(caught.value) and "long-random" not in str(caught.value)


def test_api_docs_are_hidden_in_production(monkeypatch):
    monkeypatch.setattr(get_settings(), "app_env", "production")
    assert "/docs" not in {getattr(r, "path", "") for r in create_app().routes}


def test_large_bodies_are_refused_and_answers_not_cached(worker):
    r = worker.post("/api/v1/worker/drafts", content=b"0" * 3_200_000)
    assert code_of(r) == (413, "audio_too_large")
    assert worker.get("/api/v1/worker/me").headers["cache-control"] == "no-store"


# --- the live-check and evaluation tools ------------------------------------------------------


@pytest.mark.parametrize("status,body,expected", [
    (200, {"supportedGenerationMethods": ["generateContent"]}, "available"),
    (200, {"supportedGenerationMethods": ["embedContent"]}, "exists, but"),
    (404, {}, "HTTP 404"), (403, {}, "HTTP 403"),
])
def test_model_check(status, body, expected):
    seen = []

    def handle(request):
        seen.append(request)
        return httpx.Response(status, json=body)

    client = httpx.Client(transport=httpx.MockTransport(handle))
    assert expected in check_live.model_status(client, "https://x", "k-1", "m")
    assert seen[0].method == "GET" and "k-1" not in str(seen[0].url)


def test_simulated_speech_can_never_be_scored(tmp_path, capsys):
    clips = tmp_path / "c.jsonl"
    clips.write_text("")
    assert evaluate.main([str(clips), "--audio", str(tmp_path), "--yes"]) == 2


def test_error_rates_and_outcomes():
    assert evaluate.edit_distance("a b c".split(), "a x c d".split()) == 2
    xp = FieldName.EXPERIENCE
    assert evaluate.outcome(12, Proposal(xp, 12, "", True)) == "correct"
    assert evaluate.outcome(12, Proposal(xp, 12, "", False)) == "correct_but_asked"
    assert evaluate.outcome(12, Proposal(xp, 20, "", True)) == "wrong"
    assert evaluate.outcome(None, Proposal(xp, 20, "", True)) == "wrong"
    assert evaluate.outcome(12, None) == "missing"
    assert evaluate.outcome(None, None) == "correctly_empty"


def test_clip_scripts_never_produce_a_clear_wrong_value(capsys):
    evaluate.main(["eval/clips.jsonl"])
    report = json.loads(capsys.readouterr().out)
    assert report["transcription"].startswith("NOT MEASURED")
    for group in report["extraction_from_script"].values():
        assert "wrong" not in group["outcomes"]
