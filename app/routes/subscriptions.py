"""Subscription, billing, mock checkout, and verified webhook routes."""

from __future__ import annotations

import secrets

from flask import Blueprint, current_app, jsonify, render_template, request
from flask_login import current_user, login_required

from app.extensions import csrf, db
from app.models.subscription import SUBSCRIPTION_PLANS
from app.models.user import User
from app.services.subscription_service import (
    activate_subscription,
    cancel_subscription,
    get_usage_summary,
    verify_razorpay_signature,
)
from app.utils.validators import clean_str, get_request_data

subscriptions_bp = Blueprint("subscriptions", __name__)


@subscriptions_bp.route("/billing")
@login_required
def billing_page():
    usage = get_usage_summary(current_user.id)
    return render_template(
        "subscriptions/index.html",
        usage=usage,
        plans=SUBSCRIPTION_PLANS,
        payment_mode=current_app.config.get("PAYMENT_MODE", "mock"),
    )


@subscriptions_bp.route("/api/subscription", methods=["GET"])
@login_required
def api_get_subscription():
    usage = get_usage_summary(current_user.id)
    usage["plans"] = SUBSCRIPTION_PLANS
    usage["payment_mode"] = current_app.config.get("PAYMENT_MODE", "mock")
    return jsonify(usage)


@subscriptions_bp.route("/api/subscription/checkout", methods=["POST"])
@login_required
def api_checkout_subscription():
    data = get_request_data()
    plan_key = clean_str(data.get("plan"), 32)
    if plan_key not in ("premium_monthly", "premium_annual"):
        return jsonify({"error": "Select a valid Premium plan."}), 400

    payment_mode = current_app.config.get("PAYMENT_MODE", "mock").lower()
    if payment_mode == "mock":
        # Local MVP testing flow: server-side simulated verified payment
        mock_payment_id = f"mock_pay_{secrets.token_hex(8)}"
        sub = activate_subscription(
            user_id=current_user.id,
            plan_key=plan_key,
            provider="mock",
            provider_payment_id=mock_payment_id,
        )
        return jsonify(
            {
                "message": f"{SUBSCRIPTION_PLANS[plan_key]['name']} activated (mock test mode).",
                "subscription": sub.to_dict(),
                "mode": "mock",
            }
        )

    # Real gateway mode: never mark active from frontend input alone;
    # create an order/session ID and wait for verified webhook confirmation.
    plan_meta = SUBSCRIPTION_PLANS[plan_key]
    order_ref = f"order_{secrets.token_hex(8)}"
    return (
        jsonify(
            {
                "message": "Checkout order initialized. Complete payment and await webhook verification.",
                "mode": "razorpay",
                "order": {
                    "reference": order_ref,
                    "amount_paise": plan_meta["price_paise"],
                    "currency": "INR",
                    "plan": plan_key,
                    "razorpay_key_id": current_app.config.get("RAZORPAY_KEY_ID", ""),
                },
            }
        ),
        202,
    )


@subscriptions_bp.route("/api/subscription/cancel", methods=["POST"])
@login_required
def api_cancel_subscription():
    sub = cancel_subscription(current_user.id)
    return jsonify(
        {
            "message": "Subscription reverted to the Free plan.",
            "subscription": sub.to_dict(),
        }
    )


@subscriptions_bp.route("/api/subscription/webhook", methods=["POST"])
@csrf.exempt
def api_subscription_webhook():
    """Verify payment provider webhook signature before activating any paid plan."""
    secret = current_app.config.get("RAZORPAY_WEBHOOK_SECRET", "")
    signature = request.headers.get("X-Razorpay-Signature", "")
    raw_body = request.get_data()

    if not secret or not verify_razorpay_signature(raw_body, signature, secret):
        return jsonify({"error": "Invalid webhook signature."}), 401

    payload = request.get_json(silent=True) or {}
    event_type = payload.get("event", "")
    if event_type not in ("payment.captured", "subscription.activated"):
        return jsonify({"status": "ignored"}), 200

    notes = (
        payload.get("payload", {})
        .get("payment", {})
        .get("entity", {})
        .get("notes", {})
    )
    user_id = notes.get("user_id")
    plan_key = notes.get("plan")
    payment_id = (
        payload.get("payload", {}).get("payment", {}).get("entity", {}).get("id")
    )
    if not user_id or plan_key not in ("premium_monthly", "premium_annual"):
        return jsonify({"error": "Missing verified subscription metadata."}), 400

    user = db.session.get(User, int(user_id))
    if not user:
        return jsonify({"error": "User not found."}), 404

    sub = activate_subscription(
        user_id=user.id,
        plan_key=plan_key,
        provider="razorpay",
        provider_payment_id=payment_id,
    )
    return jsonify({"status": "verified", "subscription": sub.to_dict()}), 200
