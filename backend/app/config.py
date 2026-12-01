"""Centralised, validated application configuration.

Every setting is read from the environment. Secrets are never defaulted to a
production-safe-looking value: in production the application refuses to start
without them.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Environment = Literal["development", "staging", "production"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", case_sensitive=False
    )

    # --- Core -----------------------------------------------------------------
    app_name: str = "SIU Result Monitor"
    environment: Environment = "development"
    version: str = "1.0.0"
    # Public origin of the frontend, used for CORS, cookies and push payloads.
    app_origin: str = "http://localhost:5173"
    allowed_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    # One-time token required to create the very first (and only) account.
    setup_token: str = ""

    # --- Database -------------------------------------------------------------
    database_url: str = "sqlite+pysqlite:///./siu_monitor.db"
    database_echo: bool = False
    db_pool_size: int = 5
    db_max_overflow: int = 5

    # --- Session / crypto -----------------------------------------------------
    secret_key: str = ""
    # Fernet key (base64, 32 bytes). Encrypts PRN, seat number and email at rest.
    encryption_key: str = ""
    session_cookie_name: str = "siu_session"
    csrf_cookie_name: str = "siu_csrf"
    session_ttl_seconds: int = 60 * 60 * 12
    cookie_secure: bool = False
    cookie_domain: str | None = None
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    max_failed_logins: int = 6
    login_lockout_seconds: int = 900

    # --- Rate limiting --------------------------------------------------------
    rate_limit_enabled: bool = True
    rate_limit_default_per_minute: int = 120
    rate_limit_login_per_minute: int = 8
    rate_limit_check_per_minute: int = 6

    # --- SIU portal -----------------------------------------------------------
    siu_base_url: str = "https://siuexam.siu.edu.in"
    siu_result_page_path: str = "/forms/resultview.html"
    siu_db_name: str = "siucore"
    siu_timeout_seconds: float = 25.0
    siu_connect_timeout_seconds: float = 10.0
    siu_max_retries: int = 2
    siu_retry_backoff_seconds: float = 4.0
    siu_user_agent: str = (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    )
    # Portal automation via headless browser is opt-in (heavier, needs Playwright).
    siu_use_browser: bool = False
    siu_max_response_bytes: int = 3_000_000
    # Hard stop: never more than this many portal requests per hour, per user.
    siu_max_requests_per_hour: int = 60

    # --- Monitoring -----------------------------------------------------------
    monitor_interval_seconds: int = 300
    monitor_min_interval_seconds: int = 120
    monitor_max_interval_seconds: int = 3600
    monitor_enabled: bool = True
    worker_poll_seconds: int = 20
    monitor_lock_ttl_seconds: int = 240
    monitor_stale_job_seconds: int = 600
    monitor_max_attempts: int = 3
    # A portal outage must last this long before we notify about it.
    portal_outage_notify_seconds: int = 1800

    # --- OTP ------------------------------------------------------------------
    otp_session_ttl_seconds: int = 900
    otp_max_attempts: int = 3

    # --- Documents ------------------------------------------------------------
    document_storage_dir: str = "./storage/documents"
    max_document_bytes: int = 10 * 1024 * 1024

    # --- Android app release --------------------------------------------------
    # Directory that holds a signed APK (if one has been built). When the file is
    # absent the download endpoint reports that honestly instead of serving a
    # placeholder, and the web app falls back to PWA installation.
    app_release_dir: str = "./storage/releases"
    app_release_apk_name: str = "siu-result-monitor.apk"

    # --- Notifications --------------------------------------------------------
    vapid_public_key: str = ""
    vapid_private_key: str = ""
    vapid_subject: str = "mailto:owner@example.com"
    push_enabled: bool = True
    notification_max_attempts: int = 5
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_use_tls: bool = True

    # --- Observability --------------------------------------------------------
    log_level: str = "INFO"
    # Optional Sentry DSN; used only if the sentry-sdk package is installed.
    sentry_dsn: str = ""

    @field_validator("app_origin")
    @classmethod
    def _strip_origin(cls, value: str) -> str:
        cleaned = value.strip().rstrip("/")
        # Accept a bare hostname (e.g. a host-provided "app.onrender.com"); a
        # public origin is always served over HTTPS.
        if cleaned and "://" not in cleaned:
            cleaned = f"https://{cleaned}"
        return cleaned

    @property
    def origin_list(self) -> list[str]:
        configured = [o.strip().rstrip("/") for o in self.allowed_origins.split(",") if o.strip()]
        # The public origin is always trusted, so a deployment only needs
        # APP_ORIGIN set; ALLOWED_ORIGINS stays optional for extra hosts.
        values = [self.app_origin.rstrip("/"), *configured]
        return list(dict.fromkeys(value for value in values if value))

    @property
    def is_production(self) -> bool:
        return self.environment in ("production", "staging")

    @model_validator(mode="after")
    def _require_secrets_in_production(self) -> "Settings":
        if self.is_production:
            missing = [
                name
                for name in ("secret_key", "encryption_key")
                if not getattr(self, name)
            ]
            if missing:
                raise ValueError(
                    "Missing required production secrets: " + ", ".join(missing)
                )
            if not self.cookie_secure:
                raise ValueError("cookie_secure must be true in production")
            if self.database_url.startswith("sqlite"):
                raise ValueError("production requires a PostgreSQL database_url")
        return self

    def validate_encryption_key(self) -> None:
        """Fail fast if the encryption key is unusable."""
        from cryptography.fernet import Fernet

        if not self.encryption_key:
            raise ValueError("encryption_key is not configured")
        try:
            Fernet(self.encryption_key.encode())
        except Exception as exc:  # pragma: no cover - config error path
            raise ValueError("encryption_key is not a valid Fernet key") from exc


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
