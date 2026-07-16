from datetime import date


def test_auth_goal_and_run_create_versioned_turns(client):
    assert client.get("/").status_code == 200
    assert client.get("/plan").status_code == 200
    assert client.get("/api/auth/me").status_code == 401

    login = client.post("/api/auth/login", json={"email": "runner@test.dev", "name": "Test Runner"})
    assert login.status_code == 200
    assert client.get("/api/auth/me").json()["email"] == "runner@test.dev"

    goal = client.post("/api/goals", json={
        "race_name": "Test Half Marathon",
        "distance_km": 21.1,
        "race_date": "2026-12-31",
        "target_time_seconds": None,
    })
    assert goal.status_code == 200
    assert goal.json()["turn"]["plan_version"] == 1

    run = client.post("/api/runs", json={
        "date": date.today().isoformat(),
        "distance_km": 5.0,
        "duration_seconds": 1800,
        "effort": "easy",
        "feel": "ok",
        "notes": "Regression test run",
    })
    assert run.status_code == 200
    assert run.json()["turn"]["plan_version"] == 2
    assert len(client.get("/api/predictions").json()) == 2
    assert len(client.get("/api/plan/history").json()) == 2
