"""Application settings, loaded from environment variables (see .env.example)."""
from functools import lru_cache
from typing import List

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

INSECURE_DEFAULT_SECRET = "dev-only-insecure-secret-change-me-0123456789abcdef"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    app_name: str = "CardioInsight AI"
    environment: str = "development"  # development | test | production
    debug: bool = False
    api_prefix: str = "/api"

    database_url: str = "sqlite:///./cardioinsight_dev.db"
    secret_key: str = INSECURE_DEFAULT_SECRET

    access_token_minutes: int = 15
    refresh_token_days: int = 7
    email_token_hours: int = 24
    reset_token_minutes: int = 30

    cookie_secure: bool = False
    cookie_samesite: str = "lax"
    cookie_domain: str | None = None

    frontend_url: str = "http://localhost:5173"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    require_email_verification: bool = False
    # Email delivery. Provider is chosen automatically: Resend if RESEND_API_KEY is set, else SMTP if SMTP_HOST is set,
    # else (development/test only) a console/outbox "provider" that does NOT deliver anything.
    resend_api_key: str | None = None
    email_from: str | None = None          # e.g. "CardioInsight AI <no-reply@yourdomain.com>" (falls back to SMTP_FROM)
    email_timeout_seconds: float = 10.0
    verification_resend_cooldown_seconds: int = 60   # minimum gap between verification emails for one account
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from: str = "no-reply@cardioinsight.local"

    google_client_id: str | None = None
    google_client_secret: str | None = None
    google_redirect_uri: str | None = None

    admin_bootstrap_email: str | None = None
    admin_bootstrap_password: str | None = None

    rate_limit_enabled: bool = True
    login_rate_limit: int = 8        # attempts per window, per IP
    login_rate_window_seconds: int = 60
    account_lockout_threshold: int = 5
    account_lockout_minutes: int = 15
    auth_rate_limit: int = 10        # register / forgot / reset per window per IP
    predict_rate_limit: int = 60

    max_history_per_user: int = 1000
    model_artifacts_dir: str | None = None  # defaults to ml/artifacts
    log_level: str = "INFO"
    log_json: bool = True
    auto_migrate: bool = True  # run `alembic upgrade head` at start-up (development only)

    @field_validator("secret_key", mode="before")
    @classmethod
    def _secret(cls, v):
        # `SECRET_KEY=` in a .env file arrives as "", which would otherwise override the default and make
        # every JWT signing call fail with "HMAC key must not be empty" (HTTP 500 on register/login).
        if v is None or not str(v).strip():
            return INSECURE_DEFAULT_SECRET
        return str(v).strip()

    @field_validator("cookie_domain", "smtp_host", "smtp_user", "smtp_password", "resend_api_key", "email_from",
                     "google_client_id",
                     "google_client_secret", "google_redirect_uri", "admin_bootstrap_email",
                     "admin_bootstrap_password", "model_artifacts_dir", mode="before")
    @classmethod
    def _blank_is_none(cls, v):
        return None if v is None or not str(v).strip() else str(v).strip()

    @field_validator("frontend_url", mode="after")
    @classmethod
    def _frontend(cls, v: str) -> str:
        return v.rstrip("/")

    @field_validator("environment")
    @classmethod
    def _env(cls, v: str) -> str:
        v = v.lower()
        if v not in {"development", "test", "production"}:
            raise ValueError("environment must be development, test or production")
        return v

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]

    @property
    def email_provider(self) -> str:
        """resend | smtp | console (console = nothing is delivered; development/test only) | none (production, unconfigured)."""
        if self.resend_api_key:
            return "resend"
        if self.smtp_host:
            return "smtp"
        return "none" if self.is_production else "console"

    @property
    def email_sender(self) -> str:
        return self.email_from or self.smtp_from

    @property
    def effective_google_redirect_uri(self) -> str:
        """The API is reached through the frontend origin (Vite proxy locally, Vercel rewrite in production), so the
        callback must live on FRONTEND_URL: the OAuth state cookie and the session cookies are then first-party."""
        return self.google_redirect_uri or f"{self.frontend_url}{self.api_prefix}/auth/google/callback"

    @property
    def google_enabled(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret)

    def validate_for_production(self) -> None:
        problems = []
        if self.secret_key == INSECURE_DEFAULT_SECRET or len(self.secret_key) < 32:
            problems.append("SECRET_KEY must be set to a random value of at least 32 characters")
        if not self.cookie_secure:
            problems.append("COOKIE_SECURE must be true behind HTTPS")
        if self.database_url.startswith("sqlite"):
            problems.append("DATABASE_URL should point to PostgreSQL in production")
        if problems:
            raise RuntimeError("Unsafe production configuration: " + "; ".join(problems))


@lru_cache
def get_settings() -> Settings:
    return Settings()
