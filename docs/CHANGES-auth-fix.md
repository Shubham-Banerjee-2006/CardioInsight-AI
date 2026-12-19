# Authentication fix - what was wrong and what changed

## Root causes found by running the code
1. **Blank `SECRET_KEY` broke every login and registration.** `.env.example` ships `SECRET_KEY=`; Pydantic reads that as an empty string (not "unset"), so PyJWT raised `HMAC key must not be empty` while issuing the session cookie -> HTTP 500. The UI showed the generic message. Register also committed the user *before* failing, so a retry said "email already exists".
2. **`ECONNREFUSED 127.0.0.1:8000`**: nothing was listening on the API port (backend not running or crashed at start-up). The Vite dev proxy converts that into an empty HTTP 500, which is why the **Google button** showed "HTTP ERROR 500" and the forms said "Something went wrong". (If the backend stops on start-up on your machine, its console shows the reason - see README troubleshooting.)
3. Tables were only created by a separate manual `alembic upgrade head`; skipping it gives "no such table" errors.
4. Google: unconfigured/cancelled/failed flows returned raw JSON error pages; any failure showed one generic message.
5. Security: Google linking to an existing **unverified** password account left the (possibly attacker-set) password in place.
6. Dev password reset was unusable: the email was kept only in memory.

## Changes
Backend: `core/config.py` (blank secret -> safe dev default + production check unchanged; blank optional values -> None), `main.py` (auto-migrate in development, warning for default secret), `alembic/env.py` (does not disable app logging), `api/auth.py` (race-safe register, Google flow rewritten with readable error codes + cancel handling), `services/google.py` (hijack fix), `services/email.py` (dev console email, SMTP 465), `schemas` (optional `confirm_password`), tests (+6 regression tests, 81 passing).
Frontend: `vite.config.ts` (clear 503 when API down), `lib/api.ts` (specific fallback errors), `AuthPages.tsx` (confirm-password field in existing style, Google error messages), `AuthContext.tsx` types, Playwright helpers.
Docs/config: `.env.example` files, README troubleshooting, `docs/google-oauth-setup.md`.

## Already correct (verified, left unchanged)
Argon2id hashing, JWT access + rotating hashed refresh tokens with reuse detection, HttpOnly/SameSite cookies, CSRF double-submit, IP + account lockout rate limits, email-enumeration-safe forgot password, single-use 30-min reset tokens, ownership-scoped queries (other users' records -> 404), consent-gated storage.
