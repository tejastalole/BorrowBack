"""Blueprint registration package."""

from app.routes.auth import auth_bp
from app.routes.borrowers import borrowers_bp
from app.routes.confirmations import confirmations_bp
from app.routes.dashboard import dashboard_bp
from app.routes.loans import loans_bp
from app.routes.reminders import reminders_bp
from app.routes.repayments import repayments_bp
from app.routes.reports import reports_bp
from app.routes.subscriptions import subscriptions_bp

ALL_BLUEPRINTS = (
    auth_bp,
    dashboard_bp,
    borrowers_bp,
    loans_bp,
    repayments_bp,
    confirmations_bp,
    reminders_bp,
    reports_bp,
    subscriptions_bp,
)
