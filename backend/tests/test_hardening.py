"""Defects found in the M4 review, and checks that had no test before."""

from sqlalchemy import func, select, text

from app.config import get_settings
from app.ledger import today
from app.main import app
from app.models import Base
from app.providers.base import ProviderError, ProviderErrorKind, Transcription
from app.providers.fixture import FixtureSpeechToText
from app.providers.offline_rules import OfflineRulesExtractor
from app.providers.registry import get_extractor, get_speech_to_text
from tests.conftest import code_of

V = "/api/v1"


class LiveLike(FixtureSpeechToText):
    """Behaves like a paid provider that keeps failing. No network."""

    simulated = False
    calls = 0

    def __init__(self, result="error"):
        self.result = result

    def transcribe(self, clip, scenario, target):
        LiveLike.calls += 1
        if self.result == "error":
            raise ProviderError(ProviderErrorKind.UNAVAILABLE, "down")
        return Transcription("", None)


def test_failed_and_empty_provider_calls_count_towards_the_ceiling(worker, monkeypatch):
    monkeypatch.setattr(get_settings(), "max_provider_calls_per_day", 3)
    draft = worker.new_draft()
    LiveLike.calls = 0
    for result in ("error", "silent", "error", "silent", "error"):
        app.dependency_overrides[get_speech_to_text] = lambda r=result: LiveLike(r)
        last = worker.speak(draft)
    assert LiveLike.calls == 3 and code_of(last) == (429, "daily_limit")


def test_repeated_failed_extraction_is_limited(worker, monkeypatch):
    class Failing(OfflineRulesExtractor):
        sends_text_to = "Google Gemini"
        calls = 0

        def extract(self, transcript, language, target):
            Failing.calls += 1
            raise ProviderError(ProviderErrorKind.UNAVAILABLE, "down")

    monkeypatch.setattr(get_settings(), "max_provider_calls_per_day_total", 2)
    draft = worker.new_draft()
    note = worker.speak(draft).json()
    # consent has to name the company the replacement extractor sends text to
    app.dependency_overrides[get_extractor] = Failing
    worker.post(f"{V}/worker/consents/voice", json={
        "text_version": worker.get(f"{V}/config").json()["consent_text_version"],
        "recipients": ["Google Gemini"], "voice_processing": True, "profile_storage": True})
    codes = [worker.extract(draft, note).status_code for _ in range(4)]
    assert Failing.calls == 2 and codes == [503, 503, 429, 429]


def test_offline_mode_spends_no_provider_budget(worker, monkeypatch):
    monkeypatch.setattr(get_settings(), "max_provider_calls_per_day", 0)
    worker.say(worker.new_draft())


def test_a_body_without_a_declared_length_is_refused(worker):
    r = worker.post(f"{V}/worker/drafts", content=(b"0" * 1_000_000 for _ in range(5)))
    assert code_of(r) == (411, "length_required")


def test_employer_sign_in_does_not_replace_a_workers_session(worker, make_employer):
    make_employer("employer-one-long-code")
    r = worker.post(f"{V}/auth/employer", json={"access_code": "employer-one-long-code"})
    assert code_of(r) == (409, "worker_signed_in")
    assert worker.get(f"{V}/worker/me").status_code == 200
    worker.post(f"{V}/auth/sign-out")
    assert worker.post(f"{V}/auth/employer", json={"access_code": "employer-one-long-code"}).status_code == 200


def test_the_worker_can_tell_active_share_codes_apart(worker):
    a = worker.post(f"{V}/worker/agreements", json={
        "employer_name": "Demo Builders", "daily_rate_paise": 70000, "starts_on": today().isoformat()}).json()
    worker.post(f"{V}/worker/record-shares", json={"subject_type": "agreement", "subject_id": a["id"]})
    [share] = worker.get(f"{V}/worker/attestations").json()["shares"]
    assert share["record"]["employer_name"] == "Demo Builders"


