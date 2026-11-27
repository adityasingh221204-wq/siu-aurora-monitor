"""Optional transactional email channel (SMTP).

Disabled unless SMTP settings are configured. Delivery is attempted in a worker
thread so the monitoring loop never blocks on a slow mail server.
"""

from __future__ import annotations

import asyncio
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage

from app.config import settings
from app.logging_conf import get_logger

logger = get_logger(__name__)


@dataclass
class EmailResult:
    ok: bool
    error: str | None = None


def email_configured() -> bool:
    return bool(settings.smtp_host and settings.smtp_from)


def _send_sync(to_address: str, subject: str, body: str) -> EmailResult:
    message = EmailMessage()
    message["From"] = settings.smtp_from
    message["To"] = to_address
    message["Subject"] = subject
    message.set_content(f"{body}\n\n— SIU Result Monitor\n{settings.app_origin}")
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as smtp:
            if settings.smtp_use_tls:
                smtp.starttls()
            if settings.smtp_username:
                smtp.login(settings.smtp_username, settings.smtp_password)
            smtp.send_message(message)
        return EmailResult(ok=True)
    except Exception as exc:
        return EmailResult(ok=False, error=f"{type(exc).__name__}: {str(exc)[:160]}")


async def send_email(to_address: str, subject: str, body: str) -> EmailResult:
    if not email_configured():
        return EmailResult(ok=False, error="email_not_configured")
    return await asyncio.to_thread(_send_sync, to_address, subject, body)
