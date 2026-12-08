"""Repayment model tracking partial and full loan repayments."""

from __future__ import annotations

from app.extensions import db
from app.utils.dates import utc_now
from app.utils.money import format_currency, paise_to_rupees


class Repayment(db.Model):
    __tablename__ = "repayments"

    id = db.Column(db.Integer, primary_key=True)
    loan_id = db.Column(
        db.Integer,
        db.ForeignKey("loans.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    amount_paise = db.Column(db.Integer, nullable=False)
    repayment_date = db.Column(db.Date, nullable=False, index=True)
    payment_method = db.Column(db.String(40), nullable=False, default="UPI")
    transaction_reference = db.Column(db.String(120), nullable=True)
    notes = db.Column(db.Text, nullable=True)
    is_correction = db.Column(db.Boolean, nullable=False, default=False)
    corrected_from_paise = db.Column(db.Integer, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utc_now)
    updated_at = db.Column(
        db.DateTime, nullable=False, default=utc_now, onupdate=utc_now
    )

    __table_args__ = (
        db.CheckConstraint("amount_paise > 0", name="ck_repayments_positive_amount"),
    )

    loan = db.relationship("Loan", back_populates="repayments")

    def to_dict(self, currency: str = "INR") -> dict:
        return {
            "id": self.id,
            "loan_id": self.loan_id,
            "user_id": self.user_id,
            "amount_paise": self.amount_paise,
            "amount": paise_to_rupees(self.amount_paise),
            "amount_formatted": format_currency(self.amount_paise, currency),
            "repayment_date": (
                self.repayment_date.isoformat() if self.repayment_date else None
            ),
            "payment_method": self.payment_method,
            "transaction_reference": self.transaction_reference or "",
            "notes": self.notes or "",
            "is_correction": bool(self.is_correction),
            "corrected_from_paise": self.corrected_from_paise,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
