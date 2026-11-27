"""Test configuration.

Environment is pinned *before* importing the application so the settings
singleton and database engine point at an isolated temporary database.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="siu-monitor-tests-"))

os.environ.update(
    {
        "ENVIRONMENT": "development",
        "DATABASE_URL": f"sqlite+pysqlite:///{_TMP / 'test.db'}",
        "SECRET_KEY": "test-secret-key-not-for-production-use-only",
        "ENCRYPTION_KEY": "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=",
        "SETUP_TOKEN": "test-setup-token",
        "APP_ORIGIN": "http://testserver",
        "ALLOWED_ORIGINS": "http://testserver",
        "COOKIE_SECURE": "false",
        "MONITOR_ENABLED": "false",
        "RATE_LIMIT_ENABLED": "false",
        "PUSH_ENABLED": "false",
        "DOCUMENT_STORAGE_DIR": str(_TMP / "documents"),
        "LOG_LEVEL": "WARNING",
        "VAPID_PRIVATE_KEY": "",
        "VAPID_PUBLIC_KEY": "",
    }
)

import pytest  # noqa: E402

from app.db import Base, SessionLocal, engine  # noqa: E402
from app import models  # noqa: E402,F401  (register metadata)


@pytest.fixture(scope="session", autouse=True)
def _schema():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def db():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture()
def client():
    from fastapi.testclient import TestClient

    from app.main import create_app

    with TestClient(create_app()) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def _clean_tables():
    """Keep each test isolated."""
    from sqlalchemy import delete

    from app.models import (
        AuditEvent,
        DeviceSubscription,
        MonitoringJob,
        Notification,
        OtpSession,
        PortalCheck,
        PortalLock,
        PortalObservation,
        PortalStateRecord,
        Result,
        ResultDocument,
        ResultSubject,
        StateTransition,
        StudentConfig,
        User,
        WorkerHeartbeat,
    )

    yield
    with SessionLocal() as session:
        for model in (
            ResultDocument, ResultSubject, Result, OtpSession, DeviceSubscription,
            Notification, StateTransition, PortalObservation, PortalCheck, MonitoringJob,
            PortalLock, PortalStateRecord, StudentConfig, WorkerHeartbeat, AuditEvent, User,
        ):
            session.execute(delete(model))
        session.commit()
