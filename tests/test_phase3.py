"""Tests for Phase 3: ai_tag, carry-forward, replan, and daily review.

All use the Gemini mock fallback (no API key in the test env).
"""
from __future__ import annotations

from datetime import date, timedelta


def _auth_headers(client, email="ph3@test.com"):
    client.post("/api/auth/register", json={"email": email, "password": "supersecret1"})
    tokens = client.post(
        "/api/auth/login", data={"username": email, "password": "supersecret1"}
    ).json()
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def test_generated_tasks_have_ai_tags(client):
    headers = _auth_headers(client)
    plan = client.post(
        "/api/plans",
        headers=headers,
        json={"prompt": "study DSA 2 hours, gym in the evening, finish resume"},
    ).json()
    # Every task should carry a valid ai_tag from the mock planner.
    assert all(t["ai_tag"] in ("urgent", "deep-work", "routine") for t in plan["tasks"])
    assert any(t["ai_tag"] == "deep-work" for t in plan["tasks"])


def test_carry_forward_suggests_yesterdays_incomplete(client):
    headers = _auth_headers(client)
    yesterday = (date.today() - timedelta(days=1)).isoformat()

    # Create yesterday's plan and mark one task done; the rest stay incomplete.
    plan = client.post(
        "/api/plans",
        headers=headers,
        json={"prompt": "study DSA, finish resume", "date": yesterday},
    ).json()
    first = next(t for t in plan["tasks"] if t["category"] != "break")
    client.patch(
        f"/api/tasks/{first['id']}/status", headers=headers, json={"status": "done"}
    )

    cf = client.get("/api/plans/carry-forward", headers=headers)
    assert cf.status_code == 200
    titles = [t["title"] for t in cf.json()]
    # The completed task should not be suggested; incomplete ones should be.
    assert first["title"] not in titles
    assert len(titles) >= 1


def test_replan_preserves_done_and_reshuffles_rest(client):
    headers = _auth_headers(client)
    plan = client.post(
        "/api/plans",
        headers=headers,
        json={"prompt": "study DSA 2 hours, gym in the evening, finish resume"},
    ).json()
    done_task = next(t for t in plan["tasks"] if t["category"] != "break")
    client.patch(
        f"/api/tasks/{done_task['id']}/status", headers=headers, json={"status": "done"}
    )

    replanned = client.post(
        f"/api/plans/{plan['id']}/replan",
        headers=headers,
        json={"message": "I lost 2 hours", "current_time": "15:00"},
    )
    assert replanned.status_code == 200, replanned.text
    body = replanned.json()
    assert body["source"] == "replanned"
    # The completed task survives the replan.
    assert any(t["id"] == done_task["id"] and t["status"] == "done" for t in body["tasks"])


def test_daily_review_generated_and_attached(client):
    headers = _auth_headers(client)
    plan = client.post(
        "/api/plans", headers=headers, json={"prompt": "study DSA, gym"}
    ).json()

    review = client.post(f"/api/plans/{plan['id']}/review", headers=headers)
    assert review.status_code == 200, review.text
    body = review.json()
    assert body["went_well"] and body["to_improve"]

    # Fetching the plan now includes the review.
    fetched = client.get(f"/api/plans/{plan['id']}", headers=headers).json()
    assert fetched["review"] is not None
    assert fetched["review"]["to_improve"] == body["to_improve"]
