"""Subscription model managing Free and Premium plans."""

from __future__ import annotations

from app.extensions import db
from app.utils.dates import utc_now

SUBSCRIPTION_PLANS = {
    "free": {
        "name": "Free Plan",
        "price_paise": 0,
        "billing_cycle": "forever",
        "duration_days": None,
        "features": [
            "Maximum 5 active loans",
            "Maximum 5 borrowers",
            "Basic dashboard",
            "Basic repayment tracking",
            "Basic reminders",
            "Standard loan history",
        ],
    },
    "premium_monthly": {
        "name": "Premium Monthly",
        "price_paise": 4900,
        "billing_cycle": "monthly",
        "duration_days": 30,
        "features": [
            "Unlimited loans",
            "Unlimited borrowers",
            "Advanced reports & CSV/PDF exports",
            "PDF digital loan receipts",
            "Advanced reminders",
            "Borrower confirmation links",
            "Cloud backup ready",
            "Extended analytics",
        ],
    },
    "premium_annual": {
        "name": "Premium Annual",
        "price_paise": 39900,
        "billing_cycle": "annual",
        "duration_days": 365,
        "features": [
            "All Premium Monthly features",
            "Save 32% compared to monthly",
            "Unlimited loans & borrowers",
            "PDF receipts & advanced reports",
            "Borrower confirmation links",
        ],
    },
}


class Subscription(db.Model):
    __tablename__ = "subscriptions"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    plan = db.Column(db.String(32), nullable=False, default="free", index=True)
    status = db.Column(db.String(24), nullable=False, default="active", index=True)
    amount_paise = db.Column(db.Integer, nullable=False, default=0)
    currency = db.Column(db.String(8), nullable=False, default="INR")
    provider = db.Column(db.String(32), nullable=False, default="mock")
    provider_customer_id = db.Column(db.String(120), nullable=True)
    provider_subscription_id = db.Column(db.String(120), nullable=True)
    provider_payment_id = db.Column(db.String(120), nullable=True)
    started_at = db.Column(db.DateTime, nullable=False, default=utc_now)
    expires_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utc_now)
    updated_at = db.Column(
        db.DateTime, nullable=False, default=utc_now, onupdate=utc_now
    )

    user = db.relationship("User", back_populates="subscription")

    @property
    def is_premium(self) -> bool:
        if self.plan not in ("premium_monthly", "premium_annual"):
            return False
        if self.status != "active":
            return False
        if self.expires_at and self.expires_at < utc_now():
            return False
        return True

    def to_dict(self) -> dict:
        plan_meta = SUBSCRIPTION_PLANS.get(self.plan, SUBSCRIPTION_PLANS["free"])
        effective_status = self.status
        if (
            self.plan != "free"
            and self.status == "active"
            and self.expires_at
            and self.expires_at < utc_now()
        ):
            effective_status = "expired"
        return {
            "id": self.id,
            "user_id": self.user_id,
            "plan": self.plan,
            "plan_name": plan_meta["name"],
            "status": effective_status,
            "is_premium": self.is_premium,
            "amount_paise": self.amount_paise,
            "currency": self.currency,
            "provider": self.provider,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "expires_at": self.expires_at.isoformat() if self.expires_at else None,
            "features": plan_meta["features"],
        }
