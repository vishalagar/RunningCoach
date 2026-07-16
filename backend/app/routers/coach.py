from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..agent.loop import run_coach_agent
from ..db import get_db
from ..deps import active_goal, coach_turn_out, current_user
from ..models import ChatMessage, CoachNote, User
from ..schemas import ChatIn, ChatMessageOut, CoachNoteOut, CoachTurnOut

router = APIRouter(prefix="/api/coach", tags=["coach"])


@router.get("/notes", response_model=list[CoachNoteOut])
def get_notes(limit: int = 20, db: Session = Depends(get_db), user: User = Depends(current_user)) -> list[CoachNote]:
    limit = max(1, min(limit, 100))
    return list(db.scalars(
        select(CoachNote).where(CoachNote.user_id == user.id).order_by(CoachNote.created_at.desc()).limit(limit)
    ))


@router.post("/checkin", response_model=CoachTurnOut)
def checkin(db: Session = Depends(get_db), user: User = Depends(current_user)) -> CoachTurnOut:
    goal = active_goal(db, user)
    return coach_turn_out(run_coach_agent(db, user, goal, "checkin"))


@router.post("/chat", response_model=CoachTurnOut)
def chat(payload: ChatIn, db: Session = Depends(get_db), user: User = Depends(current_user)) -> CoachTurnOut:
    goal = active_goal(db, user)
    turn = run_coach_agent(db, user, goal, "user_request", chat_message=payload.message.strip())
    return coach_turn_out(turn)


@router.get("/chat", response_model=list[ChatMessageOut])
def chat_history(limit: int = 50, db: Session = Depends(get_db), user: User = Depends(current_user)) -> list[ChatMessage]:
    limit = max(1, min(limit, 200))
    messages = db.scalars(
        select(ChatMessage).where(ChatMessage.user_id == user.id).order_by(ChatMessage.created_at.desc()).limit(limit)
    )
    return list(reversed(list(messages)))
