import pytest
from sqlalchemy import select

from app.models import (
    DeliveryStatus,
    Notification,
    NotificationKind,
    NotificationSeverity,
    StudentConfig,
    User,
)
from app.notifications import service as notifications
from app.monitoring.state_machine import NotificationSpec
from app.security import hash_password


@pytest.fixture()
def user(db):
    user = User(password_hash=hash_password("VeryStrongPass123"))
    db.add(user)
    db.flush()
    db.add(StudentConfig(user_id=user.id))
    db.commit()
    return user


def spec(key: str = "result_declared:5:october_2026") -> NotificationSpec:
    return NotificationSpec(
        kind=NotificationKind.RESULT_DECLARED,
        severity=NotificationSeverity.ACTION,
        title="Result declared",
        body="Your result is ready.",
        dedupe_key=key,
        url="/result",
    )


def test_emit_deduplicates_by_key(db, user):
    first = notifications.emit(db, user.id, spec())
    db.commit()
    assert first is not None
    second = notifications.emit(db, user.id, spec())
    db.commit()
    assert second is None

    rows = db.scalars(select(Notification).where(Notification.user_id == user.id)).all()
    assert len(rows) == 1


def test_unread_count_and_mark_read(db, user):
    notifications.emit(db, user.id, spec("a"))
    notifications.emit(db, user.id, spec("b"))
    db.commit()
    assert notifications.unread_count(db, user.id) == 2
    notifications.mark_read(db, user.id)
    db.commit()
    assert notifications.unread_count(db, user.id) == 0


@pytest.mark.asyncio
async def test_delivery_without_channels_is_retained(db, user):
    notification = notifications.emit(db, user.id, spec())
    db.commit()
    status = await notifications.deliver(db, notification)
    db.commit()
    assert status in (DeliveryStatus.PENDING, DeliveryStatus.FAILED)
    assert notification.delivery_attempts == 1
    assert notification.delivered_at is None, "never report delivery without a successful channel"
