from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..agent.loop import run_coach_agent
from ..agent.planner import user_today
from ..db import get_db
from ..deps import active_goal, coach_turn_out, current_user
from ..models import Goal, PlannedWorkout, Run, User
from ..schemas import RunIn, RunOut

router = APIRouter(prefix="/api/runs", tags=["runs"])


@router.get("", response_model=list[RunOut])
def get_runs(days_back: int = 90, db: Session = Depends(get_db), user: User = Depends(current_user)) -> list[Run]:
    days_back = max(1, min(days_back, 730))
    since = user_today(user) - timedelta(days=days_back)
    return list(db.scalars(
        select(Run).where(Run.user_id == user.id, Run.date >= since).order_by(Run.date.desc())
    ))


@router.post("")
def create_run(payload: RunIn, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:
    goal = active_goal(db, user)
    run = Run(
        user_id=user.id,
        goal_id=goal.id,
        avg_pace_sec_per_km=round(payload.duration_seconds / payload.distance_km),
        **payload.model_dump(),
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    turn = run_coach_agent(db, user, goal, "run_logged")
    return {"run": RunOut.model_validate(run).model_dump(), "turn": coach_turn_out(turn)}


@router.delete("/{run_id}", status_code=204)
def delete_run(run_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)) -> None:
    run = db.get(Run, run_id)
    if not run or run.user_id != user.id:
        raise HTTPException(status_code=404, detail="Run not found.")

    # A run can have completed a workout on a previous plan. Clear that link
    # before deleting it (including for databases that enforce foreign keys),
    # and restore the workout to the state it would have without that run.
    today = user_today(user)
    linked_workouts = db.scalars(
        select(PlannedWorkout).where(PlannedWorkout.matched_run_id == run.id)
    )
    for workout in linked_workouts:
        workout.matched_run_id = None
        if workout.workout_type not in ("rest", "cross") and workout.status == "completed":
            workout.status = "missed" if workout.date < today else "upcoming"
    # Persist the reference updates before deleting the row. This keeps the
    # handler valid even on databases that enforce the foreign-key constraint.
    db.flush()

    goal = db.scalar(
        select(Goal).where(Goal.user_id == user.id, Goal.status == "active").order_by(Goal.created_at.desc())
    )
    db.delete(run)
    # Make the deletion visible to reconciliation and the coaching snapshot
    # before the one replan below reads the runner's history.
    db.flush()

    if goal:
        run_coach_agent(db, user, goal, "run_deleted")
    else:
        # Historical data can outlive a goal. It should still be deletable
        # even when there is no active plan to refresh.
        db.commit()
