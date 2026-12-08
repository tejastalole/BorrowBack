"""Loan management views, REST API endpoints, and PDF receipt download."""

from __future__ import annotations

from flask import Blueprint, Response, abort, jsonify, render_template, request
from flask_login import current_user, login_required

from app.models.borrower import Borrower
from app.models.loan import LOAN_CATEGORIES, LOAN_STATUSES, PAYMENT_METHODS, Loan
from app.models.reminder import REMINDER_TONES
from app.services.loan_service import create_loan, delete_loan, list_loans, update_loan
from app.services.receipt_service import generate_loan_receipt_pdf
from app.services.subscription_service import get_usage_summary, premium_required
from app.utils.validators import get_request_data

loans_bp = Blueprint("loans", __name__)


@loans_bp.route("/loans")
@login_required
def loans_page():
    borrowers = (
        Borrower.query.filter_by(user_id=current_user.id)
        .order_by(Borrower.full_name.asc())
        .all()
    )
    usage = get_usage_summary(current_user.id)
    return render_template(
        "loans/index.html",
        borrowers=borrowers,
        categories=LOAN_CATEGORIES,
        payment_methods=PAYMENT_METHODS,
        statuses=LOAN_STATUSES,
        usage=usage,
    )


@loans_bp.route("/loans/<int:loan_id>")
@login_required
def loan_detail_page(loan_id: int):
    loan = Loan.query.filter_by(id=loan_id, user_id=current_user.id).first()
    if not loan:
        abort(404)
    usage = get_usage_summary(current_user.id)
    borrowers = (
        Borrower.query.filter_by(user_id=current_user.id)
        .order_by(Borrower.full_name.asc())
        .all()
    )
    latest_conf = loan.latest_confirmation
    return render_template(
        "loans/detail.html",
        loan=loan,
        loan_data=loan.to_dict(include_repayments=True),
        confirmation=latest_conf.to_dict() if latest_conf else None,
        usage=usage,
        borrowers=borrowers,
        categories=LOAN_CATEGORIES,
        payment_methods=PAYMENT_METHODS,
        tones=REMINDER_TONES,
    )


@loans_bp.route("/loans/<int:loan_id>/receipt.pdf")
@login_required
@premium_required
def download_loan_receipt_pdf(loan_id: int):
    loan = Loan.query.filter_by(id=loan_id, user_id=current_user.id).first()
    if not loan:
        abort(404)
    pdf_bytes = generate_loan_receipt_pdf(loan)
    disposition = "inline" if request.args.get("inline") == "1" else "attachment"
    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={
            "Content-Disposition": f'{disposition}; filename="borrowback-receipt-{loan.id:05d}.pdf"'
        },
    )


@loans_bp.route("/api/loans", methods=["GET"])
@login_required
def api_list_loans():
    search = request.args.get("search", "")
    status = request.args.get("status", "")
    category = request.args.get("category", "")
    sort = request.args.get("sort", "newest")
    borrower_id_raw = request.args.get("borrower_id")
    borrower_id = int(borrower_id_raw) if borrower_id_raw and borrower_id_raw.isdigit() else None

    loans = list_loans(
        user_id=current_user.id,
        search=search,
        status=status,
        category=category,
        borrower_id=borrower_id,
        sort=sort,
    )
    return jsonify({"loans": [l.to_dict() for l in loans], "count": len(loans)})


@loans_bp.route("/api/loans", methods=["POST"])
@login_required
def api_create_loan():
    data = get_request_data()
    try:
        loan = create_loan(
            current_user.id, data, currency=current_user.preferred_currency
        )
    except PermissionError as exc:
        return jsonify({"error": str(exc), "upgrade_required": True}), 403
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    return (
        jsonify(
            {
                "message": "Loan created successfully.",
                "loan": loan.to_dict(include_repayments=True),
            }
        ),
        201,
    )


@loans_bp.route("/api/loans/<int:loan_id>", methods=["GET"])
@login_required
def api_get_loan(loan_id: int):
    loan = Loan.query.filter_by(id=loan_id, user_id=current_user.id).first()
    if not loan:
        return jsonify({"error": "Loan not found."}), 404
    return jsonify(
        {
            "loan": loan.to_dict(include_repayments=True),
            "confirmation": (
                loan.latest_confirmation.to_dict() if loan.latest_confirmation else None
            ),
        }
    )


@loans_bp.route("/api/loans/<int:loan_id>", methods=["PUT"])
@login_required
def api_update_loan(loan_id: int):
    loan = Loan.query.filter_by(id=loan_id, user_id=current_user.id).first()
    if not loan:
        return jsonify({"error": "Loan not found."}), 404
    data = get_request_data()
    try:
        updated = update_loan(current_user.id, loan, data)
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    return jsonify(
        {
            "message": "Loan updated successfully.",
            "loan": updated.to_dict(include_repayments=True),
        }
    )


@loans_bp.route("/api/loans/<int:loan_id>", methods=["DELETE"])
@login_required
def api_delete_loan(loan_id: int):
    loan = Loan.query.filter_by(id=loan_id, user_id=current_user.id).first()
    if not loan:
        return jsonify({"error": "Loan not found."}), 404
    try:
        delete_loan(current_user.id, loan)
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    return jsonify({"message": "Loan deleted successfully."})
