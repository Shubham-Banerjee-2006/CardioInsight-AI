# Architecture
Browser (React SPA) → `/api/*` (same origin via Vercel rewrite or nginx) → FastAPI → SQLAlchemy → SQLite/PostgreSQL. The model bundle (`backend/ml/artifacts/<version>/model.joblib`) is loaded once at startup by `ml_service` and used for inference and SHAP; `registry.json` names the active version.

* **Auth**: access JWT in HttpOnly cookie (`tv` claim = token_version, so password change/revocation invalidates it); opaque refresh token stored hashed, rotated on use; reuse revokes all sessions. CSRF double-submit for cookie-authenticated unsafe methods.
* **Predictions**: input validated against the feature schema served at `/api/model/schema` (the frontend builds its form and Zod schema from it). Saving requires `consent_to_store`.
* **Monitoring**: `prediction_events` is anonymous (no user id, no features). Drift (PSI) is computed in aggregate from saved assessments against `drift_reference.json`.
* **Admin**: aggregate counts, user management (role/active), audit log, model metrics, health, config (no secrets).
* **Migrations**: Alembic (`0001_initial_schema`); a test checks migrations match the models.
