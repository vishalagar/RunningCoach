import logging
import shutil
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..agent import weather
from ..db import get_db
from ..deps import current_user
from ..models import (
    ChatMessage,
    CoachNote,
    Goal,
    GroupMembership,
    Plan,
    PlannedWorkout,
    Prediction,
    Run,
    RunnerGroup,
    ScreenshotImport,
    User,
)
from ..schemas import DeleteAccountIn, PERSONALITIES, UserOut, UserUpdateIn

router = APIRouter(prefix="/api/users", tags=["users"])
logger = logging.getLogger(__name__)
UPLOADS_ROOT = Path(__file__).resolve().parents[3] / "data" / "uploads"


@router.get("/me", response_model=UserOut)
def get_profile(user: User = Depends(current_user)) -> User:
    return user


@router.patch("/me", response_model=UserOut)
def update_profile(payload: UserUpdateIn, db: Session = Depends(get_db), user: User = Depends(current_user)) -> User:
    if payload.coach_personality is not None and payload.coach_personality not in PERSONALITIES:
        raise HTTPException(status_code=422, detail=f"Personality must be one of {', '.join(PERSONALITIES)}.")
    if payload.name is not None:
        user.name = payload.name.strip()
    if payload.timezone is not None:
        user.timezone = payload.timezone
    if payload.coach_personality is not None:
        user.coach_personality = payload.coach_personality
    if payload.city is not None and payload.city.strip() != user.city:
        user.city = payload.city.strip()
        coordinates = weather.geocode_city(user.city)
        # A failed lookup keeps the city but drops stale coordinates; weather degrades gracefully.
        user.lat, user.lon = coordinates if coordinates else (None, None)
    db.commit()
    db.refresh(user)
    return user


def _user_upload_dir(user_id: int) -> Path | None:
    """Return only the exact per-user upload directory, never its parent."""
    uploads_root = UPLOADS_ROOT.resolve()
    candidate = (uploads_root / str(user_id)).resolve()
    return candidate if candidate.is_relative_to(uploads_root) else None


def _transfer_or_remove_led_groups(db: Session, user: User) -> None:
    """Keep a group usable when possible before its leader deletes an account."""
    led_groups = list(db.scalars(select(RunnerGroup).where(RunnerGroup.leader_id == user.id)))
    for group in led_groups:
        successor = db.scalar(
            select(GroupMembership)
            .where(GroupMembership.group_id == group.id, GroupMembership.user_id != user.id)
            .order_by(GroupMembership.joined_at, GroupMembership.id)
        )
        if successor:
            group.leader_id = successor.user_id
            successor.role = "leader"
        else:
            db.execute(delete(GroupMembership).where(GroupMembership.group_id == group.id))
            db.delete(group)
    # Remove the departing runner from any groups they were a member of after
    # a potential leadership hand-off above.
    db.execute(delete(GroupMembership).where(GroupMembership.user_id == user.id))


@router.delete("/me", status_code=204)
def delete_account(
    payload: DeleteAccountIn,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> Response:
    """Permanently remove one runner and their private coaching data.

    The typed-email confirmation makes this deliberate.  Group leadership is
    handed to the longest-standing remaining member where possible; otherwise
    the empty group is removed.  Upload files are removed only after the
    database transaction succeeds.
    """
    if payload.confirmation_email.strip().lower() != user.email.lower():
        raise HTTPException(status_code=422, detail="Type the email of this account to confirm deletion.")

    user_id = user.id
    upload_dir = _user_upload_dir(user_id)
    try:
        _transfer_or_remove_led_groups(db, user)

        plan_ids = list(db.scalars(select(Plan.id).where(Plan.user_id == user_id)))
        if plan_ids:
            db.execute(delete(PlannedWorkout).where(PlannedWorkout.plan_id.in_(plan_ids)))

        # Delete child rows first so the handler works even when the database
        # enforces every foreign key (SQLite does not by default).
        db.execute(delete(Prediction).where(Prediction.user_id == user_id))
        db.execute(delete(CoachNote).where(CoachNote.user_id == user_id))
        db.execute(delete(ChatMessage).where(ChatMessage.user_id == user_id))
        db.execute(delete(Plan).where(Plan.user_id == user_id))
        db.execute(delete(Run).where(Run.user_id == user_id))
        db.execute(delete(ScreenshotImport).where(ScreenshotImport.user_id == user_id))
        db.execute(delete(Goal).where(Goal.user_id == user_id))
        db.delete(user)
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.exception("Account deletion failed for user %s.", user_id)
        raise HTTPException(status_code=500, detail="We could not delete this account. Please try again.") from exc

    request.session.clear()
    if upload_dir and upload_dir.exists():
        try:
            shutil.rmtree(upload_dir)
        except OSError:
            # The account and database data are already gone.  Avoid making a
            # successful deletion look like a failure because stale uploads
            # could not be cleaned up; leave a clear server-side audit trail.
            logger.warning("Could not remove uploads for deleted user %s.", user_id, exc_info=True)
    return Response(status_code=204)
