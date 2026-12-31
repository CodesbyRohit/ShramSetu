import pytest
from sqlalchemy import select, text

from app.models import DraftField, ProfileClaim, VoiceNote, Worker
from app.providers.base import ProviderError, ProviderErrorKind, Transcription
from app.providers.fixture import SCENARIOS, FixtureSpeechToText
from app.providers.registry import get_extractor, get_speech_to_text
from tests.conftest import WAV, code_of


def fields(draft):
    return {f["field"]: f for f in draft["fields"]}


def test_health(anon):
    assert anon.get("/api/v1/health/live").json() == {"status": "ok"}
    assert anon.get("/api/v1/health/ready").json() == {"status": "ok", "migration": "0004"}


def test_speak_review_confirm_retrieve(worker):
    draft = worker.say(worker.new_draft())
    assert draft["next_question"] is None
    assert worker.get("/api/v1/worker/me").json()["profile"] is None  # nothing is a profile before confirmation

    assert worker.confirm(draft).status_code == 200
    me = worker.get("/api/v1/worker/me").json()
    assert me["draft"] is None and me["profile"]["employer_attested"] == []
    claims = {c["field"]: c for c in me["profile"]["self_reported"]}
    assert claims["daily_wage_paise"]["value"] == 85000
    assert [s["code"] for s in claims["skills"]["value"]] == ["mason", "plasterer", "tiler"]  # not plumber
    for claim in claims.values():
        assert claim["label"] == "SELF_REPORTED"
        assert claim["source"]["evidence"] and claim["source"]["simulated"] is True
        assert claim["source"]["asr_provider"] == "fixture"


def test_missing_fact_triggers_a_question_and_the_answer_completes_it(worker):
    draft = worker.say(worker.new_draft(), scenario="hi-cook")
    assert draft["next_question"] == "experience_months"
    assert code_of(worker.confirm(draft)) == (409, "draft_incomplete")
    draft = worker.say(draft, scenario="hi-cook", target="experience_months")
    assert draft["next_question"] is None and fields(draft)["experience_months"]["value"] == 84
    assert worker.confirm(draft).status_code == 200


def test_uncertain_value_must_be_settled_by_the_worker(make_worker):
    worker = make_worker("mr")
    draft = worker.say(worker.new_draft(), scenario="mr-painter")
    assert fields(draft)["experience_months"]["state"] == "uncertain"
    assert draft["next_question"] == "experience_months"
    assert code_of(worker.confirm(draft)) == (409, "draft_uncertain")
    draft = worker.settle(draft, "experience_months", "accept").json()
    assert worker.confirm(draft).status_code == 200


@pytest.mark.parametrize("scenario", SCENARIOS)
def test_every_demo_scenario_can_be_finished(make_worker, scenario):
    worker = make_worker(SCENARIOS[scenario]["language"])
    draft = worker.say(worker.new_draft(), scenario=scenario)
    while draft["next_question"]:
        draft = worker.say(draft, scenario=scenario, target=draft["next_question"])
    assert worker.confirm(draft).status_code == 200


def test_edit_is_recorded_as_manual_and_survives_later_speech(worker):
    draft = worker.say(worker.new_draft())
    draft = worker.settle(draft, "experience_months", "edit", 120).json()
    draft = worker.say(draft)
    row = fields(draft)["experience_months"]
    assert (row["value"], row["source"]["kind"], row["source"]["evidence"]) == (120, "manual", None)
    assert code_of(worker.settle(draft, "experience_months", "edit", -1)) == (422, "invalid_value")


def test_removed_field_is_not_saved(worker):
    draft = worker.say(worker.new_draft())
    draft = worker.settle(draft, "daily_wage_paise", "remove").json()
    saved = worker.confirm(draft).json()["self_reported"]
    assert "daily_wage_paise" not in {c["field"] for c in saved}


def test_confirming_a_stale_version_is_refused(worker):
    read_out = worker.say(worker.new_draft())
    worker.settle(read_out, "name", "edit", "सुरेश")
    assert code_of(worker.confirm(read_out)) == (409, "draft_changed")


