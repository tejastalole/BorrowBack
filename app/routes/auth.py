"""Authentication, profile, password reset, data export, and account deletion routes."""

from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta

from flask import (
    Blueprint,
    Response,
    current_app,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_login import current_user, login_required, login_user, logout_user

from app.extensions import db
from app.models.borrower import Borrower
from app.models.loan import Loan
from app.models.user import User
from app.services.audit_service import log_event
from app.services.subscription_service import ensure_user_subscription, get_usage_summary
from app.utils.dates import utc_now
from app.utils.rate_limit import rate_limit
from app.utils.validators import (
    clean_str,
    get_request_data,
    validate_email,
    validate_password_strength,
)

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/")
def index():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.dashboard_page"))
    return render_template("public/landing.html")


@auth_bp.route("/register", methods=["GET", "POST"])
def register_page():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.dashboard_page"))
    if request.method == "POST":
        data = get_request_data()
        try:
            user = _register_user_from_data(data)
            login_user(user, remember=False)
            session.permanent = True
            flash("Welcome to BorrowBack! Your account is ready.", "success")
            return redirect(url_for("dashboard.dashboard_page"))
        except ValueError as exc:
            flash(str(exc), "danger")
    return render_template("auth/register.html")


@auth_bp.route("/login", methods=["GET", "POST"])
def login_page():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.dashboard_page"))
    if request.method == "POST":
        data = get_request_data()
        try:
            user = _authenticate_user_from_data(data)
            remember = str(data.get("remember", "")).lower() in ("1", "true", "on", "yes")
            login_user(user, remember=remember)
            session.permanent = True
            next_url = request.args.get("next")
            if next_url and next_url.startswith("/") and not next_url.startswith("//"):
                return redirect(next_url)
            return redirect(url_for("dashboard.dashboard_page"))
        except ValueError as exc:
            flash(str(exc), "danger")
    return render_template("auth/login.html")


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout_page():
    log_event("auth.logout", "user", current_user.id, user_id=current_user.id, commit=True)
    logout_user()
    flash("You have been signed out.", "info")
    return redirect(url_for("auth.login_page"))


@auth_bp.route("/forgot-password", methods=["GET", "POST"])
def forgot_password_page():
    reset_preview_url = None
    if request.method == "POST":
        data = get_request_data()
        try:
            email = validate_email(data.get("email", ""))
            user = User.query.filter_by(email=email).first()
            if user:
                raw_token = secrets.token_urlsafe(32)
                user.reset_token_hash = hashlib.sha256(
                    raw_token.encode("utf-8")
                ).hexdigest()
                user.reset_token_expires_at = utc_now() + timedelta(minutes=30)
                log_event(
                    "auth.password_reset_requested",
                    "user",
                    user.id,
                    user_id=user.id,
                )
                db.session.commit()
                if current_app.debug or current_app.testing:
                    reset_preview_url = url_for(
                        "auth.reset_password_page", token=raw_token, _external=True
                    )
            flash(
                "If an account exists for that email, password reset instructions have been prepared.",
                "info",
            )
        except ValueError as exc:
            flash(str(exc), "danger")
    return render_template(
        "auth/forgot_password.html", reset_preview_url=reset_preview_url
    )


@auth_bp.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password_page(token: str):
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    user = User.query.filter_by(reset_token_hash=token_hash).first()
    valid = bool(
        user
        and user.reset_token_expires_at
        and user.reset_token_expires_at >= utc_now()
    )
    if request.method == "POST":
        if not valid:
            flash("This password reset link is invalid or has expired.", "danger")
            return redirect(url_for("auth.forgot_password_page"))
        data = get_request_data()
        password = data.get("password", "")
        confirm = data.get("confirm_password", "")
        try:
            validate_password_strength(password)
            if password != confirm:
                raise ValueError("Passwords do not match.")
            user.set_password(password)
            user.reset_token_hash = None
            user.reset_token_expires_at = None
            log_event("auth.password_reset_completed", "user", user.id, user_id=user.id)
            db.session.commit()
            flash("Password updated! Please sign in with your new password.", "success")
            return redirect(url_for("auth.login_page"))
        except ValueError as exc:
            flash(str(exc), "danger")
    return render_template("auth/reset_password.html", token=token, valid=valid)


@auth_bp.route("/settings")
@login_required
def settings_page():
    usage = get_usage_summary(current_user.id)
    return render_template("settings/index.html", usage=usage)


# --- REST API Endpoints ---


def _register_user_from_data(data: dict) -> User:
    full_name = clean_str(data.get("full_name"), 120)
    if len(full_name) < 2:
        raise ValueError("Full name must be at least 2 characters.")

    email = validate_email(data.get("email", ""))
    password = data.get("password") or ""
    confirm_password = data.get("confirm_password") or ""

    validate_password_strength(password)
    if password != confirm_password:
        raise ValueError("Password confirmation does not match.")

    if User.query.filter_by(email=email).first():
        raise ValueError("An account with this email already exists.")

    user = User(
        full_name=full_name,
        email=email,
        preferred_currency="INR",
        theme_preference="light",
    )
    user.set_password(password)
    db.session.add(user)
    db.session.flush()

    ensure_user_subscription(user.id)
    log_event(
        action="auth.registered",
        entity_type="user",
        entity_id=user.id,
        details={"email": email},
        user_id=user.id,
    )
    db.session.commit()
    return user


def _authenticate_user_from_data(data: dict) -> User:
    email = validate_email(data.get("email", ""))
    password = data.get("password") or ""
    if not password:
        raise ValueError("Password is required.")

    user = User.query.filter_by(email=email).first()
    if not user or not user.check_password(password):
        raise ValueError("Invalid email or password.")
    if not user.is_active:
        raise ValueError("This account is inactive.")

    log_event(
        action="auth.login",
        entity_type="user",
        entity_id=user.id,
        user_id=user.id,
        commit=True,
    )
    return user


@auth_bp.route("/api/auth/register", methods=["POST"])
@rate_limit(max_requests=20, window_seconds=60, key_prefix="register")
def api_register():
    data = get_request_data()
    try:
        user = _register_user_from_data(data)
    except ValueError as exc:
        status_code = 409 if "already exists" in str(exc).lower() else 400
        return jsonify({"error": str(exc)}), status_code

    login_user(user)
    session.permanent = True
    return jsonify({"message": "Registration successful.", "user": user.to_dict()}), 201


@auth_bp.route("/api/auth/login", methods=["POST"])
@rate_limit(max_requests=25, window_seconds=60, key_prefix="login")
def api_login():
    data = get_request_data()
    try:
        user = _authenticate_user_from_data(data)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 401

    remember = str(data.get("remember", "")).lower() in ("1", "true", "on", "yes")
    login_user(user, remember=remember)
    session.permanent = True
    return jsonify({"message": "Login successful.", "user": user.to_dict()}), 200


@auth_bp.route("/api/auth/logout", methods=["POST"])
@login_required
def api_logout():
    log_event("auth.logout", "user", current_user.id, user_id=current_user.id, commit=True)
    logout_user()
    return jsonify({"message": "Logged out successfully."}), 200


@auth_bp.route("/api/auth/me", methods=["GET"])
@login_required
def api_me():
    return jsonify(
        {
            "user": current_user.to_dict(),
            "usage": get_usage_summary(current_user.id),
        }
    )


@auth_bp.route("/api/auth/profile", methods=["PUT"])
@login_required
def api_update_profile():
    data = get_request_data()
    full_name = clean_str(data.get("full_name"), 120)
    if len(full_name) < 2:
        return jsonify({"error": "Full name must be at least 2 characters."}), 400

    currency = clean_str(data.get("preferred_currency") or "INR", 8).upper()
    if currency not in ("INR", "USD", "EUR", "GBP"):
        return jsonify({"error": "Unsupported currency."}), 400

    theme = clean_str(data.get("theme_preference") or "light", 16).lower()
    if theme not in ("light", "dark"):
        theme = "light"

    current_user.full_name = full_name
    current_user.preferred_currency = currency
    current_user.theme_preference = theme
    log_event(
        "auth.profile_updated",
        "user",
        current_user.id,
        details={"preferred_currency": currency, "theme_preference": theme},
        user_id=current_user.id,
    )
    db.session.commit()
    return jsonify({"message": "Profile updated.", "user": current_user.to_dict()})


@auth_bp.route("/api/auth/change-password", methods=["POST"])
@login_required
def api_change_password():
    data = get_request_data()
    current_pw = data.get("current_password") or ""
    new_pw = data.get("new_password") or ""
    confirm_pw = data.get("confirm_password") or ""

    if not current_user.check_password(current_pw):
        return jsonify({"error": "Current password is incorrect."}), 400
    try:
        validate_password_strength(new_pw)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    if new_pw != confirm_pw:
        return jsonify({"error": "New passwords do not match."}), 400

    current_user.set_password(new_pw)
    log_event("auth.password_changed", "user", current_user.id, user_id=current_user.id)
    db.session.commit()
    return jsonify({"message": "Password changed successfully."})


@auth_bp.route("/api/auth/forgot-password", methods=["POST"])
@rate_limit(max_requests=10, window_seconds=60, key_prefix="forgot")
def api_forgot_password():
    data = get_request_data()
    try:
        email = validate_email(data.get("email", ""))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    user = User.query.filter_by(email=email).first()
    payload = {
        "message": "If an account exists for that email, a reset link has been generated."
    }
    if user:
        raw_token = secrets.token_urlsafe(32)
        user.reset_token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        user.reset_token_expires_at = utc_now() + timedelta(minutes=30)
        log_event("auth.password_reset_requested", "user", user.id, user_id=user.id)
        db.session.commit()
        if current_app.debug or current_app.testing:
            payload["dev_reset_token"] = raw_token
            payload["dev_reset_url"] = url_for(
                "auth.reset_password_page", token=raw_token, _external=True
            )
    return jsonify(payload)


@auth_bp.route("/api/auth/export-data", methods=["GET"])
@login_required
def api_export_data():
    """Export all user-owned records as JSON for portability and privacy."""
    borrowers = Borrower.query.filter_by(user_id=current_user.id).all()
    loans = Loan.query.filter_by(user_id=current_user.id).all()
    data = {
        "exported_at": utc_now().isoformat() + "Z",
        "user": current_user.to_dict(),
        "borrowers": [b.to_dict(include_summary=False) for b in borrowers],
        "loans": [l.to_dict(include_repayments=True) for l in loans],
    }
    import json

    return Response(
        json.dumps(data, indent=2),
        mimetype="application/json",
        headers={
            "Content-Disposition": "attachment; filename=borrowback-account-export.json"
        },
    )


@auth_bp.route("/api/auth/delete-account", methods=["POST"])
@login_required
def api_delete_account():
    data = get_request_data()
    password = data.get("password") or ""
    if not current_user.check_password(password):
        return jsonify({"error": "Password confirmation failed."}), 400

    user = current_user._get_current_object()
    user_id = user.id
    logout_user()
    db.session.delete(user)
    db.session.commit()
    return jsonify({"message": "Your account and all associated data have been deleted.", "deleted_user_id": user_id})
