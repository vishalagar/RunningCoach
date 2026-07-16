"""Tool definitions and implementations for the coach agent loop.

Each tool is a plain function returning JSON-serializable data; the loop
dispatches model tool calls by name. Plan/prediction proposals are NOT tools —
they arrive in the final structured output so the server can validate and
commit one coherent turn.
"""
from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Goal, Plan, PlannedWorkout, Prediction, Run, User
from . import weather

TOOL_DEFINITIONS = [
    {
        "type": "function",
        "name": "get_run_history",
        "description": "The runner's logged runs, most recent first.",
        "parameters": {
            "type": "object",
            "properties": {
                "days_back": {"type": "integer", "minimum": 1, "maximum": 365,
                              "description": "How many days of history to fetch."},
            },
            "required": ["days_back"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "type": "function",
        "name": "get_current_plan",
        "description": "The active training plan with every workout and its completion status.",
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        "strict": True,
    },
    {
        "type": "function",
        "name": "get_weather_forecast",
        "description": "Daily forecast for the runner's city, including 5-10 AM temperature and humidity.",
        "parameters": {
            "type": "object",
            "properties": {
                "days_ahead": {"type": "integer", "minimum": 1, "maximum": 10},
            },
            "required": ["days_ahead"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "type": "function",
        "name": "get_prediction_history",
        "description": "Past finish-time predictions for the active goal, oldest first.",
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        "strict": True,
    },
]


def dispatch_tool(name: str, args: dict, db: Session, user: User, goal: Goal) -> dict | list:
    if name == "get_run_history":
        return get_run_history(db, user, int(args.get("days_back", 90)))
    if name == "get_current_plan":
        return get_current_plan(db, goal)
    if name == "get_weather_forecast":
        return get_weather_forecast(user, int(args.get("days_ahead", 7)))
    if name == "get_prediction_history":
        return get_prediction_history(db, goal)
    return {"error": f"Unknown tool '{name}'."}


def get_run_history(db: Session, user: User, days_back: int) -> list[dict]:
    since = date.fromordinal(max(1, date.today().toordinal() - days_back))
    runs = db.scalars(
        select(Run).where(Run.user_id == user.id, Run.date >= since).order_by(Run.date.desc())
    )
    return [
        {
            "date": run.date.isoformat(),
            "distance_km": run.distance_km,
            "duration_seconds": run.duration_seconds,
            "avg_pace_sec_per_km": run.avg_pace_sec_per_km,
            "effort": run.effort,
            "feel": run.feel,
            "notes": run.notes,
        }
        for run in runs
    ]


def get_current_plan(db: Session, goal: Goal) -> dict:
    plan = db.scalar(
        select(Plan).where(Plan.goal_id == goal.id, Plan.status == "active").order_by(Plan.version.desc())
    )
    if not plan:
        return {"plan": None}
    workouts = db.scalars(
        select(PlannedWorkout).where(PlannedWorkout.plan_id == plan.id).order_by(PlannedWorkout.date)
    )
    return {
        "version": plan.version,
        "rationale": plan.rationale,
        "workouts": [
            {
                "date": workout.date.isoformat(),
                "type": workout.workout_type,
                "distance_km": workout.distance_km,
                "description": workout.description,
                "target_pace_sec_per_km": workout.target_pace_sec_per_km,
                "status": workout.status,
            }
            for workout in workouts
        ],
    }


def get_weather_forecast(user: User, days_ahead: int) -> dict:
    if user.lat is None or user.lon is None:
        return {"available": False, "reason": f"No coordinates stored for {user.city}."}
    forecast = weather.get_forecast(user.lat, user.lon, user.timezone, days_ahead)
    if forecast is None:
        return {"available": False, "reason": "Weather service unavailable; plan without it."}
    return {"available": True, "city": user.city, **forecast}


def get_prediction_history(db: Session, goal: Goal) -> list[dict]:
    predictions = db.scalars(
        select(Prediction).where(Prediction.goal_id == goal.id).order_by(Prediction.created_at)
    )
    return [
        {
            "created_at": prediction.created_at.isoformat(),
            "predicted_time_seconds": prediction.predicted_time_seconds,
            "confidence": prediction.confidence,
            "top_factor": prediction.top_factor,
        }
        for prediction in predictions
    ]
