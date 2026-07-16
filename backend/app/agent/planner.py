"""Deterministic training logic.

This module is the trustworthy core: a conservative baseline prediction, a
sensible week-by-week schedule, and run-to-workout reconciliation. The GPT
loop builds on top of it; when no API key is configured (or the model turn
fails validation twice) this is also the complete fallback coach.
"""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Goal, Plan, PlannedWorkout, Run, User
from .turn import PredictionDraft, TurnDraft, WorkoutDraft

RIEGEL_EXPONENT = 1.06  # standard distance-extrapolation formula
FALLBACK_PACE_SEC_PER_KM = 390
MATCH_DISTANCE_RATIO = 0.6  # a run counts for a workout at >=60% of planned distance
MATCH_DAY_TOLERANCE = 1
PAIN_PAUSE_RATIONALE = "Training paused after a pain report"


def user_today(user: User) -> date:
    try:
        return datetime.now(ZoneInfo(user.timezone)).date()
    except Exception:
        return date.today()


def format_duration(seconds: int) -> str:
    return f"{seconds // 3600}:{(seconds % 3600) // 60:02d}:{seconds % 60:02d}"


def pace_label(seconds: int) -> str:
    return f"{seconds // 60}:{seconds % 60:02d}/km"


def recent_pace(runs: list[Run]) -> int:
    recent = sorted(runs, key=lambda run: run.date)[-6:]
    if not recent:
        return FALLBACK_PACE_SEC_PER_KM
    return sum(run.avg_pace_sec_per_km for run in recent) // len(recent)


def baseline_prediction(runs: list[Run], goal: Goal) -> PredictionDraft:
    """Conservative deterministic estimate; the anchor for GPT sanity checks."""
    if not runs:
        return PredictionDraft(
            predicted_time_seconds=int(goal.distance_km * FALLBACK_PACE_SEC_PER_KM),
            confidence="low",
            top_factor="No recent run history yet — this is a cautious starting estimate.",
        )
    comparable = [run for run in runs if run.distance_km >= min(5, goal.distance_km * 0.4)]
    source = max(comparable or runs, key=lambda run: run.distance_km)
    riegel = source.duration_seconds * math.pow(goal.distance_km / source.distance_km, RIEGEL_EXPONENT)
    avg_pace = recent_pace(runs)
    pace_based = avg_pace * goal.distance_km * 1.02
    predicted = int(max(riegel, pace_based * 0.94))
    max_distance = max(run.distance_km for run in runs)
    if max_distance < goal.distance_km * 0.4:
        confidence = "low"
    elif max_distance >= goal.distance_km * 0.65 and len(runs) >= 12:
        confidence = "high"
    else:
        confidence = "medium"
    recent_count = min(len(runs), 6)
    factor = f"Your recent {pace_label(avg_pace)} average across {recent_count} runs sets the current estimate."
    return PredictionDraft(predicted_time_seconds=predicted, confidence=confidence, top_factor=factor)


def build_workouts(goal: Goal, baseline_pace: int, today: date) -> tuple[WorkoutDraft, ...]:
    """A conservative week template from today through race day."""
    first_monday = today - timedelta(days=today.weekday())
    weeks = max(1, math.ceil((goal.race_date - first_monday).days / 7))
    base_long = max(6.0, min(14.0, goal.distance_km * 0.55))
    drafts: list[WorkoutDraft] = []
    for week in range(weeks):
        week_start = first_monday + timedelta(days=7 * week)
        taper = (goal.race_date - week_start).days <= 14
        long_km = max(5.0, base_long * (0.72 if taper else min(1.0 + week * 0.06, 1.35)))
        for offset, kind, distance, description, pace in _week_template(long_km, baseline_pace):
            workout_date = week_start + timedelta(days=offset)
            if workout_date < today or workout_date > goal.race_date:
                continue
            if workout_date == goal.race_date:
                kind, distance, description, pace = (
                    "rest", None, "Race day: warm up gently, then trust the work.", None,
                )
            drafts.append(WorkoutDraft(workout_date, kind, distance, description, pace))
    return tuple(drafts)


