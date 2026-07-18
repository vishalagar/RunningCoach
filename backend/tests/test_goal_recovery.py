from datetime import date, timedelta

from sqlalchemy import select

from app.db import SessionLocal
from app.models import Goal, User
from app.routers import goals as goals_router


def _goal_payload(race_name: str = "Recovery Half Marathon") -> dict:
    return {
        "race_name": race_name,
        "distance_km": 21.1,
        "race_date": (date.today() + timedelta(days=90)).isoformat(),
        "target_time_seconds": None,
    }


def _create_planless_goal(client) -> Goal:
    client.post("/api/auth/login", json={"email": "runner@test.dev", "name": "Test Runner"})
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == "runner@test.dev"))
        goal = Goal(
            user_id=user.id,
            race_name="Interrupted Setup",
            distance_km=10,
            race_date=date.today() + timedelta(days=60),
            target_time_seconds=None,
        )
        db.add(goal)
        db.commit()
        db.refresh(goal)
        return goal


def test_goal_creation_rolls_back_when_initial_planning_fails(logged_in_client, monkeypatch):
    def fail_planning(*args, **kwargs):
        raise RuntimeError("coach unavailable")

    monkeypatch.setattr(goals_router, "run_coach_agent", fail_planning)

    response = logged_in_client.post("/api/goals", json=_goal_payload())

    assert response.status_code == 503
    assert logged_in_client.get("/api/goals/active").status_code == 404
    with SessionLocal() as db:
        assert list(db.scalars(select(Goal))) == []


def test_goal_creation_failure_keeps_the_previous_active_goal(logged_in_client, monkeypatch):
    original = logged_in_client.post("/api/goals", json=_goal_payload("Existing Goal"))
    assert original.status_code == 200

    def fail_planning(*args, **kwargs):
        raise RuntimeError("coach unavailable")

    monkeypatch.setattr(goals_router, "run_coach_agent", fail_planning)
    failed = logged_in_client.post("/api/goals", json=_goal_payload("Replacement Goal"))

    assert failed.status_code == 503
    active = logged_in_client.get("/api/goals/active")
    assert active.status_code == 200
    assert active.json()["id"] == original.json()["goal"]["id"]
    assert active.json()["race_name"] == "Existing Goal"


def test_rebuild_endpoint_creates_a_plan_for_an_active_goal_without_one(client):
    goal = _create_planless_goal(client)

    rebuilt = client.post("/api/goals/active/rebuild-plan")

    assert rebuilt.status_code == 200
    assert rebuilt.json()["goal"]["id"] == goal.id
    assert rebuilt.json()["turn"]["plan_version"] == 1
    active_plan = client.get("/api/plan/active")
    assert active_plan.status_code == 200
    assert active_plan.json()["version"] == 1


def test_rebuild_endpoint_refuses_to_replace_an_existing_plan(logged_in_client):
    created = logged_in_client.post("/api/goals", json=_goal_payload())
    assert created.status_code == 200

    rebuilt = logged_in_client.post("/api/goals/active/rebuild-plan")

    assert rebuilt.status_code == 409
    assert rebuilt.json()["detail"] == "This goal already has a plan."
