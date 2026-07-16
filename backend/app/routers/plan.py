from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import active_goal, current_user, plan_out
from ..models import Plan, User
from ..schemas import PlanOut, PlanVersionOut

router = APIRouter(prefix="/api/plan", tags=["plan"])


@router.get("/active", response_model=PlanOut)
def get_active_plan(db: Session = Depends(get_db), user: User = Depends(current_user)) -> PlanOut:
    goal = active_goal(db, user)
    plan = db.scalar(
        select(Plan).where(Plan.goal_id == goal.id, Plan.status == "active").order_by(Plan.version.desc())
    )
    if not plan:
        raise HTTPException(status_code=404, detail="Your coach has not built a plan yet.")
    return plan_out(db, plan)


@router.get("/history", response_model=list[PlanVersionOut])
def get_plan_history(db: Session = Depends(get_db), user: User = Depends(current_user)) -> list[Plan]:
    goal = active_goal(db, user)
    return list(db.scalars(
        select(Plan).where(Plan.goal_id == goal.id).order_by(Plan.version.desc())
    ))
