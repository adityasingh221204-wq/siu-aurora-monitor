"""Web Push delivery (VAPID).

Standard Web Push is used instead of Firebase Cloud Messaging because it works
in every PWA-capable browser on Android and desktop, requires no third-party
account, and keeps the student's data inside this deployment. The backend only
needs a VAPID key pair, which is generated locally.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass

from app.config import settings
from app.logging_conf import get_logger

logger = get_logger(__name__)


@dataclass
class PushResult:
    ok: bool
    status_code: int | None = None
    error: str | None = None
    expired: bool = False


def push_configured() -> bool:
    return bool(settings.push_enabled and settings.vapid_private_key and settings.vapid_public_key)


def _send_sync(subscription: dict, payload: dict) -> PushResult:
    from pywebpush import WebPushException, webpush

    try:
        response = webpush(
            subscription_info=subscription,
            data=json.dumps(payload),
            vapid_private_key=settings.vapid_private_key,
            vapid_claims={"sub": settings.vapid_subject},
            timeout=15,
        )
        code = getattr(response, "status_code", 201)
        return PushResult(ok=200 <= int(code) < 300, status_code=int(code))
    except WebPushException as exc:
        code = getattr(getattr(exc, "response", None), "status_code", None)
        expired = code in (404, 410)
        return PushResult(ok=False, status_code=code, error=str(exc)[:200], expired=expired)
    except Exception as exc:  # pragma: no cover - transport/library failure
        return PushResult(ok=False, error=f"{type(exc).__name__}: {str(exc)[:160]}")


async def send_push(subscription: dict, payload: dict) -> PushResult:
    if not push_configured():
        return PushResult(ok=False, error="push_not_configured")
    return await asyncio.to_thread(_send_sync, subscription, payload)
