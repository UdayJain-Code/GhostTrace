"""Tests run against TEST_DATABASE_URL if set (PostgreSQL), otherwise a temporary SQLite file."""
import os
import tempfile
from pathlib import Path

os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL") or f"sqlite:///{Path(tempfile.mkdtemp()) / 'test.db'}"
os.environ["DEMO_MODE"] = "1"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import config, throttle  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import User  # noqa: E402
from app.security import hash_password  # noqa: E402

AURORA = (config.SAMPLES_DIR / "Project_Aurora_brief.pdf").read_bytes()
LINE = "The Jaipur pilot starts on 14 May."


@pytest.fixture(autouse=True)
def database():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    throttle._failures.clear()
    with SessionLocal() as db:
        for name, role in (("owner", "OWNER"), ("rival", "OWNER"), ("analyst", "ANALYST")):
            db.add(User(name=name.title(), email=f"{name}@test.example", role=role, password_hash=hash_password("pw-" + name)))
        db.commit()


def sign_in(name: str) -> TestClient:
    client = TestClient(app)
    assert client.post("/api/auth/login", json={"email": f"{name}@test.example", "password": "pw-" + name}).status_code == 200
    return client


@pytest.fixture
def owner():
    return sign_in("owner")


@pytest.fixture
def rival():
    return sign_in("rival")


@pytest.fixture
def analyst():
    return sign_in("analyst")


class World:
    """Project Aurora registered, the Jaipur line marked, inbox denied and folder allowed."""

    def __init__(self, client: TestClient):
        self.client = client
        self.inbox = client.post("/api/destinations", json={"name": "Shared Inbox", "kind": "INBOX"}).json()["id"]
        self.folder = client.post("/api/destinations", json={"name": "Team Folder", "kind": "FOLDER"}).json()["id"]
        self.doc = register(client, "Project Aurora brief", AURORA).json()["id"]
        self.marked = mark(client, self.doc, LINE).json()["marked_line"]
        self.policy(self.inbox, False)
        self.policy(self.folder, True)
        self.sent = 0

    def policy(self, destination: str, allowed: bool):
        assert self.client.put(f"/api/documents/{self.doc}/policies/{destination}", json={"allowed": allowed}).status_code == 200

    def send(self, destination: str, text: str = "", file=None, event_id: str | None = None, client=None):
        self.sent += 1
        return (client or self.client).post(
            "/api/monitoring/ingest", files={"attachment": file} if file else None,
            data={"destination_id": destination, "external_event_id": event_id or f"e{self.sent}", "text": text})


def register(client, title, data, filename="Project_Aurora_brief.pdf"):
    return client.post("/api/documents", data={"title": title}, files={"file": (filename, data, "application/pdf")})


def mark(client, doc, line, hidden=(-2, -1), page=1):
    words = [w[0] for w in client.get(f"/api/documents/{doc}/pages/{page}").json()["words"]]
    target = line.split()
    start = next(i for i in range(len(words)) if words[i:i + len(target)] == target)
    return client.post(f"/api/documents/{doc}/excerpts", json={
        "page": page, "start": start, "end": start + len(target) - 1, "text": line,
        "hidden": [i % len(target) for i in hidden]})


@pytest.fixture
def world(owner):
    return World(owner)
