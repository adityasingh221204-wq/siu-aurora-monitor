"""Authentication: single-owner setup, login, logout, session introspection."""

from __future__ import annotations

import hmac

from fastapi import APIRouter, HTTPException, Request, Response, status
from sqlalchemy import func, select

from app.api import serializers
from app.api.deps import (
    DbSession,
    clear_session_cookies,
    client_ip,
    enforce_rate_limit,
    same_origin,
    set_session_cookies,
    user_from_cookie,
)
from app.api.schemas import LoginRequest, ResetPasswordRequest, SetupRequest
from app.config import settings
from app.models import MonitoringConfig, PortalStateRecord, StudentConfig, User
from app.security import (
    create_session_token,
    hash_password,
    new_csrf_token,
    validate_password_strength,
    verify_password,
)
from app.services import audit
from app.services.student import ensure_monitoring, set_prn, set_seat_number
from app.timeutils import aware, utcnow

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _user_count(db) -> int:
    return int(db.scalar(select(func.count(User.id))) or 0)


@router.get("/status")
def auth_status(request: Request, db: DbSession) -> dict:
    user = user_from_cookie(request, db)
    return {
        "initialized": _user_count(db) > 0,
        "authenticated": user is not None,
        "setup_requires_token": bool(settings.setup_token),
        "user": serializers.user_public(user) if user else None,
    }


@router.post("/setup", status_code=status.HTTP_201_CREATED)
def setup(payload: SetupRequest, request: Request, response: Response, db: DbSession) -> dict:
    enforce_rate_limit(request, "setup", 5)
    if not same_origin(request):
        raise HTTPException(status_code=403, detail="Cross-origin request rejected")
    if _user_count(db) > 0:
        raise HTTPException(status_code=409, detail="Application is already initialised")
    if not settings.setup_token:
        raise HTTPException(
            status_code=503,
            detail="SETUP_TOKEN is not configured on the server; onboarding is disabled.",
        )
    if payload.setup_token != settings.setup_token:
        audit.record(db, "setup_failed", actor="anonymous", ip=client_ip(request), detail={"reason": "bad_token"})
        db.commit()
        raise HTTPException(status_code=403, detail="Invalid setup token")

    problems = validate_password_strength(payload.password)
    if problems:
        raise HTTPException(status_code=422, detail=" ".join(problems))

    user = User(
        email=payload.email,
        password_hash=hash_password(payload.password),
        display_name=payload.display_name or "SIU Student",
        last_login_at=utcnow(),
    )
    db.add(user)
    db.flush()

    config = StudentConfig(user_id=user.id, semester=5)
    if payload.prn:
        set_prn(config, payload.prn)
    if payload.seat_number:
        set_seat_number(config, payload.seat_number)
    db.add(config)
    db.add(MonitoringConfig(user_id=user.id, interval_seconds=settings.monitor_interval_seconds, enabled=True))
    db.add(PortalStateRecord(user_id=user.id, state="NOT_CONFIGURED"))
    audit.record(db, "account_created", user_id=user.id, actor="owner", ip=client_ip(request))
    db.commit()

    token = create_session_token(user.id, user.session_version)
    set_session_cookies(response, token, new_csrf_token())
    return {"user": serializers.user_public(user), "configured": bool(payload.prn)}


@router.post("/login")
def login(payload: LoginRequest, request: Request, response: Response, db: DbSession) -> dict:
    enforce_rate_limit(request, "login", settings.rate_limit_login_per_minute)
    if not same_origin(request):
        raise HTTPException(status_code=403, detail="Cross-origin request rejected")

    user = db.scalar(select(User).limit(1))
    if user is None:
        raise HTTPException(status_code=409, detail="Application is not initialised")

    locked_until = aware(user.locked_until)
    if locked_until is not None and locked_until > utcnow():
        retry = int((locked_until - utcnow()).total_seconds())
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed attempts. Try again later.",
            headers={"Retry-After": str(max(retry, 1))},
        )

    if not verify_password(payload.password, user.password_hash):
        user.failed_login_count += 1
        if user.failed_login_count >= settings.max_failed_logins:
            from datetime import timedelta

            user.locked_until = utcnow() + timedelta(seconds=settings.login_lockout_seconds)
            user.failed_login_count = 0
        audit.record(db, "login_failed", user_id=user.id, actor="owner", ip=client_ip(request))
        db.commit()
        raise HTTPException(status_code=401, detail="Incorrect password")

    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = utcnow()
    ensure_monitoring(db, user.id, settings.monitor_interval_seconds)
    audit.record(db, "login_succeeded", user_id=user.id, actor="owner", ip=client_ip(request))
    db.commit()

    token = create_session_token(user.id, user.session_version)
    set_session_cookies(response, token, new_csrf_token())
    return {"user": serializers.user_public(user)}


@router.post("/reset-password")
def reset_password(
    payload: ResetPasswordRequest, request: Request, response: Response, db: DbSession
) -> dict:
    """Set a new owner password using the server-side setup token.

    This is the recovery path for a forgotten password: the token lives only in
    the deployment's environment, so knowing it already grants onboarding-level
    trust. Every existing session is invalidated by bumping ``session_version``.
    """
    enforce_rate_limit(request, "reset-password", 5)
    if not same_origin(request):
        raise HTTPException(status_code=403, detail="Cross-origin request rejected")
    if not settings.setup_token:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="SETUP_TOKEN is not configured on the server; password reset is disabled.",
        )

    user = db.scalar(select(User).limit(1))
    if user is None:
        raise HTTPException(status_code=409, detail="Application is not initialised")

    if not hmac.compare_digest(payload.setup_token, settings.setup_token):
        audit.record(
            db, "password_reset_failed", user_id=user.id, actor="owner", ip=client_ip(request)
        )
        db.commit()
        raise HTTPException(status_code=403, detail="Invalid setup token")

    problems = validate_password_strength(payload.password)
    if problems:
        raise HTTPException(status_code=422, detail=" ".join(problems))

    user.password_hash = hash_password(payload.password)
    user.session_version += 1
    user.failed_login_count = 0
    user.locked_until = None
    audit.record(db, "password_reset", user_id=user.id, actor="owner", ip=client_ip(request))
    db.commit()

    clear_session_cookies(response)
    return {"ok": True, "message": "Password updated. All existing sessions were signed out."}


@router.post("/logout")
def logout(response: Response, db: DbSession, request: Request) -> dict:
    user = user_from_cookie(request, db)
    if user:
        audit.record(db, "logout", user_id=user.id, actor="owner", ip=client_ip(request))
        db.commit()
    clear_session_cookies(response)
    return {"ok": True}


@router.get("/me")
def me(request: Request, db: DbSession) -> dict:
    user = user_from_cookie(request, db)
    if user is None:
        raise HTTPException(status_code=401, detail="Authentication required")
    return {"user": serializers.user_public(user)}
