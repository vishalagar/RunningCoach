import logging
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..agent.loop import run_coach_agent
from ..db import get_db
from ..deps import active_goal, coach_turn_out, current_user, goal_out, plan_out
from ..models import Goal, Plan, User
from ..schemas import GoalIn, GoalUpdateIn

router = APIRouter(prefix="/api/goals", tags=["goals"])
logger = logging.getLogger(__name__)


@router.post("")
def create_goal(payload: GoalIn, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:
    if payload.race_date <= date.today():
        raise HTTPException(status_code=422, detail="Choose a race date in the future.")
    try:
        # Keep replacing the active goal and its first coach turn in one
        # transaction.  If planning is interrupted, rollback leaves the
        # existing goal untouched rather than saving a plan-less replacement.
        for previous in db.scalars(select(Goal).where(Goal.user_id == user.id, Goal.status == "active")):
            previous.status = "abandoned"
        goal = Goal(user_id=user.id, **payload.model_dump())
        db.add(goal)
        db.flush()
        turn = run_coach_agent(db, user, goal, "initial")
    except Exception as exc:
        db.rollback()
        logger.exception("Initial plan generation failed for user %s.", user.id)
        raise HTTPException(
            status_code=503,
            detail="We couldn't build your plan. Please try creating the goal again.",
        ) from exc

    return {
        "goal": goal_out(goal, user),
        "plan": plan_out(db, turn.plan),
        "turn": coach_turn_out(turn),
    }


@router.get("/active")
def get_active_goal(db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:
    goal = active_goal(db, user)
    return goal_out(goal, user).model_dump()


@router.post("/active/rebuild-plan")
def rebuild_missing_active_plan(db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:
    """Recreate the initial plan for a legacy active goal that has none."""
    goal = active_goal(db, user)
    existing_plan = db.scalar(select(Plan).where(Plan.goal_id == goal.id).limit(1))
    if existing_plan:
        raise HTTPException(status_code=409, detail="This goal already has a plan.")

    try:
        turn = run_coach_agent(db, user, goal, "initial")
    except Exception as exc:
        db.rollback()
        logger.exception("Plan recovery failed for goal %s.", goal.id)
        raise HTTPException(
            status_code=503,
            detail="We couldn't rebuild your plan. Please try again shortly.",
        ) from exc

    return {
        "goal": goal_out(goal, user),
        "plan": plan_out(db, turn.plan),
        "turn": coach_turn_out(turn),
    }


@router.patch("/{goal_id}")
def update_goal(goal_id: int, payload: GoalUpdateIn, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:
    goal = db.get(Goal, goal_id)
    if not goal or goal.user_id != user.id or goal.status != "active":
        raise HTTPException(status_code=404, detail="Active goal not found.")
    changes = payload.model_dump(exclude_unset=True)
    if "race_date" in changes and changes["race_date"] <= date.today():
        raise HTTPException(status_code=422, detail="Choose a race date in the future.")
    material_change = any(field in changes for field in ("race_date", "distance_km"))
    for field, value in changes.items():
        setattr(goal, field, value)
    db.commit()
    db.refresh(goal)
    result: dict = {"goal": goal_out(goal, user).model_dump()}
    if material_change:
        turn = run_coach_agent(db, user, goal, "user_request")
        result["turn"] = coach_turn_out(turn)
    return result
