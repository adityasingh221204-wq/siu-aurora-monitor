# SIU Result Monitor

A private, single-owner application that monitors the official Symbiosis International University
examination result portal, detects meaningful changes, and retrieves the real result when the portal
legitimately releases it.

- **Portal:** <https://siuexam.siu.edu.in/forms/resultview.html>
- **Desktop:** full dashboard (React + Vite + Tailwind + Framer Motion + React Three Fiber)
- **Mobile:** installable PWA with bottom navigation, push notifications and OTP entry
- **Backend:** FastAPI + SQLAlchemy + PostgreSQL (SQLite only for local development/tests)
- **Worker:** in-process APScheduler loop with database-backed single-flight locking

> This repository contains no fabricated results. If the portal has not declared a result, the app
> says so and keeps monitoring. If the portal returns something unrecognised, the app says that and
> records diagnostics. It never invents academic data.

---

## 1. What is actually implemented

| Area | Status |
|---|---|
| Real SIU portal integration (season discovery + PRN probe) | **Working against the live portal** |
| Response classification for observed portal messages | **Verified live** (see §4) |
| 5-minute cloud scheduler, independent of devices | **Verified** (automatic check recorded without a manual trigger) |
| Single-flight locking, restart recovery, backoff | Implemented + unit tested |
| Explicit state machine with evidence + transitions | Implemented + unit tested |
| Notification engine with database-level deduplication | Implemented + verified (2 checks → 1 alert) |
| Web Push (VAPID) + optional email | Implemented; push needs VAPID keys and a browser subscription |
| Encrypted PRN / seat number / email at rest | Implemented + unit tested |
| Private auth (Argon2, JWT cookie, CSRF, rate limits, lockout) | Implemented + integration tested |
| Result storage, subject parsing, official document storage | Implemented; extraction tested against structural fixtures |
| Cross-device sync (WebSocket → query invalidation) | Implemented |
| Sealed document download (ownership-checked) | Implemented + integration tested |
| PWA install, offline shell, push handler | Implemented, production build verified |
| Desktop + mobile layouts, reduced-motion support | Implemented |
| Automated tests | **61 passing** |

### Deliberately not claimed

The following portal branches **could not be observed live on 2026-11-27**, because the Semester 5
result is not declared yet. Their handling exists in code but is **unverified against the real
portal**:

1. The exact declared-result seat-number form markup (`mrkexmid` extraction is structural, with a
   documented fallback).
2. Feedback-gating wording and sequence.
3. OTP dispatch (`/rsstd/genotp`) and OTP acceptance (`/rsstd/viewrsltnw`).
4. The result HTML layout and subject-table column names.
5. The generated PDF/document link and its ~60-second server-side deletion.

