"""Domain exceptions for the SIU portal integration.

Every exception carries a stable ``code`` that maps onto a portal state and is
safe to persist (no personal data).
"""

from __future__ import annotations


class SiuError(Exception):
    code = "SIU_ERROR"
    retryable = False
    state = "UNKNOWN_PORTAL_STATE"

    def __init__(self, message: str = "", *, detail: str | None = None):
        super().__init__(message or self.code)
        self.detail = detail


class PortalUnavailable(SiuError):
    code = "PORTAL_UNAVAILABLE"
    retryable = True
    state = "PORTAL_UNAVAILABLE"


class PortalTimeout(PortalUnavailable):
    code = "PORTAL_TIMEOUT"


class NetworkFailure(PortalUnavailable):
    code = "NETWORK_ERROR"
    state = "NETWORK_ERROR"


class NotDeclared(SiuError):
    code = "NOT_DECLARED"
    state = "NOT_DECLARED"


class InvalidPrn(SiuError):
    code = "INVALID_PRN"
    state = "INVALID_PRN"


class InvalidSeatNumber(SiuError):
    code = "INVALID_SEAT_NUMBER"
    state = "INVALID_SEAT_NUMBER"


class SessionExpired(SiuError):
    code = "SESSION_EXPIRED"
    retryable = True
    state = "SESSION_EXPIRED"


class RateLimited(SiuError):
    code = "RATE_LIMITED"
    retryable = True
    state = "RATE_LIMITED"


class CaptchaRequired(SiuError):
    code = "CAPTCHA_REQUIRED"
    state = "CAPTCHA_REQUIRED"


class FeedbackPending(SiuError):
    code = "FEEDBACK_PENDING"
    state = "FEEDBACK_PENDING"


class OtpRequired(SiuError):
    code = "OTP_REQUIRED"
    state = "OTP_REQUIRED"

    def __init__(self, message: str = "", *, context: dict | None = None):
        super().__init__(message)
        self.context = context or {}


class OtpRejected(SiuError):
    code = "OTP_REJECTED"
    state = "OTP_REQUIRED"


class OtpExpired(SiuError):
    code = "OTP_EXPIRED"
    state = "OTP_REQUIRED"


class ResultNotRetrievable(SiuError):
    code = "RESULT_NOT_RETRIEVABLE"
    retryable = True
    state = "RESULT_DETECTED"


class ResultParseError(SiuError):
    code = "RESULT_PARSE_ERROR"
    state = "UNKNOWN_PORTAL_STATE"


class UnknownPortalState(SiuError):
    code = "UNKNOWN_PORTAL_STATE"
    state = "UNKNOWN_PORTAL_STATE"
