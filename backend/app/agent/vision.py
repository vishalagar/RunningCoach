"""GPT-5.6-luna screenshot extraction with defensive image preprocessing.

Screenshots are resized/re-encoded before the model call so a batch of phone
screenshots stays fast and cheap. Extraction never writes runs directly —
the review/confirm step owns that.
"""
from __future__ import annotations

import base64
import io
import json
import logging
from datetime import date

from PIL import Image, ImageOps

from ..config import get_settings

logger = logging.getLogger(__name__)

MAX_DIMENSION_PX = 1280
JPEG_QUALITY = 80
MAX_TOTAL_ENCODED_BYTES = 18 * 1024 * 1024


class ExtractionError(RuntimeError):
    """Raised for any failure while extracting runs from screenshots."""


VISION_SCHEMA = {
    "type": "object",
    "properties": {
        "runs": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "date": {"type": ["string", "null"]},
                    "date_confidence": {"type": "string", "enum": ["exact", "inferred", "unknown"]},
                    "distance_km": {"type": ["number", "null"]},
                    "duration_seconds": {"type": ["integer", "null"]},
                    "avg_pace_sec_per_km": {"type": ["integer", "null"]},
                    "source_app_guess": {"type": ["string", "null"]},
                    "warnings": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["date", "date_confidence", "distance_km", "duration_seconds",
                             "avg_pace_sec_per_km", "source_app_guess", "warnings"],
                "additionalProperties": False,
            },
        },
        "unreadable_images": {"type": "array", "items": {"type": "integer"}},
    },
    "required": ["runs", "unreadable_images"],
    "additionalProperties": False,
}

EXTRACTION_PROMPT = (
    "These are screenshots of running-app activity summaries (Strava, Nike Run Club, Garmin, "
    "watch faces, etc.). Extract every distinct run — list views may contain several. "
    "Never invent values: use null plus a warning when a field is unreadable. If only pace and "
    "distance are visible, compute the duration. Dates like 'Yesterday' or 'Saturday' are "
    "'inferred', assuming the screenshot was taken today: {today}. Index unreadable images from 0."
)


def preprocess_image(body: bytes) -> bytes:
    """Downscale and re-encode one screenshot as JPEG; raises ExtractionError on bad data."""
    try:
        with Image.open(io.BytesIO(body)) as image:
            image = ImageOps.exif_transpose(image)
            image = image.convert("RGB")
            image.thumbnail((MAX_DIMENSION_PX, MAX_DIMENSION_PX))
            buffer = io.BytesIO()
            image.save(buffer, format="JPEG", quality=JPEG_QUALITY, optimize=True)
            return buffer.getvalue()
    except ExtractionError:
        raise
    except Exception as exc:
        raise ExtractionError("One of the images could not be read — is it a valid screenshot?") from exc


def extract_runs(images: list[bytes]) -> dict:
    """Run GPT-5.6-luna vision over preprocessed screenshots; returns the review payload."""
    settings = get_settings()
    if not settings.openai_api_key:
        raise ExtractionError("Screenshot import needs the AI service, which is not configured on this server.")

    processed = [preprocess_image(body) for body in images]
    if sum(len(item) for item in processed) > MAX_TOTAL_ENCODED_BYTES:
        raise ExtractionError("These screenshots are too large together — try fewer images at once.")

    content: list[dict] = [{"type": "input_text", "text": EXTRACTION_PROMPT.format(today=date.today().isoformat())}]
    content.extend(
        {"type": "input_image", "image_url": f"data:image/jpeg;base64,{base64.b64encode(item).decode()}"}
        for item in processed
    )
    try:
        from openai import OpenAI

        client = OpenAI(
            api_key=settings.openai_api_key,
            timeout=settings.openai_timeout_seconds,
            max_retries=settings.openai_max_retries,
        )
        response = client.responses.create(
            model=settings.openai_model,
            input=[{"role": "user", "content": content}],
            text={"format": {"type": "json_schema", "name": "screenshot_runs",
                             "strict": True, "schema": VISION_SCHEMA}},
        )
        return json.loads(response.output_text)
    except ExtractionError:
        raise
    except Exception as exc:
        logger.exception("Screenshot extraction failed")
        raise ExtractionError("The coach could not read those screenshots right now. Please retry in a moment.") from exc
