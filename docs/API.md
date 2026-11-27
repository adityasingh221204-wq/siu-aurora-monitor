# API reference

Base path `/api`. All responses are JSON unless noted. Authentication is a signed JWT in the
`siu_session` HttpOnly cookie. Any non-GET request additionally requires:

- `X-CSRF-Token: <value of the readable siu_csrf cookie>`
- a same-origin `Origin`/`Referer`

Errors use `{"detail": "message"}` with 400/401/403/404/409/422/429/500.

---

## Auth

| Method | Path | Auth | Notes |
|---|---|---|---|
| GET | `/auth/status` | none | `{initialized, authenticated, setup_requires_token, user}` |
| POST | `/auth/setup` | setup token | One-time account creation. `409` if already initialised. Body: `{password, setup_token, email?, display_name?, prn?, seat_number?}` |
| POST | `/auth/login` | none | `{password}`. Lockout after `MAX_FAILED_LOGINS`. `429` with `Retry-After` while locked |
| POST | `/auth/logout` | session | Clears cookies |
| GET | `/auth/me` | session | Current user |

`POST /auth/setup` → `201`:

```json
{ "user": { "id": "…", "display_name": "Owner", "created_at": "…" }, "configured": true }
```

## Configuration

| Method | Path | Notes |
|---|---|---|
| GET | `/config` | Student (masked), monitoring, state, capabilities |
| PUT | `/config/student` | `{prn?, seat_number?, semester?, institute?, programme?, batch?, email?, email_enabled?}` — blank fields are left unchanged |
| PUT | `/config/monitoring` | `{interval_seconds?, enabled?, notify_on_declaration?, notify_on_otp?, notify_on_outage?}` |
| POST | `/config/password` | `{current_password, new_password}` — bumps `session_version`, revoking all sessions |
| POST | `/config/sessions/revoke` | Revokes every session |
| DELETE | `/config/data` | `{confirmation: "DELETE", delete_results, delete_notifications}` |

`GET /config` never returns the PRN, seat number or email in clear text:

```json
{
  "student": {
    "prn_masked": "••••••6123",
    "seat_number_masked": "••••••2345",
    "email_masked": null,
    "configured": true,
    "semester": 5,
    "institute": null,
    "programme": null,
    "batch": null,
    "season": "October 2026",
    "email_enabled": false,
    "updated_at": "2026-11-27T09:34:26+00:00"
  },
  "monitoring": { "enabled": true, "interval_seconds": 300, "notify_on_declaration": true,
                  "notify_on_otp": true, "notify_on_outage": true, "paused_reason": null },
  "state": { "state": "NOT_DECLARED", "since": "…", "season": "October 2026", "semester": 5,
             "consecutive_failures": 0, "last_error": null },
  "capabilities": { "push_configured": true, "email_configured": false,
                    "vapid_public_key": "B…", "min_interval_seconds": 120, "max_interval_seconds": 3600 }
}
```

## Monitoring

| Method | Path | Notes |
|---|---|---|
| GET | `/monitoring/status` | Current state, last check, last success, next check, in-flight flag, 24 h count |
| POST | `/monitoring/check` | Runs a real portal check synchronously. `409` if one is already running |
| POST | `/monitoring/otp/request` | Calls the portal's OTP dispatch. Requires PRN + seat number. `409` on portal refusal |
| POST | `/monitoring/otp/submit` | `{otp}` — used once, never stored or logged |

`POST /monitoring/check` → `200`:

```json
{
  "status": "succeeded",
  "state": "NOT_DECLARED",
  "check_id": "0ca2771e…",
  "result_id": null,
  "otp_required": false,
  "message": "Portal reports no result available for this PRN and season.",
  "skipped_reason": null,
  "evidence": {
    "http_status": 200,
    "response_length": 23,
    "fingerprint": "5e43538421febc701992e86eeaaa82dd",
    "signature": "not_available",
    "ambiguous": true,
    "season_options": ["October 2026"]
  }
}
```

`status` is `succeeded` (the portal answered and the check is trustworthy), `failed` (transport or
unrecognised response) or `skipped` (lock held, cap reached, not configured).

## Results

| Method | Path | Notes |
|---|---|---|
| GET | `/results` | Summary list, newest first |
| GET | `/results/current` | `{result: null}` when nothing retrieved yet |
| GET | `/results/{id}` | Full result with subjects and documents |
| GET | `/results/documents/{id}` | Binary download; ownership-checked; `Cache-Control: private, no-store`, `Content-Security-Policy: default-src 'none'; sandbox` |

Subject-level values are exactly what the portal returned. Missing fields are `null`. `sgpa_source`
is `portal`, `derived` or `unavailable`, so the UI can distinguish official values from computed ones.

## Notifications

| Method | Path | Notes |
|---|---|---|
| GET | `/notifications` | `{notifications: [...], unread: n}` |
| POST | `/notifications/read` | `{notification_id?}` — omit to mark all |
| GET | `/notifications/push/config` | `{enabled, public_key}` |
| POST | `/notifications/push/subscribe` | `{endpoint, keys: {p256dh, auth}, user_agent?, label?}` |
| POST | `/notifications/push/unsubscribe` | `{endpoint}` |
| GET | `/notifications/push/devices` | Active devices (no endpoint secrets returned) |
| POST | `/notifications/push/test` | Sends a test push to every subscribed device |

## System

| Method | Path | Notes |
|---|---|---|
| GET | `/system/status` | Database, worker heartbeat, scheduler, portal reachability, state, errors |
| GET | `/system/history?kind=all\|checks\|transitions\|audit&limit=60` | Unified descending timeline |
| GET | `/system/observations` | Portal response fingerprints (drift detection) |
| GET | `/system/audit` | Audit events |
| GET | `/health` | Unauthenticated liveness/readiness probe |

`GET /system/status` excerpt:

```json
{
  "healthy": true,
  "database": { "ok": true, "error": null, "dialect": "postgresql" },
  "worker": { "worker_id": "worker-…", "alive": true, "heartbeat_age_seconds": 4,
              "checks_completed": 12, "checks_failed": 0,
              "scheduler": { "running": true, "last_tick": "…" } },
  "portal": { "base_url": "https://siuexam.siu.edu.in", "reachable": true },
  "monitoring": { "enabled": true, "interval_seconds": 300, "next_check_at": "…",
                  "in_flight": false, "pending_jobs": 0 },
  "state": { "state": "NOT_DECLARED", "consecutive_failures": 0 }
}
```

`healthy` is computed from the live database probe **and** a recent worker heartbeat — it is not a
constant.

## WebSocket

`GET /api/ws` (upgrade). Authenticates with the session cookie; closes with code `4401` if absent.
Frames are small JSON objects:

```json
{ "event": "state_changed", "data": { "state": "OTP_REQUIRED", "check_id": "…" } }
{ "event": "check_started", "data": { "check_id": "…", "trigger": "scheduled" } }
{ "event": "monitoring_updated", "data": { /* MonitoringConfig */ } }
{ "event": "ping", "data": {} }
```

Clients refetch authoritative data on any frame except `ping`/`connected`, so a missed frame can never
leave stale state.
