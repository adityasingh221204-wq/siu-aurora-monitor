"""SIU portal adapter — the single entry point the monitoring engine uses.

Flow implemented against the live portal (2026-11-27):

1. ``GET /forms/resultview.html`` → discover the currently selectable season
   (the portal decides it; users cannot change it).
2. ``GET /rsstd/DspSeatnum?dbnm&prn&mksea`` → the seat-number block, or one of
   the portal's plain-text status messages.
3. If a seat block is present, the portal is ready for seat/OTP verification.
   ``genotp`` is only called when the *user* explicitly requests an OTP, because
   it causes the university to send a real OTP message.
4. ``viewrslt`` (no OTP) or ``viewrsltnw`` (with OTP) returns the result HTML.
   The portal deletes its generated result file ~60s after viewing, so any
   document is downloaded immediately inside the same check.

Unverified branches (no result declared yet as of 2026-11-27) are handled by
structure-first parsing and reported as UNKNOWN_PORTAL_STATE instead of being
guessed.
"""

from __future__ import annotations

import time
from typing import Any

from app.config import settings
from app.logging_conf import get_logger
from app.models import PortalState

from .detector import Detection, detect_prn_response, detect_result_response
from .exceptions import (
    CaptchaRequired,
    InvalidPrn,
    InvalidSeatNumber,
    NetworkFailure,
    NotDeclared,
    OtpRejected,
    PortalUnavailable,
    RateLimited,
    ResultNotRetrievable,
    ResultParseError,
    SessionExpired,
    SiuError,
    UnknownPortalState,
)
from .models import ExtractedResult, PortalSnapshot
from .parser import parse_seat_block
from .result_extractor import extract_result
from .session import PortalSession

logger = get_logger(__name__)

_STATE_SEVERITY = {
    PortalState.NOT_DECLARED: "info",
    PortalState.RESULT_DETECTED: "action",
    PortalState.SEAT_NUMBER_REQUIRED: "action",
    PortalState.FEEDBACK_PENDING: "action",
    PortalState.OTP_REQUIRED: "action",
    PortalState.RESULT_AVAILABLE: "info",
    PortalState.PORTAL_UNAVAILABLE: "warning",
    PortalState.NETWORK_ERROR: "warning",
    PortalState.CAPTCHA_REQUIRED: "action",
    PortalState.UNKNOWN_PORTAL_STATE: "warning",
}


