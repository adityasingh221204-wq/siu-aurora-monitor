"""Validated request bodies."""

from __future__ import annotations

import re

from pydantic import BaseModel, Field, field_validator

PRN_PATTERN = re.compile(r"^[0-9A-Za-z]{6,20}$")
SEAT_PATTERN = re.compile(r"^[0-9A-Za-z\-/]{1,20}$")
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")


class SetupRequest(BaseModel):
    password: str = Field(min_length=12, max_length=256)
    setup_token: str = Field(min_length=1, max_length=256)
    email: str | None = Field(default=None, max_length=320)
    display_name: str | None = Field(default=None, max_length=120)
    prn: str | None = Field(default=None, max_length=20)
    seat_number: str | None = Field(default=None, max_length=20)

    @field_validator("email")
    @classmethod
    def _email(cls, value: str | None) -> str | None:
        if value and not EMAIL_PATTERN.match(value):
            raise ValueError("invalid email address")
        return value.lower() if value else None

    @field_validator("prn")
    @classmethod
    def _prn(cls, value: str | None) -> str | None:
        if value and not PRN_PATTERN.match(value.strip()):
            raise ValueError("PRN must be 6-20 alphanumeric characters")
        return value.strip() if value else None


class LoginRequest(BaseModel):
    password: str = Field(min_length=1, max_length=256)


class ResetPasswordRequest(BaseModel):
    """Owner-initiated reset. Authorised by the server-side setup token, never
    by anything a browser can mint."""

    setup_token: str = Field(min_length=1, max_length=256)
    password: str = Field(min_length=12, max_length=256)


class StudentConfigUpdate(BaseModel):
    prn: str | None = Field(default=None, max_length=20)
    seat_number: str | None = Field(default=None, max_length=20)
    semester: int | None = Field(default=None, ge=1, le=12)
    institute: str | None = Field(default=None, max_length=160)
    programme: str | None = Field(default=None, max_length=160)
    batch: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=320)
    email_enabled: bool | None = None

    @field_validator("prn")
    @classmethod
    def _prn(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            return None
        if not PRN_PATTERN.match(value):
            raise ValueError("PRN must be 6-20 alphanumeric characters")
        return value

    @field_validator("seat_number")
    @classmethod
    def _seat(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            return None
        if not SEAT_PATTERN.match(value):
            raise ValueError("seat number format is not valid")
        return value

    @field_validator("email")
    @classmethod
    def _email(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            return None
        if not EMAIL_PATTERN.match(value):
            raise ValueError("invalid email address")
        return value.lower()


class MonitoringUpdate(BaseModel):
    interval_seconds: int | None = Field(default=None, ge=120, le=3600)
    enabled: bool | None = None
    notify_on_declaration: bool | None = None
    notify_on_otp: bool | None = None
    notify_on_outage: bool | None = None
    paused_reason: str | None = Field(default=None, max_length=255)


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=12, max_length=256)


class OtpSubmit(BaseModel):
    otp: str = Field(min_length=4, max_length=12)

    @field_validator("otp")
    @classmethod
    def _digits(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned.isdigit():
            raise ValueError("OTP must contain digits only")
        return cleaned


class PushSubscriptionRequest(BaseModel):
    endpoint: str = Field(min_length=10, max_length=2048)
    keys: dict[str, str]
    user_agent: str | None = Field(default=None, max_length=255)
    label: str | None = Field(default=None, max_length=80)

    @field_validator("keys")
    @classmethod
    def _keys(cls, value: dict[str, str]) -> dict[str, str]:
        if "p256dh" not in value or "auth" not in value:
            raise ValueError("subscription keys must include p256dh and auth")
        return value


class UnsubscribeRequest(BaseModel):
    endpoint: str = Field(min_length=10, max_length=2048)


class ReadRequest(BaseModel):
    notification_id: str | None = Field(default=None, max_length=64)


class DataDeletionRequest(BaseModel):
    delete_results: bool = True
    delete_notifications: bool = True
    confirmation: str = Field(min_length=1, max_length=32)
