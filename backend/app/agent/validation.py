"""Server-side sanity checks for GPT-proposed turns.

The model proposes; the server verifies. A turn that fails these checks is
sent back to the model once with the errors attached; a second failure drops
the turn in favor of the deterministic planner.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date

from ..models import Goal, Run
from .planner import baseline_prediction
from .turn import PredictionDraft, TurnDraft, VALID_WORKOUT_TYPES

MAX_FASTER_THAN_BEST_RATIO = 0.75  # predicted pace may not beat best 5k+ pace by >25%
MAX_BASELINE_DEVIATION = 0.12  # model may move the deterministic estimate by ~±12%
MAX_WEEKLY_GROWTH = 1.18  # 10% rule with tolerance for rounding/rebuild weeks
UNTESTED_DISTANCE_RATIO = 0.4


def validate_turn(draft: TurnDraft, goal: Goal, runs: list[Run], today: date) -> list[str]:
    errors: list[str] = []
    if draft.prediction:
        errors.extend(_prediction_errors(draft.prediction, goal, runs))
    if draft.plan_changed:
        errors.extend(_plan_errors(draft, goal, today))
    elif draft.workouts:
        errors.append("plan_changed is false but workouts were provided; send an empty list instead.")
    if not draft.coach_note.strip():
        errors.append("coach_note must not be empty.")
    return errors


def _prediction_errors(prediction: PredictionDraft, goal: Goal, runs: list[Run]) -> list[str]:
    errors: list[str] = []
    if prediction.predicted_time_seconds <= 0:
        return ["predicted_time_seconds must be positive."]
    predicted_pace = prediction.predicted_time_seconds / goal.distance_km
    best = _best_long_run_pace(runs)
    if best and predicted_pace < best * MAX_FASTER_THAN_BEST_RATIO:
        errors.append(
            f"Predicted pace {predicted_pace:.0f}s/km is more than 25% faster than the runner's best "
            f"recorded pace at 5k+ ({best:.0f}s/km). Ground the estimate in real data."
        )
    max_distance = max((run.distance_km for run in runs), default=0.0)
    if max_distance < goal.distance_km * UNTESTED_DISTANCE_RATIO and prediction.confidence != "low":
        errors.append(
            f"The runner has never covered more than 40% of the {goal.distance_km} km goal distance; "
            "confidence must be 'low'."
        )
    baseline = baseline_prediction(runs, goal).predicted_time_seconds
    deviation = abs(prediction.predicted_time_seconds - baseline) / baseline
    if deviation > MAX_BASELINE_DEVIATION:
        errors.append(
            f"Prediction {prediction.predicted_time_seconds}s deviates {deviation:.0%} from the deterministic "
            f"baseline {baseline}s; stay within ±{MAX_BASELINE_DEVIATION:.0%} and explain the driver instead."
        )
    return errors


def _best_long_run_pace(runs: list[Run]) -> float | None:
    paces = [run.avg_pace_sec_per_km for run in runs if run.distance_km >= 5]
    return min(paces) if paces else None


def _plan_errors(draft: TurnDraft, goal: Goal, today: date) -> list[str]:
    if not draft.workouts:
        return ["plan_changed is true but no workouts were provided."]
    errors: list[str] = []
    if not draft.rationale.strip():
        errors.append("A changed plan requires a rationale.")
    weekly_km: dict[date, float] = defaultdict(float)
    weekly_rest: dict[date, int] = defaultdict(int)
    for workout in draft.workouts:
        if workout.workout_type not in VALID_WORKOUT_TYPES:
            errors.append(f"Invalid workout_type '{workout.workout_type}' on {workout.date}.")
        if workout.date < today or workout.date > goal.race_date:
            errors.append(f"Workout on {workout.date} falls outside today..race_date.")
        if workout.workout_type in ("rest", "cross") and workout.distance_km:
            errors.append(f"{workout.workout_type} on {workout.date} must have null distance.")
        if workout.workout_type not in ("rest", "cross") and not workout.distance_km:
            errors.append(f"{workout.workout_type} on {workout.date} needs a distance.")
        week = workout.date.fromordinal(workout.date.toordinal() - workout.date.weekday())
        weekly_km[week] += workout.distance_km or 0.0
        if workout.workout_type == "rest":
            weekly_rest[week] += 1
    errors.extend(_volume_errors(weekly_km, weekly_rest, goal, today))
    return errors


def _volume_errors(weekly_km: dict, weekly_rest: dict, goal: Goal, today: date) -> list[str]:
    errors: list[str] = []
    ordered = sorted(weekly_km)
    # First and last weeks can be partial; only compare consecutive full interior weeks.
    for previous, current in zip(ordered[1:-2], ordered[2:-1]):
        if weekly_km[previous] > 0 and weekly_km[current] > weekly_km[previous] * MAX_WEEKLY_GROWTH:
            errors.append(
                f"Week of {current} volume {weekly_km[current]:.1f} km grows more than ~10% over "
                f"the prior week ({weekly_km[previous]:.1f} km)."
            )
    for week in ordered:
        week_end = week.fromordinal(week.toordinal() + 6)
        full_week = week >= today and week_end <= goal.race_date
        if full_week and weekly_rest.get(week, 0) < 1:
            errors.append(f"Week of {week} has no rest day; every week needs at least one.")
    return errors
