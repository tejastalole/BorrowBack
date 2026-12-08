"""Dashboard views and live analytics API endpoints."""

from __future__ import annotations

from flask import Blueprint, jsonify, render_template
from flask_login import current_user, login_required

from app.models.borrower import Borrower
from app.models.loan import LOAN_CATEGORIES, PAYMENT_METHODS
from app.services.loan_service import get_dashboard_stats
from app.services.reminder_service import get_upcoming_and_overdue_alerts
from app.services.subscription_service import get_usage_summary

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.route("/dashboard")
@login_required
def dashboard_page():
    stats = get_dashboard_stats(
        current_user.id, currency=current_user.preferred_currency
    )
    alerts = get_upcoming_and_overdue_alerts(current_user.id)
    usage = get_usage_summary(current_user.id)
    borrowers = (
        Borrower.query.filter_by(user_id=current_user.id)
        .order_by(Borrower.full_name.asc())
        .all()
    )
    return render_template(
        "dashboard/index.html",
        stats=stats,
        alerts=alerts,
        usage=usage,
        borrowers=borrowers,
        categories=LOAN_CATEGORIES,
        payment_methods=PAYMENT_METHODS,
    )


@dashboard_bp.route("/api/dashboard/stats", methods=["GET"])
@login_required
def api_dashboard_stats():
    stats = get_dashboard_stats(
        current_user.id, currency=current_user.preferred_currency
    )
    return jsonify(stats)


@dashboard_bp.route("/api/dashboard/recent-loans", methods=["GET"])
@login_required
def api_recent_loans():
    stats = get_dashboard_stats(
        current_user.id, currency=current_user.preferred_currency
    )
    return jsonify({"loans": stats["recent_loans"]})


@dashboard_bp.route("/api/dashboard/upcoming-reminders", methods=["GET"])
@login_required
def api_upcoming_reminders():
    alerts = get_upcoming_and_overdue_alerts(current_user.id)
    return jsonify(alerts)
