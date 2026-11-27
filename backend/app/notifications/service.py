"""Notification engine: creation, deduplication, delivery and retry."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.logging_conf import get_logger
from app.models import (
    DeliveryStatus,
    DeviceSubscription,
    Notification,
    StudentConfig,
    User,
    utcnow,
)
from app.notifications.email import email_configured, send_email
from app.notifications.webpush import push_configured, send_push

from app.monitoring import state_machine

logger = get_logger(__name__)


def emit(db: Session, user_id: str, spec: state_machine.NotificationSpec) -> Notification | None:
    """Persist a notification once per dedupe key.

    Returns the created notification, or ``None`` when an equivalent one already
    exists. The database unique constraint is the authority, so concurrent
    checks cannot double-notify.
    """
    existing = db.scalar(
        select(Notification).where(
            Notification.user_id == user_id, Notification.dedupe_key == spec.dedupe_key
        )
    )
    if existing is not None:
        return None
    notification = Notification(
        user_id=user_id,
        kind=spec.kind,
        severity=spec.severity,
        title=spec.title,
        body=spec.body,
        dedupe_key=spec.dedupe_key,
        url=spec.url,
        payload=spec.payload or None,
        delivery_status=DeliveryStatus.PENDING,
    )
    try:
        with db.begin_nested():
            db.add(notification)
            db.flush()
    except IntegrityError:
        return None
    return notification


def _subscription_payload(sub: DeviceSubscription) -> dict:
    return {"endpoint": sub.endpoint, "keys": {"p256dh": sub.p256dh, "auth": sub.auth}}


async def deliver(db: Session, notification: Notification) -> DeliveryStatus:
    """Attempt delivery over every configured channel, recording the outcome."""
    user = db.get(User, notification.user_id)
    if user is None:
        notification.delivery_status = DeliveryStatus.SKIPPED
        return DeliveryStatus.SKIPPED

    any_success = False
    errors: list[str] = []

    subscriptions = db.scalars(
        select(DeviceSubscription).where(
            DeviceSubscription.user_id == user.id, DeviceSubscription.revoked_at.is_(None)
        )
    ).all()

    push_payload = {
        "title": notification.title,
        "body": notification.body,
        "url": notification.url or "/dashboard",
        "tag": notification.dedupe_key,
        "kind": notification.kind.value,
    }

    if subscriptions and push_configured():
        for sub in subscriptions:
            result = await send_push(_subscription_payload(sub), push_payload)
            if result.ok:
                any_success = True
                sub.last_seen_at = utcnow()
            elif result.expired:
                sub.revoked_at = utcnow()
                errors.append("push_subscription_expired")
            else:
                errors.append(result.error or "push_failed")
    elif subscriptions and not push_configured():
        errors.append("push_not_configured")

    config = db.scalar(select(StudentConfig).where(StudentConfig.user_id == user.id))
    if config is not None and config.email_enabled and config.email_ciphertext and email_configured():
        from app.security import get_cipher

        try:
            address = get_cipher().decrypt(config.email_ciphertext)
        except ValueError:
            address = None
        if address:
            result = await send_email(address, f"SIU Result Monitor — {notification.title}", notification.body)
            if result.ok:
                any_success = True
            else:
                errors.append(result.error or "email_failed")

    notification.delivery_attempts += 1
    if any_success:
        notification.delivery_status = DeliveryStatus.SENT
        notification.delivered_at = utcnow()
        notification.last_delivery_error = None
    else:
        exhausted = notification.delivery_attempts >= settings.notification_max_attempts
        notification.delivery_status = DeliveryStatus.FAILED if exhausted else DeliveryStatus.PENDING
        notification.last_delivery_error = ", ".join(errors)[:250] or "no_channel"

    db.flush()
    return notification.delivery_status


async def deliver_pending(db: Session, limit: int = 20) -> int:
    """Retry notifications that have not yet been delivered."""
    pending = db.scalars(
        select(Notification)
        .where(Notification.delivery_status == DeliveryStatus.PENDING)
        .order_by(Notification.created_at.asc())
        .limit(limit)
    ).all()
    delivered = 0
    for notification in pending:
        status = await deliver(db, notification)
        if status is DeliveryStatus.SENT:
            delivered += 1
    if pending:
        db.commit()
    return delivered


def mark_read(db: Session, user_id: str, notification_id: str | None = None) -> int:
    stmt = select(Notification).where(
        Notification.user_id == user_id, Notification.read_at.is_(None)
    )
    if notification_id:
        stmt = stmt.where(Notification.id == notification_id)
    items = db.scalars(stmt).all()
    now = utcnow()
    for item in items:
        item.read_at = now
    db.flush()
    return len(items)


def unread_count(db: Session, user_id: str) -> int:
    from sqlalchemy import func

    return int(
        db.scalar(
            select(func.count(Notification.id)).where(
                Notification.user_id == user_id, Notification.read_at.is_(None)
            )
        )
        or 0
    )


def prune_old(db: Session, days: int = 180) -> int:
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    old = db.scalars(
        select(Notification).where(Notification.created_at < cutoff)
    ).all()
    for item in old:
        db.delete(item)
    return len(old)
