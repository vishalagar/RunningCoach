"""The coach agent: a GPT-5.6-luna tool-calling loop with a deterministic safety net.

Flow per trigger (initial / run_logged / checkin / user_request):
  1. Acquire the per-user lock so concurrent triggers cannot double-plan.
  2. Reconcile logged runs against the active plan (completed/missed statuses).
  3. If an OpenAI key is configured, run the tool loop; the final message must
     match the CoachTurnResult schema. Server-side validation rejects
     ungrounded predictions/plans and retries once with the errors attached.
  4. On no key, model failure, or repeated validation failure, fall back to
     the deterministic planner. Persist the whole turn in one commit.
"""
from __future__ import annotations

import json
import logging
import threading
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import ChatMessage, CoachNote, Goal, Plan, PlannedWorkout, Prediction, Run, User
from . import planner, tools
from .prompts import build_system_prompt
from .turn import CoachTurn, PredictionDraft, TurnDraft, WorkoutDraft
from .validation import validate_turn

logger = logging.getLogger(__name__)

MAX_TOOL_ROUNDS = 4
MAX_VALIDATION_RETRIES = 1

_user_locks: dict[int, threading.Lock] = {}
_user_locks_guard = threading.Lock()

COACH_TURN_SCHEMA = {
    "type": "object",
    "properties": {
        "plan_changed": {"type": "boolean"},
        "workouts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "date": {"type": "string", "description": "ISO date YYYY-MM-DD"},
                    "workout_type": {"type": "string", "enum": ["easy", "tempo", "intervals", "long", "rest", "cross"]},
                    "distance_km": {"type": ["number", "null"]},
                    "description": {"type": "string"},
                    "target_pace_sec_per_km": {"type": ["integer", "null"]},
                },
                "required": ["date", "workout_type", "distance_km", "description", "target_pace_sec_per_km"],
                "additionalProperties": False,
            },
        },
        "rationale": {"type": "string"},
        "prediction": {
            "type": ["object", "null"],
            "properties": {
                "predicted_time_seconds": {"type": "integer"},
                "confidence": {"type": "string", "enum": ["low", "medium", "high"]},
                "top_factor": {"type": "string"},
            },
            "required": ["predicted_time_seconds", "confidence", "top_factor"],
            "additionalProperties": False,
        },
        "coach_note": {"type": "string"},
        "chat_reply": {"type": ["string", "null"]},
    },
    "required": ["plan_changed", "workouts", "rationale", "prediction", "coach_note", "chat_reply"],
    "additionalProperties": False,
}


def _lock_for(user_id: int) -> threading.Lock:
    with _user_locks_guard:
        return _user_locks.setdefault(user_id, threading.Lock())


def run_coach_agent(
    db: Session,
    user: User,
    goal: Goal,
    trigger: str,
    chat_message: str | None = None,
) -> CoachTurn:
    with _lock_for(user.id):
        events = planner.reconcile_workouts(db, user, goal)
        runs = list(db.scalars(select(Run).where(Run.user_id == user.id).order_by(Run.date)).all())
        active_plan = _current_plan(db, goal)
        keep_pain_pause = bool(
            active_plan
            and active_plan.rationale.startswith(planner.PAIN_PAUSE_RATIONALE)
            and not planner.confirms_pain_clearance(chat_message)
        )
        pain_pause_required = keep_pain_pause or planner.has_pain_report(
            runs, planner.user_today(user), chat_message
        )
        draft = None if pain_pause_required else _gpt_turn(db, user, goal, trigger, runs, events, chat_message)
        if draft is None:
            draft = planner.deterministic_turn(
                user, goal, trigger, runs, chat_message, force_pain_pause=pain_pause_required
            )
        return _persist_turn(db, user, goal, trigger, draft, chat_message, events)


