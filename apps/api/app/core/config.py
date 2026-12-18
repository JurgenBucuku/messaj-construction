"""Application settings, loaded from environment variables (see .env.example)."""

from decimal import Decimal
from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_SECRET = "dev-only-change-me"  # noqa: S105 - placeholder rejected outside development


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: Literal["development", "test", "staging", "production"] = "development"
    app_name: str = "Messaj Construction API"
    api_prefix: str = "/api/v1"

    database_url: str = "postgresql+psycopg://messaj:messaj@localhost:5440/messaj"

    jwt_secret: str = DEV_SECRET
    mail_mode: Literal["disabled", "catcher", "smtp"] = "disabled"
    mail_encryption_key: str | None = None
    mail_public_url: str = "http://localhost:3410"
    mail_sender: str = "messaj@example.invalid"
    smtp_host: str = "mailpit"
    smtp_port: int = 1025
    smtp_user: str | None = None
    smtp_password: str | None = None
    mfa_encryption_key: str | None = None
    mfa_required_roles: list[str] = []
    jwt_algorithm: str = "HS256"
    jwt_expires_minutes: int = Field(default=480, ge=1, le=480)
    session_idle_minutes: int = Field(default=15, ge=1, le=15)
    session_privileged_idle_minutes: int = Field(default=5, ge=1, le=5)

    cors_origins: list[str] = ["http://localhost:3410"]
    default_locale: Literal["sq", "en"] = "sq"

    s3_endpoint_url: str | None = "http://localhost:9410"
    s3_region: str = "eu-central-1"
    s3_access_key: str = "messaj"
    s3_secret_key: str = "messaj-secret"  # noqa: S105
    s3_bucket: str = "messaj-media"

    # Reservation policy (R11)
    reservation_default_days: int = 7
    reservation_warning_days: int = 2

    # Pricing policy (FR-014): a discount above this % of the list price needs a manager.
    discount_approval_threshold_pct: Decimal = Decimal("5")
    # Cash policy (FR-015): max amount of one CASH receipt; empty = no limit configured.
    # Must follow the applicable legal/accounting rules - set it per environment.
    cash_max_per_receipt: Decimal | None = None

    # Public showcase (v8 landing page): read-only, unauthenticated inventory view.
    # Never exposes customers, sales, notes or documents. Prices only for AVAILABLE units.
    public_site_enabled: bool = True
    public_show_prices: bool = False
    # Unified authentication: public self-registration creates CUSTOMER accounts only.
    customer_registration_enabled: bool = True
    require_email_verification: bool = True
    auth_token_ttl_minutes: int = 60 * 24
    # Customer Requests: sales agents also see the unassigned NEW queue (company policy).
    requests_shared_queue: bool = True
    # Automatic routing: JSON {"PROJECT_CODE": "agent@email"}; empty = manual assignment.
    request_routing: dict[str, str] = {}
    # Simple per-IP limiter for public forms (process-local; use a gateway limiter in prod).
    public_rate_limit_per_minute: int = 10
    # Login attempts per minute and client IP (brute-force protection).
    login_rate_limit_per_minute: int = 20
    architecture_download_rate_per_minute: int = 240

    # Per-asset-type upload limits in bytes (Project Import Center). Files are read into
    # memory for validation and scanning, so keep these bounded.
    asset_max_bytes: dict[str, int] = {
        "RENDER": 25 * 1024 * 1024,
        "SECTION": 25 * 1024 * 1024,
        "GALLERY": 15 * 1024 * 1024,
        "FLOOR_PLAN_SVG": 15 * 1024 * 1024,
        "UNIT_PLAN": 10 * 1024 * 1024,
        "ATTACHMENT": 50 * 1024 * 1024,
        "CAD": 100 * 1024 * 1024,
        "VIDEO": 150 * 1024 * 1024,
    }
    import_max_bytes: int = 10 * 1024 * 1024
    import_max_rows: int = 20000
    template_max_bytes: int = 10 * 1024 * 1024
    # CAD conversion adapter. "none": DWG/DXF are stored unchanged and a compatible SVG/PDF
    # derivative is requested. No converter is bundled or claimed as verified.
    cad_converter: Literal["none"] = "none"
    # Bulk asset mapping: (regex on the file stem, target). Targets: FACADE, FLOOR, UNIT,
    # GALLERY. Named groups: building, entrance, floor, unit. Suggestions only — every
    # mapping is reviewed and assets are uploaded as drafts, never published by name.
    asset_filename_patterns: list[tuple[str, str]] = [
        (r"^building[_ -]?(?P<building>[a-z0-9]+)[_ -]facade(?:[_ -][a-z0-9]+)?$", "FACADE"),
        (r"^building[_ -]?(?P<building>[a-z0-9]+)[_ -]gallery(?:[_ -][a-z0-9]+)*$", "GALLERY"),
        (
            r"^building[_ -]?(?P<building>[a-z0-9]+)(?:[_ -]entrance[_ -]?(?P<entrance>[a-z0-9]+))?"
            r"[_ -]floor[_ -]?(?P<floor>-?\d+)$",
            "FLOOR",
        ),
        (r"^(?P<unit>[a-z]{1,3}-?\d+(?:\.\d+)?)$", "UNIT"),
    ]

    # Documents (FR-024)
    storage_backend: Literal["s3", "memory"] = "s3"
    document_max_bytes: int = 15 * 1024 * 1024
    # basic = signature + structure checks (incl. EICAR test string); clamav = clamd INSTREAM
    document_scanner: Literal["basic", "clamav"] = "basic"
    clamav_host: str | None = None
    clamav_port: int = 3310

    # AlphaWeb integration (behind an adapter; request schemas not yet verified)
    alpha_mode: Literal["disabled", "mock", "live"] = "mock"
    alpha_base_url: str | None = "https://node.alpha.al/"
    alpha_username: str | None = None
    alpha_password: str | None = None
    # Live WRITE operations (sales, collections, clearing documents) stay OFF until the
    # schemas are verified against a test company and finance explicitly authorises it.
    alpha_write_enabled: bool = False
    alpha_timeout_seconds: float = 20.0

    @model_validator(mode="after")
    def _guard_production(self) -> "Settings":
        if self.mail_mode != "disabled" and not self.mail_encryption_key:
            raise ValueError("MAIL_ENCRYPTION_KEY is required")
        if self.mail_mode == "smtp" and (
            self.app_env != "production"
            or not self.mail_public_url.startswith("https://")
            or not self.smtp_user
            or not self.smtp_password
            or self.mail_sender.endswith(".invalid")
        ):
            raise ValueError(
                "Production SMTP requires TLS, credentials, sender and a public HTTPS URL"
            )
        if self.mail_mode == "catcher" and (
            self.app_env == "production"
            or self.smtp_host not in ("localhost", "127.0.0.1", "mailpit")
        ):
            raise ValueError("Use a local email catcher outside production")
        if self.mfa_required_roles and not self.mfa_encryption_key:
            raise ValueError("Configure MFA_ENCRYPTION_KEY before enforcing MFA")
        if self.app_env in ("staging", "production") and self.jwt_secret == DEV_SECRET:
            raise ValueError("JWT_SECRET must be set outside development")
        if self.app_env != "production" and self.alpha_mode == "live":
            # Fictional STAGING data must never reach Alpha production.
            raise ValueError("ALPHA_MODE=live is only allowed in production")
        if self.alpha_base_url and not self.alpha_base_url.startswith("https://"):
            raise ValueError("ALPHA_BASE_URL must use HTTPS")
        if self.app_env == "production" and self.storage_backend == "memory":
            raise ValueError("STORAGE_BACKEND=memory is not allowed in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
