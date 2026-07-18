from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

PERSONALITIES = ("steady", "hype", "drill", "data")
EFFORTS = ("easy", "moderate", "hard")
FEELS = ("great", "ok", "tired", "rough")


class LoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    name: str = Field(min_length=1, max_length=120)


class UserUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    city: str | None = Field(default=None, min_length=1, max_length=120)
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    coach_personality: str | None = None


class DeleteAccountIn(BaseModel):
    """A deliberate confirmation prevents a one-click irreversible deletion."""

    confirmation_email: str = Field(
        min_length=3,
        max_length=255,
        pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
    )


class AdminUnlockIn(BaseModel):
    password: str = Field(min_length=1, max_length=1024)
    access_key: str = Field(min_length=1, max_length=1024)


class GoalIn(BaseModel):
    race_name: str = Field(min_length=2, max_length=160)
    distance_km: float = Field(gt=1, le=100)
    race_date: date
    target_time_seconds: int | None = Field(default=None, gt=0)


class GoalUpdateIn(BaseModel):
    race_name: str | None = Field(default=None, min_length=2, max_length=160)
    distance_km: float | None = Field(default=None, gt=1, le=100)
    race_date: date | None = None
    target_time_seconds: int | None = Field(default=None, gt=0)


class RunIn(BaseModel):
    date: date
    distance_km: float = Field(gt=0, le=250)
    duration_seconds: int = Field(gt=60, le=86400)
    effort: str | None = None
    feel: str | None = None
    notes: str | None = Field(default=None, max_length=1200)


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


class ImportedRunIn(BaseModel):
    date: date
    distance_km: float = Field(gt=0, le=250)
    duration_seconds: int = Field(gt=60, le=86400)


class ImportConfirmIn(BaseModel):
    runs: list[ImportedRunIn] = Field(max_length=40)


class GroupCreateIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=500)


class GroupJoinIn(BaseModel):
    invite_code: str = Field(min_length=4, max_length=16)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    name: str
    city: str
    timezone: str
    coach_personality: str


class GoalOut(BaseModel):
    id: int
    race_name: str
    distance_km: float
    race_date: date
    target_time_seconds: int | None
    days_remaining: int


class RunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    date: date
    distance_km: float
    duration_seconds: int
    avg_pace_sec_per_km: int
    effort: str | None
    feel: str | None
    notes: str | None
    source: str


class WorkoutOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    date: date
    workout_type: str
    distance_km: float | None
    description: str
    target_pace_sec_per_km: int | None
    status: str


class PlanOut(BaseModel):
    id: int
    version: int
    rationale: str
    created_by_event: str
    created_at: datetime
    workouts: list[WorkoutOut]


class PlanVersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    version: int
    status: str
    rationale: str
    created_by_event: str
    created_at: datetime


class PredictionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    predicted_time_seconds: int
    confidence: str
    top_factor: str
    created_at: datetime


class CoachNoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    trigger: str
    message: str
    created_at: datetime


class ChatMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    role: str
    content: str
    created_at: datetime


class CoachTurnOut(BaseModel):
    """Summary returned by every endpoint that fires the coach agent."""

    coach_note: str
    prediction: PredictionOut | None
    plan_version: int
    plan_changed: bool
    chat_reply: str | None = None
    engine: str


class GroupSummaryOut(BaseModel):
    id: int
    name: str
    description: str | None
    invite_code: str | None
    leader_id: int
    leader_name: str
    member_count: int
    role: str
    created_at: datetime


class GroupMemberStatsOut(BaseModel):
    user_id: int
    name: str
    city: str
    role: str
    joined_at: datetime
    weekly_distance_km: float
    runs_last_7_days: int
    distance_last_30_days: float
    active_goal_name: str | None
    active_goal_race_date: date | None
    goal_days_remaining: int | None
    latest_prediction_seconds: int | None
    latest_prediction_confidence: str | None


class GroupDetailOut(BaseModel):
    id: int
    name: str
    description: str | None
    invite_code: str | None
    leader_id: int
    leader_name: str
    created_at: datetime
    is_leader: bool
    member_count: int
    members: list[GroupMemberStatsOut]


class GroupInviteOut(BaseModel):
    invite_code: str
