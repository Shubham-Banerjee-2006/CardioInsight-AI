# CardioInsight AI — Heart Disease Risk Analytics Platform

A full-stack platform built on an existing logistic-regression heart-disease classifier: authenticated users complete a four-step assessment, receive a **calibration-checked risk estimate with SHAP explanations**, keep a private history, and export PDF/Excel reports. Admins see aggregate model, usage and system health — never individual health data.

> **Important.** This is an educational / portfolio system. The dataset (`backend/data/heart_disease_large.csv`, 62k rows) is **unverified and appears synthetic** — it is *not* known to contain real patient records, and the model is **not clinically validated**. Outputs are not medical advice or a diagnosis. In an emergency call your local emergency number. See [docs/model-card.md](docs/model-card.md).

## Stack
| Layer | Technology |
|---|---|
| Frontend | React 18, TypeScript, Vite, Tailwind, Recharts, React Router 7, React Hook Form + Zod, Axios, Lucide |
| Backend | FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, JWT (HttpOnly cookies), Argon2id, structured JSON logging |
| ML | scikit-learn, XGBoost, LightGBM, CatBoost, SHAP |
| Data | SQLite (local dev) / PostgreSQL (docker-compose, Render) |
| Tests | pytest (75), Vitest (13), Playwright E2E (12) |
| Deploy | Docker, docker-compose, Gunicorn+Uvicorn, Render (API), Vercel (web), GitHub Actions CI |

## Repository layout
```
backend/   app/ (api, core, models, schemas, services)  ml/ (training + artifacts)  alembic/  tests/  data/  notebooks/
frontend/  src/ (pages, components, lib, context)  e2e/ (Playwright)  Dockerfile  vercel.json
docs/      architecture, API, security & privacy, deployment, model card
```

## Run locally (no Docker)
Requirements: Python 3.12, Node 20.
```bash
# Backend  (http://127.0.0.1:8000, docs at /docs)
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env            # Windows PowerShell: copy .env.example .env
# tables are created automatically on start-up in development (or run: alembic upgrade head)
uvicorn app.main:app --reload --port 8000

# Frontend (http://localhost:5173, proxies /api to :8000)
cd frontend
npm install
npm run dev
```
Create an admin: `python -m app.cli create-admin --email you@example.com` (prompts for password) or set the `ADMIN_BOOTSTRAP_*` variables.

### Troubleshooting sign-in
| Symptom | Cause / fix |
|---|---|
| Vite prints `ECONNREFUSED 127.0.0.1:8000`; UI says the API server is not running | The backend is not running. Start it (`uvicorn app.main:app --port 8000`) and read its console: a start-up error (wrong Python/package versions, model file not loading) is printed there. Check `http://127.0.0.1:8000/health`. |
| Register/login return "Unexpected server error" | Look at the backend console traceback. (Fixed: a blank `SECRET_KEY=` copied from `.env.example` used to break token signing.) |
| "Google sign-in is not configured" | Set `GOOGLE_CLIENT_ID/SECRET/REDIRECT_URI` in `backend/.env`, restart the backend. See `docs/google-oauth-setup.md`. |
| No email arrives locally | With no provider configured the email, including its link, is printed in the backend console and the UI says nothing was sent. Real delivery: `docs/resend-setup.md`. |

## Run with Docker
```bash
cp .env.example .env     # set POSTGRES_PASSWORD and SECRET_KEY
docker compose up --build   # app at http://localhost:8080
```

## Tests
```bash
cd backend  && pytest -q                      # 75 tests, uses the real model artifacts
cd frontend && npm test                       # 13 component/unit tests
cd frontend && npx playwright install chromium && npx playwright test   # 12 E2E tests, real backend + fresh migrated SQLite DB
```

