# Deployment
1. **Database**: Render PostgreSQL (created by `render.yaml`) or any PostgreSQL 14+; `DATABASE_URL=postgresql+psycopg2://…`.
2. **Backend (Render)**: deploy `render.yaml`. Required env: `SECRET_KEY` (auto-generated), `FRONTEND_URL`, `CORS_ORIGINS`. Email: `RESEND_API_KEY`, `EMAIL_FROM` (see `resend-setup.md`). Google: `GOOGLE_*` (see `google-oauth-setup.md`). Optional: `ADMIN_BOOTSTRAP_EMAIL/PASSWORD` (first admin; remove after use). Health check: `/health/ready`.
3. **Frontend (Vercel)**: root `frontend`, build `npm run build`, output `dist`. Replace the host in `vercel.json`'s `/api` rewrite with your Render URL. Because the API is proxied, no cross-site cookie settings are needed.
4. **Google sign-in**: create an OAuth client; redirect URI `https://<your-vercel-domain>/api/auth/google/callback`; set the three GOOGLE_* variables.
5. **Docker**: `docker compose up --build` (see README). Set `ENVIRONMENT=production` and `COOKIE_SECURE=true` only behind HTTPS.
6. **Scaling**: the login/registration rate limiter is per-process; run one instance or add a shared store.
Free-tier Render instances sleep; first request may be slow. These steps were written but **not executed** in the build environment.

## Auth-specific settings for Render + Vercel
- Render: `ENVIRONMENT=production`, `COOKIE_SECURE=true`, a real `SECRET_KEY` (Render generates one), `DATABASE_URL` (from the Render database), `FRONTEND_URL=https://<your-vercel-domain>`, `CORS_ORIGINS=https://<your-vercel-domain>`. Migrations run on start (`alembic upgrade head`).
- Vercel: root directory `frontend`; in `vercel.json` replace `YOUR-RENDER-SERVICE` with your Render hostname so `/api/*` is proxied (cookies stay first-party).
- Google: `GOOGLE_REDIRECT_URI=https://<your-vercel-domain>/api/auth/google/callback`, the same URI registered in Google Cloud (see `google-oauth-setup.md`). Must be set explicitly in production.
- Email: set `RESEND_API_KEY` and `EMAIL_FROM` (verified domain; see `resend-setup.md`). SMTP_* still works as a fallback. With no provider in production, emails are **not delivered** and the app says so.
- Database: the container runs `alembic upgrade head` at start. Migration `0002` only adds one nullable column (`email_tokens.created_at`); existing rows are untouched. Take a Render Postgres backup/snapshot before the first deploy anyway.
