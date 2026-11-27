"""End-to-end API flow with a controlled adapter.

The adapter is replaced with a deterministic fake here solely to exercise the
application's own logic. These tests do not claim anything about the live portal;
live behaviour is covered by the recorded-response detector tests and by the
manual live probe documented in the README.
"""

from __future__ import annotations

import pytest

from app.integrations.siu.models import ExtractedResult, PortalSnapshot, SubjectRow

SETUP = {
    "password": "VeryStrongPass123",
    "setup_token": "test-setup-token",
    "display_name": "Owner",
    "prn": "22070126123",
    "seat_number": "S12345",
}


def _csrf(client) -> dict[str, str]:
    return {"X-CSRF-Token": client.cookies.get("siu_csrf") or ""}


@pytest.fixture()
def authed(client):
    response = client.post("/api/auth/setup", json=SETUP)
    assert response.status_code == 201, response.text
    return client


class FakeAdapter:
    def __init__(self, snapshot: PortalSnapshot, extracted: ExtractedResult | None = None):
        self.snapshot = snapshot
        self.extracted = extracted
        self.calls = 0

    async def probe(self, prn: str, *, cross_check: bool = True) -> PortalSnapshot:
        self.calls += 1
        return self.snapshot

    async def retrieve_result(self, **kwargs):
        if self.extracted is None:
            return (
                PortalSnapshot(state="RESULT_DETECTED", message="no result"),
                None,
            )
        return (
            PortalSnapshot(state="RESULT_AVAILABLE", season="October 2026", http_status=200),
            self.extracted,
        )


def _extracted() -> ExtractedResult:
    return ExtractedResult(
        student_name="TEST FIXTURE",
        prn_masked="••••••••901",
        semester=5,
        season="October 2026",
        sgpa=8.1,
        cgpa=7.9,
        status="PASS",
        subjects=[SubjectRow(code="CS501", name="Operating Systems", grade="A", credits=4.0, status="PASS")],
        raw_sha256="a" * 64,
    )


def test_unauthenticated_access_is_rejected(client):
    assert client.get("/api/config").status_code == 401
    assert client.get("/api/results").status_code == 401
    assert client.get("/api/system/status").status_code == 401


def test_setup_requires_token(client):
    bad = client.post("/api/auth/setup", json={**SETUP, "setup_token": "wrong"})
    assert bad.status_code == 403


def test_setup_then_login_flow(client):
    status = client.get("/api/auth/status").json()
    assert status["initialized"] is False

    created = client.post("/api/auth/setup", json=SETUP)
    assert created.status_code == 201
    assert client.get("/api/auth/status").json()["authenticated"] is True

    # A second setup attempt must not be possible.
    assert client.post("/api/auth/setup", json=SETUP).status_code == 409

    client.post("/api/auth/logout")
    assert client.get("/api/auth/status").json()["authenticated"] is False
    assert client.post("/api/auth/login", json={"password": "wrong"}).status_code == 401
    ok = client.post("/api/auth/login", json={"password": SETUP["password"]})
    assert ok.status_code == 200


def test_config_never_returns_raw_identifiers(authed):
    config = authed.get("/api/config").json()
    body = str(config)
    assert "22070126123" not in body
    assert "S12345" not in body
    assert config["student"]["prn_masked"].endswith("6123")
    assert config["student"]["configured"] is True


def test_csrf_required_for_mutations(authed):
    without = authed.put("/api/config/student", json={"semester": 5})
    assert without.status_code == 403
    with_token = authed.put("/api/config/student", json={"semester": 5}, headers=_csrf(authed))
    assert with_token.status_code == 200


def test_monitoring_interval_validation(authed):
    too_small = authed.put("/api/config/monitoring", json={"interval_seconds": 5}, headers=_csrf(authed))
    assert too_small.status_code == 422
    ok = authed.put("/api/config/monitoring", json={"interval_seconds": 300}, headers=_csrf(authed))
    assert ok.status_code == 200
    assert ok.json()["monitoring"]["interval_seconds"] == 300


