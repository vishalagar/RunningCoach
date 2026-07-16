"""Open-Meteo client: geocoding plus a morning-run-focused forecast.

Weather is advisory only. Every function degrades to ``None`` on any
failure so a dead forecast API can never block logging a run or replanning.
"""
from __future__ import annotations

import logging
import threading
import time

import httpx

logger = logging.getLogger(__name__)

GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
HTTP_TIMEOUT_SECONDS = 6.0
CACHE_TTL_SECONDS = 30 * 60
MORNING_HOURS = range(5, 11)  # runners run mornings; trim hourly data to 5-10 AM

_cache: dict[str, tuple[float, dict]] = {}
_cache_lock = threading.Lock()


def geocode_city(city: str) -> tuple[float, float] | None:
    """Resolve a city name to (lat, lon); None when lookup fails."""
    try:
        response = httpx.get(GEOCODE_URL, params={"name": city, "count": 1}, timeout=HTTP_TIMEOUT_SECONDS)
        response.raise_for_status()
        results = response.json().get("results") or []
        if not results:
            return None
        return float(results[0]["latitude"]), float(results[0]["longitude"])
    except Exception:
        logger.warning("Geocoding failed for city %r", city, exc_info=True)
        return None


def get_forecast(lat: float, lon: float, timezone: str, days_ahead: int = 7) -> dict | None:
    """Daily forecast plus 5-10 AM temperature/humidity; None when unavailable."""
    days_ahead = max(1, min(int(days_ahead), 10))
    cache_key = f"{lat:.3f},{lon:.3f},{timezone},{days_ahead}"
    with _cache_lock:
        cached = _cache.get(cache_key)
        if cached and time.monotonic() - cached[0] < CACHE_TTL_SECONDS:
            return cached[1]
    forecast = _fetch_forecast(lat, lon, timezone, days_ahead)
    if forecast is not None:
        with _cache_lock:
            _cache[cache_key] = (time.monotonic(), forecast)
    return forecast


def _fetch_forecast(lat: float, lon: float, timezone: str, days_ahead: int) -> dict | None:
    params = {
        "latitude": lat,
        "longitude": lon,
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        "hourly": "temperature_2m,relative_humidity_2m",
        "forecast_days": days_ahead,
        "timezone": timezone,
    }
    try:
        response = httpx.get(FORECAST_URL, params=params, timeout=HTTP_TIMEOUT_SECONDS)
        response.raise_for_status()
        return _trim_forecast(response.json())
    except Exception:
        logger.warning("Forecast fetch failed for (%s, %s)", lat, lon, exc_info=True)
        return None


def _trim_forecast(payload: dict) -> dict:
    daily = payload.get("daily") or {}
    hourly = payload.get("hourly") or {}
    days = [
        {
            "date": day,
            "temp_max_c": _at(daily.get("temperature_2m_max"), index),
            "temp_min_c": _at(daily.get("temperature_2m_min"), index),
            "precipitation_probability_pct": _at(daily.get("precipitation_probability_max"), index),
            "morning": _morning_slice(hourly, day),
        }
        for index, day in enumerate(daily.get("time") or [])
    ]
    return {"days": days}


def _morning_slice(hourly: dict, day: str) -> list[dict]:
    times = hourly.get("time") or []
    return [
        {
            "hour": stamp[11:16],
            "temp_c": _at(hourly.get("temperature_2m"), index),
            "humidity_pct": _at(hourly.get("relative_humidity_2m"), index),
        }
        for index, stamp in enumerate(times)
        if stamp.startswith(day) and int(stamp[11:13]) in MORNING_HOURS
    ]


def _at(values: list | None, index: int):
    return values[index] if values and index < len(values) else None


def clear_cache() -> None:
    """Test helper."""
    with _cache_lock:
        _cache.clear()