def test_second_profile_supersedes_and_keeps_history(worker, db):
    worker.with_profile()
    draft = worker.say(worker.new_draft())
    draft = worker.settle(draft, "experience_months", "edit", 156).json()
    assert worker.confirm(draft).status_code == 200
    assert code_of(worker.confirm(draft)) == (409, "draft_closed")
    rows = db.scalars(select(ProfileClaim).where(ProfileClaim.field == "experience_months")).all()
    assert sorted((r.value, r.superseded_at is None) for r in rows) == [(144, False), (156, True)]


def test_typed_note_works_without_a_microphone(worker):
    draft = worker.new_draft()
    note = worker.post(f"/api/v1/worker/drafts/{draft['id']}/text-notes",
                       json={"text": "मैं पाँच साल से पेंटर हूँ, कल्याण में"}).json()
    draft = worker.extract(draft, note).json()["draft"]
    assert fields(draft)["experience_months"]["source"]["kind"] == "typed"
    assert fields(draft)["experience_months"]["source"]["simulated"] is False
    assert worker.confirm(draft).status_code == 200


def test_transcript_is_erased_after_confirmation(worker, db):
    worker.with_profile()
    assert db.scalars(select(VoiceNote.transcript)).all() == [None]


# --- things going wrong -------------------------------------------------------------------


@pytest.mark.parametrize("audio,expected", [
    (b"", (422, "empty_audio")), (b"x" * 10, (422, "empty_audio")),
    (b"%PDF-1.7" + b"x" * 500, (415, "unsupported_audio")), (WAV + b"0" * 3_000_000, (413, "audio_too_large")),
])
def test_bad_audio(worker, audio, expected):
    assert code_of(worker.speak(worker.new_draft(), audio=audio)) == expected


class Broken(FixtureSpeechToText):
    simulated = False

    def __init__(self, result):
        self.result = result

    def transcribe(self, *_):
        if isinstance(self.result, Exception):
            raise self.result
        return Transcription(self.result, None)


def test_silence_saves_nothing(worker, db):
    worker.app.dependency_overrides[get_speech_to_text] = lambda: Broken("  ")
    assert code_of(worker.speak(worker.new_draft())) == (422, "no_speech")
    assert db.scalars(select(VoiceNote)).all() == []


@pytest.mark.parametrize("kind,status", [
    (ProviderErrorKind.UNAVAILABLE, 503), (ProviderErrorKind.QUOTA, 503), (ProviderErrorKind.BAD_RESPONSE, 502),
])
def test_provider_failure_is_reported_and_never_replaced_by_demo_text(worker, db, kind, status):
    worker.app.dependency_overrides[get_speech_to_text] = lambda: Broken(ProviderError(kind, "secret detail"))
    r = worker.speak(worker.new_draft())
    assert code_of(r) == (status, kind) and "secret" not in r.text
    assert db.scalars(select(VoiceNote)).all() == []


def test_extraction_failure_can_be_retried_without_recording_again(worker):
    class Down:
        name = model = "down"
        sends_text_to = None

        def extract(self, *_):
            raise ProviderError(ProviderErrorKind.UNAVAILABLE, "x")

    draft = worker.new_draft()
    note = worker.speak(draft).json()
    worker.app.dependency_overrides[get_extractor] = Down
    assert code_of(worker.extract(draft, note)) == (503, "provider_unavailable")
    worker.app.dependency_overrides.clear()
    first = worker.extract(draft, note).json()
    assert first["understood"] and worker.extract(draft, note).json()["draft"] == first["draft"]


def test_daily_limit(worker, monkeypatch):
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "max_notes_per_day", 1)
    draft = worker.new_draft()
    assert worker.speak(draft).status_code == 201
    assert code_of(worker.speak(draft)) == (429, "daily_limit")


def test_starting_again_erases_the_open_draft(worker, db):
    worker.say(worker.new_draft())
    worker.new_draft()
    assert db.scalars(select(DraftField)).all() == []


def test_deleting_a_worker_leaves_only_content_free_audit(worker, db):
    worker.with_profile()
    assert worker.delete("/api/v1/worker/me").status_code == 204
    assert db.scalars(select(Worker)).all() == []
    tables = db.execute(text(
        "select table_name from information_schema.columns where column_name='worker_id' and table_schema='public'"
    )).scalars().all()
    left = {t for t in tables if db.execute(text(f"select count(*) from {t}")).scalar()}  # noqa: S608
    assert left == {"audit_events"}
    dump = str(db.execute(text("select action, detail from audit_events")).all())
    assert "रमेश" not in dump and "ठाणे" not in dump