class SiuAdapter:
    """High-level portal operations with typed results and sanitised evidence."""

    def __init__(self, session: PortalSession | None = None):
        self._session = session

    async def _with_session(self, operation):
        if self._session is not None:
            return await operation(self._session)
        async with PortalSession() as session:
            return await operation(session)

    # --- Read-only probe ---------------------------------------------------

    async def probe(self, prn: str, *, cross_check: bool = True) -> PortalSnapshot:
        """Check whether a result is available for this PRN.

        Never raises for expected portal states; returns a snapshot instead so a
        check is always recorded truthfully.
        """
        started = time.perf_counter()

        async def run(session: PortalSession) -> PortalSnapshot:
            context = await session.open()
            response = await session.probe_prn(prn)
            latency = int((time.perf_counter() - started) * 1000)
            detection: Detection = detect_prn_response(
                response.text, http_status=response.status_code
            )
            snapshot = PortalSnapshot(
                state=detection.state.value,
                season=context.season,
                season_label=context.season_label,
                http_status=response.status_code,
                latency_ms=latency,
                evidence={
                    **detection.evidence,
                    "season_options": [o.value for o in context.seasons],
                    "season_label": context.season_label,
                },
                message=detection.message,
                error_code=detection.state.value if detection.state not in {
                    PortalState.NOT_DECLARED,
                    PortalState.RESULT_DETECTED,
                    PortalState.OTP_REQUIRED,
                    PortalState.FEEDBACK_PENDING,
                } else None,
                otp_context=self._otp_context(response.text, context.season),
            )
            if detection.state is PortalState.NOT_DECLARED and cross_check:
                snapshot.evidence["declaration_cross_check"] = await self._cross_check(session)
            return snapshot

        try:
            return await self._with_session(run)
        except RateLimited as exc:
            return PortalSnapshot(state=PortalState.RATE_LIMITED.value, message=str(exc), error_code=exc.code)
        except SessionExpired as exc:
            return PortalSnapshot(state=PortalState.SESSION_EXPIRED.value, message=str(exc), error_code=exc.code)
        except PortalUnavailable as exc:
            return PortalSnapshot(state=PortalState.PORTAL_UNAVAILABLE.value, message=str(exc), error_code=exc.code)
        except NetworkFailure as exc:
            return PortalSnapshot(state=PortalState.NETWORK_ERROR.value, message=str(exc), error_code=exc.code)
        except SiuError as exc:
            return PortalSnapshot(state=exc.state, message=str(exc), error_code=exc.code)
        except Exception as exc:  # pragma: no cover - defensive boundary
            logger.exception("unexpected adapter failure")
            return PortalSnapshot(
                state=PortalState.UNKNOWN_PORTAL_STATE.value,
                message=f"unexpected adapter failure: {type(exc).__name__}",
                error_code="ADAPTER_EXCEPTION",
            )

    async def _cross_check(self, session: PortalSession) -> dict[str, Any]:
        """Public declaration table is a non-personal corroborating signal."""
        try:
            response = await session.fetch_declaration_table()
            import re

            dates = re.findall(r"\b\d{2}/\d{2}/\d{4}\b", response.text or "")
            return {
                "reachable": True,
                "declaration_dates_present": bool(dates),
                "latest_date": dates[0] if dates else None,
                "http_status": response.status_code,
            }
        except Exception as exc:  # corroboration must never fail the check
            return {"reachable": False, "error": type(exc).__name__}

    @staticmethod
    def _otp_context(raw: str, season: str | None) -> dict[str, Any] | None:
        block = parse_seat_block(raw)
        if not block.has_seat_form:
            return None
        return {
            "mrkexmid": block.mrkexmid,
            "siudbnm": block.siudbnm,
            "seat_field_id": block.seat_field_id,
            "requires_otp": block.requires_otp,
            "season": season,
        }

    # --- OTP flow ----------------------------------------------------------

    async def request_otp(
        self, *, prn: str, seat_number: str, mrkexmid: str | None = None,
        siudbnm: str | None = None,
    ) -> PortalSnapshot:
        """Ask the portal to dispatch an OTP. User-initiated only."""

        async def run(session: PortalSession) -> PortalSnapshot:
            context = await session.open()
            response = await session.probe_prn(prn)
            block = parse_seat_block(response.text)
            exam_id = mrkexmid or block.mrkexmid
            if block.captcha_present:
                raise CaptchaRequired("portal requires CAPTCHA before OTP")
            if not exam_id:
                detection = detect_prn_response(response.text, http_status=response.status_code)
                raise NotDeclared(detection.message or "no exam event available")
            otp_response = await session.request_otp(
                mrkexmid=exam_id,
                siudbnm=siudbnm or block.siudbnm,
                seat_number=seat_number,
                prn=prn,
            )
            lowered = (otp_response.text or "").lower()
            if "invalid" in lowered and "seat" in lowered:
                raise InvalidSeatNumber("portal rejected the seat number for OTP dispatch")
            return PortalSnapshot(
                state=PortalState.OTP_REQUIRED.value,
                season=context.season,
                http_status=otp_response.status_code,
                evidence={
                    "stage": "genotp",
                    "response_length": len(otp_response.text or ""),
                    "excerpt": otp_response.excerpt,
                    "otp_dispatched": "otp" in lowered or otp_response.status_code == 200,
                },
                message="OTP requested from the portal.",
                otp_context={
                    "mrkexmid": exam_id,
                    "siudbnm": siudbnm or block.siudbnm,
                    "requires_otp": True,
                    "season": context.season,
                },
            )

        return await self._guarded(run)

    async def retrieve_result(
        self,
        *,
        prn: str,
        seat_number: str,
        otp: str | None = None,
        mrkexmid: str | None = None,
        siudbnm: str | None = None,
        download_documents: bool = True,
    ) -> tuple[PortalSnapshot, ExtractedResult | None]:
        """Retrieve and parse the official result. Never fabricates data."""

        async def run(session: PortalSession) -> tuple[PortalSnapshot, ExtractedResult | None]:
            context = await session.open()
            probe = await session.probe_prn(prn)
            block = parse_seat_block(probe.text)
            exam_id = mrkexmid or block.mrkexmid
            if block.captcha_present:
                raise CaptchaRequired("portal requires CAPTCHA before result retrieval")
            if not exam_id:
                detection = detect_prn_response(probe.text, http_status=probe.status_code)
                raise ResultNotRetrievable(detection.message or "portal has no retrievable result")

            response = await session.fetch_result(
                mrkexmid=exam_id,
                siudbnm=siudbnm or block.siudbnm,
                seat_number=seat_number,
                prn=prn,
                otp=otp,
            )
            detection = detect_result_response(response.text, http_status=response.status_code)
            snapshot = PortalSnapshot(
                state=detection.state.value,
                season=context.season,
                http_status=response.status_code,
                latency_ms=response.elapsed_ms,
                evidence={**detection.evidence, "stage": "viewrsltnw" if otp else "viewrslt"},
                message=detection.message,
                otp_context=self._otp_context(probe.text, context.season),
            )

            if detection.state is PortalState.OTP_REQUIRED:
                if detection.evidence.get("otp_rejected"):
                    raise OtpRejected("portal rejected the OTP")
                raise SiuError("OTP required again", detail="otp_required")
            if detection.state is PortalState.INVALID_SEAT_NUMBER:
                raise InvalidSeatNumber("portal rejected the seat number")
            if detection.state is PortalState.FEEDBACK_PENDING:
                raise SiuError("feedback pending", detail="feedback")
            if detection.state is not PortalState.RESULT_AVAILABLE:
                raise ResultNotRetrievable(detection.message or "result not available")

            extracted = extract_result(
                response.text, base_url=settings.siu_base_url, season=context.season
            )
            if extracted.is_empty:
                raise ResultParseError("result page contained no recognisable academic data")

            if download_documents:
                for candidate in extracted.notes.get("document_candidates", [])[:3]:
                    try:
                        content, content_type = await session.download_document(candidate)
                        if content and len(content) > 128:
                            filename = _filename_from(candidate, content_type)
                            from .models import ResultDocumentPayload

                            extracted.documents.append(
                                ResultDocumentPayload(
                                    filename=filename,
                                    content=content,
                                    content_type=content_type or "application/octet-stream",
                                )
                            )
                    except (PortalUnavailable, NetworkFailure) as exc:
                        extracted.notes.setdefault("document_errors", []).append(
                            f"{type(exc).__name__}:{exc.code}"
                        )
            extracted.season = extracted.season or context.season
            return snapshot, extracted

        try:
            return await self._guarded(run)
        except (ResultNotRetrievable, ResultParseError, OtpRejected, InvalidSeatNumber) as exc:
            return (
                PortalSnapshot(
                    state=exc.state,
                    message=str(exc),
                    error_code=exc.code,
                ),
                None,
            )

    async def _guarded(self, run):
        try:
            return await self._with_session(run)
        except CaptchaRequired as exc:
            raise
        except (RateLimited, SessionExpired, PortalUnavailable, NetworkFailure):
            raise
        except (InvalidPrn, NotDeclared, InvalidSeatNumber, OtpRejected, ResultParseError):
            raise
        except SiuError:
            raise
        except Exception as exc:  # pragma: no cover - defensive
            logger.exception("adapter operation failed")
            raise UnknownPortalState(
                "unexpected adapter failure", detail=type(exc).__name__
            ) from exc


def _filename_from(url: str, content_type: str) -> str:
    from urllib.parse import unquote, urlparse

    name = unquote(urlparse(url).path.rsplit("/", 1)[-1]) or "siu-result"
    if "." not in name:
        ext = "pdf" if "pdf" in (content_type or "") else "html"
        name = f"{name}.{ext}"
    return name[:200]
