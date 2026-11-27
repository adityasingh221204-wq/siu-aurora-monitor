from app.models import NotificationKind, PortalState
from app.monitoring.state_machine import CheckContext, plan


def ctx(**kwargs) -> CheckContext:
    base = dict(semester=5, season="October 2026", previous_state=PortalState.NOT_DECLARED)
    base.update(kwargs)
    return CheckContext(**base)


def test_not_declared_is_silent_and_recorded():
    result = plan(PortalState.CHECKING, PortalState.NOT_DECLARED, ctx())
    assert result.record is True
    assert result.notification is None
    assert result.action == "record_observation"


def test_result_detected_notifies_once_per_scope():
    first = plan(PortalState.NOT_DECLARED, PortalState.RESULT_DETECTED, ctx())
    assert first.notification is not None
    assert first.notification.kind is NotificationKind.RESULT_DECLARED
    assert first.notification.dedupe_key == "result_declared:5:october_2026"

    repeat = plan(PortalState.RESULT_DETECTED, PortalState.RESULT_DETECTED, ctx(previous_state=PortalState.RESULT_DETECTED))
    assert repeat.notification is None, "must not re-notify while already in the state"


def test_otp_and_feedback_request_action():
    otp = plan(PortalState.RESULT_DETECTED, PortalState.OTP_REQUIRED, ctx())
    assert otp.action == "await_manual_otp"
    assert otp.notification.kind is NotificationKind.OTP_REQUIRED

    feedback = plan(PortalState.RESULT_DETECTED, PortalState.FEEDBACK_PENDING, ctx())
    assert feedback.action == "await_user_feedback"
    assert "feedback" in feedback.notification.body.lower()


def test_outage_notification_respects_threshold():
    early = plan(PortalState.NOT_DECLARED, PortalState.PORTAL_UNAVAILABLE, ctx(state_age_seconds=0))
    assert early.notification is None
    prolonged = plan(
        PortalState.PORTAL_UNAVAILABLE,
        PortalState.PORTAL_UNAVAILABLE,
        ctx(previous_state=PortalState.PORTAL_UNAVAILABLE, state_age_seconds=3600),
    )
    assert prolonged.notification is not None
    assert prolonged.notification.kind is NotificationKind.PORTAL_OUTAGE


def test_failure_states_schedule_backoff():
    result = plan(PortalState.CHECKING, PortalState.NETWORK_ERROR, ctx(consecutive_failures=2))
    assert result.retry_after_seconds is not None
    assert result.retry_after_seconds > 0


def test_unknown_state_is_flagged_and_never_silent():
    result = plan(PortalState.CHECKING, PortalState.UNKNOWN_PORTAL_STATE, ctx())
    assert result.action == "capture_diagnostics"
    assert result.notification is not None
    assert result.notification.kind is NotificationKind.UNKNOWN_STATE


def test_unexpected_transition_is_marked_but_still_recorded():
    result = plan(PortalState.MONITORING_PAUSED, PortalState.RESULT_AVAILABLE, ctx(previous_state=PortalState.MONITORING_PAUSED))
    assert result.record is True
    assert result.unexpected is True


def test_result_available_uses_result_notification():
    result = plan(PortalState.RESULT_DETECTED, PortalState.RESULT_AVAILABLE, ctx())
    assert result.notification.kind is NotificationKind.RESULT_AVAILABLE
    assert result.action == "store_result"
