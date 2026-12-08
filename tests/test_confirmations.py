"""Borrower confirmation workflow, expiration, disputes, and reminders tests."""

from __future__ import annotations

from datetime import date, timedelta

from app.extensions import db
from app.models.confirmation import LoanConfirmation
from app.utils.dates import utc_now
from tests.conftest import csrf_headers, register_and_login, upgrade_to_premium


def _setup_loan(client):
    register_and_login(client, full_name="Aarav Mehta", email="conf@example.com")
    upgrade_to_premium(client)
    headers = csrf_headers(client)
    b = client.post(
        "/api/borrowers",
        json={"full_name": "Neha Kapoor", "phone": "9876543210"},
        headers=headers,
    ).get_json()["borrower"]
    today = date.today()
    loan = client.post(
        "/api/loans",
        json={
            "borrower_id": b["id"],
            "amount": 3500,
            "loan_date": today.isoformat(),
            "expected_repayment_date": (today + timedelta(days=10)).isoformat(),
            "description": "Concert tickets",
        },
        headers=headers,
    ).get_json()["loan"]
    return loan["id"], headers


def test_confirmation_confirm_and_one_time_guard(client):
    loan_id, headers = _setup_loan(client)

    gen = client.post(
        f"/api/loans/{loan_id}/confirmation-link",
        json={},
        headers=headers,
    )
    assert gen.status_code == 201
    token = gen.get_json()["token"]

    # Public view exposes minimal fields only (no lender email)
    pub = client.get(f"/confirm/{token}?format=json")
    assert pub.status_code == 200
    record = pub.get_json()["record"]
    assert record["borrower_name"] == "Neha Kapoor"
    assert "conf@example.com" not in pub.get_data(as_text=True)

    # Confirm record
    resp = client.post(
        f"/confirm/{token}/respond",
        json={"action": "confirm", "note": "Yes, received via UPI"},
        headers=csrf_headers(client),
    )
    assert resp.status_code == 200
    assert resp.get_json()["record"]["status"] == "Confirmed"

    # Re-responding is blocked
    again = client.post(
        f"/confirm/{token}/respond",
        json={"action": "dispute", "note": "Changed mind"},
        headers=csrf_headers(client),
    )
    assert again.status_code == 400


def test_confirmation_dispute_and_expired_token(app, client):
    loan_id, headers = _setup_loan(client)

    gen = client.post(
        f"/api/loans/{loan_id}/confirmation-link",
        json={},
        headers=headers,
    )
    token1 = gen.get_json()["token"]

    # Dispute without note rejected
    bad_dispute = client.post(
        f"/confirm/{token1}/respond",
        json={"action": "dispute", "note": ""},
        headers=csrf_headers(client),
    )
    assert bad_dispute.status_code == 400

    # Valid dispute with reason succeeds
    dispute = client.post(
        f"/confirm/{token1}/respond",
        json={"action": "dispute", "note": "Amount was 3000, not 3500"},
        headers=csrf_headers(client),
    )
    assert dispute.status_code == 200
    assert dispute.get_json()["record"]["status"] == "Disputed"

    # Generate new link and force expiration in DB
    gen2 = client.post(
        f"/api/loans/{loan_id}/confirmation-link",
        json={},
        headers=headers,
    )
    token2 = gen2.get_json()["token"]
    with app.app_context():
        conf = LoanConfirmation.query.filter_by(
            token_hash=LoanConfirmation.hash_token(token2)
        ).first()
        conf.expires_at = utc_now() - timedelta(hours=1)
        db.session.commit()

    expired_resp = client.post(
        f"/confirm/{token2}/respond",
        json={"action": "confirm"},
        headers=csrf_headers(client),
    )
    assert expired_resp.status_code == 410


def test_whatsapp_message_generator_and_reminders(client):
    loan_id, headers = _setup_loan(client)

    rem = client.post(
        "/api/reminders",
        json={
            "loan_id": loan_id,
            "reminder_date": date.today().isoformat(),
            "tone": "Friendly",
        },
        headers=headers,
    )
    assert rem.status_code == 201

    msg = client.post(
        "/api/messages/generate",
        json={
            "borrower_name": "Neha Kapoor",
            "phone": "9876543210",
            "amount": 1500,
            "due_date": "2026-12-15",
            "tone": "Professional",
        },
        headers=headers,
    )
    assert msg.status_code == 200
    body = msg.get_json()
    assert "Neha" in body["message_text"]
    assert body["whatsapp_url"].startswith("https://wa.me/919876543210?text=")