def _week_template(long_km: float, baseline_pace: int) -> list[tuple]:
    return [
        (0, "rest", None, "Rest. Let the work settle in.", None),
        (1, "easy", round(max(4, long_km * 0.46), 1), "Easy, conversational running.", baseline_pace + 25),
        (2, "cross", None, "Optional mobility, walk, or easy cross-training.", None),
        (3, "tempo", round(max(4, long_km * 0.42), 1),
         "Controlled tempo: warm up, then finish feeling like you could do one more repeat.",
         max(240, baseline_pace - 12)),
        (4, "rest", None, "Rest day.", None),
        (5, "easy", round(max(3, long_km * 0.34), 1), "Short, relaxed shakeout.", baseline_pace + 20),
        (6, "long", round(long_km, 1), "Long run at easy effort. Keep the finish calm, not fast.", baseline_pace + 30),
    ]


def reconcile_workouts(db: Session, user: User, goal: Goal) -> tuple[str, ...]:
    """Match logged runs to past planned workouts; mark completed or missed.

    Returns human-readable events for the agent's state snapshot. Persists
    status changes on the active plan (committed by the caller's turn commit).
    """
    plan = db.scalar(
        select(Plan).where(Plan.goal_id == goal.id, Plan.status == "active").order_by(Plan.version.desc())
    )
    if not plan:
        return ()
    today = user_today(user)
    pending = list(db.scalars(
        select(PlannedWorkout).where(
            PlannedWorkout.plan_id == plan.id,
            PlannedWorkout.status == "upcoming",
            PlannedWorkout.date < today,
        )
    ))
    if not pending:
        return ()
    runs = list(db.scalars(select(Run).where(Run.user_id == user.id)))
    matched_run_ids: set[int] = set()
    events: list[str] = []
    for workout in sorted(pending, key=lambda item: item.date):
        if workout.workout_type in ("rest", "cross"):
            workout.status = "completed"
            continue
        run = _find_matching_run(workout, runs, matched_run_ids)
        if run:
            matched_run_ids.add(run.id)
            workout.status = "completed"
            workout.matched_run_id = run.id
            events.append(f"{workout.date.isoformat()}: planned {workout.workout_type} completed ({run.distance_km} km).")
        else:
            workout.status = "missed"
            events.append(f"{workout.date.isoformat()}: planned {workout.workout_type} was missed.")
    return tuple(events)


def _find_matching_run(workout: PlannedWorkout, runs: list[Run], used: set[int]) -> Run | None:
    candidates = [
        run for run in runs
        if run.id not in used
        and abs((run.date - workout.date).days) <= MATCH_DAY_TOLERANCE
        and (workout.distance_km is None or run.distance_km >= workout.distance_km * MATCH_DISTANCE_RATIO)
    ]
    if not candidates:
        return None
    return min(candidates, key=lambda run: abs((run.date - workout.date).days))


def deterministic_turn(
    user: User,
    goal: Goal,
    trigger: str,
    runs: list[Run],
    chat_message: str | None = None,
    force_pain_pause: bool = False,
) -> TurnDraft:
    """The full no-model coach turn: replan, re-predict, explain."""
    today = user_today(user)
    baseline_pace = recent_pace(runs)
    prediction = baseline_prediction(runs, goal)
    pain_reported = force_pain_pause or has_pain_report(runs, today, chat_message)
    workouts = build_pain_safe_workouts(goal, today) if pain_reported else build_workouts(goal, baseline_pace, today)
    note = _deterministic_note(goal, baseline_pace, prediction, pain_reported)
    chat_reply = None
    if chat_message is not None:
        if pain_reported:
            chat_reply = (
                "That sounds like pain, not just soreness — I've paused your training schedule. Please have it looked at "
                "by a physio or doctor before your next hard session; I'm a coach, not a medical professional."
            )
        else:
            chat_reply = (
                "Got it — I've refreshed your plan with the latest numbers. My AI reasoning engine is offline "
                "right now, so for detailed questions try again shortly. The schedule and estimate above are current."
            )
    return TurnDraft(
        plan_changed=True,
        workouts=workouts,
        rationale=_deterministic_rationale(trigger, pain_reported),
        prediction=prediction,
        coach_note=note,
        chat_reply=chat_reply,
        engine="deterministic",
    )


