"""The owner recovery path: reset the password with the server-side setup token."""

from __future__ import annotations

from app.config import settings

SETUP = {
    "password": "VeryStrongPass123",
    "setup_token": "test-setup-token",
    "prn": "22070126123",
}
NEW_PASSWORD = "AuroraBloom2026Pass"


def _initialise(client) -> None:
    response = client.post("/api/auth/setup", json=SETUP)
    assert response.status_code == 201, response.text


def test_reset_rejects_a_wrong_setup_token(client):
    _initialise(client)

    response = client.post(
        "/api/auth/reset-password",
        json={"setup_token": "not-the-token", "password": NEW_PASSWORD},
    )

    assert response.status_code == 403
    assert client.post("/api/auth/login", json={"password": SETUP["password"]}).status_code == 200


def test_reset_replaces_the_password_and_signs_sessions_out(client):
    _initialise(client)
    previous_token = client.cookies.get(settings.session_cookie_name)
    assert previous_token

    response = client.post(
        "/api/auth/reset-password",
        json={"setup_token": "test-setup-token", "password": NEW_PASSWORD},
    )

    assert response.status_code == 200
    assert client.cookies.get(settings.session_cookie_name) is None
    assert client.post("/api/auth/login", json={"password": SETUP["password"]}).status_code == 401

    login = client.post("/api/auth/login", json={"password": NEW_PASSWORD})
    assert login.status_code == 200
    fresh_token = client.cookies.get(settings.session_cookie_name)
    assert fresh_token and fresh_token != previous_token


def test_reset_enforces_password_strength(client):
    _initialise(client)

    response = client.post(
        "/api/auth/reset-password",
        json={"setup_token": "test-setup-token", "password": "lowercase1"},
    )

    assert response.status_code == 422
    assert client.post("/api/auth/login", json={"password": SETUP["password"]}).status_code == 200


def test_reset_requires_the_endpoint_to_be_enabled(client, monkeypatch):
    _initialise(client)
    monkeypatch.setattr(settings, "setup_token", "")

    response = client.post(
        "/api/auth/reset-password",
        json={"setup_token": "test-setup-token", "password": NEW_PASSWORD},
    )

    assert response.status_code == 503
