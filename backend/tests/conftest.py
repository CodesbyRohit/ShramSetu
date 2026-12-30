import os

os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://shramsetu:shramsetu@127.0.0.1:5432/shramsetu_test"
)
# Tests must never reach a paid service, whatever is in a developer's .env.
os.environ.update(ASR_PROVIDER="fixture", EXTRACTION_PROVIDER="offline_rules", GEMINI_API_KEY="", SARVAM_API_KEY="")

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import get_engine
from app.main import app

WAV = b"RIFF" + (1000).to_bytes(4, "little") + b"WAVEfmt " + b"\x00" * 1000


@pytest.fixture(scope="session", autouse=True)
def migrated():
    assert "test" in get_engine().url.database, "refusing to wipe a database without 'test' in its name"
    config = Config("alembic.ini")
    command.downgrade(config, "base")
    command.upgrade(config, "head")


@pytest.fixture(autouse=True)
def clean(migrated):
    yield
    app.dependency_overrides.clear()
    with get_engine().begin() as c:
        c.execute(text("truncate workers, employers, audit_events, wrong_codes cascade"))


@pytest.fixture
def db():
    with Session(get_engine()) as session:
        yield session


@pytest.fixture
def anon():
    return TestClient(app)


class WorkerClient(TestClient):
    """A signed-in worker plus the calls the real interface makes."""

    def start(self, language="hi"):
        config = self.get("/api/v1/config").json()
        r = self.post("/api/v1/auth/worker", json={"language": language, "consent": {
            "text_version": config["consent_text_version"], "recipients": config["recipients"],
            "voice_processing": True, "profile_storage": True,
        }})
        assert r.status_code == 201, r.text
        return self

    def new_draft(self):
        return self.post("/api/v1/worker/drafts").json()

    def speak(self, draft, scenario="hi-mason", target=None, audio=WAV):
        data = {"scenario": scenario} | ({"target_field": target} if target else {})
        return self.post(
            f"/api/v1/worker/drafts/{draft['id']}/voice-notes", files={"audio": ("a", audio, "audio/webm")}, data=data,
        )

    def extract(self, draft, note):
        return self.post(f"/api/v1/worker/drafts/{draft['id']}/notes/{note['id']}/extract")

    def say(self, draft, **kwargs):
        note = self.speak(draft, **kwargs)
        assert note.status_code == 201, note.text
        r = self.extract(draft, note.json())
        assert r.status_code == 200, r.text
        return r.json()["draft"]

    def settle(self, draft, field, action, value=None):
        return self.patch(
            f"/api/v1/worker/drafts/{draft['id']}/fields/{field}", json={"action": action, "value": value}
        )

    def confirm(self, draft):
        return self.post(f"/api/v1/worker/drafts/{draft['id']}/confirm", json={"version": draft["version"]})

    def with_profile(self):
        assert self.confirm(self.say(self.new_draft())).status_code == 200
        return self


@pytest.fixture
def worker():
    return WorkerClient(app).start()


@pytest.fixture
def make_worker():
    return lambda language="hi": WorkerClient(app).start(language)


@pytest.fixture
def make_employer(db):
    from app.models import Employer
    from app.security import digest

    def make(code):
        db.add(Employer(name=code, access_code_hash=digest(code)))
        db.commit()
        client = TestClient(app)
        assert client.post("/api/v1/auth/employer", json={"access_code": code}).status_code == 200
        return client

    return make


def code_of(response):
    return response.status_code, response.json()["error"]["code"]
