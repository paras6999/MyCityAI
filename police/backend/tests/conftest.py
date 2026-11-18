"""In-memory SQLite, no cameras, no YOLO, no real municipal backend."""

import os

os.environ["CAMERAS"] = "CAM-01|Kagal S.T. Stand|16.579176|74.312935|missing.mp4"
os.environ["ANALYTICS_ENABLED"] = "false"
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["SEED_PASSWORD"] = "test-pass"

from collections.abc import Iterator  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import Session, sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.core.db import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import seed  # noqa: E402
from app.services import alerts, bridge, evidence  # noqa: E402

PASSWORD = "test-pass"


@pytest.fixture(autouse=True)
def fast_bcrypt(monkeypatch):
    import bcrypt

    real = bcrypt.gensalt
    monkeypatch.setattr("app.core.security.bcrypt.gensalt", lambda: real(4))


@pytest.fixture
def sent(monkeypatch):
    """Bridge messages are captured instead of sent."""
    calls: list[tuple[str, dict]] = []

    def fake_post(path: str, payload: dict):
        calls.append((path, payload))
        return 202, None

    monkeypatch.setattr(bridge, "_post", fake_post)
    return calls


@pytest.fixture
def db(monkeypatch, tmp_path) -> Iterator[Session]:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)  # fmt: skip
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr(alerts, "session_factory", factory)
    monkeypatch.setattr(evidence, "evidence_dir", lambda: tmp_path)
    with factory() as s:
        seed(s)
    session = factory()
    yield session
    session.close()
    evidence.holds._items.clear()


@pytest.fixture
def client(db) -> Iterator[TestClient]:
    app.dependency_overrides[get_db] = lambda: db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def token(client, username: str) -> dict:
    r = client.post("/api/v1/auth/login", json={"username": username, "password": PASSWORD})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}
