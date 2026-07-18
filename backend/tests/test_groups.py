from datetime import date

from fastapi.testclient import TestClient

from app.main import app


def _login(client: TestClient, email: str, name: str) -> None:
    response = client.post("/api/auth/login", json={"email": email, "name": name})
    assert response.status_code == 200


def _create_goal_and_run(client: TestClient, distance_km: float = 6.4) -> None:
    goal = client.post("/api/goals", json={
        "race_name": "Autumn Half",
        "distance_km": 21.1,
        "race_date": "2026-12-31",
        "target_time_seconds": None,
    })
    assert goal.status_code == 200
    run = client.post("/api/runs", json={
        "date": date.today().isoformat(),
        "distance_km": distance_km,
        "duration_seconds": int(distance_km * 360),
        "effort": "easy",
        "feel": "ok",
        "notes": "Group stats test",
    })
    assert run.status_code == 200


def test_groups_require_login(client):
    assert client.get("/api/groups").status_code == 401
    assert client.post("/api/groups", json={"name": "Morning Club"}).status_code == 401


def test_create_join_and_view_private_group_stats():
    with TestClient(app) as leader, TestClient(app) as teammate, TestClient(app) as stranger:
        _login(leader, "leader@test.dev", "Lead Runner")
        _create_goal_and_run(leader)

        created = leader.post("/api/groups", json={
            "name": "  Sunrise Striders  ",
            "description": "  Easy miles before work.  ",
        })
        assert created.status_code == 201
        group = created.json()
        assert group["name"] == "Sunrise Striders"
        assert group["description"] == "Easy miles before work."
        assert group["is_leader"] is True
        assert group["member_count"] == 1
        assert group["members"][0]["role"] == "leader"
        invite_code = group["invite_code"]

        listing = leader.get("/api/groups")
        assert listing.status_code == 200
        assert listing.json()["groups"][0]["id"] == group["id"]
        assert listing.json()["groups"][0]["role"] == "leader"

        _login(teammate, "teammate@test.dev", "Team Mate")
        joined = teammate.post("/api/groups/join", json={"invite_code": invite_code.lower()})
        assert joined.status_code == 200
        assert joined.json()["is_leader"] is False
        assert joined.json()["member_count"] == 2

        detail = teammate.get(f"/api/groups/{group['id']}")
        assert detail.status_code == 200
        members = {member["name"]: member for member in detail.json()["members"]}
        lead_stats = members["Lead Runner"]
        assert lead_stats["weekly_distance_km"] == 6.4
        assert lead_stats["runs_last_7_days"] == 1
        assert lead_stats["distance_last_30_days"] == 6.4
        assert lead_stats["active_goal_name"] == "Autumn Half"
        assert lead_stats["latest_prediction_seconds"] is not None
        assert members["Team Mate"]["weekly_distance_km"] == 0

        _login(stranger, "stranger@test.dev", "Outside Runner")
        # Private group IDs must not expose a leaderboard to a non-member.
        assert stranger.get(f"/api/groups/{group['id']}").status_code == 404


def test_leader_can_rotate_invite_and_handoff_on_leave():
    with TestClient(app) as leader, TestClient(app) as teammate, TestClient(app) as third_runner:
        _login(leader, "leader@test.dev", "Lead Runner")
        group = leader.post("/api/groups", json={"name": "Track Night"}).json()
        group_id = group["id"]
        original_code = group["invite_code"]

        _login(teammate, "teammate@test.dev", "Team Mate")
        assert teammate.post("/api/groups/join", json={"invite_code": original_code}).status_code == 200

        # Only the active leader can issue a replacement invite.
        assert teammate.post(f"/api/groups/{group_id}/rotate-invite").status_code == 403
        rotated = leader.post(f"/api/groups/{group_id}/rotate-invite")
        assert rotated.status_code == 200
        replacement_code = rotated.json()["invite_code"]
        assert replacement_code != original_code

        _login(third_runner, "third@test.dev", "Third Runner")
        assert third_runner.post("/api/groups/join", json={"invite_code": original_code}).status_code == 404
        assert third_runner.post("/api/groups/join", json={"invite_code": replacement_code}).status_code == 200

        # A leader leaving promotes the longest-standing remaining member.
        assert leader.post(f"/api/groups/{group_id}/leave").status_code == 204
        assert leader.get(f"/api/groups/{group_id}").status_code == 404
        promoted = teammate.get(f"/api/groups/{group_id}")
        assert promoted.status_code == 200
        assert promoted.json()["is_leader"] is True
        assert promoted.json()["leader_name"] == "Team Mate"


def test_leaving_the_last_member_removes_empty_group():
    with TestClient(app) as leader:
        _login(leader, "leader@test.dev", "Solo Runner")
        group = leader.post("/api/groups", json={"name": "Solo Focus"}).json()
        assert leader.post(f"/api/groups/{group['id']}/leave").status_code == 204
        assert leader.get(f"/api/groups/{group['id']}").status_code == 404
        assert leader.get("/api/groups").json() == {"groups": []}
