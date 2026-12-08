"""Borrower model representing people the user lends money to."""

from __future__ import annotations

from app.extensions import db
from app.utils.dates import utc_now
from app.utils.money import format_currency, paise_to_rupees


class Borrower(db.Model):
    __tablename__ = "borrowers"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    full_name = db.Column(db.String(120), nullable=False, index=True)
    phone = db.Column(db.String(32), nullable=True)
    email = db.Column(db.String(255), nullable=True)
    address = db.Column(db.String(255), nullable=True)
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utc_now)
    updated_at = db.Column(
        db.DateTime, nullable=False, default=utc_now, onupdate=utc_now
    )

    user = db.relationship("User", back_populates="borrowers")
    loans = db.relationship(
        "Loan",
        back_populates="borrower",
        lazy="selectin",
    )

    def get_summary(self, currency: str = "INR") -> dict:
        total_lent_paise = sum(loan.principal_paise for loan in self.loans)
        total_repaid_paise = sum(loan.repaid_paise for loan in self.loans)
        outstanding_paise = max(0, total_lent_paise - total_repaid_paise)
        active_loans = sum(
            1 for loan in self.loans if loan.computed_status != "Fully Paid"
        )
        overdue_loans = sum(
            1 for loan in self.loans if loan.computed_status == "Overdue"
        )
        return {
            "total_loans": len(self.loans),
            "active_loans": active_loans,
            "overdue_loans": overdue_loans,
            "total_lent_paise": total_lent_paise,
            "total_repaid_paise": total_repaid_paise,
            "outstanding_paise": outstanding_paise,
            "total_lent": paise_to_rupees(total_lent_paise),
            "total_repaid": paise_to_rupees(total_repaid_paise),
            "outstanding": paise_to_rupees(outstanding_paise),
            "total_lent_formatted": format_currency(total_lent_paise, currency),
            "total_repaid_formatted": format_currency(total_repaid_paise, currency),
            "outstanding_formatted": format_currency(outstanding_paise, currency),
        }

    def to_dict(self, include_summary: bool = True, currency: str = "INR") -> dict:
        data = {
            "id": self.id,
            "user_id": self.user_id,
            "full_name": self.full_name,
            "phone": self.phone or "",
            "email": self.email or "",
            "address": self.address or "",
            "notes": self.notes or "",
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
        if include_summary:
            data["summary"] = self.get_summary(currency=currency)
        return data