def test_deleting_an_account_leaves_no_row_but_the_audit_trail(worker, make_employer, db):
    """Every table with a worker_id, including ones added later."""
    worker.with_profile()
    worker.post(f"{V}/worker/recovery-code")
    a = worker.post(f"{V}/worker/agreements", json={
        "employer_name": "Demo", "daily_rate_paise": 70000, "starts_on": today().isoformat()}).json()
    worker.post(f"{V}/worker/agreements/{a['id']}/days", json={"worked_on": today().isoformat(), "halves": 2})
    worker.post(f"{V}/worker/agreements/{a['id']}/payments",
                json={"paid_on": today().isoformat(), "amount_paise": 100})
    code = worker.post(f"{V}/worker/record-shares",
                       json={"subject_type": "agreement", "subject_id": a["id"]}).json()["code"]
    boss = make_employer("employer-one")
    boss.post(f"{V}/employer/record/decision", json={"code": code, "decision": "confirmed"})
    job = boss.post(f"{V}/employer/jobs", json={
        "skills": ["mason"], "locality": "ठाणे", "daily_pay_paise": 90000, "starts_on": today().isoformat(),
        "duration_days": 3}).json()
    worker.post(f"{V}/worker/jobs/{job['id']}/interest",
                json={"share": True, "consent_version": "2026-12-31.1", "job_version": 1})
    assert worker.delete(f"{V}/worker/me").status_code == 204

    owned = [t for t in Base.metadata.sorted_tables if "worker_id" in t.c and t.name != "audit_events"]
    assert len(owned) >= 8
    for table in [*owned, Base.metadata.tables["work_days"], Base.metadata.tables["wage_payments"]]:
        query = select(func.count()).select_from(table)
        if "worker_id" in table.c:
            query = query.where(table.c.worker_id.is_not(None))  # an employer's own session stays
        assert db.scalar(query) == 0, table.name
    assert db.execute(text("select count(*) from workers")).scalar() == 0


def test_an_unexpected_failure_says_nothing_about_itself(worker, monkeypatch):
    from fastapi.testclient import TestClient

    def boom(*_args, **_kwargs):
        raise RuntimeError("password=hunter2 at /srv/app")

    monkeypatch.setattr("app.wages.statement", boom)
    client = TestClient(app, raise_server_exceptions=False, cookies=worker.cookies)
    a = client.post(f"{V}/worker/agreements", json={
        "employer_name": "Demo", "daily_rate_paise": 70000, "starts_on": today().isoformat()})
    assert a.status_code == 500 and "hunter2" not in a.text and "/srv" not in a.text


def test_a_clip_the_provider_fails_on_counts_against_accuracy(tmp_path, monkeypatch, capsys):
    """Stand-in provider only: this checks the arithmetic, not any real accuracy."""
    import json

    from app import evaluate

    class Half(FixtureSpeechToText):
        simulated = False

        def transcribe(self, clip, scenario, target):
            if clip.language == "mr":
                raise ProviderError(ProviderErrorKind.UNAVAILABLE, "down")
            return Transcription("मैं पेंटर हूँ", "hi")

    expected = {"skills": ["painter"], "experience_months": None, "location": None, "daily_wage_paise": None}
    manifest = tmp_path / "clips.jsonl"
    manifest.write_text("\n".join(json.dumps(
        {"id": i, "language": i[:2], "source": "acted", "transcript": "मैं पेंटर हूँ", "expected": expected},
    ) for i in ("hi-1", "mr-1", "hi-2")), encoding="utf-8")
    for name in ("hi-1", "mr-1"):
        (tmp_path / f"{name}.wav").write_bytes(b"RIFF\x00\x00\x00\x00WAVEfmt " + b"\x00" * 4000)
    monkeypatch.setattr(evaluate, "get_speech_to_text", Half)
    assert evaluate.main([str(manifest), "--audio", str(tmp_path), "--yes"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["extraction_from_heard"]["acted/mr"]["accuracy"] == 0
    assert report["extraction_from_heard"]["acted/hi"]["accuracy"] == 1
    assert report["clips_without_audio"] == ["hi-2"]
    assert report["latency_ms"]["transcribe"]["calls"] == 1
