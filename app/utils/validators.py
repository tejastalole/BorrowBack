"""Input validation and sanitization helpers."""

from __future__ import annotations

import re

from flask import request

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
PHONE_RE = re.compile(r"^[+\d][\d\s\-()]{5,24}$")


def clean_str(value: object, max_len: int | None = None) -> str:
    """Convert to stripped string, optionally enforcing max length."""
    if value is None:
        return ""
    text = str(value).strip()
    if max_len is not None and len(text) > max_len:
        return text[:max_len]
    return text


def validate_email(email: str) -> str:
    cleaned = clean_str(email, 255).lower()
    if not cleaned or not EMAIL_RE.match(cleaned):
        raise ValueError("Please enter a valid email address.")
    return cleaned


def validate_optional_email(email: str | None) -> str:
    cleaned = clean_str(email, 255).lower()
    if not cleaned:
        return ""
    if not EMAIL_RE.match(cleaned):
        raise ValueError("Please enter a valid email address.")
    return cleaned


def validate_optional_phone(phone: str | None) -> str:
    cleaned = clean_str(phone, 32)
    if not cleaned:
        return ""
    if not PHONE_RE.match(cleaned):
        raise ValueError("Please enter a valid phone number.")
    return cleaned


def validate_password_strength(password: str) -> None:
    if not password or len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    if len(password) > 128:
        raise ValueError("Password must be 128 characters or fewer.")
    if not any(ch.isalpha() for ch in password) or not any(
        ch.isdigit() for ch in password
    ):
        raise ValueError(
            "Password must contain at least one letter and one number."
        )


def get_request_data() -> dict:
    """Safely extract JSON or form data as a dictionary."""
    if request.is_json:
        payload = request.get_json(silent=True)
        return payload if isinstance(payload, dict) else {}
    return request.form.to_dict()


def sanitize_csv_cell(value: object) -> str:
    """Neutralize formula injection in spreadsheet cells."""
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text
