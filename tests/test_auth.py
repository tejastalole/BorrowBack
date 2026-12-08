"""Authentication, password security, and authorization tests."""

from __future__ import annotations

from app.models.user import User
from tests.conftest import csrf_headers, register_and_login


def test_user_registration_and_password_hashing(app, client):
    data = register_and_login(
        client,
        full_name="Aarav Mehta",
        email="aarav@example.com",
        password="Password123",
    )
    assert data["user"]["email"] == "aarav@example.com"

    with app.app_context():
        user = User.query.filter_by(email="aarav@example.com").first()
        assert user is not None
        assert user.password_hash != "Password123"
        assert user.check_password("Password123")
        assert not user.check_password("WrongPass1")


def test_duplicate_email_and_validation_rejected(client):
    register_and_login(client, email="dup@example.com")
    headers = csrf_headers(client)

    # Duplicate email
    resp = client.post(
        "/api/auth/register",
        json={
            "full_name": "Another User",
            "email": "dup@example.com",
            "password": "Password123",
            "confirm_password": "Password123",
        },
        headers=headers,
    )
    assert resp.status_code == 409

    # Password mismatch
    resp2 = client.post(
        "/api/auth/register",
        json={
            "full_name": "Another User",
            "email": "new@example.com",
            "password": "Password123",
            "confirm_password": "Password999",
        },
        headers=headers,
    )
    assert resp2.status_code == 400

    # Weak password
    resp3 = client.post(
        "/api/auth/register",
        json={
            "full_name": "Another User",
            "email": "weak@example.com",
            "password": "abc",
            "confirm_password": "abc",
        },
        headers=headers,
    )
    assert resp3.status_code == 400


def test_login_logout_and_unauthorized_access(client):
    register_and_login(client, email="login@example.com", password="Password123")
    headers = csrf_headers(client)

    me_resp = client.get("/api/auth/me")
    assert me_resp.status_code == 200

    logout_resp = client.post("/api/auth/logout", headers=headers)
    assert logout_resp.status_code == 200

    # Unauthenticated API call returns 401
    unauth_api = client.get("/api/borrowers")
    assert unauth_api.status_code == 401

    # Unauthenticated web page redirects to login
    unauth_page = client.get("/dashboard")
    assert unauth_page.status_code == 302
    assert "/login" in unauth_page.headers["Location"]

    # Wrong password rejected
    bad_login = client.post(
        "/api/auth/login",
        json={"email": "login@example.com", "password": "WrongPassword1"},
        headers=csrf_headers(client),
    )
    assert bad_login.status_code == 401

    # Valid login succeeds
    good_login = client.post(
        "/api/auth/login",
        json={"email": "login@example.com", "password": "Password123"},
        headers=csrf_headers(client),
    )
    assert good_login.status_code == 200


def test_change_password_and_forgot_password_workflow(client):
    register_and_login(client, email="reset@example.com", password="OldPassword1")
    headers = csrf_headers(client)

    chg = client.post(
        "/api/auth/change-password",
        json={
            "current_password": "OldPassword1",
            "new_password": "NewPassword2",
            "confirm_password": "NewPassword2",
        },
        headers=headers,
    )
    assert chg.status_code == 200

    # Forgot password returns dev_reset_token in testing mode
    forgot = client.post(
        "/api/auth/forgot-password",
        json={"email": "reset@example.com"},
        headers=headers,
    )
    assert forgot.status_code == 200
    token = forgot.get_json()["dev_reset_token"]

    reset_resp = client.post(
        f"/reset-password/{token}",
        data={
            "csrf_token": headers["X-CSRFToken"],
            "password": "FinalPassword3",
            "confirm_password": "FinalPassword3",
        },
    )
    assert reset_resp.status_code == 302
