"""Shared FastAPI dependencies: auth, CSRF, rate limiting, client identity."""

from __future__ import annotations

from typing import Annotated
from urllib.parse import urlsplit

from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models import User
from app.security import csrf_matches, decode_session_token, limiter
from app.timeutils import aware, utcnow

DbSession = Annotated[Session, Depends(get_db)]


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def enforce_rate_limit(request: Request, bucket: str, limit: int) -> None:
    decision = limiter.check(f"{bucket}:{client_ip(request)}", limit)
    if not decision.allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests. Please slow down.",
            headers={"Retry-After": str(decision.retry_after)},
        )


def _netloc(value: str) -> str:
    """Host[:port] of a URL or origin, lower-cased. Empty when unparseable."""
    candidate = value.strip()
    if not candidate:
        return ""
    if "://" not in candidate:
        candidate = f"https://{candidate}"
    try:
        return urlsplit(candidate).netloc.lower()
    except ValueError:
        return ""


def same_origin(request: Request) -> bool:
    """Reject state-changing requests from foreign origins (defence in depth).

    A request is same-origin when its Origin/Referer netloc equals the Host the
    browser actually addressed, or when it matches the configured allowlist. The
    Host comparison keeps deployments working when the public hostname is only
    known after the first boot, without weakening the check: a browser cannot
    forge Host, and a foreign page can only claim its own origin.
    """
    origin = request.headers.get("origin") or request.headers.get("referer")
    if not origin:
        return True  # non-browser clients still need CSRF + auth

    normalised = origin.strip().rstrip("/")
    for allowed in settings.origin_list:
        # Boundary match: "https://app.example" must not accept
        # "https://app.example.evil.com".
        if normalised == allowed or normalised.startswith(f"{allowed}/"):
            return True

    origin_host = _netloc(normalised)
    request_host = (request.headers.get("host") or "").strip().lower()
    return bool(origin_host and request_host and origin_host == request_host)


def require_csrf(request: Request) -> None:
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return
    if not same_origin(request):
        raise HTTPException(status_code=403, detail="Cross-origin request rejected")
    cookie_token = request.cookies.get(settings.csrf_cookie_name)
    header_token = request.headers.get("x-csrf-token")
    if not csrf_matches(cookie_token, header_token):
        raise HTTPException(status_code=403, detail="Invalid CSRF token")


def user_from_cookie(request: Request, db: Session) -> User | None:
    token = request.cookies.get(settings.session_cookie_name)
    if not token:
        return None
    payload = decode_session_token(token)
    if payload is None:
        return None
    user = db.get(User, payload["sub"])
    if user is None or not user.is_active:
        return None
    if int(payload.get("sv", 0)) != user.session_version:
        return None
    return user


def current_user(request: Request, db: DbSession) -> User:
    user = user_from_cookie(request, db)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def set_session_cookies(response: Response, token: str, csrf_token: str) -> None:
    max_age = settings.session_ttl_seconds
    common = {
        "httponly": True,
        "secure": settings.cookie_secure,
        "samesite": settings.cookie_samesite,
        "max_age": max_age,
        "path": "/",
    }
    if settings.cookie_domain:
        common["domain"] = settings.cookie_domain
    response.set_cookie(settings.session_cookie_name, token, **common)
    # The CSRF cookie is intentionally readable by JS (double-submit pattern).
    response.set_cookie(
        settings.csrf_cookie_name,
        csrf_token,
        httponly=False,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=max_age,
        path="/",
        domain=settings.cookie_domain or None,
    )


def clear_session_cookies(response: Response) -> None:
    response.delete_cookie(settings.session_cookie_name, path="/", domain=settings.cookie_domain or None)
    response.delete_cookie(settings.csrf_cookie_name, path="/", domain=settings.cookie_domain or None)