def _gpt_turn(
    db: Session,
    user: User,
    goal: Goal,
    trigger: str,
    runs: list[Run],
    events: tuple[str, ...],
    chat_message: str | None,
) -> TurnDraft | None:
    settings = get_settings()
    if not settings.openai_api_key:
        return None
    try:
        from openai import OpenAI

        client = OpenAI(
            api_key=settings.openai_api_key,
            timeout=settings.openai_timeout_seconds,
            max_retries=settings.openai_max_retries,
        )
        snapshot = _state_snapshot(db, user, goal, trigger, runs, events, chat_message)
        response = _run_tool_loop(client, settings.openai_model, user, goal, db, snapshot)
        draft = _parse_result(response.output_text, chat_message)
        today = planner.user_today(user)
        errors = validate_turn(draft, goal, runs, today)
        for _ in range(MAX_VALIDATION_RETRIES):
            if not errors:
                break
            logger.info("Coach turn failed validation, retrying: %s", errors)
            response = _run_tool_loop(
                client, settings.openai_model, user, goal, db,
                "Your previous answer was rejected by the server's safety checks:\n- "
                + "\n- ".join(errors)
                + "\nReturn a corrected CoachTurnResult.",
                previous_response_id=response.id,
            )
            draft = _parse_result(response.output_text, chat_message)
            errors = validate_turn(draft, goal, runs, today)
        if errors:
            logger.warning("Coach turn still failing validation; using deterministic fallback. %s", errors)
            return None
        return draft
    except Exception:
        logger.exception("GPT coach turn failed; using deterministic fallback.")
        return None


def _run_tool_loop(client, model: str, user: User, goal: Goal, db: Session, user_input, previous_response_id=None):
    """Standard Responses API tool loop, capped at MAX_TOOL_ROUNDS."""
    kwargs = {
        "model": model,
        "instructions": build_system_prompt(user.coach_personality),
        "tools": tools.TOOL_DEFINITIONS,
        "input": user_input,
        "text": {"format": {"type": "json_schema", "name": "coach_turn_result",
                            "strict": True, "schema": COACH_TURN_SCHEMA}},
    }
    if previous_response_id:
        kwargs["previous_response_id"] = previous_response_id
    response = client.responses.create(**kwargs)
    for _ in range(MAX_TOOL_ROUNDS):
        calls = [item for item in response.output if item.type == "function_call"]
        if not calls:
            return response
        outputs = []
        for call in calls:
            result = tools.dispatch_tool(call.name, json.loads(call.arguments or "{}"), db, user, goal)
            outputs.append({"type": "function_call_output", "call_id": call.call_id,
                            "output": json.dumps(result)})
        response = client.responses.create(
            model=model,
            instructions=kwargs["instructions"],
            previous_response_id=response.id,
            input=outputs,
            tools=tools.TOOL_DEFINITIONS,
            text=kwargs["text"],
        )
    return response


def _state_snapshot(
    db: Session,
    user: User,
    goal: Goal,
    trigger: str,
    runs: list[Run],
    events: tuple[str, ...],
    chat_message: str | None,
) -> str:
    today = planner.user_today(user)
    baseline = planner.baseline_prediction(runs, goal)
    latest_prediction = db.scalar(
        select(Prediction).where(Prediction.goal_id == goal.id).order_by(Prediction.created_at.desc())
    )
    recent = [run for run in runs if (today - run.date).days <= 14]
    snapshot = {
        "trigger": trigger,
        "today": today.isoformat(),
        "goal": {
            "race_name": goal.race_name,
            "distance_km": goal.distance_km,
            "race_date": goal.race_date.isoformat(),
            "days_remaining": (goal.race_date - today).days,
            "target_time_seconds": goal.target_time_seconds,
        },
        "recent_runs_last_14_days": [
            {"date": run.date.isoformat(), "km": run.distance_km, "pace_sec_per_km": run.avg_pace_sec_per_km,
             "effort": run.effort, "feel": run.feel, "notes": run.notes}
            for run in recent
        ],
        "reconciliation_events": list(events),
        "deterministic_baseline_prediction": {
            "predicted_time_seconds": baseline.predicted_time_seconds,
            "confidence": baseline.confidence,
        },
        "latest_saved_prediction_seconds": latest_prediction.predicted_time_seconds if latest_prediction else None,
        "chat_message_from_runner": chat_message,
    }
    task = (
        "Respond to the runner's chat message and adjust the plan if their message warrants it."
        if chat_message
        else "Assess the runner's state and update the plan/prediction if the data warrants it."
    )
    return f"{task}\nState snapshot:\n{json.dumps(snapshot)}"


