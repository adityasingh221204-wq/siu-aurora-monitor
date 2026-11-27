"""Student configuration access with encryption at rest."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import MonitoringConfig, StudentConfig, User
from app.security import get_cipher, last4


class ConfigurationError(Exception):
    """Raised when stored configuration cannot be used."""


def get_config(db: Session, user_id: str) -> StudentConfig | None:
    return db.scalar(select(StudentConfig).where(StudentConfig.user_id == user_id))


def get_monitoring(db: Session, user_id: str) -> MonitoringConfig | None:
    return db.scalar(select(MonitoringConfig).where(MonitoringConfig.user_id == user_id))


def ensure_monitoring(db: Session, user_id: str, interval_seconds: int = 300) -> MonitoringConfig:
    config = get_monitoring(db, user_id)
    if config is None:
        config = MonitoringConfig(user_id=user_id, interval_seconds=interval_seconds)
        db.add(config)
        db.flush()
    return config


def set_prn(config: StudentConfig, prn: str) -> None:
    config.prn_ciphertext = get_cipher().encrypt(prn)
    config.prn_last4 = last4(prn)


def set_seat_number(config: StudentConfig, seat_number: str) -> None:
    config.seat_number_ciphertext = get_cipher().encrypt(seat_number)
    config.seat_number_last4 = last4(seat_number)


def set_email(config: StudentConfig, email: str | None) -> None:
    cipher = get_cipher()
    config.email_ciphertext = cipher.encrypt(email) if email else None


def read_prn(config: StudentConfig) -> str | None:
    if not config.prn_ciphertext:
        return None
    try:
        return get_cipher().decrypt(config.prn_ciphertext)
    except ValueError as exc:
        raise ConfigurationError("stored PRN could not be decrypted") from exc


def read_seat_number(config: StudentConfig) -> str | None:
    if not config.seat_number_ciphertext:
        return None
    try:
        return get_cipher().decrypt(config.seat_number_ciphertext)
    except ValueError as exc:
        raise ConfigurationError("stored seat number could not be decrypted") from exc


def read_email(config: StudentConfig) -> str | None:
    if not config.email_ciphertext:
        return None
    try:
        return get_cipher().decrypt(config.email_ciphertext)
    except ValueError:
        return None


def mask_identifier(last4_value: str | None) -> str | None:
    if not last4_value:
        return None
    return f"{'•' * 6}{last4_value}"


def mask_email(address: str | None) -> str | None:
    if not address or "@" not in address:
        return None
    local, domain = address.split("@", 1)
    visible = local[:2] if len(local) > 2 else local[:1]
    return f"{visible}{'•' * max(2, len(local) - len(visible))}@{domain}"


def masked_view(config: StudentConfig | None) -> dict:
    """Never expose the raw PRN, seat number or email to the browser."""
    if config is None:
        return {
            "prn_masked": None,
            "seat_number_masked": None,
            "email_masked": None,
            "configured": False,
        }
    return {
        "prn_masked": mask_identifier(config.prn_last4) if config.prn_ciphertext else None,
        "seat_number_masked": (
            mask_identifier(config.seat_number_last4) if config.seat_number_ciphertext else None
        ),
        "email_masked": mask_email(read_email(config)),
        "configured": bool(config.prn_ciphertext),
    }


def requires_configuration(db: Session, user: User) -> bool:
    config = get_config(db, user.id)
    if config is None:
        return True
    return not config.prn_ciphertext
