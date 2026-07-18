"""Create a safe, repeatable dummy community for Groups and Admin testing.

Run from ``backend/`` with ``../.conda/bin/python seed_sample_community.py``.
Only ``@pacecoach.sample`` accounts and their two named sample groups are
rebuilt; real runners, including the local administrator, are never deleted or
modified. The coach is forced to its deterministic path so seeding has no API
cost.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from app.agent import loop as agent_loop
from app.agent.loop import run_coach_agent
from app.db import Base, SessionLocal, engine
from app.models import (
    ChatMessage,
    CoachNote,
    Goal,
    GroupMembership,
    Plan,
    PlannedWorkout,
    Prediction,
    Run,
    RunnerGroup,
    ScreenshotImport,
    User,
)

# No network/model calls while creating sample accounts.
agent_loop._gpt_turn = lambda *args, **kwargs: None

SAMPLE_GROUPS = ("Dawn Pacers", "Weekend Finishers")


@dataclass(frozen=True)
class SampleRunner:
    email: str
    name: str
    city: str
    lat: float
    lon: float
    race_name: str
    race_distance_km: float
    race_days_away: int
    base_pace: int
    weekly_distances: tuple[float, ...]


RUNNERS = (
    SampleRunner(
        "maya@pacecoach.sample", "Maya Shah", "Bengaluru", 12.9716, 77.5946,
        "Bengaluru Half", 21.1, 71, 334, (6.0, 8.0, 12.0, 5.0),
    ),
    SampleRunner(
        "arjun@pacecoach.sample", "Arjun Mehta", "Bengaluru", 12.9716, 77.5946,
        "City 10K", 10.0, 48, 355, (5.0, 6.5, 7.5),
    ),
    SampleRunner(
        "nora@pacecoach.sample", "Nora Thomas", "Mumbai", 19.0760, 72.8777,
        "Mumbai Half", 21.1, 92, 369, (4.5, 7.0, 9.5),
    ),
    SampleRunner(
        "kiran@pacecoach.sample", "Kiran Rao", "Hyderabad", 17.3850, 78.4867,
        "Lakeside 10K", 10.0, 35, 382, (4.0, 5.5, 6.0),
    ),
    SampleRunner(
        "lila@pacecoach.sample", "Lila Sen", "Pune", 18.5204, 73.8567,
        "Pune Marathon", 42.2, 112, 404, (5.0, 8.0, 14.0, 6.0),
    ),
)


def _remove_sample_data(db) -> None:
    """Remove only the fixed sample records before recreating them."""
    emails = [runner.email for runner in RUNNERS]
    sample_users = db.query(User).filter(User.email.in_(emails)).all()
    sample_ids = [user.id for user in sample_users]

    if sample_ids:
        sample_group_ids = [
            group.id
            for group in db.query(RunnerGroup)
            .filter(RunnerGroup.leader_id.in_(sample_ids), RunnerGroup.name.in_(SAMPLE_GROUPS))
            .all()
        ]
        if sample_group_ids:
            db.query(GroupMembership).filter(GroupMembership.group_id.in_(sample_group_ids)).delete(
                synchronize_session=False
            )
            db.query(RunnerGroup).filter(RunnerGroup.id.in_(sample_group_ids)).delete(synchronize_session=False)

        for user in sample_users:
            plan_ids = [plan.id for plan in db.query(Plan).filter(Plan.user_id == user.id).all()]
            if plan_ids:
                db.query(PlannedWorkout).filter(PlannedWorkout.plan_id.in_(plan_ids)).delete(
                    synchronize_session=False
                )
            for model in (ChatMessage, CoachNote, Prediction, Plan, Run, ScreenshotImport, Goal):
                db.query(model).filter(model.user_id == user.id).delete(synchronize_session=False)
            db.query(GroupMembership).filter(GroupMembership.user_id == user.id).delete(synchronize_session=False)
            db.delete(user)
    db.commit()


def _recent_runs(runner: SampleRunner, today: date) -> list[Run]:
    """Produce 30 days of varied but deterministic, believable running data."""
    rows: list[Run] = []
    history_days = (29, 26, 23, 20, 17, 14, 11, 9)
    history_distances = (4.5, 6.0, 5.0, 7.5, 5.5, 8.0, 5.0, 6.5)
    for index, (days_ago, distance) in enumerate(zip(history_days, history_distances, strict=True)):
        pace = runner.base_pace + 10 - (index % 4) * 3
        rows.append(Run(
            date=today - timedelta(days=days_ago),
            distance_km=distance,
            duration_seconds=round(distance * pace),
            avg_pace_sec_per_km=pace,
            effort="moderate" if index in (3, 5) else "easy",
            feel="tired" if index == 5 else "ok",
            notes="Sample community run.",
            source="manual",
        ))

    # The most recent four entries are intentionally different per runner so
    # the group relay board and admin volume metric are meaningful to inspect.
    for index, distance in enumerate(runner.weekly_distances):
        days_ago = (6, 4, 2, 1)[index]
        pace = runner.base_pace - index * 2
        rows.append(Run(
            date=today - timedelta(days=days_ago),
            distance_km=distance,
            duration_seconds=round(distance * pace),
            avg_pace_sec_per_km=pace,
            effort="hard" if distance >= 12 else "easy",
            feel="great" if index == len(runner.weekly_distances) - 1 else "ok",
            notes="Sample community run.",
            source="manual",
        ))
    return rows


def _create_runner(db, runner: SampleRunner, today: date) -> User:
    user = User(
        email=runner.email,
        name=runner.name,
        city=runner.city,
        lat=runner.lat,
        lon=runner.lon,
        timezone="Asia/Kolkata",
        coach_personality="steady",
    )
    db.add(user)
    db.flush()
    goal = Goal(
        user_id=user.id,
        race_name=runner.race_name,
        distance_km=runner.race_distance_km,
        race_date=today + timedelta(days=runner.race_days_away),
        target_time_seconds=round(runner.race_distance_km * (runner.base_pace - 6)),
    )
    db.add(goal)
    db.flush()
    for run in _recent_runs(runner, today):
        run.user_id = user.id
        run.goal_id = goal.id
        db.add(run)
    db.commit()
    run_coach_agent(db, user, goal, "initial")
    return user


def _create_groups(db, users_by_email: dict[str, User]) -> None:
    dawn = RunnerGroup(
        name="Dawn Pacers",
        description="A sample early-morning half-marathon crew.",
        invite_code="SAMPLEDAWN",
        leader_id=users_by_email["maya@pacecoach.sample"].id,
    )
    weekend = RunnerGroup(
        name="Weekend Finishers",
        description="A sample long-run crew for steady weekend miles.",
        invite_code="SAMPLEWEEK",
        leader_id=users_by_email["lila@pacecoach.sample"].id,
    )
    db.add_all((dawn, weekend))
    db.flush()
    db.add_all((
        GroupMembership(group_id=dawn.id, user_id=users_by_email["maya@pacecoach.sample"].id, role="leader"),
        GroupMembership(group_id=dawn.id, user_id=users_by_email["arjun@pacecoach.sample"].id, role="member"),
        GroupMembership(group_id=dawn.id, user_id=users_by_email["nora@pacecoach.sample"].id, role="member"),
        GroupMembership(group_id=dawn.id, user_id=users_by_email["kiran@pacecoach.sample"].id, role="member"),
        GroupMembership(group_id=weekend.id, user_id=users_by_email["lila@pacecoach.sample"].id, role="leader"),
        GroupMembership(group_id=weekend.id, user_id=users_by_email["maya@pacecoach.sample"].id, role="member"),
        GroupMembership(group_id=weekend.id, user_id=users_by_email["nora@pacecoach.sample"].id, role="member"),
    ))
    db.commit()


def main() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        _remove_sample_data(db)
        today = date.today()
        users_by_email = {runner.email: _create_runner(db, runner, today) for runner in RUNNERS}
        _create_groups(db, users_by_email)
        print(
            f"Seeded {len(RUNNERS)} sample runners and {len(SAMPLE_GROUPS)} sample groups. "
            "Real runner data was not changed."
        )
    finally:
        db.close()


if __name__ == "__main__":
    main()
