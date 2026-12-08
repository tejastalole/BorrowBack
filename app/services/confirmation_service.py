"""Borrower confirmation link generation, verification, and audit history service."""

from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta

from flask import current_app, request

from app.extensions import db
from app.models.confirmation import LoanConfirmation
from app.models.loan import Loan
from app.services.audit_service import log_event
from app.utils.dates import utc_now
from app.utils.money import format_currency
from app.utils.validators import clean_str


def generate_confirmation_link(
    user_id: int, loan: Loan, expiry_hours: int | None = None
) -> tuple[LoanConfirmation, str]:
    """Generate a single-use hashed token confirmation record and return raw token once."""
    if loan.user_id != user_id:
        raise PermissionError("Unauthorized loan access.")

    hours = expiry_hours or current_app.config.get("CONFIRMATION_TOKEN_EXPIRY_HOURS", 72)
    raw_token = secrets.token_urlsafe(32)
    token_hash = LoanConfirmation.hash_token(raw_token)
    now = utc_now()

    # Expire any prior pending links for this loan so only the latest active link works
    for existing in loan.confirmations:
        if existing.status == "Pending":
            existing.status = "Expired"
            existing.append_history(
                event="superseded",
                status="Expired",
                note="Replaced by a newly generated confirmation link.",
            )

    confirmation = LoanConfirmation(
        loan_id=loan.id,
        token_hash=token_hash,
        status="Pending",
        expires_at=now + timedelta(hours=hours),
    )
    confirmation.append_history(
        event="link_generated",
        status="Pending",
        note=f"Confirmation link created (valid for {hours} hours).",
    )
    db.session.add(confirmation)
    db.session.flush()
    log_event(
        action="confirmation.link_generated",
        entity_type="loan_confirmation",
        entity_id=confirmation.id,
        details={"loan_id": loan.id, "expires_at": confirmation.expires_at.isoformat()},
        user_id=user_id,
    )
    db.session.commit()
    return confirmation, raw_token


def get_confirmation_by_token(raw_token: str) -> LoanConfirmation | None:
    if not raw_token or len(raw_token) < 16:
        return None
    token_hash = LoanConfirmation.hash_token(raw_token)
    return LoanConfirmation.query.filter_by(token_hash=token_hash).first()


def build_public_confirmation_view(confirmation: LoanConfirmation) -> dict:
    """Return strictly minimal loan info for the public borrower confirmation page."""
    loan = confirmation.loan
    lender_first = (loan.user.full_name.split()[0] if loan.user and loan.user.full_name else "Lender")
    return {
        "status": confirmation.effective_status,
        "expires_at": confirmation.expires_at.isoformat() if confirmation.expires_at else None,
        "responded_at": (
            confirmation.responded_at.isoformat() if confirmation.responded_at else None
        ),
        "borrower_note": confirmation.borrower_note or "",
        "lender_display_name": lender_first,
        "borrower_name": loan.borrower.full_name if loan.borrower else "",
        "amount_formatted": format_currency(loan.principal_paise, loan.currency),
        "outstanding_formatted": format_currency(loan.outstanding_paise, loan.currency),
        "loan_date": loan.loan_date.isoformat() if loan.loan_date else "",
        "expected_repayment_date": (
            loan.expected_repayment_date.isoformat()
            if loan.expected_repayment_date
            else ""
        ),
        "description": loan.description,
        "history": confirmation.history,
    }


def respond_to_confirmation(
    confirmation: LoanConfirmation, action: str, note: str = ""
) -> LoanConfirmation:
    """Process a borrower's confirm or dispute response safely."""
    current_status = confirmation.effective_status
    if current_status == "Expired":
        confirmation.status = "Expired"
        db.session.commit()
        raise ValueError("This confirmation link has expired.")

    if current_status in ("Confirmed", "Disputed"):
        raise ValueError(
            f"This record has already been marked as {current_status}."
        )

    normalized = clean_str(action, 20).lower()
    if normalized not in ("confirm", "dispute"):
        raise ValueError("Invalid response action. Choose confirm or dispute.")

    cleaned_note = clean_str(note, 1000)
    if normalized == "dispute" and not cleaned_note:
        raise ValueError("Please provide a brief reason when disputing a record.")

    new_status = "Confirmed" if normalized == "confirm" else "Disputed"
    confirmation.status = new_status
    confirmation.responded_at = utc_now()
    confirmation.borrower_note = cleaned_note or None

    raw_ip = request.headers.get("X-Forwarded-For", request.remote_addr or "")
    if raw_ip:
        confirmation.responded_ip_hash = hashlib.sha256(
            raw_ip.split(",")[0].strip().encode("utf-8")
        ).hexdigest()

    confirmation.append_history(
        event=f"borrower_{normalized}ed",
        status=new_status,
        note=cleaned_note or f"Borrower {normalized}ed the lending record.",
    )

    log_event(
        action=f"confirmation.{normalized}ed",
        entity_type="loan_confirmation",
        entity_id=confirmation.id,
        details={"loan_id": confirmation.loan_id, "status": new_status},
        user_id=confirmation.loan.user_id,
    )
    db.session.commit()
    return confirmation
