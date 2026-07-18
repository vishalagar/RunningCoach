"""Protected operational monitoring endpoints.

The `#/admin` client route is intentionally absent from normal navigation, but
that is only a convenience.  These endpoints require an allowlisted runner
session plus a fresh, two-factor server-side admin unlock on every request.
"""
from __future__ import annotations

import secrets
import time
from collections import defaultdict
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import admin_user, clear_admin_session, current_user
from ..models import Goal, GroupMembership, Plan, Prediction, Run, RunnerGroup, User
from ..schemas import AdminUnlockIn

router = APIRouter(prefix="/api/admin", tags=["admin"])


def _session_is_unlocked(request: Request, user: User) -> bool:
    settings = get_settings()
    authenticated_at = request.session.get("admin_authenticated_at")
    is_timestamp = isinstance(authenticated_at, (int, float)) and not isinstance(authenticated_at, bool)
    return bool(
        settings.admin_access_configured
        and user.email.lower() in settings.allowed_admin_emails
        and request.session.get("admin_user_id") == user.id
        and is_timestamp
        and (time.time() - authenticated_at) < settings.admin_session_ttl_hours * 3600
    )


def _group_memberships(db: Session, user_ids: list[int]) -> dict[int, list[dict]]:
    """Build a compact group lookup without exposing invite codes."""
    if not user_ids:
        return {}
    memberships = list(db.scalars(select(GroupMembership).where(GroupMembership.user_id.in_(user_ids))))
    group_ids = {membership.group_id for membership in memberships}
    groups = {
        group.id: group
        for group in db.scalars(select(RunnerGroup).where(RunnerGroup.id.in_(group_ids)))
    } if group_ids else {}
    result: dict[int, list[dict]] = defaultdict(list)
    for membership in memberships:
        group = groups.get(membership.group_id)
        if group:
            result[membership.user_id].append({
                "id": group.id,
                "name": group.name,
                "role": membership.role,
                "leader_id": group.leader_id,
            })
    return result


@router.get("/status")
def admin_status(request: Request, user: User = Depends(current_user)) -> dict:
    """Tell a signed-in runner whether their account may unlock admin mode."""
    settings = get_settings()
    configured = settings.admin_access_configured
    allowed = configured and user.email.lower() in settings.allowed_admin_emails
    return {
        "configured": configured,
        "allowed": allowed,
        "unlocked": allowed and _session_is_unlocked(request, user),
        "session_ttl_hours": settings.admin_session_ttl_hours if configured else None,
    }


@router.post("/unlock")
def unlock_admin(
    payload: AdminUnlockIn,
    request: Request,
    user: User = Depends(current_user),
) -> dict:
    """Unlock the short-lived monitoring session with both server-side factors."""
    settings = get_settings()
    if not settings.admin_access_configured:
        raise HTTPException(status_code=503, detail="Admin access has not been configured.")
    if user.email.lower() not in settings.allowed_admin_emails:
        clear_admin_session(request)
        raise HTTPException(status_code=403, detail="This account is not allowed to view admin data.")

    password_matches = secrets.compare_digest(payload.password, settings.admin_password or "")
    key_matches = secrets.compare_digest(payload.access_key, settings.admin_access_key or "")
    if not (password_matches and key_matches):
        clear_admin_session(request)
        raise HTTPException(status_code=403, detail="The admin password or access key is incorrect.")

    authenticated_at = time.time()
    request.session["admin_user_id"] = user.id
    request.session["admin_authenticated_at"] = authenticated_at
    return {
        "unlocked": True,
        "expires_at": int(authenticated_at + settings.admin_session_ttl_hours * 3600),
    }


@router.post("/lock", status_code=204)
def lock_admin(request: Request, user: User = Depends(current_user)) -> Response:
    """End elevated access while leaving the ordinary runner session intact."""
    clear_admin_session(request)
    return Response(status_code=204)


