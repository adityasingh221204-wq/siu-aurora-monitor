"""Authentication, encryption, CSRF and rate-limiting primitives."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from cryptography.fernet import Fernet, InvalidToken

from app.config import settings

_hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)
JWT_ALGORITHM = "HS256"


# --- Passwords ---------------------------------------------------------------

def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    try:
        return _hasher.check_needs_rehash(password_hash)
    except InvalidHashError:  # pragma: no cover - corrupt hash
        return True


def validate_password_strength(password: str) -> list[str]:
    problems: list[str] = []
    if len(password) < 12:
        problems.append("Password must be at least 12 characters long.")
    if not any(c.islower() for c in password):
        problems.append("Password must include a lowercase letter.")
    if not any(c.isupper() for c in password):
        problems.append("Password must include an uppercase letter.")
    if not any(c.isdigit() for c in password):
        problems.append("Password must include a number.")
    return problems


# --- Session tokens ----------------------------------------------------------

def create_session_token(user_id: str, session_version: int) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "sv": session_version,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=settings.session_ttl_seconds)).timestamp()),
        "jti": secrets.token_hex(8),
        "typ": "session",
    }
    return jwt.encode(payload, settings.secret_key, algorithm=JWT_ALGORITHM)


def decode_session_token(token: str) -> dict[str, Any] | None:
    try:
        payload = jwt.decode(
            token,
            settings.secret_key,
            algorithms=[JWT_ALGORITHM],
            options={"require": ["exp", "sub", "sv", "iat"]},
        )
    except jwt.PyJWTError:
        return None
    if payload.get("typ") != "session":
        return None
    return payload


def new_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def csrf_matches(cookie_token: str | None, header_token: str | None) -> bool:
    if not cookie_token or not header_token:
        return False
    return hmac.compare_digest(cookie_token, header_token)


# --- Field encryption --------------------------------------------------------

class FieldCipher:
    """Fernet-based authenticated encryption for PII at rest."""

    def __init__(self, key: str | None = None):
        raw = key or settings.encryption_key
        if not raw:
            raise RuntimeError("encryption_key is not configured")
        self._fernet = Fernet(raw.encode() if isinstance(raw, str) else raw)

    def encrypt(self, value: str | None) -> str | None:
        if not value:
            return None
        return self._fernet.encrypt(value.encode()).decode()

    def decrypt(self, token: str | None) -> str | None:
        if not token:
            return None
        try:
            return self._fernet.decrypt(token.encode()).decode()
        except InvalidToken as exc:
            raise ValueError("stored value could not be decrypted") from exc


_cipher: FieldCipher | None = None
_cipher_lock = threading.Lock()


def get_cipher() -> FieldCipher:
    global _cipher
    if _cipher is None:
        with _cipher_lock:
            if _cipher is None:
                _cipher = FieldCipher()
    return _cipher


def mask_secret(value: str | None) -> str | None:
    """Mask a stored identifier for display, revealing only the last 4 chars."""
    if not value:
        return None
    tail = value[-4:] if len(value) > 4 else value
    return "•" * max(4, len(value) - 4) + tail


def last4(value: str | None) -> str | None:
    if not value:
        return None
    return value[-4:]


def hash_ip(ip: str | None) -> str | None:
    if not ip:
        return None
    return hmac.new(
        (settings.secret_key or "dev").encode(), ip.encode(), hashlib.sha256
    ).hexdigest()[:32]


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# --- Rate limiting -----------------------------------------------------------

@dataclass
class RateDecision:
    allowed: bool
    remaining: int
    retry_after: int


class SlidingWindowLimiter:
    """In-process sliding window limiter.

    Sufficient for a single-replica private deployment. Multi-replica setups
    should front this with a shared store (documented in SECURITY.md).
    """

    def __init__(self, enabled: bool | None = None) -> None:
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()
        self._enabled = enabled

    def check(self, key: str, limit: int, window_seconds: int = 60) -> RateDecision:
        enabled = settings.rate_limit_enabled if self._enabled is None else self._enabled
        if not enabled or limit <= 0:
            return RateDecision(True, limit, 0)
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._hits.setdefault(key, deque())
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                retry = int(window_seconds - (now - bucket[0])) + 1
                return RateDecision(False, 0, max(retry, 1))
            bucket.append(now)
            if len(self._hits) > 5000:  # pragma: no cover - memory guard
                for stale in [k for k, v in self._hits.items() if not v or v[-1] < cutoff]:
                    self._hits.pop(stale, None)
            return RateDecision(True, limit - len(bucket), 0)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = SlidingWindowLimiter()
