"""Explicit result state machine with recovery rules.

A check produces a *detected* state from observed evidence. This module decides
what that means for the persisted state, whether a notification is warranted,
and which corrective action to take. Keeping the rules in one declarative table
makes the behaviour auditable and unit-testable.

Recovery rules
--------------
NOT_DECLARED          record, stay silent, keep monitoring
RESULT_DETECTED       notify once per semester/season, then retrieve
SEAT_NUMBER_REQUIRED  notify, wait for the stored seat number to be confirmed
FEEDBACK_PENDING      notify, never bypass; allow a user-triggered recheck
OTP_REQUIRED          notify, request a manual OTP; never persist the value
RESULT_AVAILABLE      notify once, store the validated result
PORTAL_UNAVAILABLE    retry with backoff, notify only after a sustained outage
UNKNOWN_PORTAL_STATE  never guess, capture sanitised evidence, notify
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

from app.models import NotificationKind, NotificationSeverity, PortalState


@dataclass
class NotificationSpec:
    kind: NotificationKind
    severity: NotificationSeverity
    title: str
    body: str
    dedupe_key: str
    url: str | None = None
    payload: dict = field(default_factory=dict)


@dataclass
class TransitionPlan:
    new_state: PortalState
    action: str
    record: bool = True
    unexpected: bool = False
    notification: NotificationSpec | None = None
    retry_after_seconds: int | None = None


@dataclass
class CheckContext:
    semester: int | None = None
    season: str | None = None
    previous_state: PortalState = PortalState.NOT_CONFIGURED
    consecutive_failures: int = 0
    state_age_seconds: int = 0
    portal_outage_notify_seconds: int = 1800
    has_seat_number: bool = False

    def scope(self) -> str:
        season = (self.season or "unknown").replace(" ", "_").lower()
        return f"{self.semester or 'na'}:{season}"


# Documented transition graph. Used for auditing; transitions outside the graph
# are still recorded (the portal can regress) but flagged as unexpected.
ALLOWED_TRANSITIONS: dict[PortalState, set[PortalState]] = {
    PortalState.NOT_CONFIGURED: {PortalState.MONITORING_ACTIVE, PortalState.NOT_DECLARED, PortalState.INVALID_PRN},
    PortalState.MONITORING_ACTIVE: {
        PortalState.CHECKING, PortalState.MONITORING_PAUSED, PortalState.NOT_CONFIGURED,
    },
    PortalState.CHECKING: {
        PortalState.NOT_DECLARED, PortalState.RESULT_DETECTED, PortalState.SEAT_NUMBER_REQUIRED,
        PortalState.FEEDBACK_PENDING, PortalState.OTP_REQUIRED, PortalState.RESULT_AVAILABLE,
        PortalState.PORTAL_UNAVAILABLE, PortalState.NETWORK_ERROR, PortalState.SESSION_EXPIRED,
        PortalState.INVALID_PRN, PortalState.INVALID_SEAT_NUMBER, PortalState.AUTHENTICATION_ERROR,
        PortalState.RATE_LIMITED, PortalState.CAPTCHA_REQUIRED, PortalState.UNKNOWN_PORTAL_STATE,
        PortalState.MONITORING_ACTIVE,
    },
    PortalState.NOT_DECLARED: {
        PortalState.CHECKING, PortalState.RESULT_DETECTED, PortalState.SEAT_NUMBER_REQUIRED,
        PortalState.FEEDBACK_PENDING, PortalState.OTP_REQUIRED, PortalState.RESULT_AVAILABLE,
        PortalState.PORTAL_UNAVAILABLE, PortalState.NETWORK_ERROR, PortalState.SESSION_EXPIRED,
        PortalState.INVALID_PRN, PortalState.CAPTCHA_REQUIRED, PortalState.UNKNOWN_PORTAL_STATE,
        PortalState.MONITORING_PAUSED, PortalState.RATE_LIMITED,
    },
    PortalState.RESULT_DETECTED: {
        PortalState.CHECKING, PortalState.SEAT_NUMBER_REQUIRED, PortalState.FEEDBACK_PENDING,
        PortalState.OTP_REQUIRED, PortalState.RESULT_RETRIEVING, PortalState.RESULT_AVAILABLE,
        PortalState.INVALID_SEAT_NUMBER, PortalState.PORTAL_UNAVAILABLE, PortalState.NETWORK_ERROR,
        PortalState.UNKNOWN_PORTAL_STATE, PortalState.NOT_DECLARED, PortalState.RATE_LIMITED,
    },
    PortalState.SEAT_NUMBER_REQUIRED: {
        PortalState.CHECKING, PortalState.OTP_REQUIRED, PortalState.RESULT_DETECTED,
        PortalState.INVALID_SEAT_NUMBER, PortalState.FEEDBACK_PENDING, PortalState.RESULT_AVAILABLE,
        PortalState.UNKNOWN_PORTAL_STATE, PortalState.NOT_DECLARED,
    },
    PortalState.FEEDBACK_PENDING: {
        PortalState.CHECKING, PortalState.RESULT_DETECTED, PortalState.OTP_REQUIRED,
        PortalState.RESULT_AVAILABLE, PortalState.NOT_DECLARED, PortalState.UNKNOWN_PORTAL_STATE,
    },
    PortalState.OTP_REQUIRED: {
        PortalState.OTP_SUBMITTED, PortalState.RESULT_RETRIEVING, PortalState.RESULT_AVAILABLE,
        PortalState.INVALID_SEAT_NUMBER, PortalState.CHECKING, PortalState.SESSION_EXPIRED,
        PortalState.RESULT_DETECTED, PortalState.FEEDBACK_PENDING, PortalState.UNKNOWN_PORTAL_STATE,
        PortalState.NOT_DECLARED, PortalState.RATE_LIMITED,
    },
    PortalState.OTP_SUBMITTED: {
        PortalState.RESULT_RETRIEVING, PortalState.RESULT_AVAILABLE, PortalState.OTP_REQUIRED,
        PortalState.INVALID_SEAT_NUMBER, PortalState.SESSION_EXPIRED, PortalState.UNKNOWN_PORTAL_STATE,
    },
    PortalState.RESULT_RETRIEVING: {
        PortalState.RESULT_AVAILABLE, PortalState.OTP_REQUIRED, PortalState.UNKNOWN_PORTAL_STATE,
        PortalState.SESSION_EXPIRED, PortalState.RESULT_DETECTED, PortalState.NOT_DECLARED,
    },
    PortalState.RESULT_AVAILABLE: {
        PortalState.CHECKING, PortalState.RESULT_AVAILABLE, PortalState.NOT_DECLARED,
        PortalState.PORTAL_UNAVAILABLE, PortalState.NETWORK_ERROR, PortalState.UNKNOWN_PORTAL_STATE,
        PortalState.MONITORING_PAUSED, PortalState.OTP_REQUIRED,
    },
    PortalState.PORTAL_UNAVAILABLE: {
        PortalState.CHECKING, PortalState.NOT_DECLARED, PortalState.RESULT_DETECTED,
        PortalState.PORTAL_UNAVAILABLE, PortalState.NETWORK_ERROR, PortalState.UNKNOWN_PORTAL_STATE,
        PortalState.RATE_LIMITED, PortalState.SESSION_EXPIRED, PortalState.OTP_REQUIRED,
        PortalState.RESULT_AVAILABLE, PortalState.FEEDBACK_PENDING, PortalState.SEAT_NUMBER_REQUIRED,
    },
    PortalState.NETWORK_ERROR: {
        PortalState.CHECKING, PortalState.NOT_DECLARED, PortalState.PORTAL_UNAVAILABLE,
        PortalState.NETWORK_ERROR, PortalState.RESULT_DETECTED, PortalState.UNKNOWN_PORTAL_STATE,
    },
    PortalState.SESSION_EXPIRED: {
        PortalState.CHECKING, PortalState.NOT_DECLARED, PortalState.RESULT_DETECTED,
        PortalState.OTP_REQUIRED, PortalState.UNKNOWN_PORTAL_STATE, PortalState.PORTAL_UNAVAILABLE,
    },
    PortalState.INVALID_PRN: {
        PortalState.CHECKING, PortalState.NOT_DECLARED, PortalState.RESULT_DETECTED,
        PortalState.INVALID_PRN, PortalState.UNKNOWN_PORTAL_STATE, PortalState.MONITORING_PAUSED,
        PortalState.RATE_LIMITED, PortalState.PORTAL_UNAVAILABLE,
    },
    PortalState.INVALID_SEAT_NUMBER: {
        PortalState.CHECKING, PortalState.OTP_REQUIRED, PortalState.RESULT_DETECTED,
        PortalState.INVALID_SEAT_NUMBER, PortalState.UNKNOWN_PORTAL_STATE, PortalState.NOT_DECLARED,
    },
    PortalState.AUTHENTICATION_ERROR: {
        PortalState.CHECKING, PortalState.UNKNOWN_PORTAL_STATE, PortalState.NOT_DECLARED,
    },
    PortalState.RATE_LIMITED: {
        PortalState.CHECKING, PortalState.NOT_DECLARED, PortalState.RESULT_DETECTED,
        PortalState.RATE_LIMITED, PortalState.PORTAL_UNAVAILABLE, PortalState.UNKNOWN_PORTAL_STATE,
    },
    PortalState.CAPTCHA_REQUIRED: {
        PortalState.CHECKING, PortalState.CAPTCHA_REQUIRED, PortalState.RESULT_DETECTED,
        PortalState.NOT_DECLARED, PortalState.UNKNOWN_PORTAL_STATE,
    },
    PortalState.UNKNOWN_PORTAL_STATE: {
        PortalState.CHECKING, PortalState.NOT_DECLARED, PortalState.RESULT_DETECTED,
        PortalState.OTP_REQUIRED, PortalState.FEEDBACK_PENDING, PortalState.RESULT_AVAILABLE,
        PortalState.PORTAL_UNAVAILABLE, PortalState.NETWORK_ERROR, PortalState.UNKNOWN_PORTAL_STATE,
        PortalState.CAPTCHA_REQUIRED, PortalState.INVALID_PRN, PortalState.SEAT_NUMBER_REQUIRED,
        PortalState.RATE_LIMITED, PortalState.SESSION_EXPIRED,
    },
    PortalState.MONITORING_PAUSED: {
        PortalState.MONITORING_ACTIVE, PortalState.NOT_CONFIGURED, PortalState.CHECKING,
    },
}

FAILURE_STATES = {
    PortalState.PORTAL_UNAVAILABLE,
    PortalState.NETWORK_ERROR,
    PortalState.SESSION_EXPIRED,
    PortalState.RATE_LIMITED,
}

# States that mean "the portal answered and there is nothing for the user to do".
QUIET_STATES = {PortalState.NOT_DECLARED, PortalState.NOT_CONFIGURED, PortalState.CHECKING}


def _notification_for(state: PortalState, ctx: CheckContext, message: str | None) -> NotificationSpec | None:
    scope = ctx.scope()
    semester_label = f"Semester {ctx.semester}" if ctx.semester else "Your"
    season = ctx.season or "the current season"

    if state is PortalState.RESULT_DETECTED:
        return NotificationSpec(
            kind=NotificationKind.RESULT_DECLARED,
            severity=NotificationSeverity.ACTION,
            title="Result declared",
            body=f"{semester_label} result ({season}) has been declared. Open SIU Result Monitor to continue.",
            dedupe_key=f"result_declared:{scope}",
            url="/result",
        )
    if state is PortalState.SEAT_NUMBER_REQUIRED:
        return NotificationSpec(
            kind=NotificationKind.RESULT_DECLARED,
            severity=NotificationSeverity.ACTION,
            title="Seat number required",
            body="The portal is asking for your seat number before it will show the result.",
            dedupe_key=f"seat_required:{scope}",
            url="/result",
        )
    if state is PortalState.FEEDBACK_PENDING:
        return NotificationSpec(
            kind=NotificationKind.FEEDBACK_PENDING,
            severity=NotificationSeverity.ACTION,
            title="Feedback completion required",
            body=f"{semester_label} result is declared, but the university requires feedback to be completed before it can be viewed. Complete it on the portal, then request a recheck.",
            dedupe_key=f"feedback:{scope}",
            url="/result",
        )
    if state is PortalState.OTP_REQUIRED:
        return NotificationSpec(
            kind=NotificationKind.OTP_REQUIRED,
            severity=NotificationSeverity.ACTION,
            title="OTP required",
            body="Your result is ready for verification. Open the app and enter the OTP sent by the university.",
            dedupe_key=f"otp:{scope}",
            url="/result",
        )
    if state is PortalState.RESULT_AVAILABLE:
        return NotificationSpec(
            kind=NotificationKind.RESULT_AVAILABLE,
            severity=NotificationSeverity.INFO,
            title="Result retrieved",
            body=f"{semester_label} result has been retrieved and validated from the official portal.",
            dedupe_key=f"result_available:{scope}",
            url="/result",
        )
    if state is PortalState.INVALID_PRN:
        return NotificationSpec(
            kind=NotificationKind.CONFIG_INVALID,
            severity=NotificationSeverity.ERROR,
            title="PRN rejected by the portal",
            body="The portal did not accept the stored PRN. Review your PRN in Settings.",
            dedupe_key=f"invalid_prn:{scope}",
            url="/settings",
        )
    if state is PortalState.INVALID_SEAT_NUMBER:
        return NotificationSpec(
            kind=NotificationKind.VERIFICATION_FAILED,
            severity=NotificationSeverity.ERROR,
            title="Seat number rejected",
            body="The portal rejected the stored seat number. Update it in Settings and retry.",
            dedupe_key=f"invalid_seat:{scope}",
            url="/settings",
        )
    if state is PortalState.AUTHENTICATION_ERROR:
        return NotificationSpec(
            kind=NotificationKind.VERIFICATION_FAILED,
            severity=NotificationSeverity.ERROR,
            title="Portal authentication failed",
            body="The portal refused the verification step. Manual intervention is required.",
            dedupe_key=f"auth_error:{scope}",
            url="/result",
        )
    if state is PortalState.CAPTCHA_REQUIRED:
        return NotificationSpec(
            kind=NotificationKind.VERIFICATION_FAILED,
            severity=NotificationSeverity.WARNING,
            title="Manual verification needed",
            body="The portal added a CAPTCHA. Automation has stopped and will never attempt to bypass it. Complete the step on the portal manually.",
            dedupe_key=f"captcha:{scope}",
            url="/result",
        )
    if state is PortalState.UNKNOWN_PORTAL_STATE:
        return NotificationSpec(
            kind=NotificationKind.UNKNOWN_STATE,
            severity=NotificationSeverity.WARNING,
            title="Portal response changed",
            body="The portal returned a response the monitor does not recognise. Monitoring continues and diagnostics have been recorded.",
            dedupe_key=f"unknown:{scope}",
            url="/system",
        )
    if state is PortalState.PORTAL_UNAVAILABLE and ctx.state_age_seconds >= ctx.portal_outage_notify_seconds:
        day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        return NotificationSpec(
            kind=NotificationKind.PORTAL_OUTAGE,
            severity=NotificationSeverity.WARNING,
            title="Portal unavailable",
            body="The SIU portal has been unreachable for an extended period. Monitoring will keep retrying with backoff.",
            dedupe_key=f"outage:{day}",
            url="/system",
        )
    if state is PortalState.RATE_LIMITED:
        day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        return NotificationSpec(
            kind=NotificationKind.PORTAL_OUTAGE,
            severity=NotificationSeverity.WARNING,
            title="Portal rate limited the monitor",
            body="The portal asked the monitor to slow down. Checks will back off automatically.",
            dedupe_key=f"rate_limited:{day}",
            url="/system",
        )
    return None


def plan(previous: PortalState, detected: PortalState, ctx: CheckContext, message: str | None = None) -> TransitionPlan:
    """Decide the persisted transition and side effects for one check."""
    ctx.previous_state = previous
    allowed = detected in ALLOWED_TRANSITIONS.get(previous, set())
    changed = previous is not detected

    action = "record_observation"
    retry_after: int | None = None

    if detected is PortalState.RESULT_DETECTED:
        action = "notify_and_retrieve"
    elif detected is PortalState.OTP_REQUIRED:
        action = "await_manual_otp"
    elif detected is PortalState.RESULT_AVAILABLE:
        action = "store_result"
    elif detected in FAILURE_STATES:
        action = "retry_with_backoff"
        retry_after = min(60 * max(ctx.consecutive_failures, 1), 900)
    elif detected is PortalState.FEEDBACK_PENDING:
        action = "await_user_feedback"
    elif detected is PortalState.UNKNOWN_PORTAL_STATE:
        action = "capture_diagnostics"
    elif detected is PortalState.CAPTCHA_REQUIRED:
        action = "stop_and_request_manual_verification"
    elif detected is PortalState.INVALID_PRN:
        action = "require_configuration_fix"

    notification = _notification_for(detected, ctx, message)
    # Never re-notify for a state we are already sitting in, except sustained
    # outages which raise at most one alert per day via their dedupe key.
    if not changed and detected not in (PortalState.PORTAL_UNAVAILABLE, PortalState.RATE_LIMITED):
        notification = None

    return TransitionPlan(
        new_state=detected,
        action=action,
        record=changed,
        unexpected=changed and not allowed,
        notification=notification,
        retry_after_seconds=retry_after,
    )
