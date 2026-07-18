"""Private running groups, leader controls, and a shared progress board."""
from __future__ import annotations

import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..agent.planner import user_today
from ..db import get_db
from ..deps import current_user
from ..models import Goal, GroupMembership, Prediction, Run, RunnerGroup, User
from ..schemas import (
    GroupCreateIn,
    GroupDetailOut,
    GroupInviteOut,
    GroupJoinIn,
    GroupMemberStatsOut,
    GroupSummaryOut,
)

router = APIRouter(prefix="/api/groups", tags=["groups"])

_INVITE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _new_invite_code(db: Session) -> str:
    """Generate a compact, human-friendly code not already in use."""
    for _ in range(20):
        code = "".join(secrets.choice(_INVITE_ALPHABET) for _ in range(8))
        existing = db.scalar(select(RunnerGroup.id).where(RunnerGroup.invite_code == code))
        if existing is None:
            return code
    # This is extraordinarily unlikely; returning a clear error is safer than
    # accidentally exposing a different group's invite through a collision.
    raise HTTPException(status_code=503, detail="Could not issue a group invite code. Please try again.")


def _get_group_membership(db: Session, group_id: int, user_id: int) -> GroupMembership:
    membership = db.scalar(
        select(GroupMembership).where(
            GroupMembership.group_id == group_id,
            GroupMembership.user_id == user_id,
        )
    )
    if not membership:
        # Do not reveal whether an unrelated private group exists.
        raise HTTPException(status_code=404, detail="Group not found.")
    return membership


def _member_stats(db: Session, group_id: int) -> tuple[list[GroupMemberStatsOut], dict[int, User]]:
    """Build the privacy-scoped leaderboard for a single group.

    Run dates are interpreted using each runner's own configured timezone,
    keeping the weekly and 30-day totals sensible for distributed groups.
    """
    rows = list(db.execute(
        select(GroupMembership, User)
        .join(User, User.id == GroupMembership.user_id)
        .where(GroupMembership.group_id == group_id)
        .order_by(GroupMembership.joined_at, GroupMembership.id)
    ))
    if not rows:
        return [], {}

    memberships = [row[0] for row in rows]
    users_by_id = {row[1].id: row[1] for row in rows}
    member_ids = list(users_by_id)
    today_by_user = {member_id: user_today(member) for member_id, member in users_by_id.items()}
    earliest_date = min(today - timedelta(days=29) for today in today_by_user.values())

    weekly_distance = {member_id: 0.0 for member_id in member_ids}
    weekly_runs = {member_id: 0 for member_id in member_ids}
    distance_30d = {member_id: 0.0 for member_id in member_ids}
    runs = db.scalars(
        select(Run).where(Run.user_id.in_(member_ids), Run.date >= earliest_date)
    )
    for run in runs:
        today = today_by_user[run.user_id]
        if run.date > today:
            continue
        if run.date >= today - timedelta(days=29):
            distance_30d[run.user_id] += run.distance_km
        if run.date >= today - timedelta(days=6):
            weekly_distance[run.user_id] += run.distance_km
            weekly_runs[run.user_id] += 1

    active_goals: dict[int, Goal] = {}
    for goal in db.scalars(
        select(Goal)
        .where(Goal.user_id.in_(member_ids), Goal.status == "active")
        .order_by(Goal.user_id, Goal.created_at.desc(), Goal.id.desc())
    ):
        active_goals.setdefault(goal.user_id, goal)

    latest_predictions: dict[int, Prediction] = {}
    for prediction in db.scalars(
        select(Prediction)
        .where(Prediction.user_id.in_(member_ids))
        .order_by(Prediction.user_id, Prediction.created_at.desc(), Prediction.id.desc())
    ):
        goal = active_goals.get(prediction.user_id)
        if goal and prediction.goal_id == goal.id:
            latest_predictions.setdefault(prediction.user_id, prediction)

    stats: list[GroupMemberStatsOut] = []
    for membership in memberships:
        member = users_by_id[membership.user_id]
        goal = active_goals.get(member.id)
        prediction = latest_predictions.get(member.id)
        stats.append(GroupMemberStatsOut(
            user_id=member.id,
            name=member.name,
            city=member.city,
            role=membership.role,
            joined_at=membership.joined_at,
            weekly_distance_km=round(weekly_distance[member.id], 2),
            runs_last_7_days=weekly_runs[member.id],
            distance_last_30_days=round(distance_30d[member.id], 2),
            active_goal_name=goal.race_name if goal else None,
            active_goal_race_date=goal.race_date if goal else None,
            goal_days_remaining=(goal.race_date - today_by_user[member.id]).days if goal else None,
            latest_prediction_seconds=prediction.predicted_time_seconds if prediction else None,
            latest_prediction_confidence=prediction.confidence if prediction else None,
        ))
    # Keep the leader visible at the top, then make the rest of the board easy
    # to scan by current weekly training volume.
    stats.sort(
        key=lambda item: (
            item.role != "leader",
            -item.weekly_distance_km,
            -item.distance_last_30_days,
            item.name.casefold(),
        )
    )
    return stats, users_by_id


