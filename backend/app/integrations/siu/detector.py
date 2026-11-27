"""Evidence-based classification of SIU portal responses into states.

The detector never guesses. If a response does not match a known signature and
is not a recognised workflow fragment, it returns UNKNOWN_PORTAL_STATE with
sanitised diagnostic evidence.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field

from app.models import PortalState

from .parser import SeatBlock, parse_seat_block, selected_season, parse_season_options
from .selectors import SIGNATURES, normalise_text


@dataclass
class Detection:
    state: PortalState
    evidence: dict = field(default_factory=dict)
    message: str | None = None
    signature_key: str | None = None


def fingerprint(raw: str) -> str:
    return hashlib.sha256((raw or "").encode("utf-8", "replace")).hexdigest()[:32]


def sanitise_excerpt(raw: str, limit: int = 400) -> str:
    """Bounded, non-identifying excerpt for diagnostics."""
    text = re.sub(r"<[^>]+>", " ", raw or "")
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit]


def match_signature(raw: str) -> str | None:
    normalised = normalise_text(raw)
    if not normalised:
        return None
    for sig in SIGNATURES:
        if re.search(sig.pattern, normalised):
            return sig.key
    return None


def detect_prn_response(raw: str, *, http_status: int = 200) -> Detection:
    """Classify the ``/rsstd/DspSeatnum`` response.

    Real observed cases (2026-11-27):
      * ``Please check !!``               -> INVALID_PRN
      * ``Result not available !!``       -> NOT_DECLARED (portal has no result
        for this PRN/season yet; we cannot distinguish "wrong PRN" from
        "undeclared" from text alone, so we treat it as undeclared *only* when
        the PRN format is valid, and cross-check with the public declaration
        table in the adapter).
      * empty body                        -> UNKNOWN_PORTAL_STATE
      * HTML containing ``txt<id>``/seat input -> RESULT_DETECTED
    """
    base_evidence = {
        "http_status": http_status,
        "response_length": len(raw or ""),
        "fingerprint": fingerprint(raw),
        "excerpt": sanitise_excerpt(raw),
    }

    if http_status == 429:
        return Detection(PortalState.RATE_LIMITED, base_evidence, "Portal rate limited the request.")
    if http_status >= 500:
        return Detection(PortalState.PORTAL_UNAVAILABLE, base_evidence, f"Portal returned HTTP {http_status}.")

    if not (raw or "").strip():
        # Ambiguous empty response. Live portal returns this for some PRNs.
        return Detection(
            PortalState.UNKNOWN_PORTAL_STATE,
            base_evidence,
            "Portal returned an empty response for the PRN probe.",
        )

    low = normalise_text(raw)
    if "captcha" in low or "not a robot" in low:
        return Detection(PortalState.CAPTCHA_REQUIRED, base_evidence, "Portal presented a CAPTCHA.")

    seat: SeatBlock = parse_seat_block(raw)

    if seat.captcha_present:
        return Detection(PortalState.CAPTCHA_REQUIRED, {**base_evidence, "stage": "seat_block"}, "Seat block contains a CAPTCHA.")
    if seat.feedback_pending:
        return Detection(
            PortalState.FEEDBACK_PENDING,
            {**base_evidence, "mrkexmid": seat.mrkexmid, "stage": "seat_block"},
            "Portal requires student feedback before releasing the result.",
        )
    if seat.has_seat_form:
        evidence = {
            **base_evidence,
            "stage": "seat_block",
            "mrkexmid": seat.mrkexmid,
            "requires_otp": seat.requires_otp,
        }
        if seat.requires_otp:
            return Detection(PortalState.OTP_REQUIRED, evidence, "Portal requires OTP verification.")
        return Detection(PortalState.RESULT_DETECTED, evidence, "Portal returned a seat-number verification form.")

    sig = match_signature(raw)
    if sig == "empty_prn":
        return Detection(PortalState.INVALID_PRN, {**base_evidence, "signature": sig}, "Portal rejected the PRN as invalid.")
    if sig == "not_declared":
        return Detection(
            PortalState.NOT_DECLARED,
            {**base_evidence, "signature": sig, "ambiguous": False},
            "Portal confirms the result has not been declared yet.",
        )
    if sig == "not_available":
        # The live portal returns this both for unknown PRNs and for PRNs with
        # no result. It cannot be distinguished from the text alone, so it is
        # treated as "no result yet" but flagged as ambiguous. The PRN is only
        # considered verified once the portal returns a seat form.
        return Detection(
            PortalState.NOT_DECLARED,
            {**base_evidence, "signature": sig, "ambiguous": True},
            "Portal reports no result available for this PRN and season.",
        )
    if sig == "session_expired":
        return Detection(PortalState.SESSION_EXPIRED, {**base_evidence, "signature": sig}, "Portal session is not valid.")
    if sig == "server_busy":
        return Detection(PortalState.PORTAL_UNAVAILABLE, {**base_evidence, "signature": sig}, "Portal reported a transient failure.")

    return Detection(
        PortalState.UNKNOWN_PORTAL_STATE,
        base_evidence,
        "Portal response did not match any known signature.",
    )


def detect_result_response(raw: str, *, http_status: int = 200) -> Detection:
    """Classify a ``viewrslt`` / ``viewrsltnw`` response."""
    evidence = {
        "http_status": http_status,
        "response_length": len(raw or ""),
        "fingerprint": fingerprint(raw),
        "excerpt": sanitise_excerpt(raw, 300),
    }
    if http_status == 429:
        return Detection(PortalState.RATE_LIMITED, evidence, "Portal rate limited the request.")
    if http_status >= 500:
        return Detection(PortalState.PORTAL_UNAVAILABLE, evidence, "Portal failed to render the result.")
    if not (raw or "").strip():
        return Detection(PortalState.UNKNOWN_PORTAL_STATE, evidence, "Portal returned an empty result body.")

    low = normalise_text(raw)
    if "otp" in low and ("invalid" in low or "incorrect" in low or "wrong" in low):
        return Detection(PortalState.OTP_REQUIRED, {**evidence, "otp_rejected": True}, "Portal rejected the OTP.")
    if "expired" in low and "otp" in low:
        return Detection(PortalState.OTP_REQUIRED, {**evidence, "otp_expired": True}, "OTP expired.")
    if "feedback" in low:
        return Detection(PortalState.FEEDBACK_PENDING, evidence, "Portal still requires feedback.")
    if "seat" in low and ("invalid" in low or "not valid" in low or "check" in low):
        return Detection(PortalState.INVALID_SEAT_NUMBER, evidence, "Portal rejected the seat number.")

    sig = match_signature(raw)
    if sig == "session_expired":
        return Detection(PortalState.SESSION_EXPIRED, {**evidence, "signature": sig}, "Session expired before the result was released.")
    if sig == "not_available":
        return Detection(PortalState.NOT_DECLARED, {**evidence, "signature": sig}, "Result no longer available.")

    from .result_extractor import looks_like_result

    if looks_like_result(raw):
        return Detection(PortalState.RESULT_AVAILABLE, evidence, "Result document rendered by the portal.")

    return Detection(PortalState.UNKNOWN_PORTAL_STATE, evidence, "Result response did not match any known structure.")


def detect_season(html: str) -> dict:
    options = parse_season_options(html)
    chosen = selected_season(options)
    return {
        "options": [{"value": o.value, "label": o.label, "selected": o.selected} for o in options],
        "selected": chosen.value if chosen else None,
        "label": chosen.label if chosen else None,
        "count": len(options),
    }
