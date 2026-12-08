"""User data isolation, CSRF enforcement, webhook HMAC verification, and CSV safety."""

from __future__ import annotations

import hashlib
import hmac
import json
from datetime import date, timedelta

from app.models.user import User
from tests.conftest import csrf_headers, register_and_login, upgrade_to_premium


def test_cross_user_isolation(client):
    # User A creates borrower + loan
    register_and_login(client, email="usera@example.com")
    headers_a = csrf_headers(client)
    b_a = client.post(
        "/api/borrowers", json={"full_name": "User A Borrower"}, headers=headers_a
    ).get_json()["borrower"]
    today = date.today()
    loan_a = client.post(
        "/api/loans",
        json={
            "borrower_id": b_a["id"],
            "amount": 4000,
            "loan_date": today.isoformat(),
            "expected_repayment_date": (today + timedelta(days=5)).isoformat(),
            "description": "Private loan A",
        },
        headers=headers_a,
    ).get_json()["loan"]
    rep_a = client.post(
        f"/api/loans/{loan_a['id']}/repayments",
        json={"amount": 1000, "repayment_date": today.isoformat()},
        headers=headers_a,
    ).get_json()["repayment"]
    client.post("/api/auth/logout", headers=headers_a)

    # User B registers and tries to access User A's records
    register_and_login(client, email="userb@example.com")
    headers_b = csrf_headers(client)

    assert client.get(f"/api/borrowers/{b_a['id']}").status_code == 404
    assert client.put(f"/api/borrowers/{b_a['id']}", json={"full_name": "Hacked"}, headers=headers_b).status_code == 404
    assert client.delete(f"/api/borrowers/{b_a['id']}", headers=headers_b).status_code == 404
    assert client.get(f"/api/loans/{loan_a['id']}").status_code == 404
    assert client.put(f"/api/loans/{loan_a['id']}", json={"description": "Hacked"}, headers=headers_b).status_code == 404
    assert client.delete(f"/api/loans/{loan_a['id']}", headers=headers_b).status_code == 404
    assert client.post(f"/api/loans/{loan_a['id']}/repayments", json={"amount": 500}, headers=headers_b).status_code == 404
    assert client.delete(f"/api/repayments/{rep_a['id']}", headers=headers_b).status_code == 404


def test_csrf_protection_blocks_missing_token(client):
    register_and_login(client, email="csrf@example.com")
    resp = client.post("/api/borrowers", json={"full_name": "No CSRF"})
    assert resp.status_code == 400


def test_subscription_webhook_requires_valid_hmac(app, client):
    register_and_login(client, email="webhook@example.com")
    with app.app_context():
        app.config["RAZORPAY_WEBHOOK_SECRET"] = "test_webhook_secret_123"
        user = User.query.filter_by(email="webhook@example.com").first()
        user_id = user.id

    payload = json.dumps(
        {
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "id": "pay_rzp_001",
                        "notes": {"user_id": user_id, "plan": "premium_monthly"},
                    }
                }
            },
        }
    ).encode("utf-8")

    # Forged signature must fail
    forged = client.post(
        "/api/subscription/webhook",
        data=payload,
        content_type="application/json",
        headers={"X-Razorpay-Signature": "bad_sig"},
    )
    assert forged.status_code == 401

    # Valid HMAC signature succeeds
    valid_sig = hmac.new(
        b"test_webhook_secret_123", payload, hashlib.sha256
    ).hexdigest()
    ok = client.post(
        "/api/subscription/webhook",
        data=payload,
        content_type="application/json",
        headers={"X-Razorpay-Signature": valid_sig},
    )
    assert ok.status_code == 200
    assert ok.get_json()["subscription"]["is_premium"] is True


def test_csv_formula_injection_neutralization(client):
    register_and_login(client, email="csvsec@example.com")
    upgrade_to_premium(client)
    headers = csrf_headers(client)
    b = client.post(
        "/api/borrowers",
        json={"full_name": "=CMD|' /C calc'!A0"},
        headers=headers,
    ).get_json()["borrower"]
    today = date.today()
    client.post(
        "/api/loans",
        json={
            "borrower_id": b["id"],
            "amount": 500,
            "loan_date": today.isoformat(),
            "expected_repayment_date": today.isoformat(),
            "description": "+SUM(1,1)",
        },
        headers=headers,
    )
    csv_text = client.get("/api/reports/export/csv").get_data(as_text=True)
    assert "'=CMD" in csv_text
    assert "'+SUM(1,1)" in csv_text
