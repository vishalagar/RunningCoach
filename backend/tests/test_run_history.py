from datetime import date, timedelta

from sqlalchemy import select

from app.db import SessionLocal
from app.models import Goal, Plan, PlannedWorkout, Prediction, Run, User
from app.routers import runs as runs_router


def _log_run(client, days_ago: int, km: float = 5.0):
    response = client.post("/api/runs", json={
        "date": (date.today() - timedelta(days=days_ago)).isoformat(),
        "distance_km": km,
        "duration_seconds": 1800,
        "effort": "easy",
        "feel": "ok",
        "notes": f"history test run {days_ago}d ago",
    })
    assert response.status_code == 200
    return response.json()["run"]


def test_runs_list_orders_newest_first_and_filters_days_back(client_with_goal):
    _log_run(client_with_goal, days_ago=120, km=8.0)
    _log_run(client_with_goal, days_ago=10, km=6.0)
    _log_run(client_with_goal, days_ago=1, km=4.0)

    recent = client_with_goal.get("/api/runs").json()
    assert [run["distance_km"] for run in recent] == [4.0, 6.0]

    everything = client_with_goal.get("/api/runs?days_back=365").json()
    assert [run["distance_km"] for run in everything] == [4.0, 6.0, 8.0]


def test_delete_run_removes_it_from_history(client_with_goal):
    run = _log_run(client_with_goal, days_ago=2)

    assert client_with_goal.delete(f"/api/runs/{run['id']}").status_code == 204
    remaining = client_with_goal.get("/api/runs").json()
    assert all(item["id"] != run["id"] for item in remaining)

    # A second delete of the same run reports it as gone.
    assert client_with_goal.delete(f"/api/runs/{run['id']}").status_code == 404


def test_delete_run_requires_ownership(client_with_goal):
    run = _log_run(client_with_goal, days_ago=3)

    # Logging in as someone else replaces the session cookie on this client.
    client_with_goal.post("/api/auth/login", json={"email": "other@test.dev", "name": "Other Runner"})
    assert client_with_goal.delete(f"/api/runs/{run['id']}").status_code == 404


def test_delete_run_clears_workout_match_and_refreshes_active_plan(client_with_goal):
    run = _log_run(client_with_goal, days_ago=2)
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == "runner@test.dev"))
        goal = db.scalar(select(Goal).where(Goal.user_id == user.id, Goal.status == "active"))
        active_plan = db.scalar(
            select(Plan).where(Plan.goal_id == goal.id, Plan.status == "active").order_by(Plan.version.desc())
        )
        linked_workout = PlannedWorkout(
            plan_id=active_plan.id,
            date=date.today() - timedelta(days=3),
            workout_type="easy",
            distance_km=5.0,
            description="Completed only because of the run being deleted.",
            target_pace_sec_per_km=360,
            status="completed",
            matched_run_id=run["id"],
        )
        db.add(linked_workout)
        db.commit()
        linked_workout_id = linked_workout.id
        goal_id = goal.id
        old_plan_version = active_plan.version

    assert client_with_goal.delete(f"/api/runs/{run['id']}").status_code == 204

    with SessionLocal() as db:
        restored_workout = db.get(PlannedWorkout, linked_workout_id)
        refreshed_plan = db.scalar(
            select(Plan).where(Plan.goal_id == goal_id, Plan.status == "active").order_by(Plan.version.desc())
        )
        refreshed_prediction = db.scalar(
            select(Prediction).where(Prediction.plan_id == refreshed_plan.id)
        )

        assert db.get(Run, run["id"]) is None
        assert restored_workout.matched_run_id is None
        assert restored_workout.status == "missed"
        assert refreshed_plan.version == old_plan_version + 1
        assert refreshed_plan.created_by_event == "run_deleted"
        assert "No recent run history" in refreshed_prediction.top_factor


def test_run_history_cutoff_uses_runner_local_date(client_with_goal, monkeypatch):
    runner_today = date.today() + timedelta(days=5)
    monkeypatch.setattr(runs_router, "user_today", lambda _user: runner_today)
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == "runner@test.dev"))
        goal = db.scalar(select(Goal).where(Goal.user_id == user.id, Goal.status == "active"))
        at_cutoff = Run(
            user_id=user.id,
            goal_id=goal.id,
            date=runner_today - timedelta(days=90),
            distance_km=5.0,
            duration_seconds=1800,
            avg_pace_sec_per_km=360,
        )
        before_cutoff = Run(
            user_id=user.id,
            goal_id=goal.id,
            date=runner_today - timedelta(days=91),
            distance_km=6.0,
            duration_seconds=2160,
            avg_pace_sec_per_km=360,
        )
        db.add_all((at_cutoff, before_cutoff))
        db.commit()
        at_cutoff_id = at_cutoff.id

    history = client_with_goal.get("/api/runs?days_back=90")

    assert history.status_code == 200
    assert [item["id"] for item in history.json()] == [at_cutoff_id]
