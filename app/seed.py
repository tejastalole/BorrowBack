"""Optional development-only demo data seeder."""

from __future__ import annotations

from datetime import date, timedelta

from app.extensions import db
from app.models.borrower import Borrower
from app.models.loan import Loan
from app.models.reminder import Reminder
from app.models.repayment import Repayment
from app.models.user import User
from app.services.confirmation_service import generate_confirmation_link
from app.services.message_service import build_reminder_message
from app.services.subscription_service import activate_subscription, ensure_user_subscription


def seed_demo_data() -> tuple[str, str]:
    """Create a sample developer test user with realistic lending records."""
    demo_email = "demo@borrowback.local"
    demo_password = "DemoPassword123"

    user = User.query.filter_by(email=demo_email).first()
    if user:
        return demo_email, demo_password

    user = User(
        full_name="Aarav Mehta",
        email=demo_email,
        preferred_currency="INR",
        theme_preference="light",
    )
    user.set_password(demo_password)
    db.session.add(user)
    db.session.flush()

    ensure_user_subscription(user.id)
    activate_subscription(user.id, "premium_monthly", provider="mock", provider_payment_id="mock_demo_seed")

    today = date.today()
    borrowers = [
        Borrower(
            user_id=user.id,
            full_name="Rahul Sharma",
            phone="9876543210",
            email="rahul@example.com",
            address="Indiranagar, Bengaluru",
            notes="College friend and former roommate.",
        ),
        Borrower(
            user_id=user.id,
            full_name="Priya Nair",
            phone="9820112233",
            email="priya@example.com",
            notes="Colleague from design team.",
        ),
        Borrower(
            user_id=user.id,
            full_name="Vikram Joshi",
            phone="9811223344",
            notes="Sibling — travel booking split.",
        ),
    ]
    db.session.add_all(borrowers)
    db.session.flush()

    loan1 = Loan(
        user_id=user.id,
        borrower_id=borrowers[0].id,
        principal_paise=1000000,  # ₹10,000
        currency="INR",
        loan_date=today - timedelta(days=25),
        expected_repayment_date=today + timedelta(days=5),
        description="Apartment security deposit help",
        category="Personal",
        payment_method="UPI",
        transaction_reference="UPI-40928172",
        notes="Agreed to repay in 2-3 parts.",
    )
    loan2 = Loan(
        user_id=user.id,
        borrower_id=borrowers[1].id,
        principal_paise=800000,  # ₹8,000
        currency="INR",
        loan_date=today - timedelta(days=40),
        expected_repayment_date=today - timedelta(days=5),
        description="Emergency medical bill",
        category="Emergency",
        payment_method="Bank transfer",
        transaction_reference="NEFT-883712",
    )
    loan3 = Loan(
        user_id=user.id,
        borrower_id=borrowers[2].id,
        principal_paise=700000,  # ₹7,000
        currency="INR",
        loan_date=today - timedelta(days=60),
        expected_repayment_date=today - timedelta(days=10),
        description="Goa flight ticket share",
        category="Travel",
        payment_method="UPI",
    )
    db.session.add_all([loan1, loan2, loan3])
    db.session.flush()

    db.session.add_all(
        [
            Repayment(
                loan_id=loan1.id,
                user_id=user.id,
                amount_paise=600000,
                repayment_date=today - timedelta(days=10),
                payment_method="UPI",
                notes="First partial transfer",
            ),
            Repayment(
                loan_id=loan3.id,
                user_id=user.id,
                amount_paise=700000,
                repayment_date=today - timedelta(days=12),
                payment_method="UPI",
                notes="Settled in full",
            ),
        ]
    )
    db.session.flush()
    db.session.expire_all()

    for l in [loan1, loan2, loan3]:
        l.sync_status()

    reminder = Reminder(
        user_id=user.id,
        loan_id=loan1.id,
        reminder_date=today + timedelta(days=2),
        tone="Friendly",
        message_text=build_reminder_message(
            borrowers[0].full_name,
            loan1.outstanding_paise,
            loan1.expected_repayment_date,
            "Friendly",
        ),
        status="Scheduled",
    )
    db.session.add(reminder)
    generate_confirmation_link(user.id, loan1)
    db.session.commit()
    return demo_email, demo_password
