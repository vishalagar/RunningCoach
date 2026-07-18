from datetime import date

from fastapi.testclient import TestClient
from sqlalchemy import select

from app import db as db_module
from app.main import app
from app.models import Goal, GroupMembership, Plan, Prediction, Run, User
from app.routers import users as users_router


def _login(client: TestClient, email: str, name: str) -> None:
    response = client.post("/api/auth/login", json={"email": email, "name": name})
    assert response.status_code == 200


def test_account_deletion_removes_training_data_and_transfers_group_leadership(tmp_path, monkeypatch):
    # Keep the filesystem assertion hermetic: only a temporary per-user upload
    # directory may be removed by the endpoint.
    monkeypatch.setattr(users_router, "UPLOADS_ROOT", tmp_path / "uploads")
    with TestClient(app) as departing_runner, TestClient(app) as teammate:
        _login(departing_runner, "delete-me@test.dev", "Departing Leader")
        _login(teammate, "teammate@test.dev", "Remaining Runner")

        goal = departing_runner.post("/api/goals", json={
            "race_name": "Autumn Half",
            "distance_km": 21.1,
            "race_date": "2026-12-31",
            "target_time_seconds": None,
        })
        assert goal.status_code == 200
        assert departing_runner.post("/api/runs", json={
            "date": date.today().isoformat(),
            "distance_km": 5.2,
            "duration_seconds": 1872,
            "effort": "easy",
            "feel": "ok",
            "notes": "Will be removed",
        }).status_code == 200
        group = departing_runner.post("/api/groups", json={"name": "Deletion Club"}).json()
        assert teammate.post("/api/groups/join", json={"invite_code": group["invite_code"]}).status_code == 200

        with db_module.SessionLocal() as session:
            departing = session.scalar(select(User).where(User.email == "delete-me@test.dev"))
            assert departing is not None
            departing_id = departing.id
            upload_dir = users_router.UPLOADS_ROOT / str(departing_id)
            upload_dir.mkdir(parents=True)
            (upload_dir / "proof.txt").write_text("temporary upload")

        wrong_confirmation = departing_runner.request("DELETE", "/api/users/me", json={
            "confirmation_email": "other@test.dev",
        })
        assert wrong_confirmation.status_code == 422
        removed = departing_runner.request("DELETE", "/api/users/me", json={
            "confirmation_email": "delete-me@test.dev",
        })
        assert removed.status_code == 204
        assert departing_runner.get("/api/auth/me").status_code == 401
        assert not upload_dir.exists()

        with db_module.SessionLocal() as session:
            assert session.scalar(select(User).where(User.email == "delete-me@test.dev")) is None
            assert session.scalar(select(Goal).where(Goal.user_id == departing_id)) is None
            assert session.scalar(select(Run).where(Run.user_id == departing_id)) is None
            assert session.scalar(select(Plan).where(Plan.user_id == departing_id)) is None
            assert session.scalar(select(Prediction).where(Prediction.user_id == departing_id)) is None
            assert session.scalar(select(GroupMembership).where(GroupMembership.user_id == departing_id)) is None

        promoted = teammate.get(f"/api/groups/{group['id']}")
        assert promoted.status_code == 200
        assert promoted.json()["is_leader"] is True
        assert promoted.json()["leader_name"] == "Remaining Runner"