def _group_detail(db: Session, group: RunnerGroup, viewer: User) -> GroupDetailOut:
    membership = _get_group_membership(db, group.id, viewer.id)
    members, users_by_id = _member_stats(db, group.id)
    leader = users_by_id.get(group.leader_id) or db.get(User, group.leader_id)
    if not leader:
        # A foreign key should prevent this, but never let a corrupted row
        # turn into an accidental data leak or a server error.
        raise HTTPException(status_code=409, detail="This group has no valid leader.")
    return GroupDetailOut(
        id=group.id,
        name=group.name,
        description=group.description,
        invite_code=group.invite_code if membership.user_id == group.leader_id else None,
        leader_id=group.leader_id,
        leader_name=leader.name,
        created_at=group.created_at,
        is_leader=membership.user_id == group.leader_id,
        member_count=len(members),
        members=members,
    )


@router.get("")
def list_groups(db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict[str, list[GroupSummaryOut]]:
    rows = list(db.execute(
        select(GroupMembership, RunnerGroup)
        .join(RunnerGroup, RunnerGroup.id == GroupMembership.group_id)
        .where(GroupMembership.user_id == user.id)
        .order_by(RunnerGroup.created_at.desc())
    ))
    if not rows:
        return {"groups": []}

    group_ids = [row[1].id for row in rows]
    member_counts = dict(db.execute(
        select(GroupMembership.group_id, func.count(GroupMembership.id))
        .where(GroupMembership.group_id.in_(group_ids))
        .group_by(GroupMembership.group_id)
    ).all())
    leader_ids = {row[1].leader_id for row in rows}
    leaders = {leader.id: leader for leader in db.scalars(select(User).where(User.id.in_(leader_ids)))}

    return {"groups": [
        GroupSummaryOut(
            id=group.id,
            name=group.name,
            description=group.description,
            invite_code=group.invite_code if membership.user_id == group.leader_id else None,
            leader_id=group.leader_id,
            leader_name=leaders[group.leader_id].name if group.leader_id in leaders else "Unknown runner",
            member_count=member_counts.get(group.id, 0),
            role=membership.role,
            created_at=group.created_at,
        )
        for membership, group in rows
    ]}


@router.post("", response_model=GroupDetailOut, status_code=status.HTTP_201_CREATED)
def create_group(
    payload: GroupCreateIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> GroupDetailOut:
    name = payload.name.strip()
    if len(name) < 2:
        raise HTTPException(status_code=422, detail="Group name must contain at least two non-space characters.")
    description = payload.description.strip() if payload.description else None
    if description == "":
        description = None
    group = RunnerGroup(
        name=name,
        description=description,
        invite_code=_new_invite_code(db),
        leader_id=user.id,
    )
    db.add(group)
    db.flush()
    db.add(GroupMembership(group_id=group.id, user_id=user.id, role="leader"))
    db.commit()
    db.refresh(group)
    return _group_detail(db, group, user)


@router.post("/join", response_model=GroupDetailOut)
def join_group(
    payload: GroupJoinIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> GroupDetailOut:
    invite_code = payload.invite_code.strip().upper()
    group = db.scalar(select(RunnerGroup).where(RunnerGroup.invite_code == invite_code))
    if not group:
        raise HTTPException(status_code=404, detail="That group invite code was not found.")
    existing = db.scalar(
        select(GroupMembership.id).where(
            GroupMembership.group_id == group.id,
            GroupMembership.user_id == user.id,
        )
    )
    if existing:
        raise HTTPException(status_code=409, detail="You are already in this group.")
    db.add(GroupMembership(group_id=group.id, user_id=user.id, role="member"))
    db.commit()
    return _group_detail(db, group, user)


@router.get("/{group_id}", response_model=GroupDetailOut)
def get_group(
    group_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> GroupDetailOut:
    group = db.get(RunnerGroup, group_id)
    if not group:
        raise HTTPException(status_code=404, detail="Group not found.")
    return _group_detail(db, group, user)


@router.post("/{group_id}/rotate-invite", response_model=GroupInviteOut)
def rotate_invite(
    group_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> GroupInviteOut:
    group = db.get(RunnerGroup, group_id)
    if not group:
        raise HTTPException(status_code=404, detail="Group not found.")
    _get_group_membership(db, group.id, user.id)
    if group.leader_id != user.id:
        raise HTTPException(status_code=403, detail="Only this group's leader can rotate its invite code.")
    group.invite_code = _new_invite_code(db)
    db.commit()
    return GroupInviteOut(invite_code=group.invite_code)


@router.post("/{group_id}/leave", status_code=status.HTTP_204_NO_CONTENT)
def leave_group(
    group_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> Response:
    group = db.get(RunnerGroup, group_id)
    if not group:
        raise HTTPException(status_code=404, detail="Group not found.")
    membership = _get_group_membership(db, group.id, user.id)

    if group.leader_id == user.id:
        successor = db.scalar(
            select(GroupMembership)
            .where(
                GroupMembership.group_id == group.id,
                GroupMembership.user_id != user.id,
            )
            .order_by(GroupMembership.joined_at, GroupMembership.id)
        )
        if successor:
            successor.role = "leader"
            group.leader_id = successor.user_id
            db.delete(membership)
        else:
            # Delete the only membership first for databases that enforce
            # foreign-key checks, then remove the empty group itself.
            db.delete(membership)
            db.flush()
            db.delete(group)
    else:
        db.delete(membership)

    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
