"""Shared value objects passed between the planner, the GPT loop, and persistence."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from ..models import CoachNote, Plan, Prediction

VALID_WORKOUT_TYPES = ("easy", "tempo", "intervals", "long", "rest", "cross")


@dataclass(frozen=True)
class WorkoutDraft:
    date: date
    workout_type: str
    distance_km: float | None
    description: str
    target_pace_sec_per_km: int | None


@dataclass(frozen=True)
class PredictionDraft:
    predicted_time_seconds: int
    confidence: str
    top_factor: str


@dataclass(frozen=True)
class TurnDraft:
    """A complete proposed coach turn, validated before anything is persisted."""

    plan_changed: bool
    workouts: tuple[WorkoutDraft, ...]
    rationale: str
    prediction: PredictionDraft | None
    coach_note: str
    chat_reply: str | None = None
    engine: str = "deterministic"


@dataclass(frozen=True)
class CoachTurn:
    """The persisted outcome of one agent trigger."""

    plan: Plan
    prediction: Prediction | None
    note: CoachNote
    plan_changed: bool
    chat_reply: str | None = None
    engine: str = "deterministic"
    reconciliation_events: tuple[str, ...] = field(default_factory=tuple)
