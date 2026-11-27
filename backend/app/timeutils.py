"""Timezone helpers.

SQLite returns naive datetimes, PostgreSQL returns aware ones. All comparisons
in the application go through :func:`aware` so behaviour is identical.
"""

from __future__ import annotations

from datetime import datetime, timezone


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def seconds_since(value: datetime | None) -> int:
    moment = aware(value)
    if moment is None:
        return 0
    return max(0, int((utcnow() - moment).total_seconds()))


def is_past(value: datetime | None) -> bool:
    moment = aware(value)
    return moment is not None and moment <= utcnow()
