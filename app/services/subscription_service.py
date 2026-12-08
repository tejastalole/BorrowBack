"""Subscription management, usage limits, and premium gating service."""

from __future__ import annotations

import hashlib
import hmac
from datetime import timedelta
from functools import wraps

from flask import current_app, flash, jsonify, redirect, request, url_for
from flask_login import current_user

from app.extensions import db
from app.models.borrower import Borrower
from app.models.loan import Loan
from app.models.subscription import SUBSCRIPTION_PLANS, Subscription
from app.services.audit_service import log_event
from app.utils.dates import utc_now


def ensure_user_subscription(user_id: int) -> Subscription:
    """Return user's subscription, creating a default Free plan if absent."""
    sub = Subscription.query.filter_by(user_id=user_id).first()
    if sub is None:
        sub = Subscription(
            user_id=user_id,
            plan="free",
            status="active",
            amount_paise=0,
            currency="INR",
            provider="mock",
            started_at=utc_now(),
        )
        db.session.add(sub)
        db.session.commit()
    return sub


def is_user_premium(user_id: int) -> bool:
    sub = ensure_user_subscription(user_id)
    return sub.is_premium


def check_borrower_limit(user_id: int) -> tuple[bool, str | None]:
    if is_user_premium(user_id):
        return True, None
    max_borrowers = current_app.config.get("FREE_MAX_BORROWERS", 5)
    count = Borrower.query.filter_by(user_id=user_id).count()
    if count >= max_borrowers:
        return (
            False,
            f"Free plan allows up to {max_borrowers} borrowers. Upgrade to Premium for unlimited borrowers.",
        )
    return True, None


def check_active_loan_limit(user_id: int) -> tuple[bool, str | None]:
    if is_user_premium(user_id):
        return True, None
    max_active = current_app.config.get("FREE_MAX_ACTIVE_LOANS", 5)
    user_loans = Loan.query.filter_by(user_id=user_id).all()
    active_count = sum(1 for loan in user_loans if loan.computed_status != "Fully Paid")
    if active_count >= max_active:
        return (
            False,
            f"Free plan allows up to {max_active} active loans. Upgrade to Premium for unlimited loans.",
        )
    return True, None


def get_usage_summary(user_id: int) -> dict:
    sub = ensure_user_subscription(user_id)
    borrower_count = Borrower.query.filter_by(user_id=user_id).count()
    loans = Loan.query.filter_by(user_id=user_id).all()
    active_loan_count = sum(1 for l in loans if l.computed_status != "Fully Paid")
    max_borrowers = None if sub.is_premium else current_app.config.get("FREE_MAX_BORROWERS", 5)
    max_active_loans = None if sub.is_premium else current_app.config.get("FREE_MAX_ACTIVE_LOANS", 5)
    return {
        "subscription": sub.to_dict(),
        "borrower_count": borrower_count,
        "max_borrowers": max_borrowers,
        "active_loan_count": active_loan_count,
        "max_active_loans": max_active_loans,
    }


def premium_required(func):
    """Decorator enforcing active Premium subscription for gated endpoints/pages."""

    @wraps(func)
    def wrapper(*args, **kwargs):
        if not current_user.is_authenticated:
            if request.path.startswith("/api/"):
                return jsonify({"error": "Authentication required."}), 401
            return redirect(url_for("auth.login_page"))

        if not is_user_premium(current_user.id):
            message = (
                "This feature requires a BorrowBack Premium plan (₹49/month or ₹399/year)."
            )
            if request.path.startswith("/api/") or request.is_json:
                return (
                    jsonify(
                        {
                            "error": message,
                            "upgrade_required": True,
                            "upgrade_url": url_for("subscriptions.billing_page"),
                        }
                    ),
                    403,
                )
            flash(message, "warning")
            return redirect(url_for("subscriptions.billing_page"))

        return func(*args, **kwargs)

    return wrapper


def activate_subscription(
    user_id: int,
    plan_key: str,
    provider: str = "mock",
    provider_payment_id: str | None = None,
    provider_subscription_id: str | None = None,
) -> Subscription:
    """Activate or switch a user's subscription after backend verification."""
    if plan_key not in SUBSCRIPTION_PLANS:
        raise ValueError("Invalid subscription plan selected.")

    plan_meta = SUBSCRIPTION_PLANS[plan_key]
    sub = ensure_user_subscription(user_id)
    now = utc_now()

    sub.plan = plan_key
    sub.status = "active"
    sub.amount_paise = plan_meta["price_paise"]
    sub.currency = "INR"
    sub.provider = provider
    sub.provider_payment_id = provider_payment_id
    sub.provider_subscription_id = provider_subscription_id
    sub.started_at = now
    duration_days = plan_meta["duration_days"]
    sub.expires_at = now + timedelta(days=duration_days) if duration_days else None

    log_event(
        action="subscription.updated",
        entity_type="subscription",
        entity_id=sub.id,
        details={
            "plan": plan_key,
            "provider": provider,
            "amount_paise": sub.amount_paise,
        },
        user_id=user_id,
    )
    db.session.commit()
    return sub


def cancel_subscription(user_id: int) -> Subscription:
    """Cancel premium subscription and revert to Free plan."""
    sub = ensure_user_subscription(user_id)
    sub.plan = "free"
    sub.status = "active"
    sub.amount_paise = 0
    sub.expires_at = None
    log_event(
        action="subscription.downgraded",
        entity_type="subscription",
        entity_id=sub.id,
        details={"plan": "free"},
        user_id=user_id,
    )
    db.session.commit()
    return sub


def verify_razorpay_signature(raw_body: bytes, signature: str, secret: str) -> bool:
    """Verify Razorpay webhook HMAC-SHA256 signature safely."""
    if not secret or not signature:
        return False
    expected = hmac.new(
        secret.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, signature)
