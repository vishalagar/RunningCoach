from app.agent import weather


def test_forecast_failure_degrades_to_none(monkeypatch):
    def _raise(*args, **kwargs):
        raise RuntimeError("network unavailable")

    monkeypatch.setattr(weather.httpx, "get", _raise)
    assert weather.get_forecast(12.9716, 77.5946, "Asia/Kolkata") is None
