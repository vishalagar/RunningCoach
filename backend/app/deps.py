"""Shared FastAPI dependencies and response builders."""
from __future__ import annotations

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .agent.planner import user_today
from .agent.turn import CoachTurn
from .db import get_db
from .models import Goal, Plan, PlannedWorkout, User
from .schemas import CoachTurnOut, GoalOut, PlanOut, PredictionOut, WorkoutOut


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    user_id = request.session.get("user_id")
    user = db.get(User, user_id) if user_id else None
    if not user:
        raise HTTPException(status_code=401, detail="Please log in to continue.")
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
