from datetime import date

from fastapi.testclient import TestClient

from app.main import app


def _login(client: TestClient, email: str, name: str) -> None:
    response = client.post("/api/auth/login", json={"email": email, "name": name})
    assert response.status_code == 200


def test_admin_requires_allowlisted_user_and_two_factors(client):
    assert client.get("/api/admin/status").status_code == 401

    _login(client, "runner@test.dev", "Regular Runner")
    status = client.get("/api/admin/status")
    assert status.status_code == 200
    assert status.json() == {
        "configured": True,
        "allowed": False,
        "unlocked": False,
        "session_ttl_hours": 8,
    }
    assert client.post("/api/admin/unlock", json={
        "password": "test-admin-password",
        "access_key": "test-admin-access-key",
    }).status_code == 403
    assert client.get("/api/admin/overview").status_code == 403


def test_allowlisted_admin_can_monitor_training_data_then_lock(client):
    with TestClient(app) as admin_client, TestClient(app) as runner_client:
        _login(admin_client, "admin@test.dev", "Admin Runner")
        _login(runner_client, "monitored@test.dev", "Monitored Runner")
        goal = runner_client.post("/api/goals", json={
            "race_name": "Autumn Half",
            "distance_km": 21.1,
            "race_date": "2026-12-31",
            "target_time_seconds": None,
        })
        assert goal.status_code == 200
        assert runner_client.post("/api/runs", json={
            "date": date.today().isoformat(),
            "distance_km": 7.5,
            "duration_seconds": 2700,
            "effort": "easy",
            "feel": "great",
            "notes": "Admin monitoring test",
        }).status_code == 200

        assert admin_client.get("/api/admin/overview").status_code == 403
        assert admin_client.post("/api/admin/unlock", json={
            "password": "wrong-password",
            "access_key": "test-admin-access-key",
        }).status_code == 403
        unlocked = admin_client.post("/api/admin/unlock", json={
            "password": "test-admin-password",
            "access_key": "test-admin-access-key",
        })
        assert unlocked.status_code == 200
        assert unlocked.json()["unlocked"] is True

        overview = admin_client.get("/api/admin/overview")
        assert overview.status_code == 200
        payload = overview.json()
        assert payload["totals"]["users"] == 2
        monitored = next(item for item in payload["users"] if item["email"] == "monitored@test.dev")
        assert monitored["runs_last_7_days"] == 1
        assert monitored["distance_last_30_days"] == 7.5
        assert monitored["active_goal"]["race_name"] == "Autumn Half"
        assert monitored["latest_prediction_seconds"] is not None

        detail = admin_client.get(f"/api/admin/users/{monitored['id']}")
        assert detail.status_code == 200
        assert detail.json()["user"]["email"] == "monitored@test.dev"
        assert detail.json()["runs"][0]["distance_km"] == 7.5
        assert "chat" not in detail.json()

        assert admin_client.post("/api/admin/lock").status_code == 204
        assert admin_client.get("/api/admin/overview").status_code == 403
