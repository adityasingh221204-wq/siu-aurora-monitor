"""Detector tests.

The string fixtures in ``REAL_RESPONSES`` are the exact bodies observed from the
live SIU portal on 2026-11-27. They are the authoritative evidence for the
classification rules. HTML workflow fixtures are structural simulations of the
undisclosed (result-declared) branch and are labelled as such.
"""

import pytest

from app.models import PortalState
from app.integrations.siu.detector import (
    detect_prn_response,
    detect_result_response,
    detect_season,
)
from app.integrations.siu.detector import fingerprint, sanitise_excerpt

REAL_RESPONSES = {
    "empty_prn": "Please check !!",
    "not_available": "Result not available !!",
    "session_expired": "Please try after some time !!",
    "empty_body": "",
}

REAL_SEASON_HTML = """
<form id="form1"><select id="grp" name="grp" class="form-control">
  <option value="October 2026" selected>ODD 2026</option>
</select><input name="login" type="text" id="login"></form>
"""

# Structural simulation of the declared-result branch (not observed live yet).
SEAT_BLOCK_HTML = """
<div id="seatnum"><table><tr><td>
  <input type="text" id="txt881" name="txt881" />
  <input type="button" value="View Result" onclick="viewrslt(881, 'siucore')" />
</td></tr></table></div>
"""

SEAT_BLOCK_OTP_HTML = """
<div id="seatnum"><p>Enter the OTP sent to your registered mobile number</p>
  <input type="text" id="txt882" name="txt882" />
  <input type="text" id="txtotp882" />
  <input type="button" value="Submit" onclick="viewrsltnw(882, 'siucore')" />
</div>
"""

FEEDBACK_HTML = "<div id='seatnum'><p>Please complete your student feedback to view the result.</p></div>"
CAPTCHA_HTML = "<div id='seatnum'><div class='g-recaptcha'></div>Please confirm you are not a robot</div>"


@pytest.mark.parametrize(
    "raw,expected",
    [
        (REAL_RESPONSES["empty_prn"], PortalState.INVALID_PRN),
        (REAL_RESPONSES["not_available"], PortalState.NOT_DECLARED),
        (REAL_RESPONSES["session_expired"], PortalState.SESSION_EXPIRED),
        (REAL_RESPONSES["empty_body"], PortalState.UNKNOWN_PORTAL_STATE),
        (SEAT_BLOCK_HTML, PortalState.RESULT_DETECTED),
        (SEAT_BLOCK_OTP_HTML, PortalState.OTP_REQUIRED),
        (FEEDBACK_HTML, PortalState.FEEDBACK_PENDING),
        (CAPTCHA_HTML, PortalState.CAPTCHA_REQUIRED),
    ],
)
def test_prn_response_classification(raw, expected):
    detection = detect_prn_response(raw)
    assert detection.state is expected, detection.message


def test_not_declared_message_variant():
    detection = detect_prn_response("Your Semester 5 result has not yet been declared.")
    assert detection.state is PortalState.NOT_DECLARED
    assert detection.evidence["ambiguous"] is False


def test_ambiguous_not_available_is_flagged():
    detection = detect_prn_response(REAL_RESPONSES["not_available"])
    assert detection.evidence["ambiguous"] is True
    assert detection.evidence["signature"] == "not_available"


def test_empty_body_is_never_treated_as_declared_or_not_declared():
    detection = detect_prn_response("")
    assert detection.state is PortalState.UNKNOWN_PORTAL_STATE
    assert detection.evidence["response_length"] == 0


def test_http_failures_map_to_states():
    assert detect_prn_response("", http_status=503).state is PortalState.PORTAL_UNAVAILABLE
    assert detect_prn_response("", http_status=429).state is PortalState.RATE_LIMITED


def test_unknown_body_is_not_guessed():
    detection = detect_prn_response("<html><body>Something entirely new</body></html>")
    assert detection.state is PortalState.UNKNOWN_PORTAL_STATE


def test_season_discovery_reads_live_selector():
    info = detect_season(REAL_SEASON_HTML)
    assert info["selected"] == "October 2026"
    assert info["label"] == "ODD 2026"
    assert info["count"] == 1


def test_seat_block_extracts_exam_id_and_flags():
    detection = detect_prn_response(SEAT_BLOCK_HTML)
    assert detection.evidence["mrkexmid"] == "881"
    assert detection.evidence["requires_otp"] is False
    otp = detect_prn_response(SEAT_BLOCK_OTP_HTML)
    assert otp.state is PortalState.OTP_REQUIRED
    assert otp.evidence["requires_otp"] is True


def test_result_response_detects_only_real_structures():
    assert detect_result_response(REAL_RESPONSES["not_available"]).state is PortalState.NOT_DECLARED
    assert detect_result_response(REAL_RESPONSES["session_expired"]).state is PortalState.SESSION_EXPIRED
    assert detect_result_response("").state is PortalState.UNKNOWN_PORTAL_STATE
    assert detect_result_response("<html><body>maintenance</body></html>").state is PortalState.UNKNOWN_PORTAL_STATE


def test_sanitisation_removes_markup_and_bounds_length():
    excerpt = sanitise_excerpt("<b>hello</b>\n\n world" + "x" * 1000, limit=20)
    assert "<b>" not in excerpt
    assert len(excerpt) <= 20


def test_fingerprint_is_stable_and_short():
    assert fingerprint("abc") == fingerprint("abc")
    assert fingerprint("abc") != fingerprint("abd")
    assert len(fingerprint("abc")) == 32
