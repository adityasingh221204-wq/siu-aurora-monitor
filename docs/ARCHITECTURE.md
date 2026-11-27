# Architecture

## 1. Components

| Layer | Location | Responsibility |
|---|---|---|
| PWA frontend | `frontend/` | Desktop dashboard + mobile layout, OTP entry, document download, push subscription |
| API | `backend/app/api/` | Auth, configuration, monitoring controls, results, notifications, system status, WebSocket |
| Engine | `backend/app/monitoring/engine.py` | One check = one transactionally-recorded observation + transition + notification |
| Scheduler | `backend/app/monitoring/scheduler.py` | APScheduler loop, due-check discovery, stale lock/job recovery |
| State machine | `backend/app/monitoring/state_machine.py` | Explicit transition + notification rules |
| SIU adapter | `backend/app/integrations/siu/` | Portal contract, HTTP client, session, parsing, extraction |
| Notifications | `backend/app/notifications/` | Dedupe, Web Push, email, retry |
| Persistence | `backend/app/models.py` | 17 normalised tables |
| Security | `backend/app/security.py` | Argon2, JWT, Fernet, CSRF, rate limiter |

## 2. Check lifecycle

```
scheduler tick (every WORKER_POLL_SECONDS)
  └─ for each active user with a PRN:
       ├─ skip if lock held / running job not stale / next_check_at in future
       ├─ create MonitoringJob(queued)
       └─ engine.run_check()
            ├─ acquire PortalLock (atomic, TTL)        ← single-flight
            ├─ create PortalCheck
            ├─ transition → CHECKING (published to WebSocket)
            ├─ adapter.probe(prn):
            │     GET /forms/resultview.html  → live season from #grp
            │     GET /rsstd/DspSeatnum       → signature / seat block
            ├─ classify → PortalState + evidence (hash, length, excerpt)
            ├─ if RESULT_DETECTED and seat known and no OTP: retrieve + persist
            ├─ transition → detected state (+ notification if meaningful)
            ├─ update heartbeat (last/next check, counters)
            ├─ commit, publish state_changed
            └─ release lock
```

If any exception escapes, the engine records a failure state — never a success and never
`NOT_DECLARED`.

## 3. State machine

States: `NOT_CONFIGURED`, `MONITORING_ACTIVE`, `CHECKING`, `NOT_DECLARED`, `RESULT_DETECTED`,
`SEAT_NUMBER_REQUIRED`, `FEEDBACK_PENDING`, `OTP_REQUIRED`, `OTP_SUBMITTED`, `RESULT_RETRIEVING`,
`RESULT_AVAILABLE`, `PORTAL_UNAVAILABLE`, `NETWORK_ERROR`, `SESSION_EXPIRED`, `INVALID_PRN`,
`INVALID_SEAT_NUMBER`, `AUTHENTICATION_ERROR`, `RATE_LIMITED`, `CAPTCHA_REQUIRED`,
`UNKNOWN_PORTAL_STATE`, `MONITORING_PAUSED`.

`ALLOWED_TRANSITIONS` documents the expected graph. Out-of-graph transitions still happen (portals
regress) but are recorded with `evidence.unexpected_transition = true`.

Each transition row stores: previous state, new state, timestamp, evidence (sanitised), error code,
error message, action taken, and whether a notification was emitted.

### Notification policy

| Detected state | Notify? | Dedupe key |
|---|---|---|
| `NOT_DECLARED` | never | — |
| `RESULT_DETECTED` | once per semester+season | `result_declared:<semester>:<season>` |
| `SEAT_NUMBER_REQUIRED` | once per scope | `seat_required:…` |
| `FEEDBACK_PENDING` | once per scope | `feedback:…` |
| `OTP_REQUIRED` | once per scope | `otp:…` |
| `RESULT_AVAILABLE` | once per scope | `result_available:…` |
| `INVALID_PRN` / `INVALID_SEAT_NUMBER` | once per scope | `invalid_prn:…` |
| `PORTAL_UNAVAILABLE` | only after `PORTAL_OUTAGE_NOTIFY_SECONDS` | `outage:<date>` |
| `RATE_LIMITED` | at most once per day | `rate_limited:<date>` |
| `UNKNOWN_PORTAL_STATE` | once per scope | `unknown:…` |

