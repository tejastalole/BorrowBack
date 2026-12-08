"""Loan CRUD, filtering, status calculation, and dashboard analytics service."""

from __future__ import annotations

from datetime import date, timedelta

from app.extensions import db
from app.models.borrower import Borrower
from app.models.loan import LOAN_CATEGORIES, PAYMENT_METHODS, Loan
from app.services.audit_service import log_event
from app.services.subscription_service import check_active_loan_limit
from app.utils.dates import parse_iso_date
from app.utils.money import format_currency, paise_to_rupees, rupees_to_paise
from app.utils.validators import clean_str


def create_loan(user_id: int, data: dict, currency: str = "INR") -> Loan:
    allowed, limit_msg = check_active_loan_limit(user_id)
    if not allowed:
        raise PermissionError(limit_msg)

    borrower_id_raw = data.get("borrower_id")
    try:
        borrower_id = int(borrower_id_raw)
    except (TypeError, ValueError) as exc:
        raise ValueError("Please select a valid borrower.") from exc

    borrower = Borrower.query.filter_by(id=borrower_id, user_id=user_id).first()
    if not borrower:
        raise ValueError("Selected borrower does not exist.")

    principal_paise = rupees_to_paise(data.get("amount"))
    if principal_paise <= 0:
        raise ValueError("Loan amount must be greater than zero.")

    loan_date = parse_iso_date(data.get("loan_date") or date.today(), "loan date")
    expected_repayment_date = parse_iso_date(
        data.get("expected_repayment_date"), "expected repayment date"
    )
    if expected_repayment_date < loan_date:
        raise ValueError("Expected repayment date cannot be earlier than the loan date.")

    description = clean_str(data.get("description"), 255)
    if not description:
        raise ValueError("Loan description is required.")

    category = clean_str(data.get("category") or "Personal", 40)
    if category not in LOAN_CATEGORIES:
        raise ValueError("Invalid loan category.")

    payment_method = clean_str(data.get("payment_method") or "UPI", 40)
    if payment_method not in PAYMENT_METHODS:
        raise ValueError("Invalid payment method.")

    loan_currency = clean_str(data.get("currency") or currency or "INR", 8).upper()
    if loan_currency not in ("INR", "USD", "EUR", "GBP"):
        loan_currency = "INR"

    loan = Loan(
        user_id=user_id,
        borrower_id=borrower.id,
        principal_paise=principal_paise,
        currency=loan_currency,
        loan_date=loan_date,
        expected_repayment_date=expected_repayment_date,
        description=description,
        category=category,
        payment_method=payment_method,
        transaction_reference=clean_str(data.get("transaction_reference"), 120) or None,
        notes=clean_str(data.get("notes"), 2000) or None,
        status="Pending",
    )
    loan.sync_status()

    db.session.add(loan)
    db.session.flush()
    log_event(
        action="loan.created",
        entity_type="loan",
        entity_id=loan.id,
        details={
            "borrower_id": borrower.id,
            "principal_paise": principal_paise,
            "status": loan.status,
        },
        user_id=user_id,
    )
    db.session.commit()
    return loan


