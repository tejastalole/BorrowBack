"""Repayment reminders and WhatsApp message generator routes."""

from __future__ import annotations

from flask import Blueprint, jsonify, render_template
from flask_login import current_user, login_required

from app.models.borrower import Borrower
from app.models.loan import Loan
from app.models.reminder import REMINDER_TONES, Reminder
from app.services.message_service import build_reminder_message, build_whatsapp_url
from app.services.reminder_service import (
    create_reminder,
    delete_reminder,
    get_upcoming_and_overdue_alerts,
    update_reminder,
)
from app.utils.money import rupees_to_paise
from app.utils.validators import clean_str, get_request_data

reminders_bp = Blueprint("reminders", __name__)


@reminders_bp.route("/reminders")
@login_required
def reminders_page():
    alerts = get_upcoming_and_overdue_alerts(current_user.id)
    active_loans = [
        l
        for l in Loan.query.filter_by(user_id=current_user.id)
        .order_by(Loan.expected_repayment_date.asc())
        .all()
        if l.computed_status != "Fully Paid"
    ]
    borrowers = (
        Borrower.query.filter_by(user_id=current_user.id)
        .order_by(Borrower.full_name.asc())
        .all()
    )
    return render_template(
        "reminders/index.html",
        alerts=alerts,
        active_loans=[l.to_dict() for l in active_loans],
        borrowers=[b.to_dict(currency=current_user.preferred_currency) for b in borrowers],
        tones=REMINDER_TONES,
    )


@reminders_bp.route("/api/reminders", methods=["GET"])
@login_required
def api_list_reminders():
    return jsonify(get_upcoming_and_overdue_alerts(current_user.id))


@reminders_bp.route("/api/reminders", methods=["POST"])
@login_required
def api_create_reminder():
    data = get_request_data()
    try:
        reminder = create_reminder(current_user.id, data)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    return (
        jsonify(
            {
                "message": "Reminder saved.",
                "reminder": reminder.to_dict(),
            }
        ),
        201,
    )


@reminders_bp.route("/api/reminders/<int:reminder_id>", methods=["PUT"])
@login_required
def api_update_reminder(reminder_id: int):
    reminder = Reminder.query.filter_by(
        id=reminder_id, user_id=current_user.id
    ).first()
    if not reminder:
        return jsonify({"error": "Reminder not found."}), 404

    data = get_request_data()
    try:
        updated = update_reminder(current_user.id, reminder, data)
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    return jsonify({"message": "Reminder updated.", "reminder": updated.to_dict()})


@reminders_bp.route("/api/reminders/<int:reminder_id>", methods=["DELETE"])
@login_required
def api_delete_reminder(reminder_id: int):
    reminder = Reminder.query.filter_by(
        id=reminder_id, user_id=current_user.id
    ).first()
    if not reminder:
        return jsonify({"error": "Reminder not found."}), 404
    try:
        delete_reminder(current_user.id, reminder)
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    return jsonify({"message": "Reminder deleted."})


@reminders_bp.route("/api/messages/generate", methods=["POST"])
@login_required
def api_generate_whatsapp_message():
    data = get_request_data()
    borrower_name = clean_str(data.get("borrower_name"), 120)
    phone = clean_str(data.get("phone"), 32)
    due_date = clean_str(data.get("due_date"), 40) or None
    tone = clean_str(data.get("tone") or "Friendly", 32)
    custom_message = clean_str(data.get("custom_message"), 2000)

    borrower_id = data.get("borrower_id")
    if borrower_id:
        try:
            b_obj = Borrower.query.filter_by(
                id=int(borrower_id), user_id=current_user.id
            ).first()
        except (TypeError, ValueError):
            b_obj = None
        if not b_obj:
            return jsonify({"error": "Selected borrower not found."}), 404
        borrower_name = b_obj.full_name
        phone = b_obj.phone or phone

    if custom_message:
        message = custom_message
    else:
        if not borrower_name:
            return jsonify({"error": "Borrower name is required."}), 400
        try:
            outstanding_paise = rupees_to_paise(data.get("amount"))
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        if outstanding_paise <= 0:
            return jsonify({"error": "Outstanding amount must be greater than zero."}), 400
        message = build_reminder_message(
            borrower_name=borrower_name,
            outstanding_paise=outstanding_paise,
            due_date=due_date,
            tone=tone,
            currency=current_user.preferred_currency,
        )

    whatsapp_url = build_whatsapp_url(message=message, phone=phone)
    return jsonify(
        {
            "message_text": message,
            "whatsapp_url": whatsapp_url,
            "tone": tone,
        }
    )
