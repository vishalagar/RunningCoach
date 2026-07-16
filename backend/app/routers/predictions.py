from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import active_goal, current_user
from ..models import Prediction, User
from ..schemas import PredictionOut

router = APIRouter(prefix="/api/predictions", tags=["predictions"])


@router.get("", response_model=list[PredictionOut])
def get_predictions(db: Session = Depends(get_db), user: User = Depends(current_user)) -> list[Prediction]:
    goal = active_goal(db, user)
    return list(db.scalars(
        select(Prediction).where(Prediction.goal_id == goal.id).order_by(Prediction.created_at)
    ))
