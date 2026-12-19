# Real email verification (Resend) + Google OAuth: what was wrong, what changed, what was tested

## Root causes (found by reading and running the code)
**Email**
1. No real provider: only SMTP existed, and nothing set `SMTP_HOST` on Render, so production `send_email()` returned `False`.
2. The result was thrown away: `verification_email()` returned `None`; `/register` and `/resend-verification` always answered success, and the dashboard toasted "Verification email sent." on any 2xx. This is the "says sent, nothing arrives" bug.
3. In development with no SMTP the code returned `True` after only printing to the console, which also looked like success.
4. With `REQUIRE_EMAIL_VERIFICATION=true` a blocked user had no session, so the (authenticated) resend endpoint was unreachable.
5. React StrictMode (on in `main.tsx`) ran the single-use verify call twice in development: the first succeeded, the second overwrote the success screen with "invalid or expired". A correct link looked broken locally.
6. The resend limiter was in-memory and per process; production runs 2 gunicorn workers, so limits were not reliable.

**Google** (the flow already existed via Authlib; it is correct but needs your credentials)
1. Not configured: no client id/secret. Unconfigured, it redirects to `/login?error=google_not_configured`.
2. The redirect-URI fallback used the backend host; behind the Vercel proxy it must be on the frontend domain (state + session cookies are first-party there).
3. Expired codes and rejected client credentials collapsed into one generic error.
4. Authlib does not by itself require that the ID token's `aud` contains your client id: a crafted token with a foreign `aud` and your `azp` was accepted in my probe. Now enforced explicitly.

## Changes
Backend: `services/email.py` (Resend REST + SMTP + console; explicit `EmailResult`; retry with idempotency key; no secrets/addresses/links in prod logs; HTML + text templates), `services/auth_service.py` (token is committed, emailed, and only then supersedes older tokens; failed sends are discarded; DB-based cooldown; precise verify errors), `api/auth.py` (truthful register/resend responses, public resend, error codes, Google error mapping, `prompt=select_account`), `services/google.py` (PKCE S256, explicit audience check, `register_google`), `core/config.py` (new variables, effective redirect URI), `main.py` (start-up diagnostics), `api/admin.py` (provider in health), `models` + **migration `0002`** (nullable `email_tokens.created_at`), `schemas`.
Frontend (no visual redesign; same components/classes): `AuthPages.tsx` (honest registration message, Google error messages, resend on login when blocked, expired/used link handling, StrictMode guard), `DashboardPage.tsx` (resend reports the server's real outcome), `lib/api.ts`, `lib/types.ts`, `AuthContext.tsx`, `AdminPage.tsx` (label).
Config/docs: `.env.example` files, `render.yaml`, `docker-compose.yml`, `docs/resend-setup.md`, `docs/google-oauth-setup.md`, `docs/deployment.md`, README.
Not touched: ML model and artifacts, prediction logic, password hashing, session/JWT/CSRF design, UI styling, your database file and `.env` files.

## Tests ACTUALLY RUN here
| What | Result |
|---|---|
| Backend suite (original 81 + 72 new) | **153 passed** |
| Frontend typecheck, unit tests (13 original + 26 new), production build | **clean / 39 passed / built** |
| Migration `0002` on a copy of your real `cardioinsight_dev.db` | all 6 tables' rows identical; only `created_at` added |
| Live run: real backend + real Vite proxy over HTTP | register, honest "console" status, cooldown 429, link verify, reuse rejected, Google-unconfigured redirect, health: all pass |
Email (Resend API simulated with `httpx.MockTransport`): request shape/auth/idempotency header; 401/403/422 not retried; 429 and 5xx retried once with the same key; timeout; 2xx without id = failure; no key/address/link in logs; register `sent/failed/not_configured/console`; resend never says success on error; cooldown; failed send keeps the old link valid and starts no cooldown; new link supersedes old; expired / reused / invalid / wrong-purpose tokens; public resend enumeration-safe; audit log.
Google (a **real local OpenID provider** over HTTP; Authlib's genuine validation runs): authorize URL (state, nonce, PKCE, no secret); new user; returning user; link to verified account with history intact; cancel; forged state; missing state cookie; replayed state; expired/reused code; wrong client secret; redirect-URI mismatch; PKCE mismatch; bad audience (4 variants), issuer, expiry, nonce, signature; unverified Google email; disabled account; pre-registration hijack; Google unreachable; secret never in responses/logs; session persists across refresh and logout works.
Privacy: B cannot read/delete/export A's records, injected `user_id` (query/body) is ignored or rejected, Google-created users are isolated.

## NOT tested: needs your credentials or infrastructure
* **Real email delivery.** No Resend key, no domain, no inbox here. Confirm with section 6 of `resend-setup.md`.
* **A real Google round trip** (consent screen, your client id/secret, your redirect URI registration). The code path is proven against a local OpenID provider, not against Google.
* The Vercel rewrite and Render deployment, HTTPS cookies in a real browser, Postgres (tests use SQLite).
* Playwright browser E2E (`frontend/e2e`): browsers can't be downloaded in this sandbox.
* The Windows `.venv` and `node_modules` from your zip were not reused; installs were fresh.

## Known limitations
* Forgot-password and public-resend responses stay generic to prevent account enumeration, so a provider failure there is only logged (a missing provider is reported as 503). Response time can still hint at existence.
* "Sent" = accepted by Resend; it cannot guarantee inbox placement.
* Rate limiting per IP is in-memory (per worker); the per-account resend cooldown is in the database and exact.
* Resend only sends to arbitrary users after you verify a domain.

## Setup, step by step
**A. Local**: `cp backend/.env.example backend/.env`; set `SECRET_KEY`, optionally `RESEND_API_KEY` + `EMAIL_FROM`, `GOOGLE_*`. Backend: `cd backend && pip install -r requirements.txt && uvicorn app.main:app --port 8000` (migrates automatically). Frontend: `cd frontend && npm ci && npm run dev`, open `http://localhost:5173`. Tests: `pytest` and `npm test`.
**B. Render** (service environment): `ENVIRONMENT=production`, `COOKIE_SECURE=true`, `DATABASE_URL` (existing DB, do **not** replace it), `SECRET_KEY` (keep the existing one or all sessions end), `FRONTEND_URL=https://<vercel-domain>`, `CORS_ORIGINS=` same, `RESEND_API_KEY`, `EMAIL_FROM`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI=https://<vercel-domain>/api/auth/google/callback`. The container applies migration 0002 on start.
**C. Vercel**: root `frontend`; edit `frontend/vercel.json` so the `/api/:path*` destination is `https://<your-service>.onrender.com/api/:path*`. No environment variables are needed.
Then register `https://<vercel-domain>/api/auth/google/callback` in Google Cloud and verify your sending domain in Resend.
