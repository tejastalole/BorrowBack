"""Borrower management views and REST endpoints."""

from __future__ import annotations

from flask import Blueprint, abort, jsonify, render_template, request
from flask_login import current_user, login_required

from app.extensions import db
from app.models.borrower import Borrower
from app.models.loan import LOAN_CATEGORIES, PAYMENT_METHODS
from app.services.audit_service import log_event
from app.services.subscription_service import check_borrower_limit, get_usage_summary
from app.utils.validators import (
    clean_str,
    get_request_data,
    validate_optional_email,
    validate_optional_phone,
)

borrowers_bp = Blueprint("borrowers", __name__)


@borrowers_bp.route("/borrowers")
@login_required
def borrowers_page():
    usage = get_usage_summary(current_user.id)
    return render_template("borrowers/index.html", usage=usage)


@borrowers_bp.route("/borrowers/<int:borrower_id>")
@login_required
def borrower_detail_page(borrower_id: int):
    borrower = Borrower.query.filter_by(
        id=borrower_id, user_id=current_user.id
    ).first()
    if not borrower:
        abort(404)
    loans = sorted(
        borrower.loans, key=lambda l: (l.loan_date, l.id), reverse=True
    )
    return render_template(
        "borrowers/detail.html",
        borrower=borrower,
        summary=borrower.get_summary(currency=current_user.preferred_currency),
        loans=[l.to_dict() for l in loans],
        categories=LOAN_CATEGORIES,
        payment_methods=PAYMENT_METHODS,
    )


@borrowers_bp.route("/api/borrowers", methods=["GET"])
@login_required
def api_list_borrowers():
    search = (request.args.get("search") or "").strip().lower()
    filter_type = (request.args.get("filter") or "all").strip().lower()

    borrowers = (
        Borrower.query.filter_by(user_id=current_user.id)
        .order_by(Borrower.full_name.asc())
        .all()
    )
    items = []
    for b in borrowers:
        d = b.to_dict(include_summary=True, currency=current_user.preferred_currency)
        if search:
            haystack = " ".join(
                [d["full_name"], d["phone"], d["email"], d["notes"]]
            ).lower()
            if search not in haystack:
                continue
        summary = d["summary"]
        if filter_type == "outstanding" and summary["outstanding_paise"] <= 0:
            continue
        if filter_type == "overdue" and summary["overdue_loans"] <= 0:
            continue
        if filter_type == "settled" and (
            summary["total_loans"] == 0 or summary["outstanding_paise"] > 0
        ):
            continue
        items.append(d)

    return jsonify({"borrowers": items, "count": len(items)})


@borrowers_bp.route("/api/borrowers", methods=["POST"])
@login_required
def api_create_borrower():
    allowed, limit_msg = check_borrower_limit(current_user.id)
    if not allowed:
        return jsonify({"error": limit_msg, "upgrade_required": True}), 403

    data = get_request_data()
    full_name = clean_str(data.get("full_name"), 120)
    if len(full_name) < 2:
        return jsonify({"error": "Borrower full name is required (min 2 chars)."}), 400

    try:
        phone = validate_optional_phone(data.get("phone"))
        email = validate_optional_email(data.get("email"))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    borrower = Borrower(
        user_id=current_user.id,
        full_name=full_name,
        phone=phone or None,
        email=email or None,
        address=clean_str(data.get("address"), 255) or None,
        notes=clean_str(data.get("notes"), 2000) or None,
    )
    db.session.add(borrower)
    db.session.flush()
    log_event(
        action="borrower.created",
        entity_type="borrower",
        entity_id=borrower.id,
        details={"full_name": full_name},
        user_id=current_user.id,
    )
    db.session.commit()
    return (
        jsonify(
            {
                "message": "Borrower added successfully.",
                "borrower": borrower.to_dict(
                    currency=current_user.preferred_currency
                ),
            }
        ),
        201,
    )


@borrowers_bp.route("/api/borrowers/<int:borrower_id>", methods=["GET"])
@login_required
def api_get_borrower(borrower_id: int):
    borrower = Borrower.query.filter_by(
        id=borrower_id, user_id=current_user.id
    ).first()
    if not borrower:
        return jsonify({"error": "Borrower not found."}), 404

    loans = sorted(borrower.loans, key=lambda l: (l.loan_date, l.id), reverse=True)
    return jsonify(
        {
            "borrower": borrower.to_dict(currency=current_user.preferred_currency),
            "loans": [l.to_dict() for l in loans],
        }
    )


@borrowers_bp.route("/api/borrowers/<int:borrower_id>", methods=["PUT"])
@login_required
def api_update_borrower(borrower_id: int):
    borrower = Borrower.query.filter_by(
        id=borrower_id, user_id=current_user.id
    ).first()
    if not borrower:
        return jsonify({"error": "Borrower not found."}), 404

    data = get_request_data()
    if "full_name" in data:
        full_name = clean_str(data.get("full_name"), 120)
        if len(full_name) < 2:
            return jsonify({"error": "Borrower full name is required."}), 400
        borrower.full_name = full_name

    try:
        if "phone" in data:
            borrower.phone = validate_optional_phone(data.get("phone")) or None
        if "email" in data:
            borrower.email = validate_optional_email(data.get("email")) or None
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    if "address" in data:
        borrower.address = clean_str(data.get("address"), 255) or None
    if "notes" in data:
        borrower.notes = clean_str(data.get("notes"), 2000) or None

    log_event(
        action="borrower.updated",
        entity_type="borrower",
        entity_id=borrower.id,
        details={"full_name": borrower.full_name},
        user_id=current_user.id,
    )
    db.session.commit()
    return jsonify(
        {
            "message": "Borrower updated successfully.",
            "borrower": borrower.to_dict(currency=current_user.preferred_currency),
        }
    )


@borrowers_bp.route("/api/borrowers/<int:borrower_id>", methods=["DELETE"])
@login_required
def api_delete_borrower(borrower_id: int):
    borrower = Borrower.query.filter_by(
        id=borrower_id, user_id=current_user.id
    ).first()
    if not borrower:
        return jsonify({"error": "Borrower not found."}), 404

    if len(borrower.loans) > 0:
        return (
            jsonify(
                {
                    "error": "Cannot delete this borrower because dependent loan records exist."
                }
            ),
            409,
        )

    name = borrower.full_name
    db.session.delete(borrower)
    log_event(
        action="borrower.deleted",
        entity_type="borrower",
        entity_id=borrower_id,
        details={"full_name": name},
        user_id=current_user.id,
    )
    db.session.commit()
    return jsonify({"message": "Borrower deleted successfully."})
