"""Tests for Phase 4: chat (mini-RAG), routines, and PDF export.

All use the Gemini mock fallback (no API key in the test env).
"""
from __future__ import annotations

from datetime import date, timedelta


def _auth_headers(client, email="ph4@test.com"):
    client.post("/api/auth/register", json={"email": email, "password": "supersecret1"})
    tokens = client.post(
        "/api/auth/login", data={"username": email, "password": "supersecret1"}
    ).json()
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def _make_days(client, headers, n=4):
    """Create n consecutive past days, marking the study task done each day."""
    for offset in range(1, n + 1):
        d = (date.today() - timedelta(days=offset)).isoformat()
        plan = client.post(
            "/api/plans",
            headers=headers,
            json={"prompt": "study DSA 2 hours, gym in the evening", "date": d},
        ).json()
        study = next(t for t in plan["tasks"] if "DSA" in t["title"])
        client.patch(
            f"/api/tasks/{study['id']}/status", headers=headers, json={"status": "done"}
        )


def test_chat_answers_from_history(client):
    headers = _auth_headers(client)
    _make_days(client, headers, n=4)

    resp = client.post(
        "/api/chat", headers=headers, json={"message": "How much did I study DSA?"}
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["user_message"]["role"] == "user"
    assert body["assistant_message"]["role"] == "assistant"
    assert len(body["assistant_message"]["content"]) > 0

    # History endpoint returns both messages.
    hist = client.get("/api/chat/messages", headers=headers)
    assert hist.status_code == 200
    assert len(hist.json()) >= 2


def test_routines_detected_and_applied(client):
    headers = _auth_headers(client)
    _make_days(client, headers, n=5)  # gym/study recur across days

    routines = client.get("/api/routines", headers=headers)
    assert routines.status_code == 200, routines.text
    titles = [r["title"] for r in routines.json()]
    assert any("Gym" in t or "DSA" in t for t in titles)

    # Apply a routine to a future date with no plan.
    target = (date.today() + timedelta(days=1)).isoformat()
    apply_title = titles[0]
    applied = client.post(
        "/api/routines/apply",
        headers=headers,
        json={"date": target, "titles": [apply_title]},
    )
    assert applied.status_code == 200, applied.text
    plan = applied.json()
    assert plan["date"] == target
    assert any(t["title"] == apply_title for t in plan["tasks"])


def test_export_week_returns_pdf(client):
    headers = _auth_headers(client)
    _make_days(client, headers, n=2)

    resp = client.get("/api/export/week", headers=headers)
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/pdf"
    assert resp.content[:4] == b"%PDF"