def _parse_result(output_text: str, chat_message: str | None) -> TurnDraft:
    payload = json.loads(output_text)
    workouts = tuple(
        WorkoutDraft(
            date=date.fromisoformat(item["date"]),
            workout_type=item["workout_type"],
            distance_km=item["distance_km"],
            description=item["description"],
            target_pace_sec_per_km=item["target_pace_sec_per_km"],
        )
        for item in payload.get("workouts", [])
    )
    prediction = None
    if payload.get("prediction"):
        prediction = PredictionDraft(
            predicted_time_seconds=int(payload["prediction"]["predicted_time_seconds"]),
            confidence=payload["prediction"]["confidence"],
            top_factor=payload["prediction"]["top_factor"],
        )
    return TurnDraft(
        plan_changed=bool(payload.get("plan_changed")),
        workouts=workouts,
        rationale=payload.get("rationale") or "",
        prediction=prediction,
        coach_note=payload.get("coach_note") or "",
        chat_reply=payload.get("chat_reply") if chat_message else None,
        engine="gpt",
    )


def _persist_turn(
    db: Session,
    user: User,
    goal: Goal,
    trigger: str,
    draft: TurnDraft,
    chat_message: str | None,
    events: tuple[str, ...],
) -> CoachTurn:
    """Write plan version, prediction, note, and chat messages in one commit."""
    plan = _current_plan(db, goal)
    if draft.plan_changed or plan is None:
        plan = _create_plan_version(db, user, goal, trigger, draft)
    prediction = None
    if draft.prediction:
        prediction = Prediction(
            goal_id=goal.id, user_id=user.id, plan_id=plan.id,
            predicted_time_seconds=draft.prediction.predicted_time_seconds,
            confidence=draft.prediction.confidence,
            top_factor=draft.prediction.top_factor,
        )
        db.add(prediction)
    note = CoachNote(user_id=user.id, goal_id=goal.id, trigger=trigger, message=draft.coach_note)
    db.add(note)
    if chat_message is not None:
        db.add(ChatMessage(user_id=user.id, role="user", content=chat_message))
        if draft.chat_reply:
            db.add(ChatMessage(user_id=user.id, role="coach", content=draft.chat_reply))
    db.commit()
    db.refresh(plan)
    db.refresh(note)
    if prediction:
        db.refresh(prediction)
    return CoachTurn(
        plan=plan, prediction=prediction, note=note,
        plan_changed=draft.plan_changed, chat_reply=draft.chat_reply,
        engine=draft.engine, reconciliation_events=events,
    )


def _current_plan(db: Session, goal: Goal) -> Plan | None:
    return db.scalar(
        select(Plan).where(Plan.goal_id == goal.id, Plan.status == "active").order_by(Plan.version.desc())
    )


def _create_plan_version(db: Session, user: User, goal: Goal, trigger: str, draft: TurnDraft) -> Plan:
    version = (db.scalar(select(func.max(Plan.version)).where(Plan.goal_id == goal.id)) or 0) + 1
    for old_plan in db.scalars(select(Plan).where(Plan.goal_id == goal.id, Plan.status == "active")):
        old_plan.status = "superseded"
    rationale = draft.rationale or "Plan refreshed from the latest training data."
    plan = Plan(goal_id=goal.id, user_id=user.id, version=version, rationale=rationale, created_by_event=trigger)
    db.add(plan)
    db.flush()
    workouts = draft.workouts or planner.build_workouts(
        goal, planner.FALLBACK_PACE_SEC_PER_KM, planner.user_today(user)
    )
    db.add_all(
        PlannedWorkout(
            plan_id=plan.id,
            date=workout.date,
            workout_type=workout.workout_type,
            distance_km=workout.distance_km,
            description=workout.description,
            target_pace_sec_per_km=workout.target_pace_sec_per_km,
        )
        for workout in workouts
    )
    return plan


def latest_prediction(db: Session, goal: Goal) -> Prediction | None:
    return db.scalar(
        select(Prediction).where(Prediction.goal_id == goal.id).order_by(Prediction.created_at.desc())
    )
