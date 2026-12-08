"""Audit logging service for security and financial events."""

from __future__ import annotations

import json

from flask import has_request_context, request
from flask_login import current_user

from app.extensions import db
from app.models.audit_log import AuditLog


def log_event(
    action: str,
    entity_type: str,
    entity_id: int | None = None,
    details: dict | None = None,
    user_id: int | None = None,
    commit: bool = False,
) -> AuditLog:
    """Record an immutable audit entry for key operations."""
    resolved_user_id = user_id
    if resolved_user_id is None and has_request_context():
        if getattr(current_user, "is_authenticated", False):
            resolved_user_id = current_user.id

    ip_address = None
    if has_request_context():
        forwarded = request.headers.get("X-Forwarded-For", "")
        ip_address = (forwarded.split(",")[0].strip() if forwarded else request.remote_addr)

    entry = AuditLog(
        user_id=resolved_user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        details_json=json.dumps(details or {}),
        ip_address=ip_address,
    )
    db.session.add(entry)
    if commit:
        db.session.commit()
    return entry
