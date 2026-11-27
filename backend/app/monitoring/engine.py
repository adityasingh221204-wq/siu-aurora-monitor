"""Monitoring engine — the heart of the application.

Guarantees
----------
* One check per user at a time (database-backed lock, TTL protected).
* Every check is persisted, including failures. A failure is never recorded as
  a success.
* State transitions are recorded with evidence, action and notification flag.
* Notifications are emitted only on meaningful transitions and deduplicated in
  the database.
* The engine survives restarts: stale locks and running jobs are recovered.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.integrations.siu.adapter import SiuAdapter
from app.integrations.siu.models import ExtractedResult, PortalSnapshot
from app.logging_conf import get_logger
from app.models import (
    JobStatus,
    JobTrigger,
    MonitoringJob,
    PortalCheck,
    PortalLock,
    PortalObservation,
    PortalState,
    PortalStateRecord,
    Result,
    ResultDocument,
    ResultSubject,
    StateTransition,
    User,
    WorkerHeartbeat,
    utcnow,
)
from app.notifications import service as notifications
from app.realtime import bus
from app.services import audit, documents
from app.services.student import (
    ConfigurationError,
    ensure_monitoring,
    get_config,
    get_monitoring,
    read_prn,
    read_seat_number,
)
from app.timeutils import aware, seconds_since

from . import state_machine

logger = get_logger(__name__)

WORKER_ID = f"worker-{uuid.uuid4().hex[:10]}"


@dataclass
class CheckOutcome:
    status: str                      # succeeded | failed | skipped
    state: PortalState
    check_id: str | None = None
    job_id: str | None = None
    message: str | None = None
    result_id: str | None = None
    otp_required: bool = False
    evidence: dict = field(default_factory=dict)
    skipped_reason: str | None = None


class LockUnavailable(Exception):
    pass


# --- Locking -----------------------------------------------------------------

def acquire_lock(db: Session, user_id: str, ttl_seconds: int | None = None) -> str:
    """Acquire the per-user single-flight lock. Raises LockUnavailable."""
    ttl = ttl_seconds or settings.monitor_lock_ttl_seconds
    holder = uuid.uuid4().hex
    now = utcnow()
    existing = db.get(PortalLock, user_id)
    if existing is not None:
        expires = aware(existing.expires_at)
        if expires is not None and expires > now:
            raise LockUnavailable(f"check already running (expires in {int((expires - now).total_seconds())}s)")
        existing.holder = holder
        existing.acquired_at = now
        existing.expires_at = now + timedelta(seconds=ttl)
    else:
        db.add(PortalLock(user_id=user_id, holder=holder, acquired_at=now, expires_at=now + timedelta(seconds=ttl)))
    db.flush()
    return holder


def release_lock(db: Session, user_id: str, holder: str | None = None) -> None:
    lock = db.get(PortalLock, user_id)
    if lock is None:
        return
    if holder and lock.holder != holder:
        return
    db.delete(lock)
    db.flush()


def lock_status(db: Session, user_id: str) -> tuple[bool, int | None]:
    lock = db.get(PortalLock, user_id)
    if lock is None:
        return False, None
    expires = aware(lock.expires_at)
    if expires is None or expires <= utcnow():
        return False, None
    return True, seconds_since(lock.acquired_at)


# --- Helpers -----------------------------------------------------------------

def get_or_create_state(db: Session, user_id: str) -> PortalStateRecord:
    record = db.get(PortalStateRecord, user_id)
    if record is None:
        record = PortalStateRecord(user_id=user_id, state=PortalState.NOT_CONFIGURED, since=utcnow())
        db.add(record)
        db.flush()
    return record


def _record_transition(
    db: Session,
    *,
    user_id: str,
    previous: PortalState,
    new_state: PortalState,
    check_id: str | None,
    evidence: dict | None,
    error_code: str | None,
    error_message: str | None,
    action: str | None,
    notification_sent: bool,
) -> StateTransition:
    transition = StateTransition(
        user_id=user_id,
        previous_state=previous,
        new_state=new_state,
        check_id=check_id,
        evidence=evidence,
        error_code=error_code,
        error_message=(error_message or "")[:500] or None,
        action_taken=action,
        notification_sent=notification_sent,
    )
    db.add(transition)
    return transition


def _record_observation(db: Session, user_id: str, check_id: str | None, stage: str, snapshot: PortalSnapshot) -> None:
    evidence = snapshot.evidence or {}
    db.add(
        PortalObservation(
            user_id=user_id,
            check_id=check_id,
            stage=stage,
            fingerprint=str(evidence.get("fingerprint") or "unknown")[:64],
            http_status=snapshot.http_status,
            content_type=str(evidence.get("content_type") or "text/html")[:120],
            byte_length=evidence.get("response_length"),
            excerpt=str(evidence.get("excerpt") or "")[:500] or None,
        )
    )


def count_recent_checks(db: Session, user_id: str, hours: int = 1) -> int:
    cutoff = utcnow() - timedelta(hours=hours)
    return int(
        db.scalar(
            select(func.count(PortalCheck.id)).where(
                PortalCheck.user_id == user_id, PortalCheck.started_at >= cutoff
            )
        )
        or 0
    )


def compute_next_check(db: Session, user_id: str, interval_seconds: int) -> datetime | None:
    last = db.scalar(
        select(PortalCheck)
        .where(PortalCheck.user_id == user_id)
        .order_by(PortalCheck.started_at.desc())
        .limit(1)
    )
    if last is None:
        return utcnow()
    finished = aware(last.finished_at) or aware(last.started_at)
    if finished is None:
        return utcnow()
    return finished + timedelta(seconds=interval_seconds)


# --- Engine ------------------------------------------------------------------

class MonitorEngine:
    def __init__(self, adapter: SiuAdapter | None = None):
        self.adapter = adapter or SiuAdapter()

    async def run_check(
        self,
        db: Session,
        user_id: str,
        *,
        trigger: JobTrigger = JobTrigger.SCHEDULED,
        job: MonitoringJob | None = None,
        otp: str | None = None,
        seat_number_override: str | None = None,
    ) -> CheckOutcome:
        user = db.get(User, user_id)
        if user is None:
            return CheckOutcome(status="skipped", state=PortalState.UNKNOWN_PORTAL_STATE, skipped_reason="unknown_user")

        state_record = get_or_create_state(db, user_id)
        config = get_config(db, user_id)
        monitoring = get_monitoring(db, user_id) or ensure_monitoring(db, user_id, settings.monitor_interval_seconds)

        if not monitoring.enabled and trigger is JobTrigger.SCHEDULED:
            if state_record.state is not PortalState.MONITORING_PAUSED:
                self._transition_and_notify(
                    db, user_id, state_record, PortalState.MONITORING_PAUSED,
                    check_id=None, evidence={"reason": "monitoring_disabled"},
                    error_code=None, error_message=None, action="pause_monitoring",
                )
            return CheckOutcome(status="skipped", state=PortalState.MONITORING_PAUSED, skipped_reason="monitoring_disabled")

        try:
            holder = acquire_lock(db, user_id)
        except LockUnavailable as exc:
            return CheckOutcome(status="skipped", state=state_record.state, skipped_reason=str(exc))

        started = time.perf_counter()
        check = PortalCheck(user_id=user_id, job_id=job.id if job else None, started_at=utcnow(), success=False)
        db.add(check)
        db.flush()

        if job is not None:
            job.status = JobStatus.RUNNING
            job.started_at = utcnow()
            job.check_id = check.id
            db.flush()

        try:
            if config is None or not config.prn_ciphertext:
                outcome = self._finish_not_configured(db, user_id, state_record, check)
                return outcome

            # Respect the portal's tolerance: never exceed the hourly request cap.
            if count_recent_checks(db, user_id) > settings.siu_max_requests_per_hour and trigger is JobTrigger.SCHEDULED:
                check.finished_at = utcnow()
                check.outcome = state_record.state
                check.error_code = "HOURLY_CAP"
                check.error_message = "hourly portal request cap reached; check deferred"
                if job:
                    job.status = JobStatus.CANCELLED
                    job.finished_at = utcnow()
                    job.error_code = "HOURLY_CAP"
                db.flush()
                return CheckOutcome(
                    status="skipped", state=state_record.state, check_id=check.id,
                    job_id=job.id if job else None, skipped_reason="hourly_cap",
                )

            try:
                prn = read_prn(config)
                seat = seat_number_override or read_seat_number(config)
            except ConfigurationError:
                state_record.state = PortalState.AUTHENTICATION_ERROR
                state_record.last_error = "configuration_decryption_failed"
                db.flush()
                return CheckOutcome(
                    status="failed", state=PortalState.AUTHENTICATION_ERROR, check_id=check.id,
                    message="stored configuration could not be decrypted",
                )

            if trigger is JobTrigger.MANUAL and otp:
                return await self._retrieve_with_otp(db, user_id, state_record, check, config, prn, seat, otp)

            # Move to CHECKING so the UI reflects an in-flight check.
            db.flush()
            self._transition_and_notify(
                db, user_id, state_record, PortalState.CHECKING,
                check_id=check.id, evidence={"trigger": trigger.value},
                error_code=None, error_message=None, action="portal_probe",
            )
            db.commit()
            await bus.publish(user_id, "check_started", {"check_id": check.id, "trigger": trigger.value})

            snapshot = await self.adapter.probe(prn)
            detected = PortalState(snapshot.state)

            check.http_status = snapshot.http_status
            check.latency_ms = snapshot.latency_ms
            check.season = snapshot.season
            check.semester = config.semester
            check.response_fingerprint = str(snapshot.evidence.get("fingerprint") or "")[:64] or None
            check.response_length = snapshot.evidence.get("response_length")
            check.evidence = _bounded(snapshot.evidence)
            check.outcome = detected
            check.error_code = snapshot.error_code
            check.error_message = (snapshot.message or "")[:500] or None
            _record_observation(db, user_id, check.id, "prn_probe", snapshot)

            if config.season != snapshot.season:
                config.season = snapshot.season
            # The PRN is only considered verified once the portal actually
            # returns a seat/result form for it.
            if detected in (
                PortalState.RESULT_DETECTED,
                PortalState.SEAT_NUMBER_REQUIRED,
                PortalState.OTP_REQUIRED,
            ) and config.prn_verified_at is None:
                config.prn_verified_at = utcnow()
            if snapshot.season:
                state_record.season = snapshot.season

            result_id: str | None = None
            otp_required = detected is PortalState.OTP_REQUIRED

            # Automatically continue only when the portal permits it without
            # human input (no OTP required and a seat number is on file).
            otp_needed = bool(snapshot.otp_context and snapshot.otp_context.get("requires_otp"))
            should_retrieve = (
                detected in (PortalState.RESULT_DETECTED, PortalState.SEAT_NUMBER_REQUIRED)
                and bool(seat)
                and not otp_needed
            )
            if should_retrieve:
                result_id = await self._attempt_retrieval(
                    db, user_id, config, prn, seat, snapshot, check
                )
                if result_id:
                    detected = PortalState.RESULT_AVAILABLE

            if detected is PortalState.RESULT_DETECTED and not seat:
                detected = PortalState.SEAT_NUMBER_REQUIRED

            check.success = detected not in (
                PortalState.PORTAL_UNAVAILABLE, PortalState.NETWORK_ERROR,
                PortalState.UNKNOWN_PORTAL_STATE, PortalState.RATE_LIMITED,
                PortalState.SESSION_EXPIRED, PortalState.CAPTCHA_REQUIRED,
            )
            check.finished_at = utcnow()

            notification_sent = False
            if detected is not state_record.state:
                notification_sent = self._transition_and_notify(
                    db, user_id, state_record, detected,
                    check_id=check.id, evidence=_bounded(snapshot.evidence),
                    error_code=snapshot.error_code, error_message=snapshot.message,
                    action=_action_for(detected),
                )
            else:
                state_record.last_check_id = check.id
                state_record.updated_at = utcnow()
                state_record.consecutive_failures = 0 if check.success else state_record.consecutive_failures + 1
                state_record.last_error = (snapshot.message or "")[:255] or None

            if job:
                job.status = JobStatus.SUCCEEDED if check.success else JobStatus.FAILED
                job.finished_at = utcnow()
                job.error_code = snapshot.error_code
                job.error_detail = (snapshot.message or "")[:500] or None

            self._touch_heartbeat(db, success=check.success, user_id=user_id)
            db.commit()

            await bus.publish(
                user_id,
                "state_changed",
                {
                    "state": detected.value,
                    "previous": state_record.state.value,
                    "check_id": check.id,
                    "notification_sent": notification_sent,
                },
            )
            if notification_sent:
                await self._deliver_pending(db)

            elapsed = int((time.perf_counter() - started) * 1000)
            logger.info(
                "portal check complete",
                extra={"event": "check_complete", "state": detected.value, "check_id": check.id, "duration_ms": elapsed},
            )
            return CheckOutcome(
                status="succeeded" if check.success else "failed",
                state=detected,
                check_id=check.id,
                job_id=job.id if job else None,
                message=snapshot.message,
                result_id=result_id,
                otp_required=otp_required,
                evidence=_bounded(snapshot.evidence),
            )
        except Exception as exc:  # noqa: BLE001 - engine must never crash the worker
            logger.exception("monitoring check failed")
            db.rollback()
            return self._handle_failure(db, user_id, trigger, job, exc)
        finally:
            try:
                release_lock(db, user_id, holder)
                db.commit()
            except Exception:  # pragma: no cover - lock cleanup best effort
                db.rollback()

    # --- Internals ---------------------------------------------------------

    def _finish_not_configured(self, db: Session, user_id: str, state_record: PortalStateRecord, check: PortalCheck) -> CheckOutcome:
        check.finished_at = utcnow()
        check.outcome = PortalState.NOT_CONFIGURED
        check.success = True
        self._transition_and_notify(
            db, user_id, state_record, PortalState.NOT_CONFIGURED,
            check_id=check.id, evidence={"reason": "missing_prn"},
            error_code=None, error_message=None, action="await_configuration",
        )
        db.commit()
        return CheckOutcome(status="skipped", state=PortalState.NOT_CONFIGURED, check_id=check.id, skipped_reason="not_configured")

    async def _attempt_retrieval(
        self,
        db: Session,
        user_id: str,
        config,
        prn: str,
        seat: str,
        snapshot: PortalSnapshot,
        check: PortalCheck,
    ) -> str | None:
        context = snapshot.otp_context or {}
        if context.get("requires_otp"):
            return None
        # Do not re-download a result we already hold for this season/semester.
        existing = db.scalar(
            select(Result).where(
                Result.user_id == user_id,
                Result.season == (snapshot.season or config.season),
                Result.semester == config.semester,
            )
        )
        db.commit()
        result_snapshot, extracted = await self.adapter.retrieve_result(
            prn=prn,
            seat_number=seat,
            mrkexmid=context.get("mrkexmid"),
            siudbnm=context.get("siudbnm"),
            download_documents=existing is None,
        )
        if extracted is None:
            return None
        result = self.persist_result(db, user_id, extracted, check_id=check.id, season=snapshot.season)
        return result.id if result else None

    async def _retrieve_with_otp(
        self,
        db: Session,
        user_id: str,
        state_record: PortalStateRecord,
        check: PortalCheck,
        config,
        prn: str | None,
        seat: str | None,
        otp: str,
    ) -> CheckOutcome:
        if not prn or not seat:
            check.finished_at = utcnow()
            check.success = False
            check.error_code = "MISSING_CONFIGURATION"
            db.commit()
            return CheckOutcome(status="failed", state=PortalState.NOT_CONFIGURED, check_id=check.id)

        self._transition_and_notify(
            db, user_id, state_record, PortalState.RESULT_RETRIEVING,
            check_id=check.id, evidence={"stage": "otp_submitted"},
            error_code=None, error_message=None, action="retrieve_result",
        )
        db.commit()
        await bus.publish(user_id, "check_started", {"check_id": check.id, "trigger": "otp"})

        result_snapshot, extracted = await self.adapter.retrieve_result(
            prn=prn, seat_number=seat, otp=otp, download_documents=True
        )
        check.http_status = result_snapshot.http_status
        check.season = result_snapshot.season
        check.evidence = _bounded(result_snapshot.evidence)
        check.finished_at = utcnow()
        check.outcome = PortalState(result_snapshot.state)

        if extracted is None:
            check.success = False
            check.error_code = result_snapshot.error_code or "OTP_RETRIEVAL_FAILED"
            check.error_message = (result_snapshot.message or "")[:500] or None
            from app.models import OtpSession, OtpStatus

            session_row = db.scalar(
                select(OtpSession)
                .where(OtpSession.user_id == user_id, OtpSession.status == OtpStatus.PENDING)
                .order_by(OtpSession.created_at.desc())
                .limit(1)
            )
            if session_row is not None:
                session_row.attempts += 1
                session_row.last_error = check.error_code
                if session_row.attempts >= settings.otp_max_attempts:
                    session_row.status = OtpStatus.FAILED
            self._transition_and_notify(
                db, user_id, state_record, PortalState(result_snapshot.state),
                check_id=check.id, evidence=_bounded(result_snapshot.evidence),
                error_code=check.error_code, error_message=result_snapshot.message,
                action="report_verification_failure",
            )
            db.commit()
            return CheckOutcome(
                status="failed", state=PortalState(result_snapshot.state), check_id=check.id,
                message=result_snapshot.message,
            )

        result = self.persist_result(db, user_id, extracted, check_id=check.id, season=result_snapshot.season)
        from app.models import OtpSession, OtpStatus

        session_row = db.scalar(
            select(OtpSession)
            .where(OtpSession.user_id == user_id, OtpSession.status == OtpStatus.PENDING)
            .order_by(OtpSession.created_at.desc())
            .limit(1)
        )
        if session_row is not None:
            session_row.status = OtpStatus.CONSUMED
            session_row.consumed_at = utcnow()

        check.success = True
        check.outcome = PortalState.RESULT_AVAILABLE
        self._transition_and_notify(
            db, user_id, state_record, PortalState.RESULT_AVAILABLE,
            check_id=check.id, evidence=_bounded(result_snapshot.evidence),
            error_code=None, error_message=None, action="store_result",
        )
        self._touch_heartbeat(db, success=True, user_id=user_id)
        db.commit()
        await bus.publish(user_id, "state_changed", {"state": PortalState.RESULT_AVAILABLE.value, "check_id": check.id})
        await self._deliver_pending(db)
        return CheckOutcome(
            status="succeeded", state=PortalState.RESULT_AVAILABLE, check_id=check.id,
            result_id=result.id if result else None, message=result_snapshot.message,
        )

    def persist_result(
        self, db: Session, user_id: str, extracted: ExtractedResult, *, check_id: str | None, season: str | None
    ) -> Result | None:
        existing = db.scalar(
            select(Result).where(
                Result.user_id == user_id,
                Result.season == (season or extracted.season),
                Result.semester == extracted.semester,
            )
        )
        if existing is not None and existing.raw_sha256 == extracted.raw_sha256:
            return existing

        result = existing or Result(user_id=user_id)
        result.season = season or extracted.season
        result.semester = extracted.semester
        result.student_name = extracted.student_name
        result.prn_masked = extracted.prn_masked
        result.programme = extracted.programme
        result.institute = extracted.institute
        result.sgpa = extracted.sgpa
        result.cgpa = extracted.cgpa
        result.total_credits = extracted.total_credits
        result.status = extracted.status
        result.declared_on = extracted.declared_on
        result.raw_sha256 = extracted.raw_sha256
        result.extraction_notes = _bounded(extracted.notes)
        result.retrieved_at = utcnow()
        result.check_id = check_id
        result.is_current = True
        if existing is None:
            db.add(result)
        db.flush()

        for subject in list(result.subjects):
            db.delete(subject)
        db.flush()
        for position, subject in enumerate(extracted.subjects):
            db.add(
                ResultSubject(
                    result_id=result.id,
                    position=position,
                    code=subject.code,
                    name=subject.name,
                    marks=subject.marks,
                    max_marks=subject.max_marks,
                    grade=subject.grade,
                    grade_points=subject.grade_points,
                    credits=subject.credits,
                    status=subject.status,
                    is_backlog=subject.is_backlog,
                    raw_cells=subject.raw_cells,
                )
            )

        for payload in extracted.documents:
            try:
                stored = documents.store_document(
                    result_id=result.id,
                    filename=payload.filename,
                    content=payload.content,
                    content_type=payload.content_type,
                    source_kind=payload.source_kind,
                )
            except documents.DocumentValidationError as exc:
                logger.warning("document rejected: %s", exc)
                continue
            db.add(
                ResultDocument(
                    result_id=result.id,
                    filename=stored.filename,
                    content_type=stored.content_type,
                    size_bytes=stored.size_bytes,
                    storage_key=stored.storage_key,
                    sha256=stored.sha256,
                    source_kind=payload.source_kind,
                )
            )
        db.flush()
        audit.record(
            db, "result_persisted", user_id=user_id, actor="worker",
            detail={"result_id": result.id, "semester": result.semester, "season": result.season,
                    "subjects": len(extracted.subjects), "sgpa": result.sgpa},
        )
        return result

    def _transition_and_notify(
        self,
        db: Session,
        user_id: str,
        state_record: PortalStateRecord,
        detected: PortalState,
        *,
        check_id: str | None,
        evidence: dict | None,
        error_code: str | None,
        error_message: str | None,
        action: str | None,
    ) -> bool:
        config = get_config(db, user_id)
        monitoring = get_monitoring(db, user_id)
        previous = state_record.state
        ctx = state_machine.CheckContext(
            semester=config.semester if config else None,
            season=state_record.season or (config.season if config else None),
            previous_state=previous,
            consecutive_failures=state_record.consecutive_failures,
            state_age_seconds=seconds_since(state_record.since),
            portal_outage_notify_seconds=settings.portal_outage_notify_seconds,
        )
        plan = state_machine.plan(previous, detected, ctx, error_message)

        notification_created = False
        if plan.notification is not None:
            if self._notifications_allowed(plan.notification.kind, monitoring):
                notification = notifications.emit(db, user_id, plan.notification)
                notification_created = notification is not None

        if plan.record:
            state_record.state = detected
            state_record.since = utcnow()
            state_record.consecutive_failures = 0 if detected not in state_machine.FAILURE_STATES else state_record.consecutive_failures + 1
            state_record.last_error = (error_message or "")[:255] or None
            _record_transition(
                db, user_id=user_id, previous=previous, new_state=detected, check_id=check_id,
                evidence={**(evidence or {}), "unexpected_transition": plan.unexpected},
                error_code=error_code, error_message=error_message, action=action,
                notification_sent=notification_created,
            )
        state_record.last_check_id = check_id
        state_record.updated_at = utcnow()
        db.flush()
        return notification_created

    @staticmethod
    def _notifications_allowed(kind, monitoring) -> bool:
        if monitoring is None:
            return True
        if kind.value == "result_declared" and not monitoring.notify_on_declaration:
            return False
        if kind.value == "otp_required" and not monitoring.notify_on_otp:
            return False
        if kind.value == "portal_outage" and not monitoring.notify_on_outage:
            return False
        return True

    def _handle_failure(self, db: Session, user_id: str, trigger: JobTrigger, job: MonitoringJob | None, exc: Exception) -> CheckOutcome:
        from app.integrations.siu import exceptions as siu_exc

        if isinstance(exc, siu_exc.RateLimited):
            state, code = PortalState.RATE_LIMITED, exc.code
        elif isinstance(exc, (siu_exc.PortalUnavailable, siu_exc.PortalTimeout)):
            state, code = PortalState.PORTAL_UNAVAILABLE, exc.code
        elif isinstance(exc, siu_exc.NetworkFailure):
            state, code = PortalState.NETWORK_ERROR, exc.code
        elif isinstance(exc, siu_exc.CaptchaRequired):
            state, code = PortalState.CAPTCHA_REQUIRED, exc.code
        elif isinstance(exc, siu_exc.SessionExpired):
            state, code = PortalState.SESSION_EXPIRED, exc.code
        else:
            state, code = PortalState.UNKNOWN_PORTAL_STATE, "ENGINE_EXCEPTION"

        try:
            state_record = get_or_create_state(db, user_id)
            self._transition_and_notify(
                db, user_id, state_record, state,
                check_id=None, evidence={"unhandled": type(exc).__name__},
                error_code=code, error_message=str(exc)[:300], action="retry_with_backoff",
            )
            if job is not None:
                job.status = JobStatus.FAILED
                job.finished_at = utcnow()
                job.error_code = code
                job.error_detail = str(exc)[:500]
                backoff = min(settings.monitor_interval_seconds * (2 ** max(job.attempt - 1, 0)), 900)
                job.next_retry_at = utcnow() + timedelta(seconds=backoff)
            self._touch_heartbeat(db, success=False, user_id=user_id)
            db.commit()
            audit.record(db, "check_failed", user_id=user_id, actor="worker",
                         detail={"code": code, "exception": type(exc).__name__})
            db.commit()
        except Exception:  # pragma: no cover - last resort
            db.rollback()
        return CheckOutcome(status="failed", state=state, message=str(exc)[:300], evidence={"error_code": code})

    async def _deliver_pending(self, db: Session) -> None:
        try:
            await notifications.deliver_pending(db)
        except Exception:  # pragma: no cover - delivery must not break monitoring
            logger.exception("notification delivery failed")
            db.rollback()

    def _touch_heartbeat(self, db: Session, *, success: bool, user_id: str) -> None:
        heartbeat = db.get(WorkerHeartbeat, WORKER_ID)
        if heartbeat is None:
            heartbeat = WorkerHeartbeat(worker_id=WORKER_ID)
            db.add(heartbeat)
        heartbeat.last_heartbeat_at = utcnow()
        heartbeat.last_check_at = utcnow()
        if success:
            heartbeat.checks_completed = (heartbeat.checks_completed or 0) + 1
        else:
            heartbeat.checks_failed = (heartbeat.checks_failed or 0) + 1
        monitoring = get_monitoring(db, user_id)
        if monitoring is not None:
            heartbeat.next_check_at = compute_next_check(db, user_id, monitoring.interval_seconds)
        db.flush()


def _action_for(state: PortalState) -> str:
    mapping = {
        PortalState.NOT_DECLARED: "record_observation",
        PortalState.RESULT_DETECTED: "notify_and_retrieve",
        PortalState.SEAT_NUMBER_REQUIRED: "await_seat_number",
        PortalState.FEEDBACK_PENDING: "await_user_feedback",
        PortalState.OTP_REQUIRED: "await_manual_otp",
        PortalState.RESULT_AVAILABLE: "store_result",
        PortalState.PORTAL_UNAVAILABLE: "retry_with_backoff",
        PortalState.UNKNOWN_PORTAL_STATE: "capture_diagnostics",
    }
    return mapping.get(state, "record_observation")


def _bounded(payload: Any, limit: int = 2000) -> Any:
    """Keep JSON evidence small and free of oversized payloads."""
    import json

    try:
        encoded = json.dumps(payload, default=str)
    except (TypeError, ValueError):
        return {"truncated": True}
    if len(encoded) > limit:
        return {"truncated": True, "preview": encoded[:limit]}
    return payload


engine = MonitorEngine()
