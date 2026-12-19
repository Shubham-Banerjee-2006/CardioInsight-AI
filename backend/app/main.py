"""CardioInsight AI - FastAPI application factory."""
import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.sessions import SessionMiddleware

from app import __version__
from app.api import admin, auth, health, model, predictions, reports, users
from app.core.config import INSECURE_DEFAULT_SECRET, get_settings
from app.core.logging import configure_logging, request_id_var
from app.services.ml_service import get_model_service

log = logging.getLogger("app")
DOCS_PATHS = ("/docs", "/redoc", "/openapi.json")


def friendly_errors(exc: RequestValidationError) -> dict:
    fields = {}
    for e in exc.errors():
        loc = [str(p) for p in e["loc"] if p not in ("body", "query", "path")]
        key = ".".join(loc[1:] if loc[:1] == ["inputs"] else loc) or "_form"
        msg = e["msg"].removeprefix("Value error, ")
        fields.setdefault(key, msg)
    return fields


def _migrate_dev_database() -> None:
    """Create/upgrade tables so a fresh checkout works without a separate `alembic upgrade head` step."""
    from pathlib import Path

    from alembic import command
    from alembic.config import Config
    root = Path(__file__).resolve().parent.parent
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "alembic"))
    try:
        command.upgrade(cfg, "head")
        log.info("database schema is up to date")
    except Exception:  # noqa: BLE001
        log.exception("automatic database migration failed; run `alembic upgrade head` manually")
        raise


def _warn_about_auth_configuration(s) -> None:
    """Loud, secret-free start-up diagnostics for the two integrations that need external credentials."""
    from urllib.parse import urlparse
    if s.email_provider == "none":
        log.error("EMAIL: no provider configured. Verification and password-reset emails will NOT be delivered. "
                  "Set RESEND_API_KEY and EMAIL_FROM (see docs/resend-setup.md).")
    elif s.email_provider == "resend" and not s.email_from:
        log.error("EMAIL: RESEND_API_KEY is set but EMAIL_FROM is empty; Resend will reject every message.")
    elif s.email_provider == "console":
        log.warning("EMAIL: development console mode - emails are printed here, NOT delivered.")
    if s.google_enabled and s.is_production:
        redirect_host = urlparse(s.effective_google_redirect_uri).netloc
        if redirect_host != urlparse(s.frontend_url).netloc:
            log.error("GOOGLE: redirect URI host (%s) differs from FRONTEND_URL host. Behind the Vercel proxy the OAuth state "
                      "cookie is set on the frontend domain, so the callback must be on the frontend domain too.", redirect_host)
        if not s.effective_google_redirect_uri.startswith("https://"):
            log.error("GOOGLE: redirect URI must be https:// in production.")
    elif not s.google_enabled:
        log.info("GOOGLE: sign-in disabled (GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET not set).")


def create_app() -> FastAPI:
    s = get_settings()
    configure_logging(s.log_level, s.log_json)
    if s.is_production:
        s.validate_for_production()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if not s.is_production and s.environment != "test" and s.auto_migrate:
            _migrate_dev_database()
        if s.secret_key == INSECURE_DEFAULT_SECRET and not s.is_production and s.environment != "test":
            log.warning("SECRET_KEY is not set: using the insecure development default. Set SECRET_KEY in .env.")
        _warn_about_auth_configuration(s)
        get_model_service()  # load model once at start-up
        if s.admin_bootstrap_email and s.admin_bootstrap_password:
            from app.cli import ensure_admin
            ensure_admin(s.admin_bootstrap_email, s.admin_bootstrap_password)
        yield

    app = FastAPI(title=s.app_name, version=__version__, lifespan=lifespan,
                  description=("REST API for CardioInsight AI. **Educational project: model output is not a medical diagnosis.** "
                               "Authenticate with the cookie set by `/api/auth/login`, or send `Authorization: Bearer <token>`."),
                  docs_url="/docs", redoc_url="/redoc")

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        rid = request.headers.get("x-request-id", "")[:64] or uuid.uuid4().hex[:16]
        request_id_var.set(rid)
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:  # noqa: BLE001
            log.exception("unhandled error")
            response = JSONResponse({"detail": "Unexpected server error."}, status_code=500)
        response.headers["X-Request-ID"] = rid
        h = response.headers
        h["X-Content-Type-Options"] = "nosniff"
        h["X-Frame-Options"] = "DENY"
        h["Referrer-Policy"] = "no-referrer"
        h["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        h["Cross-Origin-Opener-Policy"] = "same-origin"
        if request.url.path.startswith(DOCS_PATHS):
            h["Content-Security-Policy"] = ("default-src 'self'; img-src 'self' data: https://fastapi.tiangolo.com; "
                                            "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
                                            "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; frame-ancestors 'none'")
        else:
            h["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
            h.setdefault("Cache-Control", "no-store")
        if s.is_production:
            h["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        log.info("request", extra={"method": request.method, "path": request.url.path, "status": response.status_code,
                                   "duration_ms": round((time.perf_counter() - start) * 1000, 1)})
        return response

    # Session middleware is used only for the OAuth state parameter.
    app.add_middleware(SessionMiddleware, secret_key=s.secret_key, same_site="lax", https_only=s.cookie_secure,
                       session_cookie="oauth_state", max_age=600)
    app.add_middleware(CORSMiddleware, allow_origins=s.cors_origin_list, allow_credentials=True,
                       allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
                       allow_headers=["Content-Type", "Authorization", "X-CSRF-Token", "X-Request-ID"],
                       expose_headers=["Content-Disposition", "X-Request-ID", "Retry-After", "X-Error-Code"])

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, exc: RequestValidationError):
        return JSONResponse({"detail": "Please correct the highlighted fields.", "fields": friendly_errors(exc)}, status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def http_handler(request: Request, exc: StarletteHTTPException):
        return JSONResponse({"detail": exc.detail}, status_code=exc.status_code, headers=getattr(exc, "headers", None))

    for r in (auth.router, users.router, predictions.router, reports.router, admin.router, model.router):
        app.include_router(r, prefix=s.api_prefix)
    app.include_router(health.router)
    app.include_router(health.router, prefix=s.api_prefix)
    return app


app = create_app()
