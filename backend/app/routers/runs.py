from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..agent.loop import run_coach_agent
from ..db import get_db
from ..deps import active_goal, coach_turn_out, current_user
from ..models import Run, User
from ..schemas import RunIn, RunOut

router = APIRouter(prefix="/api/runs", tags=["runs"])


@router.get("", response_model=list[RunOut])
def get_runs(days_back: int = 90, db: Session = Depends(get_db), user: User = Depends(current_user)) -> list[Run]:
    days_back = max(1, min(days_back, 730))
    since = date.fromordinal(max(1, date.today().toordinal() - days_back))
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
    db.delete(run)
    db.commit()
