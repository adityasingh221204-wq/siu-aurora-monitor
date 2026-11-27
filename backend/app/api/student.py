"""Student configuration, monitoring controls and manual verification endpoints."""

from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import delete, func, select

from app.api import serializers
from app.api.deps import CurrentUser, DbSession, client_ip, enforce_rate_limit, require_csrf
from app.api.schemas import (
    DataDeletionRequest,
    MonitoringUpdate,
    OtpSubmit,
    PasswordChange,
    StudentConfigUpdate,
)
from app.config import settings
from app.integrations.siu.adapter import SiuAdapter
from app.integrations.siu.exceptions import RateLimited, SiuError
from app.logging_conf import get_logger
from app.models import (
    DeviceSubscription,
    JobStatus,
    JobTrigger,
    MonitoringJob,
    Notification,
    OtpSession,
    OtpStatus,
    PortalCheck,
    PortalState,
    PortalStateRecord,
    Result,
    ResultDocument,
    StateTransition,
    StudentConfig,
    User,
    utcnow,
)
from app.monitoring.engine import compute_next_check, engine, get_or_create_state, lock_status
from app.notifications.webpush import push_configured
from app.realtime import bus
from app.security import (
    create_session_token,
    hash_password,
    new_csrf_token,
    validate_password_strength,
    verify_password,
)
from app.services import audit
from app.services.documents import delete_document
from app.services.student import (
    ConfigurationError,
    ensure_monitoring,
    get_config,
    get_monitoring,
    masked_view,
    read_prn,
    read_seat_number,
    set_email,
    set_prn,
    set_seat_number,
)
from app.timeutils import aware, utcnow

logger = get_logger(__name__)
router = APIRouter(
    prefix="/api",
    tags=["configuration"],
    dependencies=[Depends(require_csrf)],
)


def _config_or_404(db, user) -> StudentConfig:
    config = get_config(db, user.id)
    if config is None:
        raise HTTPException(status_code=404, detail="Student configuration not found")
    return config


@router.get("/config")
def read_config(user: CurrentUser, db: DbSession) -> dict:
    config = get_config(db, user.id)
    monitoring = get_monitoring(db, user.id) or ensure_monitoring(db, user.id, settings.monitor_interval_seconds)
    state = get_or_create_state(db, user.id)
    db.commit()
    return {
        "student": {
            **masked_view(config),
            "semester": config.semester if config else 5,
            "institute": config.institute if config else None,
            "programme": config.programme if config else None,
            "batch": config.batch if config else None,
            "season": config.season if config else None,
            "email_enabled": config.email_enabled if config else False,
            "updated_at": serializers._iso(config.updated_at) if config else None,
        },
        "monitoring": serializers.monitoring_config(monitoring),
        "state": serializers.portal_state(state, prn_configured=bool(config and config.prn_ciphertext)),
        "capabilities": {
            "push_configured": push_configured(),
            "email_configured": bool(settings.smtp_host),
            "vapid_public_key": settings.vapid_public_key or None,
            "min_interval_seconds": settings.monitor_min_interval_seconds,
            "max_interval_seconds": settings.monitor_max_interval_seconds,
        },
    }


@router.put("/config/student")
def update_student(payload: StudentConfigUpdate, request: Request, user: CurrentUser, db: DbSession) -> dict:
    enforce_rate_limit(request, "config_write", 30)
    config = get_config(db, user.id)
    if config is None:
        config = StudentConfig(user_id=user.id, semester=5)
        db.add(config)
        db.flush()

    changed: list[str] = []
    if payload.prn is not None:
        set_prn(config, payload.prn)
        config.prn_verified_at = None
        changed.append("prn")
    if payload.seat_number is not None:
        set_seat_number(config, payload.seat_number)
        changed.append("seat_number")
    if payload.semester is not None:
        config.semester = payload.semester
        changed.append("semester")
    if payload.institute is not None:
        config.institute = payload.institute
    if payload.programme is not None:
        config.programme = payload.programme
    if payload.batch is not None:
        config.batch = payload.batch
    if payload.email is not None:
        set_email(config, payload.email)
        changed.append("email")
    if payload.email_enabled is not None:
        if payload.email_enabled and not config.email_ciphertext:
            raise HTTPException(status_code=422, detail="Add an email address before enabling email alerts")
        config.email_enabled = payload.email_enabled
        changed.append("email_enabled")
    config.updated_at = utcnow()

    ensure_monitoring(db, user.id, settings.monitor_interval_seconds)
    state = get_or_create_state(db, user.id)
    if changed and changed[0] in ("prn", "seat_number") and state.state is PortalState.NOT_CONFIGURED:
        state.state = PortalState.MONITORING_ACTIVE
        state.since = utcnow()
        db.add(
            StateTransition(
                user_id=user.id,
                previous_state=PortalState.NOT_CONFIGURED,
                new_state=PortalState.MONITORING_ACTIVE,
                action_taken="configuration_saved",
                evidence={"fields": changed},
            )
        )
    audit.record(db, "config_updated", user_id=user.id, actor="owner", ip=client_ip(request), detail={"fields": changed})
    db.commit()
    await_publish = {"changed": changed}
    return await_publish


