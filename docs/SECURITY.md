# Security & privacy

## 1. Threat model

The realistic risks for a single-owner private deployment:

| Threat | Mitigation |
|---|---|
| Someone finds the public URL | Password + Argon2id, lockout, rate limits, `noindex`, no public signup |
| Credential stuffing / brute force | Per-IP sliding window on login, account lockout after N failures |
| Session theft via XSS | JWT in HttpOnly + `SameSite` cookie; no tokens in JS or URLs; strict response headers |
| CSRF from another origin | Double-submit CSRF cookie/header **and** Origin/Referer check on every mutation |
| Database leak | PRN, seat number and email are Fernet-encrypted; OTPs never stored; documents are opaque keys |
| Leaked logs/screenshots | Structured logs scrub `prn=`, `seat=`, `otp=`, long digit sequences; evidence excerpts are sanitised |
| Unauthorised document access | Every download resolves the owning result and compares `user_id`; 404 on mismatch |
| Portal blocking / account flagging | Hourly request cap, ≥120 s interval, no OTP spam, exponential backoff, single-flight |
| Abuse of automation against the university | CAPTCHA/OTP/feedback are never bypassed; the monitor stops and asks the human |

## 2. Authentication

- Passwords hashed with **Argon2id** (`time_cost=3, memory_cost=64 MiB, parallelism=2`), strength-checked
  at 12+ characters.
- Sessions are HS256 JWTs (`sub`, `sv`, `iat`, `exp`, `jti`) in a `HttpOnly`, `SameSite=Lax`,
  `Secure` (production) cookie, 12 h TTL.
- `session_version` is embedded in the token: changing the password or pressing **Revoke all sessions**
  invalidates every existing cookie immediately.
- Login lockout: `MAX_FAILED_LOGINS` (default 6) → `LOGIN_LOCKOUT_SECONDS` (default 900).
- First-run onboarding requires `SETUP_TOKEN` from the server environment and is refused once a user
  exists.

## 3. Encryption at rest

`ENCRYPTION_KEY` is a Fernet key (AES-128-CBC + HMAC-SHA256) kept **only** in environment variables.
It encrypts:

- `student_configs.prn_ciphertext`
- `student_configs.seat_number_ciphertext`
- `student_configs.email_ciphertext`
- `otp_sessions.seat_number_ciphertext` (metadata copy for resuming verification)

Only the last four characters (for display masking) are stored in clear. The browser never receives
the plaintext or the ciphertext — it receives `••••••6123` style masks.

Key rotation: decrypt with the old key, write with the new one via a small migration script, then
retire the old key. Keep a backup of the key: **losing it means the encrypted fields must be re-entered.**

## 4. Transport & headers

- HTTPS is required in production (`COOKIE_SECURE=true`, HSTS enabled).
- Response headers: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`,
  `Referrer-Policy: no-referrer`, `Permissions-Policy` (geo/mic/camera denied),
  `Cross-Origin-Opener-Policy: same-origin`.
- `/api/*` responses are `Cache-Control: private, no-store`.
- Document downloads add `Content-Security-Policy: default-src 'none'; sandbox` and
  `Content-Disposition: attachment`.
- CORS allows only the configured origins, with credentials.

## 5. Input validation & rate limits

- Every request body is a Pydantic model with length/format constraints (PRN 6–20 alphanumeric, seat
  ≤20 chars, OTP digits only, interval 120–3600).
- Rate limits (per IP, sliding window): login 8/min, setup 5/min, manual check 6/min, OTP request 4/min,
  OTP submit 6/min, config writes 30/min, password change 5/min, data deletion 3/min.
- `SIU_MAX_REQUESTS_PER_HOUR` caps outbound portal traffic independently.

## 6. Secrets

| Secret | Where |
|---|---|
| `SECRET_KEY`, `ENCRYPTION_KEY`, `SETUP_TOKEN`, `VAPID_PRIVATE_KEY`, `SMTP_PASSWORD` | host environment only |
| Session tokens | HttpOnly cookie |
| OTP digits | request memory only — never written to DB, logs, or responses |

`.env` is git-ignored; `.env.example` contains placeholders only. The repository contains no real
credentials, and the frontend bundle contains no secrets (only the public VAPID key).

## 7. Audit trail

`audit_events` records logins, failures, configuration changes, OTP requests, downloads, deletions and
worker failures with a **hashed IP** (HMAC-SHA256 with `SECRET_KEY`) and sanitised detail. Sensitive
keys (`prn`, `seat`, `otp`, `password`, `token`, `endpoint`, `auth`, `p256dh`) are replaced with
`[redacted]`.

## 8. Data deletion

`DELETE /config/data` requires typing `DELETE` and removes the encrypted PRN/seat/email, device
subscriptions, notifications, results, subject rows, stored document files and sets monitoring to
paused. Audit rows are retained (they contain no personal data) so the deletion itself is traceable.

## 9. Residual risks / accepted limitations

1. **Single-replica assumptions.** The rate limiter and realtime bus are in-process. Multi-replica
   deployments must move the limiter to Redis and the bus to Postgres `LISTEN/NOTIFY` or similar.
2. **No MFA.** The design is a private single-owner app protected by a strong password; TOTP could be
   added at the login layer without changing anything else.
3. **Email fallback is plain SMTP.** Use a provider with TLS and an app-specific password.
4. **Portal data accuracy.** The app faithfully reproduces what the portal returns; it cannot verify
   the university's own numbers.
5. **No secrets in this repository.** If you fork it, never commit your `.env`.

## 10. Dependency audit status

`npm audit --omit=dev` after the React Router upgrade (6.30.6):

```
4 moderate severity vulnerabilities
@react-three/drei 9.85.0 - 9.120.8  Depends on vulnerable versions of uuid
```

- The previous **high-severity** React Router open-redirect advisories were fixed by upgrading
  `react-router-dom` to the patched 6.30.6 release.
- The remaining moderate advisory is transitive (`drei → uuid`, missing buffer bounds check in
  uuid v3/v5/v6 when a `buf` argument is supplied). It is not reachable from this application: the
  affected API is not used by the components here, and the code runs in the browser, not in a
  server-side uuid consumer. Resolving it requires a breaking major upgrade of the 3D library stack;
  it is tracked rather than forced.
- Python dependencies are pinned in `backend/requirements.txt`. Run `pip-audit -r requirements.txt`
  after any upgrade to re-check advisories.