Deduplication is enforced by a **unique constraint** on `(user_id, dedupe_key)`, so concurrent checks
cannot double-notify.

## 4. Reliability guarantees

- **Single-flight:** `portal_locks` row per user with TTL; acquisition is a row insert/update in one
  transaction. A crashed worker leaves a lock that expires.
- **Restart recovery:** on boot, expired locks are deleted, `running` jobs older than
  `MONITOR_STALE_JOB_SECONDS` are failed with `RECOVERED_AFTER_RESTART`, and any state stuck in
  `CHECKING` becomes `SESSION_EXPIRED` (never a success).
- **Backoff:** transport failures retry inside the HTTP client (bounded), then the engine records a
  failure state and the scheduler simply tries again at the interval; `MONITOR_MAX_ATTEMPTS` bounds
  job retries.
- **Portal politeness:** hourly request cap per user, minimum interval of 120 s, no concurrent checks,
  and no OTP dispatch without explicit user action.
- **Duplicate result protection:** results are unique on `(user_id, semester, season)` and compared by
  raw HTML SHA-256; an identical re-fetch does not duplicate rows, documents or alerts.

## 5. Database schema

```
users ─┬─ student_configs           (encrypted PRN/seat/email, semester, season)
       ├─ monitoring_configs        (interval, enabled, notification prefs)
       ├─ portal_states  (1:1)      (current state + since + failure counter)
       ├─ monitoring_jobs           (queued/running/succeeded/failed, retry info)
       ├─ portal_checks             (every probe: outcome, http, latency, evidence)
       ├─ state_transitions         (from → to + evidence + action + notified)
       ├─ portal_observations       (response fingerprints for drift detection)
       ├─ notifications ── device_subscriptions
       ├─ otp_sessions              (metadata only — never the OTP value)
       ├─ results ─┬─ result_subjects
       │           └─ result_documents  (opaque storage key + SHA-256)
       ├─ audit_events
       └─ worker_heartbeats         (liveness, counters, next check)
portal_locks (user_id PK, holder, expires_at)  ← single-flight
```

Retention: notifications older than 180 days can be pruned (`notifications.service.prune_old`);
audit rows are append-only; documents live outside the database under `DOCUMENT_STORAGE_DIR`.

## 6. Cross-device synchronisation

- Backend is the single source of truth; no state is stored in `localStorage`.
- `/api/ws` authenticates with the session cookie and pushes small `{event, data}` frames.
- The client invalidates React Query caches on any non-ping frame and on reconnect, then re-fetches.
- Mutations (OTP, pause, config, read-state) go through the API, so the other device sees the change
  via the socket and a refetch.

## 7. Frontend structure

```
src/
  App.tsx                route shell + auth gating
  components/            AppShell, Hero3D (R3F), OtpDialog, ui primitives
  hooks/                 useAuth, useRealtime, usePush, usePrefersReducedMotion
  lib/                   api client, types, formatting, state metadata
  pages/                 Dashboard, Result, History, Notifications, Settings, System, Login, Setup
  sw.ts                  Workbox precache + push + notificationclick
```

Design tokens (navy `#0A0B1E`, violet `#7C3AED`, mint/sky/amber/rose accents) live in
`tailwind.config.ts`; motion respects `prefers-reduced-motion`.

## 8. Key decisions

1. **HTTP adapter over browser automation** — the portal is server-rendered Classic ASP; plain HTTPS
   requests are faster, observable and easier to reason about. Playwright is available but opt-in.
2. **Standard Web Push instead of FCM** — no third-party account, works on Android/desktop, keeps data
   in-house. FCM would add a required external project without functional benefit here.
3. **In-process scheduler instead of a separate worker service** — one container, one source of truth,
   no queue infrastructure. The trade-off (must be an always-on host) is documented and enforced in
   the deployment guide.
4. **Portable lock table instead of PostgreSQL advisory locks** — the same code path works on SQLite
   for tests and PostgreSQL in production.
