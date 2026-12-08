"""Reminder model for scheduled and overdue repayment notifications."""

from __future__ import annotations

from datetime import date

from app.extensions import db
from app.utils.dates import utc_now

REMINDER_TONES = ("Friendly", "Professional", "Firm but polite")
REMINDER_STATUSES = ("Scheduled", "Due", "Sent", "Dismissed")


class Reminder(db.Model):
    __tablename__ = "reminders"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    loan_id = db.Column(
        db.Integer,
        db.ForeignKey("loans.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    reminder_date = db.Column(db.Date, nullable=False, index=True)
    tone = db.Column(db.String(32), nullable=False, default="Friendly")
    message_text = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="Scheduled", index=True)
    sent_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utc_now)
    updated_at = db.Column(
        db.DateTime, nullable=False, default=utc_now, onupdate=utc_now
    )

    user = db.relationship("User", back_populates="reminders")
    loan = db.relationship("Loan", back_populates="reminders")

    @property
    def effective_status(self) -> str:
        if self.status == "Scheduled" and self.reminder_date <= date.today():
            return "Due"
        return self.status

    def to_dict(self) -> dict:
        loan = self.loan
        borrower_name = loan.borrower.full_name if loan and loan.borrower else ""
        borrower_phone = loan.borrower.phone if loan and loan.borrower else ""
        return {
            "id": self.id,
            "user_id": self.user_id,
            "loan_id": self.loan_id,
            "borrower_name": borrower_name,
            "borrower_phone": borrower_phone or "",
            "loan_description": loan.description if loan else "",
            "outstanding_formatted": (
                loan.to_dict()["outstanding_formatted"] if loan else "₹0"
            ),
            "expected_repayment_date": (
                loan.expected_repayment_date.isoformat()
                if loan and loan.expected_repayment_date
                else None
            ),
            "reminder_date": (
                self.reminder_date.isoformat() if self.reminder_date else None
            ),
            "tone": self.tone,
            "message_text": self.message_text,
            "status": self.effective_status,
            "sent_at": self.sent_at.isoformat() if self.sent_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