def test_manual_check_records_transition_and_no_duplicate_notification(authed, monkeypatch):
    from app.monitoring.engine import engine as monitor_engine

    monitor_engine.adapter = FakeAdapter(
        PortalSnapshot(state="NOT_DECLARED", season="October 2026", http_status=200, evidence={"signature": "not_available"})
    )

    first = authed.post("/api/monitoring/check", headers=_csrf(authed))
    assert first.status_code == 200
    assert first.json()["state"] == "NOT_DECLARED"

    notifications = authed.get("/api/notifications").json()
    assert notifications["notifications"] == [], "an undeclared result must not notify"

    status = authed.get("/api/monitoring/status").json()
    assert status["state"]["state"] == "NOT_DECLARED"
    assert status["checks_last_24h"] >= 1


def test_full_retrieval_persists_result_and_document(authed, monkeypatch):
    from app.monitoring.engine import engine as monitor_engine

    extracted = _extracted()
    from app.integrations.siu.models import ResultDocumentPayload

    extracted.documents.append(
        ResultDocumentPayload(
            filename="result.pdf", content=b"%PDF-1.4 test fixture bytes", content_type="application/pdf"
        )
    )
    monitor_engine.adapter = FakeAdapter(
        PortalSnapshot(
            state="RESULT_DETECTED",
            season="October 2026",
            http_status=200,
            evidence={"signature": "seat_block"},
            otp_context={"mrkexmid": "881", "requires_otp": False},
        ),
        extracted,
    )

    response = authed.post("/api/monitoring/check", headers=_csrf(authed))
    assert response.status_code == 200, response.text
    assert response.json()["state"] == "RESULT_AVAILABLE"
    assert response.json()["result_id"]

    current = authed.get("/api/results/current").json()["result"]
    assert current["sgpa"] == 8.1
    assert current["subjects"][0]["name"] == "Operating Systems"
    assert len(current["documents"]) == 1

    document_url = current["documents"][0]["download_url"]
    download = authed.get(document_url)
    assert download.status_code == 200
    assert download.headers["content-type"] == "application/pdf"
    assert download.content.startswith(b"%PDF")

    notifications = authed.get("/api/notifications").json()["notifications"]
    assert any(n["kind"] == "result_available" for n in notifications)

    # A repeated identical result must not create duplicate notifications.
    monitor_engine.adapter = FakeAdapter(
        PortalSnapshot(state="RESULT_DETECTED", season="October 2026", otp_context={"mrkexmid": "881", "requires_otp": False}),
        extracted,
    )
    authed.post("/api/monitoring/check", headers=_csrf(authed))
    after = authed.get("/api/notifications").json()["notifications"]
    assert len([n for n in after if n["kind"] == "result_available"]) == 1


def test_document_requires_ownership(client, authed):
    client.post("/api/auth/logout")
    assert authed.get("/api/results/documents/does-not-exist").status_code == 401


def test_system_status_reports_real_values(authed):
    status = authed.get("/api/system/status").json()
    assert "healthy" in status
    assert status["database"]["ok"] is True
    assert status["database"]["dialect"] == "sqlite"
    assert status["worker"]["scheduler"]["running"] is False  # disabled in tests


def test_pause_and_resume(authed):
    paused = authed.put("/api/config/monitoring", json={"enabled": False}, headers=_csrf(authed))
    assert paused.json()["state"]["state"] == "MONITORING_PAUSED"
    resumed = authed.put("/api/config/monitoring", json={"enabled": True}, headers=_csrf(authed))
    assert resumed.json()["state"]["state"] == "MONITORING_ACTIVE"


def test_data_deletion_clears_identifiers(authed):
    deleted = authed.request(
        "DELETE", "/api/config/data", json={"confirmation": "DELETE"}, headers=_csrf(authed)
    )
    assert deleted.status_code == 200
    # Session cookies are cleared on purpose; log in again to inspect config.
    authed.post("/api/auth/login", json={"password": SETUP["password"]})
    config = authed.get("/api/config").json()
    assert config["student"]["configured"] is False
    assert config["student"]["prn_masked"] is None


def test_password_change_revokes_old_sessions(authed):
    change = authed.post(
        "/api/config/password",
        json={"current_password": SETUP["password"], "new_password": "AnotherStrongPass456"},
        headers=_csrf(authed),
    )
    assert change.status_code == 200
    authed.post("/api/auth/logout")
    assert authed.post("/api/auth/login", json={"password": SETUP["password"]}).status_code == 401
    assert authed.post("/api/auth/login", json={"password": "AnotherStrongPass456"}).status_code == 200