def build_pain_safe_workouts(goal: Goal, today: date) -> tuple[WorkoutDraft, ...]:
    """Pause scheduled training for one week after a pain report.

    A runner needs a clinician's clearance before resuming structured training.
    A later check-in can create the next plan once the runner confirms that the
    pain has cleared.
    """
    end_date = min(goal.race_date, today + timedelta(days=6))
    return tuple(
        WorkoutDraft(
            workout_date,
            "rest",
            None,
            "Training paused after a pain report. Rest and seek clinical guidance before resuming.",
            None,
        )
        for workout_date in (today + timedelta(days=offset) for offset in range((end_date - today).days + 1))
    )


def has_pain_report(runs: list[Run], today: date, chat_message: str | None = None) -> bool:
    return _pain_reported(runs, today) or _text_reports_pain(chat_message)


def confirms_pain_clearance(text: str | None) -> bool:
    if not text:
        return False
    normalized = text.lower()
    clearance_phrases = (
        "no pain",
        "not in pain",
        "pain free",
        "pain-free",
        "without pain",
        "pain has cleared",
        "pain is gone",
        "pain resolved",
    )
    return any(phrase in normalized for phrase in clearance_phrases)


def _text_reports_pain(text: str | None) -> bool:
    if not text:
        return False
    lowered = text.lower()
    for negation in PAIN_NEGATIONS:
        lowered = lowered.replace(negation, "")
    return "pain" in lowered


def _deterministic_rationale(trigger: str, pain: bool) -> str:
    if pain:
        return f"{PAIN_PAUSE_RATIONALE} — safety comes before progress. Resume only after appropriate clinical guidance."
    by_trigger = {
        "initial": "A gradual build with two rest days protects consistency while the long run develops.",
        "run_logged": "Your latest run is folded into the pace baseline; the build stays gradual and rest days hold.",
        "checkin": "Plan re-checked against your most recent training — no red flags, so the gradual build continues.",
        "user_request": "Adjusted around what you told your coach, while keeping the ~10% volume rule and rest days intact.",
    }
    return by_trigger.get(trigger, by_trigger["run_logged"])


PAIN_NEGATIONS = ("no pain", "not pain", "pain free", "pain-free", "without pain")


def _pain_reported(runs: list[Run], today: date) -> bool:
    recent = [run for run in runs if (today - run.date).days <= 7]
    for run in recent:
        text = (run.notes or "").lower()
        for negation in PAIN_NEGATIONS:
            text = text.replace(negation, "")
        if "pain" in text:
            return True
    return False


def _deterministic_note(goal: Goal, baseline_pace: int, prediction: PredictionDraft, pain: bool) -> str:
    if pain:
        return (
            "You mentioned pain recently — I've paused your training schedule. Pain (not soreness) is a stop sign: "
            "please have it looked at by a professional before pushing on. When it has cleared, tell your coach so "
            "your plan can be rebuilt. I'm a coach, not a doctor."
        )
    days_left = max(0, (goal.race_date - date.today()).days)
    return (
        f"Plan refreshed around your current {pace_label(baseline_pace)} training pace with {days_left} days to "
        f"{goal.race_name}. Current estimate {format_duration(prediction.predicted_time_seconds)} "
        f"({prediction.confidence} confidence). Easy days stay easy so the long run has room to grow."
    )
