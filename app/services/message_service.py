"""Polite reminder message templates and WhatsApp click-to-chat URL generator."""

from __future__ import annotations

import re
from datetime import date
from urllib.parse import quote

from app.utils.money import format_currency


def build_reminder_message(
    borrower_name: str,
    outstanding_paise: int,
    due_date: date | str | None = None,
    tone: str = "Friendly",
    currency: str = "INR",
) -> str:
    """Generate a polite repayment reminder message for manual sharing."""
    first_name = (borrower_name or "there").strip().split()[0]
    amount_str = format_currency(outstanding_paise, currency)
    if isinstance(due_date, date):
        due_str = due_date.strftime("%d %B %Y")
    elif due_date:
        due_str = str(due_date)
    else:
        due_str = "the agreed date"

    normalized_tone = (tone or "Friendly").strip()
    if normalized_tone == "Professional":
        return (
            f"Hello {first_name}, this is a polite reminder regarding the outstanding "
            f"balance of {amount_str} due on {due_str}. Kindly let me know once you "
            f"have an update on the repayment. Thank you."
        )
    if normalized_tone == "Firm but polite":
        return (
            f"Hi {first_name}, following up on the pending balance of {amount_str} "
            f"which was expected by {due_str}. Please share a concrete date for "
            f"returning the remaining amount so I can update my records. Thank you."
        )
    return (
        f"Hi {first_name}, just a friendly reminder regarding the remaining "
        f"{amount_str} from the amount I lent you (expected by {due_str}). "
        f"Please let me know when it would be convenient for you to return it. Thank you!"
    )


def sanitize_phone_for_whatsapp(phone: str | None) -> str:
    """Strip non-digits; assume India (+91) for 10-digit local mobile numbers."""
    digits = re.sub(r"\D", "", phone or "")
    if len(digits) == 10:
        return "91" + digits
    return digits


def build_whatsapp_url(message: str, phone: str | None = None) -> str:
    """Build WhatsApp's official click-to-chat URL (no automated sending)."""
    encoded = quote(message or "")
    clean_phone = sanitize_phone_for_whatsapp(phone)
    if clean_phone:
        return f"https://wa.me/{clean_phone}?text={encoded}"
    return f"https://wa.me/?text={encoded}"
