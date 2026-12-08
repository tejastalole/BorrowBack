"""Repayment management views and transactional REST API endpoints."""

from __future__ import annotations

from flask import Blueprint, jsonify, render_template
from flask_login import current_user, login_required

from app.models.loan import PAYMENT_METHODS, Loan
from app.models.repayment import Repayment
from app.services.repayment_service import (
    add_repayment,
    delete_repayment,
    update_repayment,
)
from app.utils.validators import get_request_data

repayments_bp = Blueprint("repayments", __name__)


@repayments_bp.route("/repayments")
@login_required
def repayments_page():
    repayments = (
        Repayment.query.filter_by(user_id=current_user.id)
        .order_by(Repayment.repayment_date.desc(), Repayment.id.desc())
        .all()
    )
    active_loans = [
        l
        for l in Loan.query.filter_by(user_id=current_user.id)
        .order_by(Loan.expected_repayment_date.asc())
        .all()
        if l.computed_status != "Fully Paid"
    ]
    return render_template(
        "repayments/index.html",
        repayments=repayments,
        active_loans=active_loans,
        payment_methods=PAYMENT_METHODS,
    )


@repayments_bp.route("/api/loans/<int:loan_id>/repayments", methods=["GET"])
@login_required
def api_list_loan_repayments(loan_id: int):
    loan = Loan.query.filter_by(id=loan_id, user_id=current_user.id).first()
    if not loan:
        return jsonify({"error": "Loan not found."}), 404
    return jsonify(
        {
            "loan": loan.to_dict(),
            "repayments": [r.to_dict(currency=loan.currency) for r in loan.repayments],
        }
    )


@repayments_bp.route("/api/loans/<int:loan_id>/repayments", methods=["POST"])
@login_required
def api_add_repayment(loan_id: int):
    loan = Loan.query.filter_by(id=loan_id, user_id=current_user.id).first()
    if not loan:
        return jsonify({"error": "Loan not found."}), 404

    data = get_request_data()
    try:
        repayment = add_repayment(current_user.id, loan, data)
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    return (
        jsonify(
            {
                "message": "Repayment recorded successfully.",
                "repayment": repayment.to_dict(currency=loan.currency),
                "loan": loan.to_dict(include_repayments=True),
            }
        ),
        201,
    )


@repayments_bp.route("/api/repayments/<int:repayment_id>", methods=["PUT"])
@login_required
def api_update_repayment(repayment_id: int):
    repayment = Repayment.query.filter_by(
        id=repayment_id, user_id=current_user.id
    ).first()
    if not repayment:
        return jsonify({"error": "Repayment not found."}), 404

    data = get_request_data()
    try:
        updated = update_repayment(current_user.id, repayment, data)
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    loan = updated.loan
    return jsonify(
        {
            "message": "Repayment updated successfully.",
            "repayment": updated.to_dict(currency=loan.currency),
            "loan": loan.to_dict(include_repayments=True),
        }
    )


@repayments_bp.route("/api/repayments/<int:repayment_id>", methods=["DELETE"])
@login_required
def api_delete_repayment(repayment_id: int):
    repayment = Repayment.query.filter_by(
        id=repayment_id, user_id=current_user.id
    ).first()
    if not repayment:
        return jsonify({"error": "Repayment not found."}), 404

    try:
        loan = delete_repayment(current_user.id, repayment)
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403

    return jsonify(
        {
            "message": "Repayment deleted successfully.",
            "loan": loan.to_dict(include_repayments=True),
        }
    )