## Deploy
**Backend → Render.** Use `render.yaml` (Blueprint). Set `FRONTEND_URL`/`CORS_ORIGINS` to your Vercel URL. Migrations run on start. `ENVIRONMENT=production` refuses to boot with a weak `SECRET_KEY`, insecure cookies or SQLite.
**Frontend → Vercel.** Root directory `frontend`. Edit `vercel.json` and replace `YOUR-RENDER-SERVICE` with your Render hostname: `/api/*` is rewritten to the backend so session cookies are first-party (SameSite=Lax) and CSRF stays simple. Details: [docs/deployment.md](docs/deployment.md).

## Machine-learning methodology (and honest results)
Eight algorithm families were compared on identical stratified 5-fold splits of the training partition (tuned inside CV), with preprocessing inside the pipeline to avoid leakage, a held-out test set touched once, post-hoc calibration compared (none / sigmoid / isotonic) and a max-F1 threshold chosen on out-of-fold predictions. A challenger replaces the existing model only if its paired CV ROC-AUC gain exceeds 2 standard errors *and* 0.001.

| Model | CV ROC-AUC | Δ vs existing LR |
|---|---|---|
| Logistic Regression (existing, C=10) | 0.9609 | — |
| LR + L1 selection / + engineered features | 0.9609 / 0.9609 | ≈ 0 |
| CatBoost | 0.9598 | −0.0011 |
| SVM (RBF, 8k subsample) | 0.9593 | −0.0016 |
| XGBoost | 0.9581 | −0.0028 |
| LightGBM | 0.9574 | −0.0035 |
| HistGradientBoosting | 0.9562 | −0.0047 |
| Random Forest | 0.9472 | −0.0137 |
| Extra Trees | 0.9357 | −0.0252 |

**Outcome: no challenger won, so the existing logistic regression was retained** (refit reproduces it to 1e-15). The improvement is in rigor, not accuracy: calibration comparison, threshold selection, bootstrap CIs, PR-AUC/Brier, drift reference, SHAP, versioned artifacts.
Held-out test (n≈12.4k, threshold 0.44): accuracy 0.894, precision 0.840, recall 0.857, specificity 0.913, F1 0.849, ROC-AUC 0.962 (95% CI ≈ 0.959–0.965), PR-AUC 0.936, Brier 0.074. These describe performance **on this (likely synthetic) dataset only**. Full numbers: `backend/ml/artifacts/v1.0.0/`. Retrain: `python -m ml.train` (from `backend/`; `--quick` for a smoke run).

## Security & privacy summary
Argon2id passwords; 15-min access JWT + rotating hashed refresh tokens with reuse detection; HttpOnly/Secure/SameSite cookies; CSRF double-submit; lockout + IP rate limiting; strict ownership checks (other users' records return 404, even for admins); admins have no endpoint returning individual assessments; assessments are stored **only with explicit consent**; audit log with hashed IPs; security headers; one-click data export and permanent account deletion. Details: [docs/security-privacy.md](docs/security-privacy.md). The legal pages are **templates, not legal advice, and have had no legal review**; no regulatory compliance (DPDP, GDPR, HIPAA) is claimed.

## Known limitations / not verified here
- **Google OAuth** is implemented with Authlib (state + nonce + ID-token verification). Its error paths (cancel, bad state, unconfigured) are tested, but a full live sign-in has **not** been run: it needs your own Google credentials (see `docs/google-oauth-setup.md`).
- **Email** uses Resend (or SMTP) when configured; otherwise a dev console that never claims delivery. Real delivery needs your own Resend key + verified domain (`docs/resend-setup.md`).
- **Docker images, docker-compose runtime, Render and Vercel deployments were not run** (no Docker daemon / accounts in the build environment). `docker compose config` and YAML validity were checked.
- **PostgreSQL** was not exercised at runtime; tests use SQLite. The Alembic migration is dialect-neutral but should be verified on first deploy.
- Rate limiting is in-memory (single instance); use a shared store (e.g. Redis) before scaling horizontally.
- Dataset is unverified/synthetic; model is not clinically validated; SHAP explains model behaviour, not causation.
- `zod` 3.x has an advisory (memory exhaustion on oversized collections) that does not apply to our schemas; upgrading needs `@hookform/resolvers` 5 and zod 4.
