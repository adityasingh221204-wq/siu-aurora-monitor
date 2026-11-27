"""Operational status, activity history and diagnostics."""

from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Query
from sqlalchemy import func, select

from app.api import serializers
from app.api.deps import CurrentUser, DbSession
from app.config import settings
from app.db import check_database
from app.models import (
    AuditEvent,
    MonitoringJob,
    PortalCheck,
    PortalObservation,
    PortalState,
    Result,
    StateTransition,
    WorkerHeartbeat,
    utcnow,
)
from app.monitoring.engine import compute_next_check, get_or_create_state, lock_status
from app.monitoring.scheduler import scheduler
from app.services.student import ensure_monitoring, get_config, get_monitoring, read_prn
from app.timeutils import aware, seconds_since

router = APIRouter(prefix="/api/system", tags=["system"])

HEARTBEAT_STALE_SECONDS = 180


@router.get("/status")
def system_status(user: CurrentUser, db: DbSession) -> dict:
    db_ok, db_error = check_database()
    heartbeat = db.scalar(
        select(WorkerHeartbeat).order_by(WorkerHeartbeat.last_heartbeat_at.desc()).limit(1)
    )
    config = get_config(db, user.id)
    monitoring = ensure_monitoring(db, user.id, settings.monitor_interval_seconds)
    state = get_or_create_state(db, user.id)

    last_check = db.scalar(
        select(PortalCheck).where(PortalCheck.user_id == user.id).order_by(PortalCheck.started_at.desc()).limit(1)
    )
    recent_errors = db.scalars(
        select(PortalCheck)
        .where(PortalCheck.user_id == user.id, PortalCheck.success.is_(False))
        .order_by(PortalCheck.started_at.desc())
        .limit(5)
    ).all()
    last_transition = db.scalar(
        select(StateTransition)
        .where(StateTransition.user_id == user.id)
        .order_by(StateTransition.created_at.desc())
        .limit(1)
    )
    pending_jobs = int(
        db.scalar(
            select(func.count(MonitoringJob.id)).where(
                MonitoringJob.user_id == user.id,
                MonitoringJob.status.in_(["queued", "running"]),
            )
        )
        or 0
    )
    heartbeat_age = seconds_since(heartbeat.last_heartbeat_at) if heartbeat else None
    worker_alive = bool(heartbeat and heartbeat_age is not None and heartbeat_age < HEARTBEAT_STALE_SECONDS)
    in_flight, held_for = lock_status(db, user.id)
    db.commit()

    portal_reachable = None
    if last_check is not None:
        portal_reachable = last_check.outcome not in (
            PortalState.PORTAL_UNAVAILABLE, PortalState.NETWORK_ERROR
        )

    prn_available = False
    if config is not None and config.prn_ciphertext:
        try:
            prn_available = read_prn(config) is not None
        except Exception:
            prn_available = False

    healthy = bool(db_ok and worker_alive and prn_available)
    return {
        "healthy": healthy,
        "database": {"ok": db_ok, "error": db_error, "dialect": "postgresql" if "postgres" in settings.database_url else "sqlite"},
        "worker": {
            **serializers.heartbeat_public(heartbeat),
            "alive": worker_alive,
            "heartbeat_age_seconds": heartbeat_age,
            "scheduler": scheduler.health(),
        },
        "portal": {
            "base_url": settings.siu_base_url,
            "reachable": portal_reachable,
            "last_check": serializers.check_public(last_check) if last_check else None,
        },
        "monitoring": {
            "enabled": monitoring.enabled,
            "interval_seconds": monitoring.interval_seconds,
            "next_check_at": serializers._iso(compute_next_check(db, user.id, monitoring.interval_seconds)),
            "in_flight": in_flight,
            "in_flight_seconds": held_for,
            "pending_jobs": pending_jobs,
        },
        "state": serializers.portal_state(state, prn_configured=prn_available),
        "last_transition": serializers.transition_public(last_transition) if last_transition else None,
        "recent_errors": [serializers.check_public(c) for c in recent_errors],
        "version": settings.version,
        "environment": settings.environment,
        "server_time": serializers._iso(utcnow()),
    }


@router.get("/history")
def history(
    user: CurrentUser,
    db: DbSession,
    limit: int = Query(default=60, ge=1, le=200),
    kind: str = Query(default="all", pattern="^(all|checks|transitions|audit)$"),
) -> dict:
    items: list[dict] = []

    if kind in ("all", "checks"):
        checks = db.scalars(
            select(PortalCheck).where(PortalCheck.user_id == user.id).order_by(PortalCheck.started_at.desc()).limit(limit)
        ).all()
        items += [{"type": "check", **serializers.check_public(c), "at": serializers._iso(c.started_at)} for c in checks]

    if kind in ("all", "transitions"):
        transitions = db.scalars(
            select(StateTransition)
            .where(StateTransition.user_id == user.id)
            .order_by(StateTransition.created_at.desc())
            .limit(limit)
        ).all()
        items += [{"type": "transition", **serializers.transition_public(t), "at": serializers._iso(t.created_at)} for t in transitions]

    if kind in ("all", "audit"):
        events = db.scalars(
            select(AuditEvent).where(AuditEvent.user_id == user.id).order_by(AuditEvent.created_at.desc()).limit(limit)
        ).all()
        items += [
            {
                "type": "audit",
                "id": e.id,
                "event": e.event,
                "actor": e.actor,
                "detail": e.detail,
                "at": serializers._iso(e.created_at),
            }
            for e in events
        ]

    items.sort(key=lambda i: i.get("at") or "", reverse=True)
    return {"items": items[:limit], "kind": kind}


@router.get("/observations")
def observations(user: CurrentUser, db: DbSession, limit: int = 40) -> dict:
    rows = db.scalars(
        select(PortalObservation)
        .where(PortalObservation.user_id == user.id)
        .order_by(PortalObservation.created_at.desc())
        .limit(min(limit, 100))
    ).all()
    return {
        "observations": [
            {
                "id": o.id,
                "stage": o.stage,
                "fingerprint": o.fingerprint,
                "http_status": o.http_status,
                "byte_length": o.byte_length,
                "excerpt": o.excerpt,
                "created_at": serializers._iso(o.created_at),
            }
            for o in rows
        ]
    }


@router.get("/audit")
def audit_log(user: CurrentUser, db: DbSession, limit: int = 80) -> dict:
    rows = db.scalars(
        select(AuditEvent).where(AuditEvent.user_id == user.id).order_by(AuditEvent.created_at.desc()).limit(min(limit, 200))
    ).all()
    return {
        "events": [
            {
                "id": e.id,
                "event": e.event,
                "actor": e.actor,
                "detail": e.detail,
                "created_at": serializers._iso(e.created_at),
            }
            for e in rows
        ]
    }
