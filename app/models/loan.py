"""Loan model tracking lending records, categories, and calculated statuses."""

from __future__ import annotations

from datetime import date

from app.extensions import db
from app.utils.dates import utc_now
from app.utils.money import format_currency, paise_to_rupees

LOAN_CATEGORIES = (
    "Personal",
    "Emergency",
    "Education",
    "Shopping",
    "Travel",
    "Business",
    "Other",
)

PAYMENT_METHODS = (
    "Cash",
    "UPI",
    "Bank transfer",
    "Other",
)

LOAN_STATUSES = (
    "Pending",
    "Partially Paid",
    "Fully Paid",
    "Overdue",
)


class Loan(db.Model):
    __tablename__ = "loans"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    borrower_id = db.Column(
        db.Integer,
        db.ForeignKey("borrowers.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    principal_paise = db.Column(db.Integer, nullable=False)
    currency = db.Column(db.String(8), nullable=False, default="INR")
    loan_date = db.Column(db.Date, nullable=False, index=True)
    expected_repayment_date = db.Column(db.Date, nullable=False, index=True)
    description = db.Column(db.String(255), nullable=False)
    category = db.Column(db.String(40), nullable=False, default="Personal", index=True)
    payment_method = db.Column(db.String(40), nullable=False, default="UPI")
    transaction_reference = db.Column(db.String(120), nullable=True)
    notes = db.Column(db.Text, nullable=True)
    status = db.Column(db.String(24), nullable=False, default="Pending", index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utc_now)
    updated_at = db.Column(
        db.DateTime, nullable=False, default=utc_now, onupdate=utc_now
    )

    __table_args__ = (
        db.CheckConstraint("principal_paise > 0", name="ck_loans_positive_principal"),
        db.CheckConstraint(
            "expected_repayment_date >= loan_date",
            name="ck_loans_valid_due_date",
        ),
    )

    user = db.relationship("User", back_populates="loans")
    borrower = db.relationship("Borrower", back_populates="loans")
    repayments = db.relationship(
        "Repayment",
        back_populates="loan",
        cascade="all, delete-orphan",
        order_by="Repayment.repayment_date.desc(), Repayment.id.desc()",
        lazy="selectin",
    )
    confirmations = db.relationship(
        "LoanConfirmation",
        back_populates="loan",
        cascade="all, delete-orphan",
        order_by="LoanConfirmation.created_at.desc(), LoanConfirmation.id.desc()",
        lazy="selectin",
    )
    reminders = db.relationship(
        "Reminder",
        back_populates="loan",
        cascade="all, delete-orphan",
        order_by="Reminder.reminder_date.asc(), Reminder.id.asc()",
        lazy="selectin",
    )

    @property
    def repaid_paise(self) -> int:
        return sum(int(r.amount_paise) for r in self.repayments)

    @property
    def outstanding_paise(self) -> int:
        return max(0, int(self.principal_paise) - self.repaid_paise)

    @property
    def computed_status(self) -> str:
        """Calculate authoritative loan status from balance and due date."""
        repaid = self.repaid_paise
        outstanding = max(0, int(self.principal_paise) - repaid)
        if outstanding == 0:
            return "Fully Paid"
        if self.expected_repayment_date and self.expected_repayment_date < date.today():
            return "Overdue"
        if repaid > 0:
            return "Partially Paid"
        return "Pending"

    def sync_status(self) -> str:
        """Persist the dynamically computed status on the model column."""
        self.status = self.computed_status
        return self.status

    @property
    def latest_confirmation(self):
        return self.confirmations[0] if self.confirmations else None

    @property
    def confirmation_status(self) -> str:
        latest = self.latest_confirmation
        if not latest:
            return "Not Requested"
        return latest.effective_status

    @property
    def progress_percent(self) -> float:
        if self.principal_paise <= 0:
            return 0.0
        pct = (self.repaid_paise / self.principal_paise) * 100.0
        return round(min(100.0, max(0.0, pct)), 1)

    def to_dict(self, include_repayments: bool = False) -> dict:
        repaid = self.repaid_paise
        outstanding = self.outstanding_paise
        status = self.computed_status
        data = {
            "id": self.id,
            "user_id": self.user_id,
            "borrower_id": self.borrower_id,
            "borrower_name": self.borrower.full_name if self.borrower else "",
            "borrower_phone": self.borrower.phone if self.borrower else "",
            "principal_paise": self.principal_paise,
            "repaid_paise": repaid,
            "outstanding_paise": outstanding,
            "principal_amount": paise_to_rupees(self.principal_paise),
            "repaid_amount": paise_to_rupees(repaid),
            "outstanding_amount": paise_to_rupees(outstanding),
            "principal_formatted": format_currency(self.principal_paise, self.currency),
            "repaid_formatted": format_currency(repaid, self.currency),
            "outstanding_formatted": format_currency(outstanding, self.currency),
            "currency": self.currency,
            "loan_date": self.loan_date.isoformat() if self.loan_date else None,
            "expected_repayment_date": (
                self.expected_repayment_date.isoformat()
                if self.expected_repayment_date
                else None
            ),
            "description": self.description,
            "category": self.category,
            "payment_method": self.payment_method,
            "transaction_reference": self.transaction_reference or "",
            "notes": self.notes or "",
            "status": status,
            "confirmation_status": self.confirmation_status,
            "progress_percent": self.progress_percent,
            "is_overdue": status == "Overdue",
            "days_until_due": (
                (self.expected_repayment_date - date.today()).days
                if self.expected_repayment_date
                else None
            ),
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
        if include_repayments:
            data["repayments"] = [
                r.to_dict(currency=self.currency) for r in self.repayments
            ]
        return data
