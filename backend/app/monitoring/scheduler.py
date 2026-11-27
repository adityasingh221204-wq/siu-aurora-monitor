"""Persistent monitoring scheduler.

The scheduler lives inside the backend process (APScheduler) and is designed for
an always-on container (Render/Fly/Railway/Docker). It is *not* dependent on any
user device.

On start-up it recovers stale locks and orphaned jobs, so a restart resumes
monitoring rather than losing it. A PostgreSQL advisory-lock alternative is not
used because the per-user ``PortalLock`` row already gives atomic single-flight
across replicas.
"""

from __future__ import annotations

import asyncio
import socket
from datetime import timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy import select

from app.config import settings
from app.db import session_scope
from app.logging_conf import get_logger
from app.models import (
    JobStatus,
    JobTrigger,
    MonitoringJob,
    PortalLock,
    PortalState,
    PortalStateRecord,
    StateTransition,
    User,
    WorkerHeartbeat,
    utcnow,
)
from app.monitoring.engine import WORKER_ID, compute_next_check, engine, lock_status
from app.notifications.service import deliver_pending
from app.services.student import get_config, get_monitoring
from app.timeutils import aware, utcnow as now_utc

logger = get_logger(__name__)


class MonitoringScheduler:
    def __init__(self) -> None:
        self._scheduler = AsyncIOScheduler(timezone="UTC")
        self._tick_lock = asyncio.Lock()
        self._started = False
        self._last_tick: str | None = None

    async def start(self) -> None:
        if self._started:
            return
        await asyncio.to_thread(self._recover)
        self._scheduler.add_job(
            self._safe_tick,
            trigger=IntervalTrigger(seconds=settings.worker_poll_seconds),
            id="monitor-tick",
            max_instances=1,
            coalesce=True,
            misfire_grace_time=60,
        )
        self._scheduler.add_job(
            self._safe_tick,
            trigger="date",
            run_date=now_utc() + timedelta(seconds=5),
            id="monitor-first-tick",
        )
        self._scheduler.start()
        self._started = True
        logger.info("monitoring scheduler started (interval=%ss)", settings.worker_poll_seconds)

    async def stop(self) -> None:
        if self._scheduler.running:
            self._scheduler.shutdown(wait=False)
        self._started = False

    def health(self) -> dict:
        return {
            "running": self._started and self._scheduler.running,
            "worker_id": WORKER_ID,
            "last_tick": self._last_tick,
            "jobs": [j.id for j in self._scheduler.get_jobs()] if self._started else [],
        }

    async def _safe_tick(self) -> None:
        if self._tick_lock.locked():
            logger.debug("tick skipped: previous tick still running")
            return
        async with self._tick_lock:
            try:
                await self.tick()
            except Exception:  # pragma: no cover - scheduler must not die
                logger.exception("scheduler tick failed")

    async def tick(self) -> None:
        self._last_tick = utcnow().isoformat()
        due: list[tuple[str, str]] = []

        with session_scope() as db:
            self._update_heartbeat(db)
            users = db.scalars(select(User).where(User.is_active.is_(True))).all()
            for user in users:
                config = get_config(db, user.id)
                monitoring = get_monitoring(db, user.id)
                if monitoring is None or not monitoring.enabled:
                    continue
                if config is None or not config.prn_ciphertext:
                    continue
                locked, _ = lock_status(db, user.id)
                if locked:
                    continue
                running = db.scalar(
                    select(MonitoringJob).where(
                        MonitoringJob.user_id == user.id,
                        MonitoringJob.status == JobStatus.RUNNING,
                    )
                )
                if running is not None:
                    started = aware(running.started_at)
                    if started and (utcnow() - started).total_seconds() < settings.monitor_stale_job_seconds:
                        continue
                    running.status = JobStatus.FAILED
                    running.finished_at = utcnow()
                    running.error_code = "STALE_JOB"
                    db.flush()

                next_at = compute_next_check(db, user.id, monitoring.interval_seconds)
                if next_at is not None and aware(next_at) > utcnow():
                    continue

                job = MonitoringJob(user_id=user.id, trigger=JobTrigger.SCHEDULED, status=JobStatus.QUEUED)
                db.add(job)
                db.flush()
                due.append((user.id, job.id))

        for user_id, job_id in due:
            await self._run_job(user_id, job_id)

        with session_scope() as db:
            try:
                await deliver_pending(db)
            except Exception:  # pragma: no cover
                logger.exception("pending notification delivery failed")

    async def _run_job(self, user_id: str, job_id: str) -> None:
        # The engine manages its own transaction boundaries so a long portal
        # request never holds a database transaction open.
        with session_scope() as db:
            job = db.get(MonitoringJob, job_id)
            if job is None:
                return
            job.status = JobStatus.RUNNING
            job.started_at = utcnow()
            db.flush()
        db_session = session_scope()
        db = db_session.__enter__()
        try:
            outcome = await engine.run_check(db, user_id, trigger=JobTrigger.SCHEDULED, job=db.get(MonitoringJob, job_id))
            logger.info(
                "scheduled check finished",
                extra={"event": "scheduled_check", "state": outcome.state.value, "job_id": job_id},
            )
        finally:
            db_session.__exit__(None, None, None)

    def _update_heartbeat(self, db) -> None:
        heartbeat = db.get(WorkerHeartbeat, WORKER_ID)
        if heartbeat is None:
            heartbeat = WorkerHeartbeat(worker_id=WORKER_ID, hostname=socket.gethostname(), version=settings.version)
            db.add(heartbeat)
        heartbeat.last_heartbeat_at = utcnow()
        heartbeat.version = settings.version
        heartbeat.hostname = socket.gethostname()
        users = db.scalars(select(User).where(User.is_active.is_(True))).all()
        if users:
            monitoring = get_monitoring(db, users[0].id)
            if monitoring is not None:
                heartbeat.next_check_at = compute_next_check(db, users[0].id, monitoring.interval_seconds)
        db.flush()

    def _recover(self) -> None:
        """Recover locks and jobs orphaned by a crash or deploy."""
        with session_scope() as db:
            now = utcnow()
            for lock in db.scalars(select(PortalLock)).all():
                expires = aware(lock.expires_at)
                if expires is None or expires <= now:
                    db.delete(lock)

            stale_before = now - timedelta(seconds=settings.monitor_stale_job_seconds)
            for job in db.scalars(
                select(MonitoringJob).where(MonitoringJob.status == JobStatus.RUNNING)
            ).all():
                started = aware(job.started_at)
                if started is None or started < stale_before:
                    job.status = JobStatus.FAILED
                    job.finished_at = now
                    job.error_code = "RECOVERED_AFTER_RESTART"
                    job.error_detail = "job was running when the worker stopped"
                    job.next_retry_at = now

            for record in db.scalars(select(PortalStateRecord)).all():
                if record.state is PortalState.CHECKING:
                    # A check interrupted mid-flight: mark it as an interrupted
                    # session, never as a successful observation.
                    previous = record.state
                    record.state = PortalState.SESSION_EXPIRED
                    record.since = now
                    record.last_error = "interrupted_by_restart"
                    db.add(
                        StateTransition(
                            user_id=record.user_id,
                            previous_state=previous,
                            new_state=PortalState.SESSION_EXPIRED,
                            action_taken="recover_after_restart",
                            evidence={"reason": "worker_restart"},
                        )
                    )

            heartbeat = db.get(WorkerHeartbeat, WORKER_ID)
            if heartbeat is None:
                db.add(WorkerHeartbeat(worker_id=WORKER_ID, hostname=socket.gethostname(), version=settings.version))
            else:
                heartbeat.last_heartbeat_at = utcnow()
            logger.info("worker recovery complete")


scheduler = MonitoringScheduler()