When these become reachable, the detector logs an `UNKNOWN_PORTAL_STATE` observation with a response
fingerprint rather than guessing — that fingerprint is the starting point for extending the parser.
See [§7](#7-extending-the-integration-when-the-result-is-declared).

---

## 2. Architecture at a glance

```
┌────────────────────────┐      ┌─────────────────────────────┐      ┌──────────────────┐
│  React PWA (desktop +  │◄────►│  FastAPI backend            │◄────►│  PostgreSQL      │
│  mobile)               │ WS   │  · auth / CSRF / rate limit │      │  (SQLite in dev) │
└────────────────────────┘      │  · monitoring engine        │      └──────────────────┘
                                │  · SIU adapter              │
                                │  · scheduler (APScheduler)  │─────► SIU portal (HTTPS)
                                │  · notifications (VAPID)    │
                                └─────────────────────────────┘
```

One backend, one database, one monitoring engine. The phone and the laptop are two views of the same
state; there is no second monitor.

Full details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

## 3. Quick start (local)

```bash
# 1. Backend
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m app.cli generate-keys        # prints SECRET_KEY and ENCRYPTION_KEY
.venv/bin/python -m app.cli generate-vapid       # prints VAPID keys (optional, for push)
cp .env.example .env                             # paste the generated keys, set SETUP_TOKEN
.venv/bin/alembic upgrade head                   # or let SQLite auto-create on first run
.venv/bin/uvicorn app.main:app --reload --port 8000

# 2. Frontend (separate terminal)
cd frontend
npm ci
npm run dev                                      # http://localhost:3000, proxies /api to :8000
```

Open the app, complete **first-run setup** with the `SETUP_TOKEN` from `backend/.env`, then add your
PRN and seat number in **Settings**.

Minimum required environment for a local run:

```env
ENVIRONMENT=development
SETUP_TOKEN=<random string>
SECRET_KEY=<from generate-keys>
ENCRYPTION_KEY=<from generate-keys>
DATABASE_URL=sqlite+pysqlite:///./siu_monitor.db
```

Diagnostics:

```bash
cd backend && .venv/bin/python -m app.cli doctor
```

---

## 4. Live portal findings (2026-11-27)

These were observed directly from the production portal and are the evidence base for the detector.

**Page & workflow (from `/forms/resultview.html` and `/script/siuexamresultjs20260225.js`)**

| Element | Observed value |
|---|---|
| Season selector `#grp` | one option, `October 2026` labelled `ODD 2026`, selected and not user-changeable |
| Hidden database field `#dbnm` | `siucore` |
| PRN input | `#login`, submitted via `prnverify()` |
| Seat stage | `GET /rsstd/DspSeatnum?dbnm&prn&mksea` → HTML injected into `#seatnum` |
| OTP dispatch | `GET /rsstd/genotp?dbnm&mrkexmid&siudbnm&seatno&p&se` |
| Result (no OTP) | `GET /rsstd/viewrslt?dbnm&mrkexmid&siudbnm&seatno&p&se` |
| Result (with OTP) | `GET /rsstd/viewrsltnw?...&otp=` |
| File cleanup | `GET /script/resultdeletefile.php?filenm=` fired ~60 s after viewing |
| Public declarations | `GET /rsstd/dsprslt?dbnm=siucore` (programme/batch/result-date table) |

**Response signatures observed live**

| Request | Body | Bytes | Classification |
|---|---|---|---|
| `DspSeatnum` with empty PRN | `Please check !!` | 23 | `INVALID_PRN` |
| `DspSeatnum` with a non-existent PRN | `Result not available !!` | 23 | `NOT_DECLARED` (flagged `ambiguous: true`) |
| `DspSeatnum` with a format-valid PRN | *(empty body)* | 0 | `UNKNOWN_PORTAL_STATE` — **never guessed** |
| `viewrslt` without a live session | `Please try after some time !!` | 29 | `SESSION_EXPIRED` |

The portal did not expose the declaration state of the owner's PRN during this build (the PRN was not
supplied), so the message described as *"Semester 5 result has not yet been declared"* is matched by a
tolerant regex but has not been seen directly. The `not_available` message is ambiguous between
"unknown PRN" and "not declared", so it is treated as *no result yet* and flagged; the PRN is only
marked verified once the portal returns a seat form.

---

## 5. Configuration

All settings live in `backend/.env` (see `backend/.env.example`).

| Variable | Purpose |
|---|---|
| `ENVIRONMENT` | `development` / `staging` / `production` (production enforces secrets, HTTPS cookies, PostgreSQL) |
| `SETUP_TOKEN` | one-time token required to create the single owner account |
| `SECRET_KEY` | signs session JWTs |
| `ENCRYPTION_KEY` | Fernet key encrypting PRN, seat number and email at rest |
| `DATABASE_URL` | `postgresql+psycopg://…` in production |
| `APP_ORIGIN` / `ALLOWED_ORIGINS` | CORS + same-origin checks |
| `COOKIE_SECURE` | must be `true` behind HTTPS |
| `MONITOR_INTERVAL_SECONDS` | default 300 (288 checks/day); min 120, max 3600 |
| `SIU_MAX_REQUESTS_PER_HOUR` | hard ceiling on portal requests per user (default 60) |
| `SIU_USE_BROWSER` | opt-in headless Playwright path (requires `playwright install chromium`) |
| `VAPID_*` | Web Push keys (`python -m app.cli generate-vapid`) |
| `SMTP_*` | optional email channel |
| `DOCUMENT_STORAGE_DIR` | where original result documents are stored |

