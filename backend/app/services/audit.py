"""Append-only audit trail. Never stores credentials or identifiers in the clear."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.models import AuditEvent
from app.security import hash_ip


def record(
    db: Session,
    event: str,
    *,
    user_id: str | None = None,
    actor: str = "system",
    ip: str | None = None,
    detail: dict[str, Any] | None = None,
) -> AuditEvent:
    entry = AuditEvent(
        user_id=user_id,
        event=event[:80],
        actor=actor[:40],
        ip_hash=hash_ip(ip),
        detail=_sanitise(detail) if detail else None,
    )
    db.add(entry)
    return entry


_SENSITIVE_KEYS = {"prn", "seat", "seatno", "otp", "password", "token", "endpoint", "auth", "p256dh"}


def _sanitise(detail: dict[str, Any]) -> dict[str, Any]:
    clean: dict[str, Any] = {}
    for key, value in detail.items():
        if key.lower() in _SENSITIVE_KEYS:
            clean[key] = "[redacted]"
        elif isinstance(value, (str, int, float, bool)) or value is None:
            clean[key] = value if not isinstance(value, str) else value[:200]
        elif isinstance(value, dict):
            clean[key] = _sanitise(value)
        elif isinstance(value, list):
            clean[key] = [str(v)[:80] for v in value[:10]]
    return clean
