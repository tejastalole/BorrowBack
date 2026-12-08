"""Partial repayments, full repayment, over-repayment guard, and corrections."""

from __future__ import annotations

from datetime import date, timedelta

from tests.conftest import csrf_headers, register_and_login


def test_partial_full_and_correction_repayments(client):
    register_and_login(client, email="repay@example.com")
    headers = csrf_headers(client)
    today = date.today()

    b_resp = client.post("/api/borrowers", json={"full_name": "Rahul"}, headers=headers)
    bid = b_resp.get_json()["borrower"]["id"]

    l_resp = client.post(
        "/api/loans",
        json={
            "borrower_id": bid,
            "amount": 10000,
            "loan_date": today.isoformat(),
            "expected_repayment_date": (today + timedelta(days=20)).isoformat(),
            "description": "Deposit split",
        },
        headers=headers,
    )
    loan_id = l_resp.get_json()["loan"]["id"]

    # Partial repayments: 2000 + 3000 + 1000 => 4000 remaining
    r1 = client.post(
        f"/api/loans/{loan_id}/repayments",
        json={"amount": 2000, "repayment_date": today.isoformat(), "payment_method": "UPI"},
        headers=headers,
    )
    assert r1.status_code == 201
    assert r1.get_json()["loan"]["status"] == "Partially Paid"
    assert r1.get_json()["loan"]["outstanding_paise"] == 800000

    r2 = client.post(
        f"/api/loans/{loan_id}/repayments",
        json={"amount": 3000, "repayment_date": today.isoformat(), "payment_method": "Cash"},
        headers=headers,
    )
    assert r2.status_code == 201
    rep2_id = r2.get_json()["repayment"]["id"]

    r3 = client.post(
        f"/api/loans/{loan_id}/repayments",
        json={"amount": 1000, "repayment_date": today.isoformat(), "payment_method": "UPI"},
        headers=headers,
    )
    assert r3.status_code == 201
    assert r3.get_json()["loan"]["outstanding_paise"] == 400000

    # Exceeding outstanding balance (4000) must fail
    r_excess = client.post(
        f"/api/loans/{loan_id}/repayments",
        json={"amount": 4500, "repayment_date": today.isoformat()},
        headers=headers,
    )
    assert r_excess.status_code == 400

    # Zero/negative repayment must fail
    r_zero = client.post(
        f"/api/loans/{loan_id}/repayments",
        json={"amount": 0, "repayment_date": today.isoformat()},
        headers=headers,
    )
    assert r_zero.status_code == 400

    # Repayment correction (change 3000 -> 2500) sets is_correction & updates balance to 4500
    r_corr = client.put(
        f"/api/repayments/{rep2_id}",
        json={"amount": 2500, "notes": "Typo correction"},
        headers=headers,
    )
    assert r_corr.status_code == 200
    assert r_corr.get_json()["repayment"]["is_correction"] is True
    assert r_corr.get_json()["repayment"]["corrected_from_paise"] == 300000
    assert r_corr.get_json()["loan"]["outstanding_paise"] == 450000

    # Final repayment of 4500 marks loan Fully Paid
    r_final = client.post(
        f"/api/loans/{loan_id}/repayments",
        json={"amount": 4500, "repayment_date": today.isoformat()},
        headers=headers,
    )
    assert r_final.status_code == 201
    assert r_final.get_json()["loan"]["status"] == "Fully Paid"
    assert r_final.get_json()["loan"]["outstanding_paise"] == 0

    # Deleting a repayment reverts loan back to Partially Paid
    del_resp = client.delete(f"/api/repayments/{rep2_id}", headers=headers)
    assert del_resp.status_code == 200
    assert del_resp.get_json()["loan"]["status"] == "Partially Paid"
    assert del_resp.get_json()["loan"]["outstanding_paise"] == 250000
