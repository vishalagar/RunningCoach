"""Idempotent demo seed for the judge account.

Creates demo@pacecoach.app with ~6 weeks of realistic history, an active
Bengaluru Half goal, several plan versions with rationales, predictions
trending downward, and coach notes — so the first login shows a lived-in app.
Only the demo user's data is wiped and rebuilt; other accounts are untouched.
"""
from __future__ import annotations

import random
from datetime import date, datetime, time, timedelta

from app.agent import loop as agent_loop
from app.agent.loop import run_coach_agent
from app.db import Base, SessionLocal, engine

# Seeding replays ~4 agent turns; force the deterministic planner so a
# configured OPENAI_API_KEY never turns a reseed into billable GPT calls.
agent_loop._gpt_turn = lambda *args, **kwargs: None
from app.models import ChatMessage, CoachNote, Goal, Plan, PlannedWorkout, Prediction, Run, ScreenshotImport, User

DEMO_EMAIL = "demo@pacecoach.app"
RACE_DATE = date(2026, 9, 26)
BENGALURU_LAT, BENGALURU_LON = 12.9716, 77.5946

# (days_ago, km, pace sec/km, effort, feel, notes) — improving from ~6:20 to ~5:45,
# with a travel week gap and a couple of tired days for the coach to talk about.
def demo_runs(today: date) -> list[tuple[date, float, int, str, str | None, str | None]]:
    random.seed(21)
    rows = []
    plan_shape = [
        (42, 5.0, 382, "easy"), (40, 6.0, 378, "easy"), (38, 8.0, 380, "moderate"), (36, 5.0, 375, "easy"),
        (35, 10.0, 384, "moderate"), (33, 6.0, 372, "easy"), (31, 7.0, 368, "easy"), (29, 11.0, 376, "moderate"),
        # travel week: nothing between day 28 and day 22
        (21, 5.5, 370, "easy"), (19, 8.2, 366, "moderate"), (17, 6.0, 362, "easy"), (16, 12.0, 372, "moderate"),
        (14, 6.0, 360, "easy"), (12, 9.0, 358, "moderate"), (10, 5.0, 356, "easy"), (9, 13.5, 368, "hard"),
        (7, 6.5, 352, "easy"), (5, 7.5, 350, "moderate"), (3, 14.0, 362, "hard"), (1, 6.0, 346, "easy"),
    ]
    for days_ago, km, pace, effort in plan_shape:
        run_date = today - timedelta(days=days_ago)
        pace = pace + random.randint(-4, 4)
        feel = "tired" if days_ago in (35, 9) else ("rough" if days_ago == 3 else "ok")
        notes = None
        if days_ago == 29:
            notes = "Last run before a work trip — travelling next week."
        if days_ago == 3:
            notes = "Legs heavy in the last 3k, but no pain."
        rows.append((run_date, km, pace, effort, feel, notes))
    return rows


def wipe_demo_data(db, user: User) -> None:
    plan_ids = [plan_id for (plan_id,) in db.query(Plan.id).filter(Plan.user_id == user.id).all()]
    if plan_ids:
        db.query(PlannedWorkout).filter(PlannedWorkout.plan_id.in_(plan_ids)).delete(synchronize_session=False)
    for table in (ChatMessage, CoachNote, Prediction, Plan, Run, ScreenshotImport, Goal):
        db.query(table).filter(table.user_id == user.id).delete(synchronize_session=False)
    db.commit()


def backdate(db, goal_id: int, days_ago: int) -> None:
    """Shift the most recent plan/prediction/note to look historical."""
    stamp = datetime.combine(date.today() - timedelta(days=days_ago), time(7, 30))
    for model in (Plan, Prediction, CoachNote):
        row = db.query(model).filter(model.goal_id == goal_id).order_by(model.created_at.desc(), model.id.desc()).first()
        if row:
            row.created_at = stamp
    db.commit()


def main() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == DEMO_EMAIL).one_or_none()
        if not user:
            user = User(email=DEMO_EMAIL, name="Demo Runner", city="Bengaluru",
                        lat=BENGALURU_LAT, lon=BENGALURU_LON)
            db.add(user)
            db.commit()
            db.refresh(user)
        if user.lat is None:
            user.lat, user.lon = BENGALURU_LAT, BENGALURU_LON
        wipe_demo_data(db, user)

        goal = Goal(user_id=user.id, race_name="Bengaluru Half Marathon", distance_km=21.1,
                    race_date=RACE_DATE, target_time_seconds=7800)
        db.add(goal)
        db.commit()
        db.refresh(goal)

        today = date.today()
        all_runs = demo_runs(today)

        # Replay history in stages so plans, predictions, and notes evolve like a real season.
        stages = [
            (28, 8, "initial"),        # after the first 8 runs, ~4 weeks ago
            (20, 9, "checkin"),        # coach reacts to the travel gap
            (8, 16, "run_logged"),     # solid block, prediction improves
            (0, len(all_runs), "run_logged"),  # everything up to yesterday
        ]
        seeded = 0
        for days_ago, run_count, trigger in stages:
            for run_date, km, pace, effort, feel, notes in all_runs[seeded:run_count]:
                db.add(Run(user_id=user.id, goal_id=goal.id, date=run_date, distance_km=km,
                           duration_seconds=round(km * pace), avg_pace_sec_per_km=pace,
                           effort=effort, feel=feel, notes=notes))
            seeded = run_count
            db.commit()
            run_coach_agent(db, user, goal, trigger)
            backdate(db, goal.id, days_ago)
        print(f"Seeded {DEMO_EMAIL}: {seeded} runs, "
              f"{db.query(Plan).filter(Plan.goal_id == goal.id).count()} plan versions, "
              f"{db.query(Prediction).filter(Prediction.goal_id == goal.id).count()} predictions.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
