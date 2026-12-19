# API
Interactive OpenAPI docs: `http://127.0.0.1:8000/docs` (also `/redoc`, `/openapi.json`). All routes are under `/api`; `/health` and `/health/ready` are also at the root.

| Area | Endpoints |
|---|---|
| Auth | `POST /auth/register, /login, /refresh, /logout, /forgot-password, /reset-password, /verify-email, /resend-verification, /change-password`; `GET /auth/csrf, /me, /google/login, /google/callback` |
| Users | `GET/PUT /users/profile`, `PUT /users/consent`, `GET /users/data-export`, `DELETE /users/account` |
| Predictions | `POST /predictions` (optionally saved), `GET /predictions` (paged; filters/search), `GET /predictions/stats`, `GET/DELETE /predictions/{id}`, `DELETE /predictions` |
| Reports | `GET /reports/{id}/pdf`, `GET /reports/export/excel` |
| Model | `GET /model/info, /schema`; `GET /model/metrics, /explainability` (signed in) |
| Admin (ADMIN only) | `GET /admin/dashboard, /users, /audit-logs, /model-performance, /model-monitoring, /dataset-info, /system-health, /system-config`; `PATCH /admin/users/{id}` |

Cookie-authenticated unsafe requests must send `X-CSRF-Token` equal to the `csrf_token` cookie. Bearer tokens are also accepted (no CSRF needed).