@router.put("/config/monitoring")
async def update_monitoring(payload: MonitoringUpdate, request: Request, user: CurrentUser, db: DbSession) -> dict:
    enforce_rate_limit(request, "config_write", 30)
    monitoring = ensure_monitoring(db, user.id, settings.monitor_interval_seconds)
    state = get_or_create_state(db, user.id)

    if payload.interval_seconds is not None:
        if not (settings.monitor_min_interval_seconds <= payload.interval_seconds <= settings.monitor_max_interval_seconds):
            raise HTTPException(
                status_code=422,
                detail=f"Interval must be between {settings.monitor_min_interval_seconds} and {settings.monitor_max_interval_seconds} seconds",
            )
        monitoring.interval_seconds = payload.interval_seconds
    if payload.notify_on_declaration is not None:
        monitoring.notify_on_declaration = payload.notify_on_declaration
    if payload.notify_on_otp is not None:
        monitoring.notify_on_otp = payload.notify_on_otp
    if payload.notify_on_outage is not None:
        monitoring.notify_on_outage = payload.notify_on_outage
    if payload.enabled is not None and payload.enabled != monitoring.enabled:
        monitoring.enabled = payload.enabled
        if payload.enabled:
            monitoring.paused_at = None
            monitoring.paused_reason = None
            state.state = PortalState.MONITORING_ACTIVE
            state.since = utcnow()
            db.add(
                StateTransition(
                    user_id=user.id,
                    previous_state=PortalState.MONITORING_PAUSED,
                    new_state=PortalState.MONITORING_ACTIVE,
                    action_taken="resume_monitoring",
                    evidence={},
                )
            )
        else:
            monitoring.paused_at = utcnow()
            monitoring.paused_reason = payload.paused_reason or "paused by owner"
            state.state = PortalState.MONITORING_PAUSED
            state.since = utcnow()
            db.add(
                StateTransition(
                    user_id=user.id,
                    previous_state=PortalState.CHECKING,
                    new_state=PortalState.MONITORING_PAUSED,
                    action_taken="pause_monitoring",
                    evidence={"reason": monitoring.paused_reason},
                )
            )
    monitoring.updated_at = utcnow()
    audit.record(
        db, "monitoring_updated", user_id=user.id, actor="owner", ip=client_ip(request),
        detail={"enabled": monitoring.enabled, "interval": monitoring.interval_seconds},
    )
    db.commit()
    await bus.publish(user.id, "monitoring_updated", serializers.monitoring_config(monitoring))
    return {
        "monitoring": serializers.monitoring_config(monitoring),
        "state": serializers.portal_state(state),
    }


@router.get("/monitoring/status")
def monitoring_status(user: CurrentUser, db: DbSession) -> dict:
    config = get_config(db, user.id)
    monitoring = ensure_monitoring(db, user.id, settings.monitor_interval_seconds)
    state = get_or_create_state(db, user.id)
    last_check = db.scalar(
        select(PortalCheck).where(PortalCheck.user_id == user.id).order_by(PortalCheck.started_at.desc()).limit(1)
    )
    last_success = db.scalar(
        select(PortalCheck)
        .where(PortalCheck.user_id == user.id, PortalCheck.success.is_(True))
        .order_by(PortalCheck.started_at.desc())
        .limit(1)
    )
    in_flight, held_for = lock_status(db, user.id)
    checks_today = int(
        db.scalar(
            select(func.count(PortalCheck.id)).where(
                PortalCheck.user_id == user.id,
                PortalCheck.started_at >= utcnow() - timedelta(days=1),
            )
        )
        or 0
    )
    db.commit()
    return {
        "state": serializers.portal_state(state, prn_configured=bool(config and config.prn_ciphertext)),
        "monitoring": serializers.monitoring_config(monitoring),
        "last_check": serializers.check_public(last_check) if last_check else None,
        "last_successful_check_at": serializers._iso(last_success.started_at) if last_success else None,
        "next_check_at": serializers._iso(compute_next_check(db, user.id, monitoring.interval_seconds)),
        "in_flight": in_flight,
        "in_flight_seconds": held_for,
        "checks_last_24h": checks_today,
        "prn_configured": bool(config and config.prn_ciphertext),
        "seat_configured": bool(config and config.seat_number_ciphertext),
    }


