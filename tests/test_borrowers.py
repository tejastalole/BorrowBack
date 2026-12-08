"""Borrower CRUD, deletion safeguards, and free-plan borrower limits."""

from __future__ import annotations

from datetime import date, timedelta

from tests.conftest import csrf_headers, register_and_login, upgrade_to_premium


def test_borrower_crud_and_search(client):
    register_and_login(client, email="borrower_owner@example.com")
    headers = csrf_headers(client)

    create_resp = client.post(
        "/api/borrowers",
        json={
            "full_name": "Rahul Sharma",
            "phone": "9876543210",
            "email": "rahul@example.com",
            "notes": "Roommate",
        },
        headers=headers,
    )
    assert create_resp.status_code == 201
    borrower_id = create_resp.get_json()["borrower"]["id"]

    # Search
    list_resp = client.get("/api/borrowers?search=Rahul")
    assert list_resp.status_code == 200
    assert list_resp.get_json()["count"] == 1

    # Update
    upd_resp = client.put(
        f"/api/borrowers/{borrower_id}",
        json={"full_name": "Rahul K. Sharma", "notes": "Updated note"},
        headers=headers,
    )
    assert upd_resp.status_code == 200
    assert upd_resp.get_json()["borrower"]["full_name"] == "Rahul K. Sharma"

    # Delete when no loans exist
    del_resp = client.delete(f"/api/borrowers/{borrower_id}", headers=headers)
    assert del_resp.status_code == 200


def test_cannot_delete_borrower_with_dependent_loans(client):
    register_and_login(client, email="dep@example.com")
    headers = csrf_headers(client)

    b_resp = client.post(
        "/api/borrowers",
        json={"full_name": "Priya Nair"},
        headers=headers,
    )
    borrower_id = b_resp.get_json()["borrower"]["id"]

    today = date.today()
    l_resp = client.post(
        "/api/loans",
        json={
            "borrower_id": borrower_id,
            "amount": 2500,
            "loan_date": today.isoformat(),
            "expected_repayment_date": (today + timedelta(days=10)).isoformat(),
            "description": "Train tickets",
            "category": "Travel",
            "payment_method": "UPI",
        },
        headers=headers,
    )
    assert l_resp.status_code == 201

    del_resp = client.delete(f"/api/borrowers/{borrower_id}", headers=headers)
    assert del_resp.status_code == 409


def test_free_plan_borrower_limit_and_premium_unlock(client):
    register_and_login(client, email="limitb@example.com")
    headers = csrf_headers(client)

    for idx in range(5):
        resp = client.post(
            "/api/borrowers",
            json={"full_name": f"Borrower {idx}"},
            headers=headers,
        )
        assert resp.status_code == 201

    # 6th borrower blocked on Free plan
    blocked = client.post(
        "/api/borrowers",
        json={"full_name": "Borrower 6"},
        headers=headers,
    )
    assert blocked.status_code == 403
    assert blocked.get_json()["upgrade_required"] is True

    # Upgrade to Premium -> 6th borrower succeeds
    upgrade_to_premium(client)
    allowed = client.post(
        "/api/borrowers",
        json={"full_name": "Borrower 6"},
        headers=csrf_headers(client),
    )
    assert allowed.status_code == 201
