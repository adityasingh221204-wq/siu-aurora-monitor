"""Stable description of the SIU result portal contract.

Everything here was derived from the *live* portal on 2026-11-27:

* ``/forms/resultview.html`` serves a form with ``#grp`` (season select) and
  ``#login`` (PRN input) plus a hidden ``dbnm=siucore``.
* ``/script/siuexamresultjs20260225.js`` defines the request graph:
    - ``GET /rsstd/DspSeatnum?dbnm&prn&mksea``   -> seat-number block HTML
    - ``GET /rsstd/genotp?dbnm&mrkexmid&siudbnm&seatno&p&se`` -> OTP UI
    - ``GET /rsstd/viewrslt?dbnm&mrkexmid&siudbnm&seatno&p&se`` -> result HTML
    - ``GET /rsstd/viewrsltnw?...&otp=``          -> result HTML after OTP
    - ``GET /script/resultdeletefile.php?filenm=`` -> server deletes the
      generated result file ~60s after viewing (so we must persist immediately).
* Observed plain-text responses (HTTP 200, text/html):
    - ``Please check !!``                (empty PRN submitted)
    - ``Result not available !!``        (unknown/unavailable PRN+season)
    - ``Please try after some time !!``  (invalid/finished portal session)
    - ``""`` (empty body)                (ambiguous: must NOT be treated as
                                          "not declared")

Anything not matching a known signature is reported as UNKNOWN_PORTAL_STATE.
"""

from __future__ import annotations

from dataclasses import dataclass

# --- Endpoint paths (relative to the portal base URL) -------------------------
RESULT_PAGE = "/forms/resultview.html"
DSP_SEATNUM = "/rsstd/DspSeatnum"
GEN_OTP = "/rsstd/genotp"
VIEW_RESULT = "/rsstd/viewrslt"
VIEW_RESULT_WITH_OTP = "/rsstd/viewrsltnw"
DELETE_FILE = "/script/resultdeletefile.php"
DSP_RESULT_LIST = "/rsstd/dsprslt"

# --- Form field names as used by the live page -------------------------------
FIELD_DB_NAME = "dbnm"
FIELD_PRN = "prn"          # DspSeatnum query param (the form input id is `login`)
FIELD_SEASON = "mksea"     # season marker from #grp
FIELD_SEASON_PARAM = "se"
FIELD_EXAM_ID = "mrkexmid"
FIELD_SIU_DB = "siudbnm"
FIELD_SEAT = "seatno"
FIELD_OTP = "otp"

DEFAULT_DB_NAME = "siucore"


@dataclass(frozen=True)
class ResponseSignature:
    """A recognised, non-identifying portal response signature."""

    key: str
    pattern: str       # regex matched against normalised text
    meaning: str


# Signatures observed live (2026-11-27) plus wording variants the portal has
# used. Matching is normalised: markup stripped, lowercase, whitespace collapsed.
# Patterns are deliberately narrow so an unknown page is never mistaken for a
# known state.
SIGNATURES: tuple[ResponseSignature, ...] = (
    ResponseSignature("empty_prn", r"please\s+check", "Portal rejected the submitted PRN as empty or malformed."),
    ResponseSignature(
        "not_declared",
        r"not\s+(?:yet\s+)?(?:been\s+)?declared",
        "Portal states the result has not been declared yet.",
    ),
    ResponseSignature("not_available", r"result\s+not\s+available", "Portal reports no result for this PRN/season."),
    ResponseSignature("session_expired", r"please\s+try\s+after\s+some\s+time", "Portal session is missing or no longer valid."),
    ResponseSignature("server_busy", r"please\s+try\s+again", "Portal reported a transient failure."),
)

# Markers that indicate a genuine portal-side workflow step, not an error.
SEAT_INPUT_MARKERS = ("seat", "txt")
OTP_MARKERS = ("otp", "one time password", "one-time password")
FEEDBACK_MARKERS = ("feedback", "student feedback")
CAPTCHA_MARKERS = ("captcha", "recaptcha", "i am not a robot")


def normalise_text(raw: str) -> str:
    """Normalise a portal response fragment for signature comparison."""
    import re

    text = re.sub(r"<[^>]+>", " ", raw or "")
    text = text.replace("\u00a0", " ").lower()
    text = re.sub(r"\s+", " ", text).strip()
    return text.rstrip(".! ").strip()
