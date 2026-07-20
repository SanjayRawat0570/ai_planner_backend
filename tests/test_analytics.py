"""Tests for the analytics service and endpoints."""
from __future__ import annotations

from datetime import date, timedelta

from app.services import analytics_service
from app.services.analytics_service import _compute_streak


def test_streak_counts_consecutive_qualifying_days():
    today = date(2026, 7, 20)
    scores = {
        today: 0.9,
        today - timedelta(days=1): 0.85,
        today - timedelta(days=2): 0.8,
        today - timedelta(days=3): 0.5,  # breaks the streak
        today - timedelta(days=4): 0.95,
    }
    assert _compute_streak(scores, today) == 3


def test_streak_ignores_unfinished_today():
    today = date(2026, 7, 20)
    # No plan today, but yesterday and the day before qualify.
    scores = {
        today - timedelta(days=1): 0.9,
        today - timedelta(days=2): 0.82,
    }
    assert _compute_streak(scores, today) == 2


def _auth_headers(client):
    client.post(
        "/api/auth/register",
        json={"email": "a@test.com", "password": "supersecret1"},
    )
    tokens = client.post(
        "/api/auth/login",
        data={"username": "a@test.com", "password": "supersecret1"},
    ).json()
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def test_dashboard_and_history_endpoints(client):
    headers = _auth_headers(client)

    # Create today's plan and complete one task so the dashboard has data.
    plan = client.post(
        "/api/plans",
        headers=headers,
        json={"prompt": "study DSA 2 hours, gym in the evening"},
    ).json()
    first = next(t for t in plan["tasks"] if t["category"] != "break")
    client.patch(
        f"/api/tasks/{first['id']}/status",
        headers=headers,
        json={"status": "done"},
    )

    dash = client.get("/api/analytics/dashboard", headers=headers)
    assert dash.status_code == 200, dash.text
    body = dash.json()
    assert len(body["trend"]) == 7
    assert body["days_planned"] >= 1
    assert isinstance(body["streak"], int)

    hist = client.get("/api/analytics/history", headers=headers)
    assert hist.status_code == 200
    assert any(item["done_count"] >= 1 for item in hist.json())
