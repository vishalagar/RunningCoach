"""Shared FastAPI dependencies and response builders."""
from __future__ import annotations

import time

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .agent.planner import user_today
from .agent.turn import CoachTurn
from .config import get_settings
from .db import get_db
from .models import Goal, Plan, PlannedWorkout, User
from .schemas import CoachTurnOut, GoalOut, PlanOut, PredictionOut, WorkoutOut


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    user_id = request.session.get("user_id")
    user = db.get(User, user_id) if user_id else None
    if not user:
        raise HTTPException(status_code=401, detail="Please log in to continue.")
    return user


def clear_admin_session(request: Request) -> None:
    """Remove only the short-lived elevated session, keeping runner login."""
    request.session.pop("admin_user_id", None)
    request.session.pop("admin_authenticated_at", None)


def admin_user(request: Request, db: Session = Depends(get_db)) -> User:
    """Return a currently unlocked, allowlisted administrator.

    Being on the hidden route is not authorization.  Every monitoring endpoint
    calls this dependency so a copied URL or stale browser tab cannot expose
    runner data.
    """
    user_id = request.session.get("user_id")
    user = db.get(User, user_id) if user_id else None
    if not user:
        raise HTTPException(status_code=401, detail="Please log in to continue.")

    settings = get_settings()
    if not settings.admin_access_configured:
        clear_admin_session(request)
        raise HTTPException(status_code=503, detail="Admin access has not been configured.")
    if user.email.lower() not in settings.allowed_admin_emails:
        clear_admin_session(request)
        raise HTTPException(status_code=403, detail="This account is not allowed to view admin data.")

    authenticated_user_id = request.session.get("admin_user_id")
    authenticated_at = request.session.get("admin_authenticated_at")
    is_timestamp = isinstance(authenticated_at, (int, float)) and not isinstance(authenticated_at, bool)
    is_current = is_timestamp and (time.time() - authenticated_at) < settings.admin_session_ttl_hours * 3600
    if authenticated_user_id != user.id or not is_current:
        clear_admin_session(request)
        raise HTTPException(status_code=403, detail="Unlock the admin view to continue.")
    return user


def active_goal(db: Session, user: User) -> Goal:
    goal = db.scalar(
        select(Goal).where(Goal.user_id == user.id, Goal.status == "active").order_by(Goal.created_at.desc())
    )
    if not goal:
        raise HTTPException(status_code=404, detail="Create a race goal first.")
    return goal


def goal_out(goal: Goal, user: User) -> GoalOut:
    return GoalOut(
        id=goal.id,
        race_name=goal.race_name,
        distance_km=goal.distance_km,
        race_date=goal.race_date,
        target_time_seconds=goal.target_time_seconds,
        days_remaining=(goal.race_date - user_today(user)).days,
    )


def plan_out(db: Session, plan: Plan) -> PlanOut:
    workouts = db.scalars(
        select(PlannedWorkout).where(PlannedWorkout.plan_id == plan.id).order_by(PlannedWorkout.date)
    )
    return PlanOut(
        id=plan.id,
        version=plan.version,
        rationale=plan.rationale,
        created_by_event=plan.created_by_event,
        created_at=plan.created_at,
        workouts=[WorkoutOut.model_validate(workout) for workout in workouts],
    )


def coach_turn_out(turn: CoachTurn) -> CoachTurnOut:
    return CoachTurnOut(
        coach_note=turn.note.message,
        prediction=PredictionOut.model_validate(turn.prediction) if turn.prediction else None,
        plan_version=turn.plan.version,
        plan_changed=turn.plan_changed,
        chat_reply=turn.chat_reply,
        engine=turn.engine,
    )