def update_loan(user_id: int, loan: Loan, data: dict) -> Loan:
    if loan.user_id != user_id:
        raise PermissionError("Unauthorized loan access.")

    if "borrower_id" in data and data.get("borrower_id") not in (None, ""):
        try:
            borrower_id = int(data.get("borrower_id"))
        except (TypeError, ValueError) as exc:
            raise ValueError("Please select a valid borrower.") from exc
        borrower = Borrower.query.filter_by(id=borrower_id, user_id=user_id).first()
        if not borrower:
            raise ValueError("Selected borrower does not exist.")
        loan.borrower_id = borrower.id

    if "amount" in data and data.get("amount") not in (None, ""):
        principal_paise = rupees_to_paise(data.get("amount"))
        if principal_paise <= 0:
            raise ValueError("Loan amount must be greater than zero.")
        if principal_paise < loan.repaid_paise:
            raise ValueError(
                "Loan amount cannot be less than the total amount already repaid."
            )
        loan.principal_paise = principal_paise

    if "loan_date" in data and data.get("loan_date"):
        loan.loan_date = parse_iso_date(data.get("loan_date"), "loan date")

    if "expected_repayment_date" in data and data.get("expected_repayment_date"):
        loan.expected_repayment_date = parse_iso_date(
            data.get("expected_repayment_date"), "expected repayment date"
        )

    if loan.expected_repayment_date < loan.loan_date:
        raise ValueError("Expected repayment date cannot be earlier than the loan date.")

    if "description" in data:
        description = clean_str(data.get("description"), 255)
        if not description:
            raise ValueError("Loan description is required.")
        loan.description = description

    if "category" in data and data.get("category"):
        category = clean_str(data.get("category"), 40)
        if category not in LOAN_CATEGORIES:
            raise ValueError("Invalid loan category.")
        loan.category = category

    if "payment_method" in data and data.get("payment_method"):
        payment_method = clean_str(data.get("payment_method"), 40)
        if payment_method not in PAYMENT_METHODS:
            raise ValueError("Invalid payment method.")
        loan.payment_method = payment_method

    if "transaction_reference" in data:
        loan.transaction_reference = (
            clean_str(data.get("transaction_reference"), 120) or None
        )

    if "notes" in data:
        loan.notes = clean_str(data.get("notes"), 2000) or None

    loan.sync_status()
    log_event(
        action="loan.updated",
        entity_type="loan",
        entity_id=loan.id,
        details={"status": loan.status, "principal_paise": loan.principal_paise},
        user_id=user_id,
    )
    db.session.commit()
    return loan


def delete_loan(user_id: int, loan: Loan) -> None:
    if loan.user_id != user_id:
        raise PermissionError("Unauthorized loan access.")

    loan_id = loan.id
    principal = loan.principal_paise
    db.session.delete(loan)
    log_event(
        action="loan.deleted",
        entity_type="loan",
        entity_id=loan_id,
        details={"principal_paise": principal},
        user_id=user_id,
    )
    db.session.commit()


def list_loans(
    user_id: int,
    search: str = "",
    status: str = "",
    category: str = "",
    borrower_id: int | None = None,
    sort: str = "newest",
) -> list[Loan]:
    query = Loan.query.filter_by(user_id=user_id)
    if borrower_id:
        query = query.filter(Loan.borrower_id == borrower_id)
    if category and category in LOAN_CATEGORIES:
        query = query.filter(Loan.category == category)

    loans = query.all()

    # Keep stored status synchronized with current date
    dirty = False
    for loan in loans:
        if loan.status != loan.computed_status:
            loan.sync_status()
            dirty = True
    if dirty:
        db.session.commit()

    if search:
        term = search.strip().lower()
        loans = [
            l
            for l in loans
            if term in l.description.lower()
            or term in (l.borrower.full_name.lower() if l.borrower else "")
            or term in (l.transaction_reference or "").lower()
            or term in (l.notes or "").lower()
        ]

    if status:
        if status == "Active":
            loans = [l for l in loans if l.computed_status != "Fully Paid"]
        else:
            loans = [l for l in loans if l.computed_status == status]

    sort_key = sort or "newest"
    if sort_key == "oldest":
        loans.sort(key=lambda l: (l.loan_date, l.id))
    elif sort_key == "due_asc":
        loans.sort(key=lambda l: (l.expected_repayment_date, l.id))
    elif sort_key == "due_desc":
        loans.sort(key=lambda l: (l.expected_repayment_date, l.id), reverse=True)
    elif sort_key == "amount_desc":
        loans.sort(key=lambda l: l.principal_paise, reverse=True)
    elif sort_key == "amount_asc":
        loans.sort(key=lambda l: l.principal_paise)
    elif sort_key == "outstanding_desc":
        loans.sort(key=lambda l: l.outstanding_paise, reverse=True)
    else:
        loans.sort(key=lambda l: (l.loan_date, l.id), reverse=True)

    return loans


