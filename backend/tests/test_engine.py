"""Engine behaviour: locking, truthful recording, transitions, recovery."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.integrations.siu.models import PortalSnapshot
from app.models import (
    JobStatus,
    JobTrigger,
    MonitoringJob,
    PortalCheck,
    PortalState,
    PortalStateRecord,
    StateTransition,
    StudentConfig,
    User,
)
from app.monitoring.engine import MonitorEngine, acquire_lock, release_lock
from app.security import hash_password
from app.services.student import set_prn, set_seat_number


@pytest.fixture()
def user(db):
    user = User(email="owner@example.com", password_hash=hash_password("VeryStrongPass123"))
    db.add(user)
    db.flush()
    config = StudentConfig(user_id=user.id, semester=5)
    set_prn(config, "22070126123")
    set_seat_number(config, "S12345")
    db.add(config)
    db.add(PortalStateRecord(user_id=user.id, state=PortalState.MONITORING_ACTIVE))
    db.commit()
    return user


class StubAdapter:
    def __init__(self, snapshot=None, error=None):
        self.snapshot = snapshot
        self.error = error
        self.probes = 0

    async def probe(self, prn, *, cross_check=True):
        self.probes += 1
        if self.error:
            raise self.error
        return self.snapshot


@pytest.mark.asyncio
async def test_not_declared_check_is_recorded_truthfully(db, user):
    engine = MonitorEngine(StubAdapter(PortalSnapshot(state="NOT_DECLARED", season="October 2026", http_status=200)))
    outcome = await engine.run_check(db, user.id)

    assert outcome.state is PortalState.NOT_DECLARED
    check = db.scalar(select(PortalCheck).where(PortalCheck.user_id == user.id))
    assert check is not None and check.success is True
    assert check.outcome is PortalState.NOT_DECLARED

    state = db.get(PortalStateRecord, user.id)
    db.refresh(state)
    assert state.state is PortalState.NOT_DECLARED

    transitions = db.scalars(select(StateTransition).where(StateTransition.user_id == user.id)).all()
    assert any(t.new_state is PortalState.NOT_DECLARED for t in transitions)
    # Every transition carries evidence and an action.
    assert all(t.action_taken for t in transitions)


@pytest.mark.asyncio
async def test_portal_outage_is_not_recorded_as_declared(db, user):
    from app.integrations.siu.exceptions import PortalUnavailable

    engine = MonitorEngine(StubAdapter(error=PortalUnavailable("down")))
    outcome = await engine.run_check(db, user.id)

    assert outcome.state is PortalState.PORTAL_UNAVAILABLE
    check = db.scalar(select(PortalCheck).where(PortalCheck.user_id == user.id))
    assert check is None or check.outcome is not PortalState.NOT_DECLARED
    state = db.get(PortalStateRecord, user.id)
    db.refresh(state)
    assert state.state is PortalState.PORTAL_UNAVAILABLE


@pytest.mark.asyncio
async def test_single_flight_lock_prevents_concurrent_checks(db, user):
    held = acquire_lock(db, user.id)
    engine = MonitorEngine(StubAdapter(PortalSnapshot(state="NOT_DECLARED")))
    outcome = await engine.run_check(db, user.id)
    assert outcome.status == "skipped"
    assert "already running" in (outcome.skipped_reason or "")
    release_lock(db, user.id, held)


@pytest.mark.asyncio
async def test_missing_prn_transitions_to_not_configured(db):
    user = User(password_hash=hash_password("VeryStrongPass123"))
    db.add(user)
    db.flush()
    db.add(StudentConfig(user_id=user.id))
    db.commit()

    engine = MonitorEngine(StubAdapter(PortalSnapshot(state="NOT_DECLARED")))
    outcome = await engine.run_check(db, user.id)
    assert outcome.state is PortalState.NOT_CONFIGURED


@pytest.mark.asyncio
async def test_job_lifecycle_is_persisted(db, user):
    job = MonitoringJob(user_id=user.id, trigger=JobTrigger.MANUAL, status=JobStatus.RUNNING)
    db.add(job)
    db.commit()
    engine = MonitorEngine(StubAdapter(PortalSnapshot(state="NOT_DECLARED", season="October 2026")))
    await engine.run_check(db, user.id, trigger=JobTrigger.MANUAL, job=job)
    db.refresh(job)
    assert job.status in (JobStatus.SUCCEEDED, JobStatus.FAILED)
    assert job.finished_at is not None
    assert job.check_id is not None


def test_stale_lock_is_reacquirable(db, user):
    from datetime import timedelta

    from app.models import PortalLock, utcnow

    db.add(
        PortalLock(
            user_id=user.id,
            holder="dead-worker",
            acquired_at=utcnow() - timedelta(hours=1),
            expires_at=utcnow() - timedelta(hours=1),
        )
    )
    db.commit()
    holder = acquire_lock(db, user.id)
    assert holder != "dead-worker"
    release_lock(db, user.id, holder)
