"""Response serialisers. These are the only shapes the frontend ever sees."""

from __future__ import annotations

from typing import Any

from app.models import (
    MonitoringJob,
    Notification,
    PortalCheck,
    PortalStateRecord,
    Result,
    ResultDocument,
    ResultSubject,
    StateTransition,
    User,
    WorkerHeartbeat,
)
from app.timeutils import aware


def _iso(value) -> str | None:
    moment = aware(value)
    return moment.isoformat() if moment else None


def user_public(user: User) -> dict[str, Any]:
    return {
        "id": user.id,
        "email": user.email,
        "display_name": user.display_name,
        "created_at": _iso(user.created_at),
        "last_login_at": _iso(user.last_login_at),
    }


def portal_state(state: PortalStateRecord | None, *, prn_configured: bool = True) -> dict[str, Any]:
    if state is None:
        return {
            "state": "NOT_CONFIGURED" if not prn_configured else "MONITORING_ACTIVE",
            "since": None,
            "season": None,
            "semester": None,
            "consecutive_failures": 0,
            "last_error": None,
        }
    return {
        "state": state.state.value,
        "since": _iso(state.since),
        "season": state.season,
        "semester": state.semester,
        "consecutive_failures": state.consecutive_failures,
        "last_error": state.last_error,
        "last_check_id": state.last_check_id,
    }


def monitoring_config(config) -> dict[str, Any]:
    if config is None:
        return {
            "enabled": False,
            "interval_seconds": 300,
            "paused_reason": None,
            "notify_on_declaration": True,
            "notify_on_otp": True,
            "notify_on_outage": True,
        }
    return {
        "enabled": config.enabled,
        "interval_seconds": config.interval_seconds,
        "paused_at": _iso(config.paused_at),
        "paused_reason": config.paused_reason,
        "notify_on_declaration": config.notify_on_declaration,
        "notify_on_otp": config.notify_on_otp,
        "notify_on_outage": config.notify_on_outage,
    }


def check_public(check: PortalCheck) -> dict[str, Any]:
    return {
        "id": check.id,
        "started_at": _iso(check.started_at),
        "finished_at": _iso(check.finished_at),
        "outcome": check.outcome.value if check.outcome else None,
        "success": check.success,
        "http_status": check.http_status,
        "latency_ms": check.latency_ms,
        "season": check.season,
        "semester": check.semester,
        "error_code": check.error_code,
        "error_message": check.error_message,
        "evidence": _sanitise_evidence(check.evidence),
    }


def _sanitise_evidence(evidence: dict | None) -> dict | None:
    if not evidence:
        return None
    blocked = {"prn", "seat", "seatno", "otp", "p", "siudbnm"}
    cleaned: dict[str, Any] = {}
    for key, value in list(evidence.items())[:12]:
        if key.lower() in blocked:
            continue
        if isinstance(value, (str, int, float, bool)) or value is None:
            cleaned[key] = value if not isinstance(value, str) else value[:200]
        elif isinstance(value, list):
            cleaned[key] = [str(v)[:60] for v in value[:8]]
        elif isinstance(value, dict):
            cleaned[key] = {
                k: (v if isinstance(v, (int, float, bool)) or v is None else str(v)[:80])
                for k, v in list(value.items())[:8]
            }
    return cleaned


def transition_public(transition: StateTransition) -> dict[str, Any]:
    return {
        "id": transition.id,
        "previous_state": transition.previous_state.value,
        "new_state": transition.new_state.value,
        "created_at": _iso(transition.created_at),
        "evidence": _sanitise_evidence(transition.evidence),
        "error_code": transition.error_code,
        "error_message": transition.error_message,
        "action_taken": transition.action_taken,
        "notification_sent": transition.notification_sent,
    }


def notification_public(notification: Notification) -> dict[str, Any]:
    return {
        "id": notification.id,
        "kind": notification.kind.value,
        "severity": notification.severity.value,
        "title": notification.title,
        "body": notification.body,
        "url": notification.url,
        "created_at": _iso(notification.created_at),
        "read_at": _iso(notification.read_at),
        "delivery_status": notification.delivery_status.value,
        "delivery_attempts": notification.delivery_attempts,
    }


def subject_public(subject: ResultSubject) -> dict[str, Any]:
    return {
        "id": subject.id,
        "code": subject.code,
        "name": subject.name,
        "marks": subject.marks,
        "max_marks": subject.max_marks,
        "grade": subject.grade,
        "grade_points": subject.grade_points,
        "credits": subject.credits,
        "status": subject.status,
        "is_backlog": subject.is_backlog,
    }


def document_public(document: ResultDocument) -> dict[str, Any]:
    return {
        "id": document.id,
        "filename": document.filename,
        "content_type": document.content_type,
        "size_bytes": document.size_bytes,
        "sha256": document.sha256,
        "created_at": _iso(document.created_at),
        "download_url": f"/api/results/documents/{document.id}",
    }


def result_public(result: Result, *, include_subjects: bool = True) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "id": result.id,
        "semester": result.semester,
        "season": result.season,
        "student_name": result.student_name,
        "prn_masked": result.prn_masked,
        "programme": result.programme,
        "institute": result.institute,
        "sgpa": result.sgpa,
        "cgpa": result.cgpa,
        "total_credits": result.total_credits,
        "status": result.status,
        "declared_on": result.declared_on,
        "source": result.source,
        "retrieved_at": _iso(result.retrieved_at),
        "is_current": result.is_current,
        "sgpa_source": (result.extraction_notes or {}).get("sgpa_source", "portal" if result.sgpa else "unavailable"),
        "documents": [document_public(d) for d in result.documents],
        "subjects": [subject_public(s) for s in result.subjects] if include_subjects else [],
        "backlog_count": sum(1 for s in result.subjects if s.is_backlog),
    }
    return payload


def job_public(job: MonitoringJob) -> dict[str, Any]:
    return {
        "id": job.id,
        "status": job.status.value,
        "trigger": job.trigger.value,
        "attempt": job.attempt,
        "scheduled_for": _iso(job.scheduled_for),
        "started_at": _iso(job.started_at),
        "finished_at": _iso(job.finished_at),
        "next_retry_at": _iso(job.next_retry_at),
        "error_code": job.error_code,
    }


def heartbeat_public(heartbeat: WorkerHeartbeat | None) -> dict[str, Any]:
    if heartbeat is None:
        return {"worker_id": None, "alive": False}
    return {
        "worker_id": heartbeat.worker_id,
        "hostname": heartbeat.hostname,
        "version": heartbeat.version,
        "started_at": _iso(heartbeat.started_at),
        "last_heartbeat_at": _iso(heartbeat.last_heartbeat_at),
        "last_check_at": _iso(heartbeat.last_check_at),
        "next_check_at": _iso(heartbeat.next_check_at),
        "checks_completed": heartbeat.checks_completed,
        "checks_failed": heartbeat.checks_failed,
        "last_error": heartbeat.last_error,
    }
