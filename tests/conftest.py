"""Pytest fixtures and CSRF-aware test client helpers for BorrowBack."""

from __future__ import annotations

import re

import pytest

from app import create_app
from app.extensions import db
from app.utils.rate_limit import rate_limiter

CSRF_META_RE = re.compile(r'<meta\s+name="csrf-token"\s+content="([^"]+)"')


@pytest.fixture
def app():
    rate_limiter.reset()
    application = create_app("testing")
    with application.app_context():
        db.create_all()
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


def get_csrf_token(client) -> str:
    """Fetch a page and extract the current session CSRF token from meta tag."""
    resp = client.get("/login", follow_redirects=True)
    match = CSRF_META_RE.search(resp.get_data(as_text=True))
    assert match is not None, "Expected CSRF token meta tag"
    return match.group(1)


def csrf_headers(client) -> dict[str, str]:
    return {"X-CSRFToken": get_csrf_token(client)}


def register_and_login(
    client,
    full_name: str = "Test User",
    email: str = "test@example.com",
    password: str = "SecurePass123",
) -> dict:
    headers = csrf_headers(client)
    resp = client.post(
        "/api/auth/register",
        json={
            "full_name": full_name,
            "email": email,
            "password": password,
            "confirm_password": password,
        },
        headers=headers,
    )
    assert resp.status_code == 201, resp.get_data(as_text=True)
    return resp.get_json()


def upgrade_to_premium(client, plan: str = "premium_monthly") -> dict:
    headers = csrf_headers(client)
    resp = client.post(
        "/api/subscription/checkout",
        json={"plan": plan},
        headers=headers,
    )
    assert resp.status_code == 200, resp.get_data(as_text=True)
    return resp.get_json()
