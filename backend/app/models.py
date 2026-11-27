"""Normalised persistence model.

Design notes
------------
* Sensitive student fields (PRN, seat number, email) are stored Fernet-encrypted
  in ``*_ciphertext`` columns and are never selected for API output.
* OTP values are never persisted. ``OtpSession`` stores only the metadata needed
  to resume a legitimate verification flow.
* ``PortalLock`` gives us atomic single-flight across processes without relying
  on PostgreSQL-only advisory locks, so the same code path works on SQLite.
"""

from __future__ import annotations

import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    DateTime,
    Enum as SAEnum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_id() -> str:
    return uuid.uuid4().hex


class PortalState(str, enum.Enum):
    NOT_CONFIGURED = "NOT_CONFIGURED"
    MONITORING_ACTIVE = "MONITORING_ACTIVE"
    CHECKING = "CHECKING"
    NOT_DECLARED = "NOT_DECLARED"
    RESULT_DETECTED = "RESULT_DETECTED"
    SEAT_NUMBER_REQUIRED = "SEAT_NUMBER_REQUIRED"
    FEEDBACK_PENDING = "FEEDBACK_PENDING"
    OTP_REQUIRED = "OTP_REQUIRED"
    OTP_SUBMITTED = "OTP_SUBMITTED"
    RESULT_RETRIEVING = "RESULT_RETRIEVING"
    RESULT_AVAILABLE = "RESULT_AVAILABLE"
    PORTAL_UNAVAILABLE = "PORTAL_UNAVAILABLE"
    NETWORK_ERROR = "NETWORK_ERROR"
    SESSION_EXPIRED = "SESSION_EXPIRED"
    INVALID_PRN = "INVALID_PRN"
    INVALID_SEAT_NUMBER = "INVALID_SEAT_NUMBER"
    AUTHENTICATION_ERROR = "AUTHENTICATION_ERROR"
    RATE_LIMITED = "RATE_LIMITED"
    CAPTCHA_REQUIRED = "CAPTCHA_REQUIRED"
    UNKNOWN_PORTAL_STATE = "UNKNOWN_PORTAL_STATE"
    MONITORING_PAUSED = "MONITORING_PAUSED"


