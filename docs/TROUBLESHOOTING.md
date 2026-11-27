# Operational troubleshooting

Start every investigation on **System Status**, then **Monitoring History** (filter: state changes),
then **System Status → Portal response fingerprints**.

## Quick triage

```bash
curl -fsS https://<host>/api/health          # liveness + database
cd backend && python -m app.cli doctor        # config sanity check
docker compose logs -f app                    # container logs
```

---

## "Unknown portal response"

**Symptom:** state `UNKNOWN_PORTAL_STATE`, notification *"Portal response changed"*.

The portal returned something that matches no known signature. This is intentional — the monitor
refuses to guess.

1. Open the portal manually and see what it shows for your PRN.
2. Check **Portal response fingerprints** for the response length and excerpt.
3. Extend the detector:
   - add a regex signature in `backend/app/integrations/siu/selectors.py`, or
   - extend the structural parser (`parser.parse_seat_block`, `result_extractor._parse_subjects`).
4. Add the captured body to `backend/tests/test_detector.py` and run `pytest`.

A zero-length body (observed live for some PRNs) is deliberately **not** treated as "not declared".

## Result declared but nothing was retrieved

1. `SEAT_NUMBER_REQUIRED` → add your seat number in Settings.
2. `FEEDBACK_PENDING` → complete the university feedback on the portal, then **Recheck portal**. The
   monitor will not bypass it.
3. `OTP_REQUIRED` → **Result → Enter OTP → Send OTP** (this asks the university to dispatch a real
   OTP), then enter it. OTPs are single-use and never stored.
4. `CAPTCHA_REQUIRED` → automation stopped by design; complete the portal step manually.
5. `INVALID_SEAT_NUMBER` / `INVALID_PRN` → correct the value in Settings and recheck.

## OTP problems

| Symptom | Meaning | Action |
|---|---|---|
| `409 No active OTP session` | none requested, or it expired (15 min) | Send OTP again |
| `429 OTP attempt limit reached` | 3 wrong attempts | Request a new OTP |
| Portal rejects the OTP | wrong/expired code | Request a fresh OTP |
| "Send OTP" disabled | seat number missing | Add it in Settings |

## Monitoring appears stopped

1. **System Status → Worker**: `alive` requires a heartbeat within 180 s.
2. Scheduler stopped? Look for `monitoring scheduler not started` in the startup log — usually
   `MONITOR_ENABLED=false` or the database was unreachable at boot.
3. Confirm **Settings → Monitoring enabled** is on. `MONITORING_PAUSED` means zero scheduled requests.
4. Check the hourly cap: `SIU_MAX_REQUESTS_PER_HOUR` (default 60). Exceeding it defers checks with
   `HOURLY_CAP` instead of hammering the portal.

## Locks or jobs stuck after a crash

Recovery is automatic on boot:

- expired `portal_locks` rows are deleted,
- `running` jobs older than `MONITOR_STALE_JOB_SECONDS` (600 s) are failed with
  `RECOVERED_AFTER_RESTART`,
- any state stuck in `CHECKING` becomes `SESSION_EXPIRED`.

If checks still will not start, inspect the lock table:

```sql
select user_id, holder, acquired_at, expires_at from portal_locks;
```

Deleting an expired row is safe; never delete a live one (it can allow concurrent checks).

## Notifications not arriving

1. **Notifications → push state**:
   - `unconfigured` → VAPID keys missing on the server;
   - `denied` → browser permission blocked; reset it in site settings;
   - `unsupported` → on iOS the PWA must be installed to the Home Screen.
2. Press **Send test**. `sent: 0 of 1` means the push service rejected the endpoint; expired endpoints
   are unsubscribed automatically — re-enable.
3. Check `notifications.delivery_status`: `pending` will be retried, `failed` means the retry budget
   (`NOTIFICATION_MAX_ATTEMPTS`) is exhausted.
4. Remember the policy: no alert every five minutes. Silence while `NOT_DECLARED` is correct.

## Database errors

- `status: degraded` with `database: false` → PostgreSQL unreachable; check URL, network and credentials.
- `relation "…" does not exist` → run `alembic upgrade head`.
- SQLite `database is locked` (development only) → stop duplicate processes; WAL and a busy timeout are
  already configured.

## Login and session issues

| Symptom | Cause / fix |
|---|---|
| `429 Too many failed attempts` | lockout after 6 failures; wait 15 minutes or clear `locked_until` |
| Logged out unexpectedly | password change or revoke bumped `session_version`; sign in again |
| Cookie not set behind a proxy | `APP_ORIGIN` must match the public URL exactly; `COOKIE_SECURE=true` needs HTTPS |
| `403 Cross-origin request rejected` | add the exact origin to `ALLOWED_ORIGINS` |
| `403 Invalid CSRF token` | `siu_csrf` cookie missing — reload (a stale tab after logout also causes this) |

## Documents

- `410 The stored document is no longer available` → file missing from `DOCUMENT_STORAGE_DIR`; restore
  the volume from backup.
- `404` → not owned by you or does not exist (intentionally indistinguishable).
- If the portal exposed no document, the Result page says so; nothing is fabricated.

## Portal is slow or returning 5xx

`PORTAL_UNAVAILABLE` / `NETWORK_ERROR` are distinct from `NOT_DECLARED`. The HTTP client retries with
backoff and the scheduler keeps its cadence. An outage notification arrives only after
`PORTAL_OUTAGE_NOTIFY_SECONDS` (default 30 min). No action is needed unless it persists for days.

## Useful queries

```sql
-- recent checks with outcomes
select started_at, outcome, success, http_status, latency_ms, error_code
from portal_checks order by started_at desc limit 20;

-- transitions in the last day
select created_at, previous_state, new_state, action_taken, notification_sent
from state_transitions order by created_at desc limit 20;

-- notification delivery health
select kind, delivery_status, delivery_attempts, last_delivery_error, created_at
from notifications order by created_at desc limit 20;
```

## Escalation checklist

When reporting a problem include: state name, `check_id`, HTTP status, response length and fingerprint
— **never** your PRN, seat number, OTP or session cookie.