def _month_series(loans: list[Loan], months: int = 6) -> list[dict]:
    """Build monthly lent vs repaid totals for the last N months."""
    today = date.today()
    # Build ordered list of (year, month) tuples ending at current month
    ym_list: list[tuple[int, int]] = []
    year, month = today.year, today.month
    for _ in range(months):
        ym_list.append((year, month))
        month -= 1
        if month == 0:
            month = 12
            year -= 1
    ym_list.reverse()

    buckets = {ym: {"lent_paise": 0, "repaid_paise": 0} for ym in ym_list}
    for loan in loans:
        ym = (loan.loan_date.year, loan.loan_date.month)
        if ym in buckets:
            buckets[ym]["lent_paise"] += loan.principal_paise
        for rep in loan.repayments:
            ry = (rep.repayment_date.year, rep.repayment_date.month)
            if ry in buckets:
                buckets[ry]["repaid_paise"] += rep.amount_paise

    series = []
    for y, m in ym_list:
        label = date(y, m, 1).strftime("%b %Y")
        data = buckets[(y, m)]
        series.append(
            {
                "month": f"{y:04d}-{m:02d}",
                "label": label,
                "lent_paise": data["lent_paise"],
                "repaid_paise": data["repaid_paise"],
                "lent": paise_to_rupees(data["lent_paise"]),
                "repaid": paise_to_rupees(data["repaid_paise"]),
            }
        )
    return series


def get_dashboard_stats(user_id: int, currency: str = "INR") -> dict:
    loans = Loan.query.filter_by(user_id=user_id).all()
    today = date.today()
    upcoming_cutoff = today + timedelta(days=7)

    total_lent_paise = sum(l.principal_paise for l in loans)
    total_received_paise = sum(l.repaid_paise for l in loans)
    total_outstanding_paise = max(0, total_lent_paise - total_received_paise)

    active_loans = [l for l in loans if l.computed_status != "Fully Paid"]
    fully_repaid_loans = [l for l in loans if l.computed_status == "Fully Paid"]
    overdue_loans = [l for l in loans if l.computed_status == "Overdue"]
    upcoming_loans = [
        l
        for l in active_loans
        if today <= l.expected_repayment_date <= upcoming_cutoff
    ]

    overdue_loans.sort(key=lambda l: l.expected_repayment_date)
    upcoming_loans.sort(key=lambda l: l.expected_repayment_date)

    recent_loans = sorted(loans, key=lambda l: (l.created_at, l.id), reverse=True)[:5]

    return {
        "total_lent_paise": total_lent_paise,
        "total_received_paise": total_received_paise,
        "total_outstanding_paise": total_outstanding_paise,
        "total_lent": paise_to_rupees(total_lent_paise),
        "total_received": paise_to_rupees(total_received_paise),
        "total_outstanding": paise_to_rupees(total_outstanding_paise),
        "total_lent_formatted": format_currency(total_lent_paise, currency),
        "total_received_formatted": format_currency(total_received_paise, currency),
        "total_outstanding_formatted": format_currency(total_outstanding_paise, currency),
        "total_loans": len(loans),
        "active_loans_count": len(active_loans),
        "fully_repaid_count": len(fully_repaid_loans),
        "overdue_loans_count": len(overdue_loans),
        "upcoming_repayments_count": len(upcoming_loans),
        "recent_loans": [l.to_dict() for l in recent_loans],
        "upcoming_repayments": [l.to_dict() for l in upcoming_loans[:5]],
        "overdue_loans": [l.to_dict() for l in overdue_loans[:5]],
        "monthly_chart": _month_series(loans, months=6),
    }
