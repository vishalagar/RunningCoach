import json
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..agent.loop import run_coach_agent
from ..agent.vision import ExtractionError, extract_runs
from ..db import get_db
from ..deps import active_goal, coach_turn_out, current_user
from ..models import Run, ScreenshotImport, User
from ..schemas import ImportConfirmIn

router = APIRouter(prefix="/api/imports", tags=["imports"])

ALLOWED_TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
MAX_IMAGES = 5
MAX_IMAGE_BYTES = 10 * 1024 * 1024
DUPLICATE_DISTANCE_TOLERANCE_KM = 0.2


def _upload_dir(user_id: int, import_id: int) -> Path:
    return Path(__file__).resolve().parents[3] / "data" / "uploads" / str(user_id) / str(import_id)


async def _read_valid_images(images: list[UploadFile]) -> list[tuple[bytes, str]]:
    if not 1 <= len(images) <= MAX_IMAGES:
        raise HTTPException(status_code=422, detail=f"Upload between 1 and {MAX_IMAGES} screenshots.")
    files: list[tuple[bytes, str]] = []
    for image in images:
        if image.content_type not in ALLOWED_TYPES:
            raise HTTPException(status_code=422, detail="Use JPEG, PNG, or WebP screenshots.")
        body = await image.read()
        if len(body) > MAX_IMAGE_BYTES:
            raise HTTPException(status_code=422, detail="Each screenshot must be 10 MB or smaller.")
        files.append((body, ALLOWED_TYPES[image.content_type]))
    return files


@router.post("")
async def create_import(
    images: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    files = await _read_valid_images(images)
    imported = ScreenshotImport(user_id=user.id, image_count=len(files))
    db.add(imported)
    db.commit()
    db.refresh(imported)

    upload_dir = _upload_dir(user.id, imported.id)
    upload_dir.mkdir(parents=True, exist_ok=True)
    for index, (body, extension) in enumerate(files):
        (upload_dir / f"{index}.{extension}").write_bytes(body)

    try:
        extraction = extract_runs([body for body, _ in files])
    except ExtractionError as exc:
        imported.status = "failed"
        db.commit()
        raise HTTPException(status_code=502, detail=str(exc))
    imported.status = "review"
    imported.raw_extraction_json = json.dumps(extraction)
    db.commit()
    return {
        "import_id": imported.id,
        "extracted_runs": extraction["runs"],
        "unreadable_images": extraction["unreadable_images"],
    }


@router.post("/{import_id}/confirm")
def confirm_import(
    import_id: int,
    payload: ImportConfirmIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    imported = db.get(ScreenshotImport, import_id)
    if not imported or imported.user_id != user.id or imported.status != "review":
        raise HTTPException(status_code=404, detail="That import is not ready for review.")
    goal = active_goal(db, user)
    existing = list(db.scalars(select(Run).where(Run.user_id == user.id)))
    created, skipped = 0, 0
    for item in payload.runs:
        is_duplicate = any(
            run.date == item.date and abs(run.distance_km - item.distance_km) <= DUPLICATE_DISTANCE_TOLERANCE_KM
            for run in existing
        )
        if is_duplicate:
            skipped += 1
            continue
        run = Run(
            user_id=user.id,
            goal_id=goal.id,
            source="screenshot",
            import_id=imported.id,
            avg_pace_sec_per_km=round(item.duration_seconds / item.distance_km),
            **item.model_dump(),
        )
        db.add(run)
        # Keep newly accepted rows in the comparison set so duplicates in the
        # same confirmation payload are skipped as well as existing history.
        existing.append(run)
        created += 1
    imported.status = "confirmed"
    db.commit()
    result: dict = {"created": created, "skipped": skipped}
    if created:
        turn = run_coach_agent(db, user, goal, "run_logged")
        result["turn"] = coach_turn_out(turn)
    return result