async def _start_manual_job(db, user, *, trigger: JobTrigger = JobTrigger.MANUAL) -> MonitoringJob:
    config = get_config(db, user.id)
    if config is None or not config.prn_ciphertext:
        raise HTTPException(status_code=409, detail="PRN is not configured yet")
    in_flight, _ = lock_status(db, user.id)
    if in_flight:
        raise HTTPException(status_code=409, detail="A portal check is already running")
    job = MonitoringJob(user_id=user.id, trigger=trigger, status=JobStatus.RUNNING, started_at=utcnow())
    db.add(job)
    audit.record(db, "manual_check_requested", user_id=user.id, actor="owner")
    db.commit()
    return job


@router.post("/monitoring/check", status_code=status.HTTP_200_OK)
async def manual_check(request: Request, user: CurrentUser, db: DbSession) -> dict:
    enforce_rate_limit(request, "manual_check", settings.rate_limit_check_per_minute)
    job = await _start_manual_job(db, user)
    outcome = await engine.run_check(db, user.id, trigger=JobTrigger.MANUAL, job=job)
    return {
        "status": outcome.status,
        "state": outcome.state.value,
        "check_id": outcome.check_id,
        "result_id": outcome.result_id,
        "otp_required": outcome.otp_required,
        "message": outcome.message,
        "skipped_reason": outcome.skipped_reason,
        "evidence": serializers._sanitise_evidence(outcome.evidence),
    }


@router.post("/monitoring/otp/request")
async def request_otp(request: Request, user: CurrentUser, db: DbSession) -> dict:
    """Ask the portal to send an OTP. This is user-initiated because it causes
    the university to dispatch a real OTP message."""
    enforce_rate_limit(request, "otp_request", 4)
    config = _config_or_404(db, user)
    try:
        prn = read_prn(config)
        seat = read_seat_number(config)
    except ConfigurationError:
        raise HTTPException(status_code=409, detail="Stored configuration cannot be decrypted")
    if not prn or not seat:
        raise HTTPException(status_code=409, detail="PRN and seat number are both required before requesting an OTP")

    adapter = SiuAdapter()
    try:
        snapshot = await adapter.request_otp(prn=prn, seat_number=seat)
    except RateLimited:
        raise HTTPException(status_code=429, detail="The portal is rate limiting requests. Try again shortly.")
    except SiuError as exc:
        audit.record(db, "otp_request_failed", user_id=user.id, actor="owner", detail={"code": exc.code})
        db.commit()
        raise HTTPException(status_code=409, detail=str(exc) or exc.code)

    state = get_or_create_state(db, user.id)
    previous = state.state
    state.state = PortalState.OTP_REQUIRED
    state.since = utcnow()
    db.add(
        StateTransition(
            user_id=user.id,
            previous_state=previous,
            new_state=PortalState.OTP_REQUIRED,
            action_taken="otp_requested",
            evidence={"stage": "genotp"},
        )
    )
    expires = utcnow() + timedelta(seconds=settings.otp_session_ttl_seconds)
    db.add(
        OtpSession(
            user_id=user.id,
            mrkexmid=(snapshot.otp_context or {}).get("mrkexmid"),
            siudbnm=(snapshot.otp_context or {}).get("siudbnm"),
            seat_number_ciphertext=config.seat_number_ciphertext,
            season=snapshot.season,
            status=OtpStatus.PENDING,
            expires_at=expires,
        )
    )
    audit.record(db, "otp_requested", user_id=user.id, actor="owner", ip=client_ip(request))
    db.commit()
    await bus.publish(user.id, "state_changed", {"state": PortalState.OTP_REQUIRED.value})
    return {
        "ok": True,
        "expires_at": serializers._iso(expires),
        "message": snapshot.message,
        "state": serializers.portal_state(state),
    }


