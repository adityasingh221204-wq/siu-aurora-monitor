"""Notification history, read state and device subscription management."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select

from app.api import serializers
from app.api.deps import CurrentUser, DbSession, client_ip, enforce_rate_limit, require_csrf
from app.api.schemas import PushSubscriptionRequest, ReadRequest, UnsubscribeRequest
from app.config import settings
from app.models import DeviceSubscription, Notification, utcnow
from app.notifications import service as notifications
from app.notifications.webpush import push_configured, send_push
from app.services import audit

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


@router.get("")
def list_notifications(user: CurrentUser, db: DbSession, limit: int = 50) -> dict:
    limit = max(1, min(limit, 100))
    items = db.scalars(
        select(Notification)
        .where(Notification.user_id == user.id)
        .order_by(Notification.created_at.desc())
        .limit(limit)
    ).all()
    return {
        "notifications": [serializers.notification_public(n) for n in items],
        "unread": notifications.unread_count(db, user.id),
    }


@router.post("/read", dependencies=[Depends(require_csrf)])
def mark_read(payload: ReadRequest, user: CurrentUser, db: DbSession) -> dict:
    updated = notifications.mark_read(db, user.id, payload.notification_id)
    db.commit()
    return {"updated": updated, "unread": notifications.unread_count(db, user.id)}


@router.get("/push/config")
def push_config(user: CurrentUser) -> dict:
    return {
        "enabled": push_configured(),
        "public_key": settings.vapid_public_key or None,
    }


@router.post("/push/subscribe", dependencies=[Depends(require_csrf)], status_code=status.HTTP_201_CREATED)
def subscribe(payload: PushSubscriptionRequest, request: Request, user: CurrentUser, db: DbSession) -> dict:
    enforce_rate_limit(request, "push_subscribe", 20)
    if not push_configured():
        raise HTTPException(
            status_code=503,
            detail="Push notifications are not configured on the server (VAPID keys missing).",
        )
    existing = db.scalar(select(DeviceSubscription).where(DeviceSubscription.endpoint == payload.endpoint))
    if existing is not None:
        existing.user_id = user.id
        existing.p256dh = payload.keys["p256dh"]
        existing.auth = payload.keys["auth"]
        existing.user_agent = (payload.user_agent or existing.user_agent or "")[:255] or None
        existing.label = (payload.label or existing.label or "")[:80] or None
        existing.revoked_at = None
        existing.last_seen_at = utcnow()
    else:
        db.add(
            DeviceSubscription(
                user_id=user.id,
                endpoint=payload.endpoint,
                p256dh=payload.keys["p256dh"],
                auth=payload.keys["auth"],
                user_agent=(payload.user_agent or "")[:255] or None,
                label=(payload.label or "")[:80] or None,
                last_seen_at=utcnow(),
            )
        )
    audit.record(db, "push_subscribed", user_id=user.id, actor="owner", ip=client_ip(request),
                 detail={"label": payload.label})
    db.commit()
    return {"ok": True, "devices": _device_count(db, user.id)}


@router.post("/push/unsubscribe", dependencies=[Depends(require_csrf)])
def unsubscribe(payload: UnsubscribeRequest, request: Request, user: CurrentUser, db: DbSession) -> dict:
    existing = db.scalar(select(DeviceSubscription).where(DeviceSubscription.endpoint == payload.endpoint))
    if existing is not None and existing.user_id == user.id:
        existing.revoked_at = utcnow()
        audit.record(db, "push_unsubscribed", user_id=user.id, actor="owner", ip=client_ip(request))
        db.commit()
    return {"ok": True, "devices": _device_count(db, user.id)}


@router.get("/push/devices")
def list_devices(user: CurrentUser, db: DbSession) -> dict:
    devices = db.scalars(
        select(DeviceSubscription).where(
            DeviceSubscription.user_id == user.id, DeviceSubscription.revoked_at.is_(None)
        )
    ).all()
    return {
        "devices": [
            {
                "id": d.id,
                "label": d.label,
                "user_agent": d.user_agent,
                "created_at": serializers._iso(d.created_at),
                "last_seen_at": serializers._iso(d.last_seen_at),
            }
            for d in devices
        ]
    }


@router.post("/push/test", dependencies=[Depends(require_csrf)])
async def test_push(request: Request, user: CurrentUser, db: DbSession) -> dict:
    enforce_rate_limit(request, "push_test", 3)
    if not push_configured():
        raise HTTPException(status_code=503, detail="Push notifications are not configured")
    devices = db.scalars(
        select(DeviceSubscription).where(
            DeviceSubscription.user_id == user.id, DeviceSubscription.revoked_at.is_(None)
        )
    ).all()
    if not devices:
        raise HTTPException(status_code=409, detail="No subscribed device yet")
    sent = 0
    for device in devices:
        result = await send_push(
            {"endpoint": device.endpoint, "keys": {"p256dh": device.p256dh, "auth": device.auth}},
            {
                "title": "SIU Result Monitor",
                "body": "Test notification — push delivery is working.",
                "url": "/dashboard",
                "tag": "test",
            },
        )
        if result.ok:
            sent += 1
    return {"sent": sent, "devices": len(devices)}


def _device_count(db, user_id: str) -> int:
    return len(
        db.scalars(
            select(DeviceSubscription).where(
                DeviceSubscription.user_id == user_id, DeviceSubscription.revoked_at.is_(None)
            )
        ).all()
    )
