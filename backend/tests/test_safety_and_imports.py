from pathlib import Path

from app.routers import imports as imports_router


def test_pain_report_pauses_the_deterministic_schedule(client_with_goal):
    response = client_with_goal.post("/api/coach/chat", json={"message": "I have sharp pain in my left knee."})

    assert response.status_code == 200
    assert "paused" in response.json()["coach_note"].lower()
    plan = client_with_goal.get("/api/plan/active").json()
    assert plan["workouts"]
    assert {workout["workout_type"] for workout in plan["workouts"]} == {"rest"}
    assert all(workout["distance_km"] is None for workout in plan["workouts"])

    follow_up = client_with_goal.post("/api/coach/checkin")
    assert follow_up.status_code == 200
    assert {workout["workout_type"] for workout in client_with_goal.get("/api/plan/active").json()["workouts"]} == {"rest"}

    cleared = client_with_goal.post("/api/coach/chat", json={"message": "I am pain-free and cleared to resume."})
    assert cleared.status_code == 200
    assert "easy" in {workout["workout_type"] for workout in client_with_goal.get("/api/plan/active").json()["workouts"]}


def test_confirm_import_deduplicates_rows_within_one_payload(client_with_goal, monkeypatch, tmp_path):
    monkeypatch.setattr(
        imports_router,
        "_upload_dir",
        lambda user_id, import_id: Path(tmp_path) / str(user_id) / str(import_id),
    )
    monkeypatch.setattr(imports_router, "extract_runs", lambda images: {
        "runs": [{
            "date": "2026-07-14",
            "date_confidence": "exact",
            "distance_km": 6.2,
            "duration_seconds": 2250,
            "avg_pace_sec_per_km": 363,
            "source_app_guess": "Strava",
            "warnings": [],
        }],
        "unreadable_images": [],
    })

    uploaded = client_with_goal.post(
        "/api/imports",
        files=[("images", ("run.png", b"test-image", "image/png"))],
    )
    assert uploaded.status_code == 200
    import_id = uploaded.json()["import_id"]

    row = {"date": "2026-07-14", "distance_km": 6.2, "duration_seconds": 2250}
    confirmed = client_with_goal.post(f"/api/imports/{import_id}/confirm", json={"runs": [row, row]})

    assert confirmed.status_code == 200
    assert confirmed.json()["created"] == 1
    assert confirmed.json()["skipped"] == 1
