"""Borrower confirmation link generation and public response routes."""

from __future__ import annotations

from flask import Blueprint, jsonify, render_template, request, url_for
from flask_login import current_user, login_required

from app.models.loan import Loan
from app.services.confirmation_service import (
    build_public_confirmation_view,
    generate_confirmation_link,
    get_confirmation_by_token,
    respond_to_confirmation,
)
from app.services.subscription_service import premium_required
from app.utils.rate_limit import rate_limit
from app.utils.validators import get_request_data

confirmations_bp = Blueprint("confirmations", __name__)


@confirmations_bp.route("/api/loans/<int:loan_id>/confirmation-link", methods=["POST"])
@login_required
@premium_required
@rate_limit(max_requests=15, window_seconds=60, key_prefix="conf_gen")
def api_generate_confirmation_link(loan_id: int):
    loan = Loan.query.filter_by(id=loan_id, user_id=current_user.id).first()
    if not loan:
        return jsonify({"error": "Loan not found."}), 404

    data = get_request_data()
    expiry_hours = data.get("expiry_hours")
    if expiry_hours is not None:
        try:
            expiry_hours = int(expiry_hours)
            if expiry_hours < 1 or expiry_hours > 720:
                return jsonify({"error": "Expiry hours must be between 1 and 720."}), 400
        except (TypeError, ValueError):
            return jsonify({"error": "Invalid expiry hours."}), 400

    confirmation, raw_token = generate_confirmation_link(
        current_user.id, loan, expiry_hours=expiry_hours
    )
    confirm_url = url_for(
        "confirmations.public_confirm_page", token=raw_token, _external=True
    )
    return (
        jsonify(
            {
                "message": "Confirmation link generated.",
                "confirmation_url": confirm_url,
                "token": raw_token,
                "confirmation": confirmation.to_dict(),
            }
        ),
        201,
    )


@confirmations_bp.route("/confirm/<token>", methods=["GET"])
@rate_limit(max_requests=30, window_seconds=60, key_prefix="conf_view")
def public_confirm_page(token: str):
    confirmation = get_confirmation_by_token(token)
    if not confirmation:
        return (
            render_template(
                "public/confirm.html",
                not_found=True,
                record=None,
                token=token,
            ),
            404,
        )

    record = build_public_confirmation_view(confirmation)
    if request.args.get("format") == "json" or (
        request.accept_mimetypes.best == "application/json"
        and not request.accept_mimetypes.accept_html
    ):
        return jsonify({"record": record})

    return render_template(
        "public/confirm.html",
        not_found=False,
        record=record,
        token=token,
    )


@confirmations_bp.route("/confirm/<token>/respond", methods=["POST"])
@rate_limit(max_requests=10, window_seconds=60, key_prefix="conf_resp")
def public_confirm_respond(token: str):
    confirmation = get_confirmation_by_token(token)
    if not confirmation:
        return jsonify({"error": "Confirmation link is invalid."}), 404

    data = get_request_data()
    action = data.get("action", "")
    note = data.get("note", "")
    try:
        updated = respond_to_confirmation(confirmation, action=action, note=note)
    except ValueError as exc:
        status_code = 410 if "expired" in str(exc).lower() else 400
        return jsonify({"error": str(exc)}), status_code

    return jsonify(
        {
            "message": f"Thank you. Record marked as {updated.status}.",
            "record": build_public_confirmation_view(updated),
        }
    )