@router.get("/overview")
def get_overview(db: Session = Depends(get_db), _: User = Depends(admin_user)) -> dict:
    """Return training-only operational metrics for all runners.

    This deliberately excludes chat contents and screenshots.  It gives the
    administrator enough information to monitor training progress without
    turning the dashboard into a view of private conversations or source media.
    """
    today = date.today()
    seven_days_ago = today - timedelta(days=6)
    thirty_days_ago = today - timedelta(days=29)
    users = list(db.scalars(select(User).order_by(User.created_at.desc())))
    user_ids = [user.id for user in users]
    if not user_ids:
        return {
            "totals": {
                "users": 0,
                "groups": 0,
                "active_users_7_days": 0,
                "runs_last_7_days": 0,
                "distance_last_7_days": 0.0,
            },
            "users": [],
        }

    active_goals: dict[int, Goal] = {}
    for goal in db.scalars(
        select(Goal)
        .where(Goal.user_id.in_(user_ids), Goal.status == "active")
        .order_by(Goal.created_at.desc())
    ):
        active_goals.setdefault(goal.user_id, goal)

    runs_by_user: dict[int, list[Run]] = defaultdict(list)
    for run in db.scalars(
        select(Run)
        .where(Run.user_id.in_(user_ids), Run.date >= thirty_days_ago)
        .order_by(Run.date.desc())
    ):
        runs_by_user[run.user_id].append(run)

    latest_predictions: dict[int, Prediction] = {}
    for prediction in db.scalars(
        select(Prediction)
        .where(Prediction.user_id.in_(user_ids))
        .order_by(Prediction.created_at.desc())
    ):
        latest_predictions.setdefault(prediction.user_id, prediction)

    memberships = _group_memberships(db, user_ids)
    group_count = len(list(db.scalars(select(RunnerGroup.id))))
    overview_users = []
    active_user_ids: set[int] = set()
    total_recent_runs = 0
    total_recent_distance = 0.0
    for user in users:
        recent_runs = runs_by_user.get(user.id, [])
        seven_day_runs = [run for run in recent_runs if run.date >= seven_days_ago]
        if seven_day_runs:
            active_user_ids.add(user.id)
        total_recent_runs += len(seven_day_runs)
        total_recent_distance += sum(run.distance_km for run in seven_day_runs)
        goal = active_goals.get(user.id)
        prediction = latest_predictions.get(user.id)
        overview_users.append({
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "city": user.city,
            "created_at": user.created_at,
            "runs_last_7_days": len(seven_day_runs),
            "distance_last_30_days": round(sum(run.distance_km for run in recent_runs), 2),
            "active_goal": {
                "race_name": goal.race_name,
                "distance_km": goal.distance_km,
                "race_date": goal.race_date,
                "days_remaining": (goal.race_date - today).days,
            } if goal else None,
            "latest_prediction_seconds": prediction.predicted_time_seconds if prediction else None,
            "latest_prediction_confidence": prediction.confidence if prediction else None,
            "groups": memberships.get(user.id, []),
        })

    return {
        "totals": {
            "users": len(users),
            "groups": group_count,
            "active_users_7_days": len(active_user_ids),
            "runs_last_7_days": total_recent_runs,
            "distance_last_7_days": round(total_recent_distance, 2),
        },
        "users": overview_users,
    }


@router.get("/users/{user_id}")
def get_user_detail(
    user_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(admin_user),
) -> dict:
    """Return the selected runner's training history for operational review."""
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Runner not found.")

    goals = list(db.scalars(
        select(Goal).where(Goal.user_id == user.id).order_by(Goal.created_at.desc()).limit(8)
    ))
    runs = list(db.scalars(
        select(Run).where(Run.user_id == user.id).order_by(Run.date.desc()).limit(30)
    ))
    predictions = list(db.scalars(
        select(Prediction).where(Prediction.user_id == user.id).order_by(Prediction.created_at.desc()).limit(12)
    ))
    plans = list(db.scalars(
        select(Plan).where(Plan.user_id == user.id).order_by(Plan.created_at.desc()).limit(8)
    ))
    groups = _group_memberships(db, [user.id]).get(user.id, [])
    return {
        "user": {
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "city": user.city,
            "timezone": user.timezone,
            "coach_personality": user.coach_personality,
            "created_at": user.created_at,
        },
        "groups": groups,
        "goals": [
            {
                "id": goal.id,
                "race_name": goal.race_name,
                "distance_km": goal.distance_km,
                "race_date": goal.race_date,
                "target_time_seconds": goal.target_time_seconds,
                "status": goal.status,
                "created_at": goal.created_at,
            }
            for goal in goals
        ],
        "runs": [
            {
                "id": run.id,
                "date": run.date,
                "distance_km": run.distance_km,
                "duration_seconds": run.duration_seconds,
                "avg_pace_sec_per_km": run.avg_pace_sec_per_km,
                "effort": run.effort,
                "feel": run.feel,
                "source": run.source,
            }
            for run in runs
        ],
        "predictions": [
            {
                "predicted_time_seconds": prediction.predicted_time_seconds,
                "confidence": prediction.confidence,
                "top_factor": prediction.top_factor,
                "created_at": prediction.created_at,
            }
            for prediction in predictions
        ],
        "plans": [
            {
                "id": plan.id,
                "version": plan.version,
                "status": plan.status,
                "created_by_event": plan.created_by_event,
                "created_at": plan.created_at,
            }
            for plan in plans
        ],
    }
