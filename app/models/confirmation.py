"""LoanConfirmation model for borrower verification and dispute workflow."""

from __future__ import annotations

import hashlib
import json

from app.extensions import db
from app.utils.dates import utc_now

CONFIRMATION_STATUSES = ("Pending", "Confirmed", "Disputed", "Expired")


class LoanConfirmation(db.Model):
    __tablename__ = "loan_confirmations"

    id = db.Column(db.Integer, primary_key=True)
    loan_id = db.Column(
        db.Integer,
        db.ForeignKey("loans.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    token_hash = db.Column(db.String(64), unique=True, nullable=False, index=True)
    status = db.Column(db.String(20), nullable=False, default="Pending", index=True)
    expires_at = db.Column(db.DateTime, nullable=False)
    responded_at = db.Column(db.DateTime, nullable=True)
    borrower_note = db.Column(db.Text, nullable=True)
    responded_ip_hash = db.Column(db.String(64), nullable=True)
    history_json = db.Column(db.Text, nullable=False, default="[]")
    created_at = db.Column(db.DateTime, nullable=False, default=utc_now)

    loan = db.relationship("Loan", back_populates="confirmations")

    @staticmethod
    def hash_token(raw_token: str) -> str:
        return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()

    @property
    def effective_status(self) -> str:
        if self.status == "Pending" and self.expires_at and self.expires_at < utc_now():
            return "Expired"
        return self.status

    @property
    def history(self) -> list[dict]:
        try:
            data = json.loads(self.history_json or "[]")
            return data if isinstance(data, list) else []
        except ValueError:
            return []

    def append_history(self, event: str, status: str, note: str = "") -> None:
        items = self.history
        items.append(
            {
                "event": event,
                "status": status,
                "note": note,
                "timestamp": utc_now().isoformat() + "Z",
            }
        )
        self.history_json = json.dumps(items)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "loan_id": self.loan_id,
            "status": self.effective_status,
            "expires_at": self.expires_at.isoformat() if self.expires_at else None,
            "responded_at": (
                self.responded_at.isoformat() if self.responded_at else None
            ),
            "borrower_note": self.borrower_note or "",
            "history": self.history,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
