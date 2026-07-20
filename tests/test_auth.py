"""Unit/integration tests for authentication."""
from __future__ import annotations


def _register(client, email="user@test.com", password="supersecret1"):
    return client.post(
        "/api/auth/register",
        json={"email": email, "password": password, "display_name": "Test"},
    )


def test_register_and_login_flow(client):
    resp = _register(client)
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["email"] == "user@test.com"

    # Duplicate registration is rejected.
    dup = _register(client)
    assert dup.status_code == 409

    # Login returns an access + refresh token pair.
    login = client.post(
        "/api/auth/login",
        data={"username": "user@test.com", "password": "supersecret1"},
    )
    assert login.status_code == 200, login.text
    tokens = login.json()
    assert "access_token" in tokens and "refresh_token" in tokens


def test_login_wrong_password(client):
    _register(client)
    login = client.post(
        "/api/auth/login",
        data={"username": "user@test.com", "password": "wrongpass123"},
    )
    assert login.status_code == 401


def test_me_requires_auth_and_returns_user(client):
    _register(client)
    tokens = client.post(
        "/api/auth/login",
        data={"username": "user@test.com", "password": "supersecret1"},
    ).json()

    # Without a token -> 401.
    assert client.get("/api/auth/me").status_code == 401

    # With a valid token -> current user.
    me = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert me.status_code == 200
    assert me.json()["email"] == "user@test.com"


def test_refresh_token_yields_new_access_token(client):
    _register(client)
    tokens = client.post(
        "/api/auth/login",
        data={"username": "user@test.com", "password": "supersecret1"},
    ).json()

    refreshed = client.post(
        "/api/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert refreshed.status_code == 200
    assert "access_token" in refreshed.json()