@router.post("/monitoring/otp/submit")
async def submit_otp(payload: OtpSubmit, request: Request, user: CurrentUser, db: DbSession) -> dict:
    """Submit an OTP through the legitimate portal workflow.

    The OTP is used for the single outbound request and is never stored, logged
    or echoed back.
    """
    enforce_rate_limit(request, "otp_submit", 6)
    config = _config_or_404(db, user)
    otp_session = db.scalar(
        select(OtpSession)
        .where(OtpSession.user_id == user.id, OtpSession.status == OtpStatus.PENDING)
        .order_by(OtpSession.created_at.desc())
        .limit(1)
    )
    expires = aware(otp_session.expires_at) if otp_session else None
    if otp_session is None or expires is None or expires <= utcnow():
        if otp_session is not None and otp_session.status is OtpStatus.PENDING:
            otp_session.status = OtpStatus.EXPIRED
            db.commit()
        raise HTTPException(status_code=409, detail="No active OTP session. Request a new OTP.")
    if otp_session.attempts >= settings.otp_max_attempts:
        otp_session.status = OtpStatus.FAILED
        db.commit()
        raise HTTPException(status_code=429, detail="OTP attempt limit reached. Request a new OTP.")

    job = await _start_manual_job(db, user, trigger=JobTrigger.MANUAL)
    outcome = await engine.run_check(db, user.id, trigger=JobTrigger.MANUAL, job=job, otp=payload.otp)
    return {
        "status": outcome.status,
        "state": outcome.state.value,
        "result_id": outcome.result_id,
        "message": outcome.message,
    }


@router.post("/config/password")
def change_password(payload: PasswordChange, request: Request, response: Response, user: CurrentUser, db: DbSession) -> dict:
    enforce_rate_limit(request, "password_change", 5)
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=401, detail="Current password is incorrect")
    problems = validate_password_strength(payload.new_password)
    if problems:
        raise HTTPException(status_code=422, detail=" ".join(problems))
    user.password_hash = hash_password(payload.new_password)
    user.session_version += 1
    audit.record(db, "password_changed", user_id=user.id, actor="owner", ip=client_ip(request))
    db.commit()
    token = create_session_token(user.id, user.session_version)
    from app.api.deps import set_session_cookies

    set_session_cookies(response, token, new_csrf_token())
    return {"ok": True}


@router.post("/config/sessions/revoke")
def revoke_sessions(request: Request, response: Response, user: CurrentUser, db: DbSession) -> dict:
    user.session_version += 1
    audit.record(db, "sessions_revoked", user_id=user.id, actor="owner", ip=client_ip(request))
    db.commit()
    from app.api.deps import clear_session_cookies

    clear_session_cookies(response)
    return {"ok": True}


@router.delete("/config/data")
def delete_data(payload: DataDeletionRequest, request: Request, response: Response, user: CurrentUser, db: DbSession) -> dict:
    """Securely delete stored student information, optionally with all results."""
    enforce_rate_limit(request, "data_delete", 3)
    if payload.confirmation.strip().upper() != "DELETE":
        raise HTTPException(status_code=422, detail='Type DELETE to confirm')

    config = get_config(db, user.id)
    if config is not None:
        config.prn_ciphertext = None
        config.prn_last4 = None
        config.seat_number_ciphertext = None
        config.seat_number_last4 = None
        config.email_ciphertext = None
        config.email_enabled = False
        config.prn_verified_at = None

    monitoring = ensure_monitoring(db, user.id)
    monitoring.enabled = False
    monitoring.paused_reason = "data deleted by owner"

    for subscription in db.scalars(select(DeviceSubscription).where(DeviceSubscription.user_id == user.id)).all():
        db.delete(subscription)

    if payload.delete_notifications:
        db.execute(delete(Notification).where(Notification.user_id == user.id))

    deleted_results = 0
    if payload.delete_results:
        for document in db.scalars(
            select(ResultDocument).join(Result, Result.id == ResultDocument.result_id).where(Result.user_id == user.id)
        ).all():
            try:
                delete_document(document.storage_key)
            except OSError:
                logger.warning("could not remove stored document %s", document.id)
            db.delete(document)
        for result in db.scalars(select(Result).where(Result.user_id == user.id)).all():
            db.delete(result)
            deleted_results += 1

    state = get_or_create_state(db, user.id)
    state.state = PortalState.NOT_CONFIGURED
    state.since = utcnow()
    db.add(
        StateTransition(
            user_id=user.id,
            previous_state=PortalState.MONITORING_PAUSED if not monitoring.enabled else state.state,
            new_state=PortalState.NOT_CONFIGURED,
            action_taken="owner_deleted_data",
            evidence={"delete_results": payload.delete_results},
        )
    )
    audit.record(
        db, "data_deleted", user_id=user.id, actor="owner", ip=client_ip(request),
        detail={"results": deleted_results, "notifications": payload.delete_notifications},
    )
    db.commit()
    from app.api.deps import clear_session_cookies

    clear_session_cookies(response)
    return {"ok": True, "deleted_results": deleted_results}
