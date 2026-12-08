"""Loan CRUD, calculations, validation edge cases, overdue status, and exports."""

from __future__ import annotations

from datetime import date, timedelta

from tests.conftest import csrf_headers, register_and_login, upgrade_to_premium


def _create_borrower(client, name="Vikram Joshi") -> int:
    resp = client.post(
        "/api/borrowers",
        json={"full_name": name, "phone": "9811223344"},
        headers=csrf_headers(client),
    )
    assert resp.status_code == 201
    return resp.get_json()["borrower"]["id"]


def test_loan_validation_edge_cases(client):
    register_and_login(client, email="loanval@example.com")
    bid = _create_borrower(client)
    headers = csrf_headers(client)
    today = date.today()

    # Zero amount
    r_zero = client.post(
        "/api/loans",
        json={
            "borrower_id": bid,
            "amount": 0,
            "loan_date": today.isoformat(),
            "expected_repayment_date": today.isoformat(),
            "description": "Zero loan",
        },
        headers=headers,
    )
    assert r_zero.status_code == 400

    # Negative amount
    r_neg = client.post(
        "/api/loans",
        json={
            "borrower_id": bid,
            "amount": -500,
            "loan_date": today.isoformat(),
            "expected_repayment_date": today.isoformat(),
            "description": "Negative loan",
        },
        headers=headers,
    )
    assert r_neg.status_code == 400

    # Due date earlier than loan date
    r_dates = client.post(
        "/api/loans",
        json={
            "borrower_id": bid,
            "amount": 1000,
            "loan_date": today.isoformat(),
            "expected_repayment_date": (today - timedelta(days=1)).isoformat(),
            "description": "Invalid dates",
        },
        headers=headers,
    )
    assert r_dates.status_code == 400

    # Invalid borrower ID
    r_bad_b = client.post(
        "/api/loans",
        json={
            "borrower_id": 99999,
            "amount": 1000,
            "loan_date": today.isoformat(),
            "expected_repayment_date": today.isoformat(),
            "description": "Unknown borrower",
        },
        headers=headers,
    )
    assert r_bad_b.status_code == 400


def test_loan_overdue_status_and_dashboard_stats(client):
    register_and_login(client, email="overdue@example.com")
    bid = _create_borrower(client)
    headers = csrf_headers(client)
    today = date.today()

    # Create overdue loan (loaned 15 days ago, due 2 days ago)
    resp = client.post(
        "/api/loans",
        json={
            "borrower_id": bid,
            "amount": 5000,
            "loan_date": (today - timedelta(days=15)).isoformat(),
            "expected_repayment_date": (today - timedelta(days=2)).isoformat(),
            "description": "Overdue rent help",
            "category": "Personal",
            "payment_method": "UPI",
        },
        headers=headers,
    )
    assert resp.status_code == 201
    loan = resp.get_json()["loan"]
    assert loan["status"] == "Overdue"
    assert loan["outstanding_paise"] == 500000

    stats_resp = client.get("/api/dashboard/stats")
    assert stats_resp.status_code == 200
    stats = stats_resp.get_json()
    assert stats["total_lent_paise"] == 500000
    assert stats["total_outstanding_paise"] == 500000
    assert stats["overdue_loans_count"] == 1


def test_free_plan_active_loan_limit_and_premium_exports(client):
    register_and_login(client, email="limits@example.com")
    bid = _create_borrower(client)
    headers = csrf_headers(client)
    today = date.today()

    loan_ids = []
    for i in range(5):
        resp = client.post(
            "/api/loans",
            json={
                "borrower_id": bid,
                "amount": 1000 + i * 100,
                "loan_date": today.isoformat(),
                "expected_repayment_date": (today + timedelta(days=7)).isoformat(),
                "description": f"Loan {i}",
            },
            headers=headers,
        )
        assert resp.status_code == 201
        loan_ids.append(resp.get_json()["loan"]["id"])

    # 6th active loan blocked on Free plan
    blocked = client.post(
        "/api/loans",
        json={
            "borrower_id": bid,
            "amount": 2000,
            "loan_date": today.isoformat(),
            "expected_repayment_date": (today + timedelta(days=7)).isoformat(),
            "description": "Loan 6",
        },
        headers=headers,
    )
    assert blocked.status_code == 403

    # Premium exports blocked on Free plan
    assert client.get("/api/reports/export/csv").status_code == 403
    assert client.get("/api/reports/export/pdf").status_code == 403
    receipt_free = client.get(f"/loans/{loan_ids[0]}/receipt.pdf")
    assert receipt_free.status_code == 302
    assert "/billing" in receipt_free.headers["Location"]

    # Upgrade to Premium -> exports & 6th loan succeed
    upgrade_to_premium(client, "premium_annual")
    headers = csrf_headers(client)

    allowed = client.post(
        "/api/loans",
        json={
            "borrower_id": bid,
            "amount": 2000,
            "loan_date": today.isoformat(),
            "expected_repayment_date": (today + timedelta(days=7)).isoformat(),
            "description": "Loan 6",
        },
        headers=headers,
    )
    assert allowed.status_code == 201

    csv_resp = client.get("/api/reports/export/csv")
    assert csv_resp.status_code == 200
    assert "Loan ID,Borrower,Description" in csv_resp.get_data(as_text=True)

    pdf_report = client.get("/api/reports/export/pdf")
    assert pdf_report.status_code == 200
    assert pdf_report.data.startswith(b"%PDF")

    pdf_receipt = client.get(f"/loans/{loan_ids[0]}/receipt.pdf")
    assert pdf_receipt.status_code == 200
    assert pdf_receipt.data.startswith(b"%PDF")


def test_all_web_pages_render_without_template_errors(client):
    assert client.get("/").status_code == 200
    assert client.get("/login").status_code == 200
    assert client.get("/register").status_code == 200
    assert client.get("/forgot-password").status_code == 200

    register_and_login(client, email="pages@example.com")
    bid = _create_borrower(client, name="Page Tester")
    today = date.today()
    loan_id = client.post(
        "/api/loans",
        json={
            "borrower_id": bid,
            "amount": 1500,
            "loan_date": today.isoformat(),
            "expected_repayment_date": (today + timedelta(days=3)).isoformat(),
            "description": "Template smoke test",
        },
        headers=csrf_headers(client),
    ).get_json()["loan"]["id"]

    for path in (
        "/dashboard",
        "/borrowers",
        f"/borrowers/{bid}",
        "/loans",
        f"/loans/{loan_id}",
        "/repayments",
        "/reminders",
        "/reports",
        "/billing",
        "/settings",
    ):
        resp = client.get(path)
        assert resp.status_code == 200, f"Failed rendering {path}"
