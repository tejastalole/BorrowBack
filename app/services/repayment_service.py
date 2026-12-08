"""Transactional repayment creation, editing, deletion, and balance updates."""

from __future__ import annotations

from datetime import date

from app.extensions import db
from app.models.loan import PAYMENT_METHODS, Loan
from app.models.repayment import Repayment
from app.services.audit_service import log_event
from app.utils.dates import parse_iso_date
from app.utils.money import rupees_to_paise
from app.utils.validators import clean_str


def add_repayment(user_id: int, loan: Loan, data: dict) -> Repayment:
    if loan.user_id != user_id:
        raise PermissionError("Unauthorized loan access.")

    amount_paise = rupees_to_paise(data.get("amount"))
    if amount_paise <= 0:
        raise ValueError("Repayment amount must be greater than zero.")

    outstanding = loan.outstanding_paise
    if outstanding <= 0:
        raise ValueError("This loan is already fully paid.")
    if amount_paise > outstanding:
        raise ValueError(
            "Repayment amount cannot exceed the remaining outstanding balance."
        )

    repayment_date = parse_iso_date(
        data.get("repayment_date") or date.today(), "repayment date"
    )
    payment_method = clean_str(data.get("payment_method") or "UPI", 40)
    if payment_method not in PAYMENT_METHODS:
        raise ValueError("Invalid payment method.")

    try:
        repayment = Repayment(
            loan_id=loan.id,
            user_id=user_id,
            amount_paise=amount_paise,
            repayment_date=repayment_date,
            payment_method=payment_method,
            transaction_reference=clean_str(data.get("transaction_reference"), 120)
            or None,
            notes=clean_str(data.get("notes"), 2000) or None,
        )
        db.session.add(repayment)
        db.session.flush()
        db.session.expire(loan, ["repayments"])
        loan.sync_status()
        log_event(
            action="repayment.added",
            entity_type="repayment",
            entity_id=repayment.id,
            details={
                "loan_id": loan.id,
                "amount_paise": amount_paise,
                "new_outstanding_paise": loan.outstanding_paise,
                "loan_status": loan.status,
            },
            user_id=user_id,
        )
        db.session.commit()
        return repayment
    except Exception:
        db.session.rollback()
        raise


def update_repayment(user_id: int, repayment: Repayment, data: dict) -> Repayment:
    if repayment.user_id != user_id or repayment.loan.user_id != user_id:
        raise PermissionError("Unauthorized repayment access.")

    loan = repayment.loan
    old_amount = repayment.amount_paise

    try:
        if "amount" in data and data.get("amount") not in (None, ""):
            new_amount = rupees_to_paise(data.get("amount"))
            if new_amount <= 0:
                raise ValueError("Repayment amount must be greater than zero.")

            other_repaid = sum(
                r.amount_paise for r in loan.repayments if r.id != repayment.id
            )
            max_allowed = loan.principal_paise - other_repaid
            if new_amount > max_allowed:
                raise ValueError(
                    "Repayment amount cannot exceed the remaining outstanding balance."
                )

            if new_amount != old_amount:
                repayment.is_correction = True
                repayment.corrected_from_paise = old_amount
                repayment.amount_paise = new_amount

        if "repayment_date" in data and data.get("repayment_date"):
            repayment.repayment_date = parse_iso_date(
                data.get("repayment_date"), "repayment date"
            )

        if "payment_method" in data and data.get("payment_method"):
            payment_method = clean_str(data.get("payment_method"), 40)
            if payment_method not in PAYMENT_METHODS:
                raise ValueError("Invalid payment method.")
            repayment.payment_method = payment_method

        if "transaction_reference" in data:
            repayment.transaction_reference = (
                clean_str(data.get("transaction_reference"), 120) or None
            )

        if "notes" in data:
            repayment.notes = clean_str(data.get("notes"), 2000) or None

        db.session.flush()
        db.session.expire(loan, ["repayments"])
        loan.sync_status()
        log_event(
            action="repayment.updated",
            entity_type="repayment",
            entity_id=repayment.id,
            details={
                "loan_id": loan.id,
                "old_amount_paise": old_amount,
                "new_amount_paise": repayment.amount_paise,
                "is_correction": repayment.is_correction,
                "loan_status": loan.status,
            },
            user_id=user_id,
        )
        db.session.commit()
        return repayment
    except Exception:
        db.session.rollback()
        raise


def delete_repayment(user_id: int, repayment: Repayment) -> Loan:
    if repayment.user_id != user_id or repayment.loan.user_id != user_id:
        raise PermissionError("Unauthorized repayment access.")

    loan = repayment.loan
    repayment_id = repayment.id
    deleted_amount = repayment.amount_paise

    try:
        db.session.delete(repayment)
        db.session.flush()
        db.session.expire(loan, ["repayments"])
        loan.sync_status()
        log_event(
            action="repayment.deleted",
            entity_type="repayment",
            entity_id=repayment_id,
            details={
                "loan_id": loan.id,
                "deleted_amount_paise": deleted_amount,
                "new_outstanding_paise": loan.outstanding_paise,
                "loan_status": loan.status,
            },
            user_id=user_id,
        )
        db.session.commit()
        return loan
    except Exception:
        db.session.rollback()
        raise
