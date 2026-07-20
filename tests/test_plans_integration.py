"""Integration test for plan creation and task status updates.

Runs against the real FastAPI app + in-memory DB, using the Gemini mock
fallback (no API key in the test environment).
"""
from __future__ import annotations


def _auth_headers(client):
    client.post(
        "/api/auth/register",
        json={"email": "p@test.com", "password": "supersecret1"},
    )
    tokens = client.post(
        "/api/auth/login",
        data={"username": "p@test.com", "password": "supersecret1"},
    ).json()
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def test_generate_plan_and_update_task(client):
    headers = _auth_headers(client)

    # Generate a plan for a fixed date.
    resp = client.post(
        "/api/plans",
        headers=headers,
        json={
            "prompt": "college 9 to 1, study DSA 2 hours, gym in the evening, finish resume",
            "date": "2026-07-19",
        },
    )
    assert resp.status_code == 201, resp.text
    plan = resp.json()
    assert plan["date"] == "2026-07-19"
    assert len(plan["tasks"]) > 0
    assert plan["completion_score"] == 0.0

    # Regenerating without force should 409.
    conflict = client.post(
        "/api/plans",
        headers=headers,
        json={"prompt": "different day", "date": "2026-07-19"},
    )
    assert conflict.status_code == 409

    # Mark the first non-break task done; score should rise above 0.
    first_task = next(t for t in plan["tasks"] if t["category"] != "break")
    updated = client.patch(
        f"/api/tasks/{first_task['id']}/status",
        headers=headers,
        json={"status": "done"},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["completion_score"] > 0.0

    # Fetch by date returns the saved plan.
    by_date = client.get("/api/plans/by-date/2026-07-19", headers=headers)
    assert by_date.status_code == 200
    assert by_date.json()["id"] == plan["id"]
