import os
import tempfile

import pytest

_TMP_DIR = tempfile.mkdtemp(prefix="pacecoach-test-")
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_TMP_DIR}/test.db")
os.environ.setdefault("SECRET_KEY", "test-secret")
# Test-only credentials are injected before app settings are imported.  The
# suite never reads a developer's local admin secrets or calls an AI model.
os.environ.setdefault("ADMIN_EMAILS", "admin@test.dev")
os.environ.setdefault("ADMIN_PASSWORD", "test-admin-password")
os.environ.setdefault("ADMIN_ACCESS_KEY", "test-admin-access-key")

from app.agent import weather as weather_module  # noqa: E402
from app.agent import loop as loop_module  # noqa: E402
from app.db import Base, engine  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(autouse=True)
def _clean_database(monkeypatch):
    # API tests cover the deterministic fallback unless a test deliberately
    # supplies a mocked GPT turn; never make a billable network call in pytest.
    monkeypatch.setattr(loop_module, "_gpt_turn", lambda *args, **kwargs: None)
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    weather_module.clear_cache()
    yield


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def logged_in_client(client):
    client.post("/api/auth/login", json={"email": "runner@test.dev", "name": "Test Runner"})
    return client


@pytest.fixture
def client_with_goal(logged_in_client):
    logged_in_client.post("/api/goals", json={
        "race_name": "Test Half Marathon",
        "distance_km": 21.1,
        "race_date": "2026-12-31",
        "target_time_seconds": None,
    })
    return logged_in_client
