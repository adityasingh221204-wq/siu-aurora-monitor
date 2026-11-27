"""Operational CLI: key generation and pre-flight diagnostics.

Usage:
    python -m app.cli generate-keys   # prints SECRET_KEY and ENCRYPTION_KEY
    python -m app.cli doctor         # checks configuration and connectivity
    python -m app.cli generate-vapid # prints a VAPID key pair for web push
"""

from __future__ import annotations

import base64
import secrets
import sys

from cryptography.fernet import Fernet


def generate_keys() -> None:
    print(f"SECRET_KEY={secrets.token_urlsafe(48)}")
    print(f"ENCRYPTION_KEY={Fernet.generate_key().decode()}")


def generate_vapid() -> None:
    """Emit a VAPID key pair as single-line base64url values.

    Raw base64url keys are used (rather than PEM) so they can live in a normal
    single-line environment variable. pywebpush accepts this format directly.
    """
    from cryptography.hazmat.primitives.asymmetric import ec

    private_key = ec.generate_private_key(ec.SECP256R1())
    private_numbers = private_key.private_numbers()
    private_raw = private_numbers.private_value.to_bytes(32, "big")
    public_numbers = private_key.public_key().public_numbers()
    public_raw = b"\x04" + public_numbers.x.to_bytes(32, "big") + public_numbers.y.to_bytes(32, "big")
    print("VAPID_PRIVATE_KEY=" + base64.urlsafe_b64encode(private_raw).rstrip(b"=").decode())
    print("VAPID_PUBLIC_KEY=" + base64.urlsafe_b64encode(public_raw).rstrip(b"=").decode())


def doctor() -> int:
    from app.config import settings
    from app.db import check_database
    from app.security import FieldCipher

    failures = 0

    print(f"environment      : {settings.environment}")
    print(f"database         : {'sqlite' if settings.database_url.startswith('sqlite') else 'postgresql'}")
    print(f"origin           : {settings.app_origin}")
    print(f"monitor interval : {settings.monitor_interval_seconds}s")

    try:
        settings.validate_encryption_key()
        FieldCipher()
        print("encryption key   : OK")
    except Exception as exc:
        print(f"encryption key   : FAILED ({exc})")
        failures += 1

    if settings.secret_key:
        print("secret key       : OK")
    else:
        print("secret key       : MISSING")
        failures += 1

    if not settings.setup_token:
        print("setup token      : MISSING (onboarding will refuse until set)")
        failures += 1
    else:
        print("setup token      : configured")

    db_ok, error = check_database()
    print(f"database check   : {'OK' if db_ok else 'FAILED ' + str(error)}")
    if not db_ok:
        failures += 1

    print(f"push (VAPID)     : {'configured' if settings.vapid_private_key else 'not configured'}")
    print(f"email (SMTP)     : {'configured' if settings.smtp_host else 'not configured'}")

    print("\nRESULT:", "READY" if failures == 0 else f"{failures} issue(s) found")
    return 0 if failures == 0 else 1


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    command = argv[1]
    if command == "generate-keys":
        generate_keys()
        return 0
    if command == "generate-vapid":
        generate_vapid()
        return 0
    if command == "doctor":
        return doctor()
    print(f"unknown command: {command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
