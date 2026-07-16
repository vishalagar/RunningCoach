from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..agent import weather
from ..db import get_db
from ..deps import current_user
from ..models import User
from ..schemas import PERSONALITIES, UserOut, UserUpdateIn

router = APIRouter(prefix="/api/users", tags=["users"])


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
