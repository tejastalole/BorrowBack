"""Reminder creation, scheduling, status updates, and dashboard alerts."""

from __future__ import annotations

from datetime import date, timedelta

from app.extensions import db
from app.models.loan import Loan
from app.models.reminder import REMINDER_STATUSES, REMINDER_TONES, Reminder
from app.services.audit_service import log_event
from app.services.message_service import build_reminder_message
from app.utils.dates import parse_iso_date, utc_now
from app.utils.validators import clean_str


def create_reminder(user_id: int, data: dict) -> Reminder:
    try:
        loan_id = int(data.get("loan_id"))
    except (TypeError, ValueError) as exc:
        raise ValueError("Please select a valid loan.") from exc

    loan = Loan.query.filter_by(id=loan_id, user_id=user_id).first()
    if not loan:
        raise ValueError("Selected loan does not exist.")
    if loan.outstanding_paise <= 0:
        raise ValueError("Cannot create a reminder for a fully paid loan.")

    reminder_date = parse_iso_date(
        data.get("reminder_date") or loan.expected_repayment_date, "reminder date"
    )
    tone = clean_str(data.get("tone") or "Friendly", 32)
    if tone not in REMINDER_TONES:
        raise ValueError("Invalid reminder tone.")

    message_text = clean_str(data.get("message_text"), 2000)
    if not message_text:
        message_text = build_reminder_message(
            borrower_name=loan.borrower.full_name,
            outstanding_paise=loan.outstanding_paise,
            due_date=loan.expected_repayment_date,
            tone=tone,
            currency=loan.currency,
        )

    status = "Due" if reminder_date <= date.today() else "Scheduled"
    reminder = Reminder(
        user_id=user_id,
        loan_id=loan.id,
        reminder_date=reminder_date,
        tone=tone,
        message_text=message_text,
        status=status,
    )
    db.session.add(reminder)
    db.session.flush()
    log_event(
        action="reminder.created",
        entity_type="reminder",
        entity_id=reminder.id,
        details={"loan_id": loan.id, "reminder_date": reminder_date.isoformat()},
        user_id=user_id,
    )
    db.session.commit()
    return reminder


def update_reminder(user_id: int, reminder: Reminder, data: dict) -> Reminder:
    if reminder.user_id != user_id:
        raise PermissionError("Unauthorized reminder access.")

    if "reminder_date" in data and data.get("reminder_date"):
        reminder.reminder_date = parse_iso_date(
            data.get("reminder_date"), "reminder date"
        )
    if "tone" in data and data.get("tone"):
        tone = clean_str(data.get("tone"), 32)
        if tone not in REMINDER_TONES:
            raise ValueError("Invalid reminder tone.")
        reminder.tone = tone
    if "message_text" in data:
        msg = clean_str(data.get("message_text"), 2000)
        if not msg:
            raise ValueError("Reminder message cannot be empty.")
        reminder.message_text = msg
    if "status" in data and data.get("status"):
        new_status = clean_str(data.get("status"), 20)
        if new_status not in REMINDER_STATUSES:
            raise ValueError("Invalid reminder status.")
        reminder.status = new_status
        if new_status == "Sent":
            reminder.sent_at = utc_now()

    log_event(
        action="reminder.updated",
        entity_type="reminder",
        entity_id=reminder.id,
        details={"status": reminder.status},
        user_id=user_id,
    )
    db.session.commit()
    return reminder


def delete_reminder(user_id: int, reminder: Reminder) -> None:
    if reminder.user_id != user_id:
        raise PermissionError("Unauthorized reminder access.")
    reminder_id = reminder.id
    db.session.delete(reminder)
    log_event(
        action="reminder.deleted",
        entity_type="reminder",
        entity_id=reminder_id,
        user_id=user_id,
    )
    db.session.commit()


def get_upcoming_and_overdue_alerts(user_id: int) -> dict:
    """Compute live in-app notifications from active loans and scheduled reminders."""
    today = date.today()
    soon_cutoff = today + timedelta(days=3)

    loans = Loan.query.filter_by(user_id=user_id).all()
    due_soon_loans = []
    overdue_loans = []
    for loan in loans:
        if loan.outstanding_paise <= 0:
            continue
        if loan.expected_repayment_date < today:
            overdue_loans.append(loan)
        elif loan.expected_repayment_date <= soon_cutoff:
            due_soon_loans.append(loan)

    reminders = (
        Reminder.query.filter_by(user_id=user_id)
        .order_by(Reminder.reminder_date.asc())
        .all()
    )
    due_reminders = [
        r for r in reminders if r.effective_status in ("Due", "Scheduled")
    ]

    notifications = []
    for loan in sorted(overdue_loans, key=lambda l: l.expected_repayment_date):
        d = loan.to_dict()
        notifications.append(
            {
                "type": "overdue",
                "loan_id": loan.id,
                "borrower_name": d["borrower_name"],
                "outstanding_formatted": d["outstanding_formatted"],
                "due_date": d["expected_repayment_date"],
                "message": (
                    f"Repayment from {d['borrower_name']} ({d['outstanding_formatted']}) "
                    f"is overdue since {loan.expected_repayment_date.strftime('%d %b %Y')}."
                ),
            }
        )
    for loan in sorted(due_soon_loans, key=lambda l: l.expected_repayment_date):
        d = loan.to_dict()
        notifications.append(
            {
                "type": "upcoming",
                "loan_id": loan.id,
                "borrower_name": d["borrower_name"],
                "outstanding_formatted": d["outstanding_formatted"],
                "due_date": d["expected_repayment_date"],
                "message": (
                    f"Your repayment from {d['borrower_name']} ({d['outstanding_formatted']}) "
                    f"is due on {loan.expected_repayment_date.strftime('%d %b %Y')}."
                ),
            }
        )

    return {
        "notifications": notifications,
        "reminders": [r.to_dict() for r in reminders],
        "due_reminders_count": sum(
            1 for r in due_reminders if r.effective_status == "Due"
        ),
    }