class JobStatus(str, enum.Enum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


class JobTrigger(str, enum.Enum):
    SCHEDULED = "scheduled"
    MANUAL = "manual"
    RETRY = "retry"
    RECOVERY = "recovery"


class NotificationKind(str, enum.Enum):
    RESULT_DECLARED = "result_declared"
    FEEDBACK_PENDING = "feedback_pending"
    OTP_REQUIRED = "otp_required"
    VERIFICATION_FAILED = "verification_failed"
    RESULT_AVAILABLE = "result_available"
    PORTAL_OUTAGE = "portal_outage"
    UNKNOWN_STATE = "unknown_state"
    MONITORING_STOPPED = "monitoring_stopped"
    CONFIG_INVALID = "config_invalid"
    SYSTEM = "system"


class NotificationSeverity(str, enum.Enum):
    INFO = "info"
    ACTION = "action"
    WARNING = "warning"
    ERROR = "error"


class DeliveryStatus(str, enum.Enum):
    PENDING = "pending"
    SENT = "sent"
    FAILED = "failed"
    SKIPPED = "skipped"


class OtpStatus(str, enum.Enum):
    PENDING = "pending"
    SUBMITTED = "submitted"
    EXPIRED = "expired"
    FAILED = "failed"
    CONSUMED = "consumed"


def _enum(enum_cls, name: str) -> SAEnum:
    return SAEnum(enum_cls, name=name, native_enum=False, length=48, validate_strings=True)


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    email: Mapped[str | None] = mapped_column(String(320), unique=True, nullable=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(120))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    session_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    failed_login_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    config: Mapped["StudentConfig | None"] = relationship(back_populates="user", uselist=False)


class StudentConfig(Base):
    __tablename__ = "student_configs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    prn_ciphertext: Mapped[str | None] = mapped_column(Text)
    prn_last4: Mapped[str | None] = mapped_column(String(4))
    seat_number_ciphertext: Mapped[str | None] = mapped_column(Text)
    seat_number_last4: Mapped[str | None] = mapped_column(String(4))
    email_ciphertext: Mapped[str | None] = mapped_column(Text)
    email_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    semester: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    institute: Mapped[str | None] = mapped_column(String(160))
    programme: Mapped[str | None] = mapped_column(String(160))
    batch: Mapped[str | None] = mapped_column(String(40))
    season: Mapped[str | None] = mapped_column(String(80))
    prn_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    user: Mapped[User] = relationship(back_populates="config")


class MonitoringConfig(Base):
    __tablename__ = "monitoring_configs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    interval_seconds: Mapped[int] = mapped_column(Integer, default=300, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    paused_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    paused_reason: Mapped[str | None] = mapped_column(String(255))
    notify_on_declaration: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notify_on_otp: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notify_on_outage: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class PortalLock(Base):
    """Atomic single-flight guard: one monitoring check per user at a time."""

    __tablename__ = "portal_locks"

    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    holder: Mapped[str] = mapped_column(String(64), nullable=False)
    acquired_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class MonitoringJob(Base):
    __tablename__ = "monitoring_jobs"
    __table_args__ = (
        Index("ix_jobs_user_status", "user_id", "status"),
        Index("ix_jobs_scheduled", "status", "scheduled_for"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    status: Mapped[JobStatus] = mapped_column(_enum(JobStatus, "job_status"), default=JobStatus.QUEUED, nullable=False)
    trigger: Mapped[JobTrigger] = mapped_column(_enum(JobTrigger, "job_trigger"), default=JobTrigger.SCHEDULED, nullable=False)
    attempt: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    scheduled_for: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(String(64))
    error_detail: Mapped[str | None] = mapped_column(String(500))
    check_id: Mapped[str | None] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class PortalCheck(Base):
    __tablename__ = "portal_checks"
    __table_args__ = (Index("ix_checks_user_time", "user_id", "started_at"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    job_id: Mapped[str | None] = mapped_column(ForeignKey("monitoring_jobs.id", ondelete="SET NULL"))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    outcome: Mapped[PortalState | None] = mapped_column(_enum(PortalState, "check_outcome"))
    success: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    http_status: Mapped[int | None] = mapped_column(Integer)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    season: Mapped[str | None] = mapped_column(String(80))
    semester: Mapped[int | None] = mapped_column(Integer)
    response_fingerprint: Mapped[str | None] = mapped_column(String(64))
    response_length: Mapped[int | None] = mapped_column(Integer)
    evidence: Mapped[dict | None] = mapped_column(JSON)
    error_code: Mapped[str | None] = mapped_column(String(64))
    error_message: Mapped[str | None] = mapped_column(String(500))


class PortalStateRecord(Base):
    __tablename__ = "portal_states"

    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    state: Mapped[PortalState] = mapped_column(_enum(PortalState, "portal_state"), default=PortalState.NOT_CONFIGURED, nullable=False)
    since: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    last_check_id: Mapped[str | None] = mapped_column(String(32))
    season: Mapped[str | None] = mapped_column(String(80))
    semester: Mapped[int | None] = mapped_column(Integer)
    last_error: Mapped[str | None] = mapped_column(String(255))
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class StateTransition(Base):
    __tablename__ = "state_transitions"
    __table_args__ = (Index("ix_transitions_user_time", "user_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    previous_state: Mapped[PortalState] = mapped_column(_enum(PortalState, "transition_from"), nullable=False)
    new_state: Mapped[PortalState] = mapped_column(_enum(PortalState, "transition_to"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    check_id: Mapped[str | None] = mapped_column(String(32))
    evidence: Mapped[dict | None] = mapped_column(JSON)
    error_code: Mapped[str | None] = mapped_column(String(64))
    error_message: Mapped[str | None] = mapped_column(String(500))
    action_taken: Mapped[str | None] = mapped_column(String(255))
    notification_sent: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (
        UniqueConstraint("user_id", "dedupe_key", name="uq_notification_dedupe"),
        Index("ix_notifications_user_time", "user_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    kind: Mapped[NotificationKind] = mapped_column(_enum(NotificationKind, "notification_kind"), nullable=False)
    severity: Mapped[NotificationSeverity] = mapped_column(_enum(NotificationSeverity, "notification_severity"), default=NotificationSeverity.INFO, nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    dedupe_key: Mapped[str] = mapped_column(String(160), nullable=False)
    url: Mapped[str | None] = mapped_column(String(255))
    payload: Mapped[dict | None] = mapped_column(JSON)
    delivery_status: Mapped[DeliveryStatus] = mapped_column(_enum(DeliveryStatus, "delivery_status"), default=DeliveryStatus.PENDING, nullable=False)
    delivery_attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_delivery_error: Mapped[str | None] = mapped_column(String(255))
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DeviceSubscription(Base):
    __tablename__ = "device_subscriptions"
    __table_args__ = (Index("ix_devices_user", "user_id", "revoked_at"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    endpoint: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    p256dh: Mapped[str] = mapped_column(String(255), nullable=False)
    auth: Mapped[str] = mapped_column(String(255), nullable=False)
    user_agent: Mapped[str | None] = mapped_column(String(255))
    label: Mapped[str | None] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OtpSession(Base):
    """Metadata only. The OTP value itself is never written to the database."""

    __tablename__ = "otp_sessions"
    __table_args__ = (Index("ix_otp_user_status", "user_id", "status"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    check_id: Mapped[str | None] = mapped_column(String(32))
    mrkexmid: Mapped[str | None] = mapped_column(String(64))
    siudbnm: Mapped[str | None] = mapped_column(String(80))
    seat_number_ciphertext: Mapped[str | None] = mapped_column(Text)
    season: Mapped[str | None] = mapped_column(String(80))
    status: Mapped[OtpStatus] = mapped_column(_enum(OtpStatus, "otp_status"), default=OtpStatus.PENDING, nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(String(255))


class Result(Base):
    __tablename__ = "results"
    __table_args__ = (
        UniqueConstraint("user_id", "semester", "season", name="uq_result_semester"),
        Index("ix_results_user_time", "user_id", "retrieved_at"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    semester: Mapped[int | None] = mapped_column(Integer)
    season: Mapped[str | None] = mapped_column(String(80))
    student_name: Mapped[str | None] = mapped_column(String(160))
    prn_masked: Mapped[str | None] = mapped_column(String(24))
    programme: Mapped[str | None] = mapped_column(String(160))
    institute: Mapped[str | None] = mapped_column(String(160))
    sgpa: Mapped[float | None] = mapped_column(Float)
    cgpa: Mapped[float | None] = mapped_column(Float)
    total_credits: Mapped[float | None] = mapped_column(Float)
    status: Mapped[str | None] = mapped_column(String(80))
    declared_on: Mapped[str | None] = mapped_column(String(40))
    source: Mapped[str] = mapped_column(String(40), default="siu_portal", nullable=False)
    raw_sha256: Mapped[str | None] = mapped_column(String(64))
    extraction_notes: Mapped[dict | None] = mapped_column(JSON)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    check_id: Mapped[str | None] = mapped_column(String(32))
    is_current: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    subjects: Mapped[list["ResultSubject"]] = relationship(
        back_populates="result", cascade="all, delete-orphan", order_by="ResultSubject.position"
    )
    documents: Mapped[list["ResultDocument"]] = relationship(
        back_populates="result", cascade="all, delete-orphan"
    )


class ResultSubject(Base):
    __tablename__ = "result_subjects"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    result_id: Mapped[str] = mapped_column(ForeignKey("results.id", ondelete="CASCADE"), nullable=False)
    position: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    code: Mapped[str | None] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    marks: Mapped[str | None] = mapped_column(String(40))
    max_marks: Mapped[str | None] = mapped_column(String(40))
    grade: Mapped[str | None] = mapped_column(String(12))
    grade_points: Mapped[float | None] = mapped_column(Float)
    credits: Mapped[float | None] = mapped_column(Float)
    status: Mapped[str | None] = mapped_column(String(40))
    is_backlog: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    raw_cells: Mapped[dict | None] = mapped_column(JSON)

    result: Mapped[Result] = relationship(back_populates="subjects")


class ResultDocument(Base):
    __tablename__ = "result_documents"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    result_id: Mapped[str] = mapped_column(ForeignKey("results.id", ondelete="CASCADE"), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    storage_key: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    source_kind: Mapped[str] = mapped_column(String(40), default="portal_download", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    result: Mapped[Result] = relationship(back_populates="documents")


class AuditEvent(Base):
    __tablename__ = "audit_events"
    __table_args__ = (Index("ix_audit_user_time", "user_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    event: Mapped[str] = mapped_column(String(80), nullable=False)
    actor: Mapped[str] = mapped_column(String(40), default="system", nullable=False)
    ip_hash: Mapped[str | None] = mapped_column(String(64))
    detail: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class WorkerHeartbeat(Base):
    __tablename__ = "worker_heartbeats"

    worker_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    hostname: Mapped[str | None] = mapped_column(String(120))
    version: Mapped[str | None] = mapped_column(String(32))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    last_heartbeat_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    last_check_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_check_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    checks_completed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    checks_failed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_error: Mapped[str | None] = mapped_column(String(255))


class PortalObservation(Base):
    """Sanitised record of raw portal responses, used to detect layout drift.

    Never stores PRN, seat number or OTP. Only a hash, length, and a bounded
    excerpt of non-identifying status text.
    """

    __tablename__ = "portal_observations"
    __table_args__ = (Index("ix_observations_fingerprint", "fingerprint"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    check_id: Mapped[str | None] = mapped_column(String(32))
    stage: Mapped[str] = mapped_column(String(40), nullable=False)
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    http_status: Mapped[int | None] = mapped_column(Integer)
    content_type: Mapped[str | None] = mapped_column(String(120))
    byte_length: Mapped[int | None] = mapped_column(Integer)
    excerpt: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
