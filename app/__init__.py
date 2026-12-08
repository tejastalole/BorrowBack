"""Flask application factory for BorrowBack."""

from __future__ import annotations

import os
from datetime import date

import click
from flask import Flask, jsonify, redirect, render_template, request, url_for
from flask_login import current_user
from flask_wtf.csrf import CSRFError
from sqlalchemy import event
from sqlalchemy.engine import Engine

from app.config import CONFIG_MAP, INSTANCE_DIR
from app.extensions import csrf, db, login_manager
from app.models.user import User
from app.routes import ALL_BLUEPRINTS
from app.services.subscription_service import is_user_premium
from app.utils.money import format_currency


@event.listens_for(Engine, "connect")
def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record):
    """Enforce SQLite foreign key constraints on every connection."""
    module_name = type(dbapi_connection).__module__
    if "sqlite3" in module_name:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def create_app(config_name: str | None = None) -> Flask:
    app = Flask(
        __name__,
        instance_path=str(INSTANCE_DIR),
        instance_relative_config=True,
    )
    os.makedirs(app.instance_path, exist_ok=True)

    resolved_env = (
        config_name or os.environ.get("FLASK_ENV") or "development"
    ).lower()
    config_cls = CONFIG_MAP.get(resolved_env, CONFIG_MAP["development"])
    app.config.from_object(config_cls)

    db.init_app(app)
    csrf.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = "auth.login_page"
    login_manager.login_message = "Please sign in to access BorrowBack."
    login_manager.login_message_category = "warning"

    @login_manager.user_loader
    def load_user(user_id: str) -> User | None:
        if not user_id or not user_id.isdigit():
            return None
        return db.session.get(User, int(user_id))

    @login_manager.unauthorized_handler
    def handle_unauthorized():
        if request.path.startswith("/api/") or request.is_json:
            return jsonify({"error": "Authentication required."}), 401
        return redirect(url_for("auth.login_page", next=request.path))

    for bp in ALL_BLUEPRINTS:
        app.register_blueprint(bp)

    @app.context_processor
    def inject_template_helpers():
        is_premium = False
        if getattr(current_user, "is_authenticated", False):
            is_premium = is_user_premium(current_user.id)
        return {
            "format_currency": format_currency,
            "current_year": date.today().year,
            "today_iso": date.today().isoformat(),
            "is_premium_user": is_premium,
        }

    @app.after_request
    def apply_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault(
            "Referrer-Policy", "strict-origin-when-cross-origin"
        )
        return response

    @app.errorhandler(CSRFError)
    def handle_csrf_error(exc: CSRFError):
        if request.path.startswith("/api/") or request.is_json:
            return jsonify({"error": f"CSRF validation failed: {exc.description}"}), 400
        return render_template("public/error.html", code=400, message="Session security token expired. Please go back, refresh, and try again."), 400

    @app.errorhandler(404)
    def handle_404(_exc):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Resource not found."}), 404
        return render_template("public/error.html", code=404, message="The requested page could not be found."), 404

    @app.errorhandler(500)
    def handle_500(_exc):
        db.session.rollback()
        if request.path.startswith("/api/"):
            return jsonify({"error": "An unexpected server error occurred."}), 500
        return render_template("public/error.html", code=500, message="Something went wrong on our end. Please try again."), 500

    @app.cli.command("init-db")
    def init_db_command():
        """Create all database tables."""
        with app.app_context():
            db.create_all()
        click.echo("Initialized SQLite database tables.")

    @app.cli.command("seed-demo")
    def seed_demo_command():
        """Seed sample borrowers, loans, repayments, and reminders for development."""
        from app.seed import seed_demo_data

        with app.app_context():
            db.create_all()
            email, password = seed_demo_data()
        click.echo(f"Demo data seeded. Login with {email} / {password}")

    with app.app_context():
        db.create_all()

    return app