---

## 6. Tests

```bash
cd backend && .venv/bin/python -m pytest -q        # 61 passed
cd frontend && npm run typecheck && npm run build  # clean
```

Coverage highlights:

- **Detector** — every signature above plus seat/OTP/feedback/CAPTCHA/unknown structures.
- **State machine** — notification dedupe, outage thresholds, backoff, unexpected transitions.
- **Engine** — truthful failure recording, single-flight lock, stale-lock reacquisition, job lifecycle.
- **Security** — Argon2, Fernet tamper detection, masking, JWT, CSRF, rate limiter.
- **API** — setup/login/logout, CSRF enforcement, config masking, manual check, OTP limits, result +
  document persistence, ownership, pause/resume, password rotation, data deletion.
- **Extraction** — header-driven column mapping, missing values left `None`, document discovery.

**Verified live (real portal):** season discovery, PRN probe, response classification, transition
recording, notification emission and dedupe, scheduler-initiated check, health endpoints.

**Not verifiable yet:** everything behind a declared result (seat form, feedback, OTP, result HTML,
PDF capture).

**Not tested here:** real VAPID push delivery to a handset (needs your browser + keys), real SMTP, and
PostgreSQL execution (this sandbox cannot install a PostgreSQL server; the migration is written for
PostgreSQL and was exercised on SQLite).

---

## 7. Extending the integration when the result is declared

1. Open **System Status → Portal response fingerprints** and find the newest
   `UNKNOWN_PORTAL_STATE` observation. Its excerpt shows the shape of the new response.
2. Add a signature in `backend/app/integrations/siu/selectors.py` **or** extend
   `parse_seat_block` / `_parse_subjects` in `parser.py` / `result_extractor.py`.
3. Add the captured body to `backend/tests/test_detector.py` (or `test_result_extractor.py`) and run
   `pytest`.
4. No other layer changes: the engine, state machine, notifications and UI already handle
   `RESULT_DETECTED`, `SEAT_NUMBER_REQUIRED`, `OTP_REQUIRED`, `FEEDBACK_PENDING` and
   `RESULT_AVAILABLE`.

If the portal introduces a CAPTCHA or a JavaScript-only step, the adapter stops and reports
`CAPTCHA_REQUIRED` / requests manual action. It never attempts to bypass access controls. A headless
browser path exists (`SIU_USE_BROWSER=true`) for JS-driven layouts, but it also stops at CAPTCHA.

---

## 8. Deployment

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md). Short version:

```bash
docker compose up -d --build      # PostgreSQL + API + worker + PWA on :8000
```

or deploy with the included `render.yaml` blueprint (always-on web service + managed PostgreSQL).

**The application is not deployed to a public URL as part of this build** — that requires your own
hosting and database accounts (see the deployment guide for the exact steps and costs).

---

## 9. Documentation

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — components, data flow, state machine, schema
- [docs/API.md](docs/API.md) — every endpoint, request/response shape, status codes
- [docs/SECURITY.md](docs/SECURITY.md) — threat model, controls, residual risks
- [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) — hosting, migrations, HTTPS, push, backups, PWA install
- [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) — operational runbook

---

## 10. Known limitations

1. **Result retrieval is unverified end-to-end** because no result is declared. The plumbing is real
   and tested with controlled fixtures; the live branch is not.
2. **Portal HTML is unstable by nature.** Parsing is header/structure-driven with fingerprint-based
   drift detection, but the university can change anything at any time.
3. **OTP cannot be automated away** — it is user-initiated and manually entered, by design.
4. **Single instance only.** Rate limiting and the event bus are in-process; a multi-replica
   deployment needs a shared limiter and pub/sub (documented in SECURITY.md).
5. **PostgreSQL was not executed in this sandbox** (no root to install it). The schema and migration
   target PostgreSQL; run `alembic upgrade head` against your managed instance.
6. **Push delivery needs your browser.** Server-side VAPID signing is implemented, but a real handset
   subscription can only be created from your device.
