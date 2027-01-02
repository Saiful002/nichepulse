"""Centralized environment-based application configuration."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_CONFIG_PARENTS = Path(__file__).resolve().parents
_ENV_FILES = tuple(
    str(parent / ".env")
    for idx in (4, 2)
    if idx < len(_CONFIG_PARENTS)
    for parent in (_CONFIG_PARENTS[idx],)
) + (".env",)

_PLACEHOLDER_SECRETS = frozenset(
    {
        "",
        "change_me",
        "change_me_generate_at_least_32_chars_random_secret",
        "secret",
        "replace_me",
        "dev-secret",
    }
)


class Settings(BaseSettings):
    """Application settings loaded from environment variables and optional .env file."""

    model_config = SettingsConfigDict(
        env_file=_ENV_FILES,
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = Field(default="SignalIntel", alias="APP_NAME")
    app_description: str = Field(
        default="AI-Powered Business Intelligence and Competitive Market Research API.",
        alias="APP_DESCRIPTION",
    )
    app_env: Literal["development", "staging", "production", "test"] = Field(
        default="development",
        alias="APP_ENV",
    )
    app_version: str = Field(default="0.1.0", alias="APP_VERSION")

    # Server & Networking
    api_host: str = Field(default="0.0.0.0", alias="API_HOST")
    api_port: int = Field(default=8000, ge=1, le=65535, alias="API_PORT")
    cors_origins: str = Field(
        default="http://localhost:3000,http://127.0.0.1:3000",
        alias="CORS_ORIGINS",
    )
    allowed_origins: str = Field(
        default="http://localhost:3000,http://127.0.0.1:3000",
        alias="ALLOWED_ORIGINS",
    )
    trusted_proxies: str = Field(default="127.0.0.1,::1", alias="TRUSTED_PROXIES")
    frontend_url: str = Field(default="http://localhost:3000", alias="FRONTEND_URL")
    backend_url: str = Field(default="http://localhost:8000", alias="BACKEND_URL")

    # Database & Redis
    database_url: str = Field(..., min_length=1, alias="DATABASE_URL")
    database_direct_url: str | None = Field(default=None, alias="DATABASE_DIRECT_URL")
    database_url_unpooled: str | None = Field(default=None, alias="DATABASE_URL_UNPOOLED")
    migration_database_url: str | None = Field(default=None, alias="MIGRATION_DATABASE_URL")
    redis_url: str = Field(..., min_length=1, alias="REDIS_URL")
    redis_socket_timeout_seconds: float = Field(
        default=3.0, gt=0.1, le=30.0, alias="REDIS_SOCKET_TIMEOUT_SECONDS"
    )
    redis_key_prefix: str = Field(default="signalintel", alias="REDIS_KEY_PREFIX")
    db_pool_size: int = Field(default=5, ge=1, le=100, alias="DB_POOL_SIZE")
    db_max_overflow: int = Field(default=10, ge=0, le=100, alias="DB_MAX_OVERFLOW")
    db_pool_recycle_seconds: int = Field(
        default=300, ge=30, le=3600, alias="DB_POOL_RECYCLE_SECONDS"
    )
    db_pool_timeout_seconds: int = Field(
        default=10, ge=1, le=60, alias="DB_POOL_TIMEOUT_SECONDS"
    )
    db_statement_timeout_ms: int = Field(
        default=30000, ge=1000, le=300000, alias="DB_STATEMENT_TIMEOUT_MS"
    )
    db_use_null_pool: bool = Field(default=False, alias="DB_USE_NULL_POOL")
    vercel_runtime: bool = Field(default=False, alias="VERCEL")
    health_check_timeout_seconds: float = Field(
        default=2.0,
        gt=0.1,
        le=30.0,
        alias="HEALTH_CHECK_TIMEOUT_SECONDS",
    )

    # Authentication & JWT
    jwt_secret_key: str = Field(
        default="dev-only-insecure-secret-key-do-not-use-in-production-0001",
        min_length=32,
        alias="JWT_SECRET_KEY",
    )
    jwt_algorithm: Literal["HS256", "HS384", "HS512"] = Field(
        default="HS256",
        alias="JWT_ALGORITHM",
    )
    jwt_issuer: str = Field(default="signalintel", alias="JWT_ISSUER")
    jwt_audience: str = Field(default="signalintel-web", alias="JWT_AUDIENCE")
    access_token_expire_minutes: int = Field(
        default=15, ge=1, le=120, alias="ACCESS_TOKEN_EXPIRE_MINUTES"
    )
    refresh_token_expire_days: int = Field(
        default=14, ge=1, le=90, alias="REFRESH_TOKEN_EXPIRE_DAYS"
    )
    session_absolute_expire_days: int = Field(
        default=30, ge=1, le=180, alias="SESSION_ABSOLUTE_EXPIRE_DAYS"
    )

    # Verification, Recovery & Invitations
    email_verification_expire_hours: int = Field(
        default=24, ge=1, le=168, alias="EMAIL_VERIFICATION_EXPIRE_HOURS"
    )
    password_reset_expire_minutes: int = Field(
        default=30, ge=5, le=120, alias="PASSWORD_RESET_EXPIRE_MINUTES"
    )
    invitation_expire_hours: int = Field(default=72, ge=1, le=336, alias="INVITATION_EXPIRE_HOURS")

    # Cookies & CSRF
    auth_cookie_secure: bool = Field(default=False, alias="AUTH_COOKIE_SECURE")
    auth_cookie_samesite: Literal["lax", "strict", "none"] = Field(
        default="lax",
        alias="AUTH_COOKIE_SAMESITE",
    )
    auth_cookie_domain: str | None = Field(default=None, alias="AUTH_COOKIE_DOMAIN")
    csrf_enabled: bool = Field(default=True, alias="CSRF_ENABLED")

    # Email
    email_provider: Literal["mailpit", "smtp", "gmail", "resend", "console"] = Field(
        default="mailpit",
        alias="EMAIL_PROVIDER",
    )
    smtp_host: str = Field(default="mailpit", alias="SMTP_HOST")
    smtp_port: int = Field(default=1025, ge=1, le=65535, alias="SMTP_PORT")
    smtp_username: str = Field(default="", alias="SMTP_USERNAME")
    smtp_password: str = Field(default="", alias="SMTP_PASSWORD")
    smtp_use_tls: bool = Field(default=True, alias="SMTP_USE_TLS")
    smtp_use_ssl: bool = Field(default=False, alias="SMTP_USE_SSL")
    email_from: str = Field(default="noreply@example.com", alias="EMAIL_FROM")
    resend_api_key: str = Field(default="", alias="RESEND_API_KEY")

    # OAuth (Google & GitHub)
    google_client_id: str = Field(default="", alias="GOOGLE_CLIENT_ID")
    google_client_secret: str = Field(default="", alias="GOOGLE_CLIENT_SECRET")
    github_client_id: str = Field(default="", alias="GITHUB_CLIENT_ID")
    github_client_secret: str = Field(default="", alias="GITHUB_CLIENT_SECRET")

    # Rate Limiting
    auth_rate_limit_enabled: bool = Field(default=True, alias="AUTH_RATE_LIMIT_ENABLED")
    login_rate_limit_attempts: int = Field(
        default=5, ge=1, le=1000, alias="LOGIN_RATE_LIMIT_ATTEMPTS"
    )
    login_rate_limit_window_seconds: int = Field(
        default=900, ge=1, le=86400, alias="LOGIN_RATE_LIMIT_WINDOW_SECONDS"
    )
    register_rate_limit_attempts: int = Field(
        default=5, ge=1, le=1000, alias="REGISTER_RATE_LIMIT_ATTEMPTS"
    )
    register_rate_limit_window_seconds: int = Field(
        default=900, ge=1, le=86400, alias="REGISTER_RATE_LIMIT_WINDOW_SECONDS"
    )
    password_reset_rate_limit_attempts: int = Field(
        default=5, ge=1, le=1000, alias="PASSWORD_RESET_RATE_LIMIT_ATTEMPTS"
    )
    password_reset_rate_limit_window_seconds: int = Field(
        default=900, ge=1, le=86400, alias="PASSWORD_RESET_RATE_LIMIT_WINDOW_SECONDS"
    )
    resend_verification_rate_limit_attempts: int = Field(
        default=3, ge=1, le=1000, alias="RESEND_VERIFICATION_RATE_LIMIT_ATTEMPTS"
    )
    resend_verification_rate_limit_window_seconds: int = Field(
        default=900, ge=1, le=86400, alias="RESEND_VERIFICATION_RATE_LIMIT_WINDOW_SECONDS"
    )
    refresh_rate_limit_attempts: int = Field(
        default=30, ge=1, le=1000, alias="REFRESH_RATE_LIMIT_ATTEMPTS"
    )
    refresh_rate_limit_window_seconds: int = Field(
        default=300, ge=1, le=86400, alias="REFRESH_RATE_LIMIT_WINDOW_SECONDS"
    )
    invitation_rate_limit_attempts: int = Field(
        default=20, ge=1, le=1000, alias="INVITATION_RATE_LIMIT_ATTEMPTS"
    )
    invitation_rate_limit_window_seconds: int = Field(
        default=900, ge=1, le=86400, alias="INVITATION_RATE_LIMIT_WINDOW_SECONDS"
    )
    rate_limit_fail_closed_in_prod: bool = Field(
        default=True, alias="RATE_LIMIT_FAIL_CLOSED_IN_PROD"
    )

    # Workspaces & Milestone 03 Business Configuration Limits
    max_workspaces_per_user: int = Field(default=5, ge=1, le=100, alias="MAX_WORKSPACES_PER_USER")
    max_active_competitors_per_workspace: int = Field(
        default=10, ge=1, le=500, alias="MAX_ACTIVE_COMPETITORS_PER_WORKSPACE"
    )
    max_ai_discovered_competitors_per_workspace: int = Field(
        default=5, ge=1, le=100, alias="MAX_AI_DISCOVERED_COMPETITORS_PER_WORKSPACE"
    )
    max_own_brands_per_workspace: int = Field(
        default=3, ge=1, le=50, alias="MAX_OWN_BRANDS_PER_WORKSPACE"
    )
    max_active_markets_per_workspace: int = Field(
        default=5, ge=1, le=50, alias="MAX_ACTIVE_MARKETS_PER_WORKSPACE"
    )
    max_configured_sources_per_workspace: int = Field(
        default=50, ge=1, le=500, alias="MAX_CONFIGURED_SOURCES_PER_WORKSPACE"
    )
    default_page_size: int = Field(default=20, ge=1, le=100, alias="DEFAULT_PAGE_SIZE")
    max_page_size: int = Field(default=100, ge=1, le=200, alias="MAX_PAGE_SIZE")
    source_policy_review_validity_days: int = Field(
        default=90, ge=1, le=730, alias="SOURCE_POLICY_REVIEW_VALIDITY_DAYS"
    )
    source_approval_required: bool = Field(default=True, alias="SOURCE_APPROVAL_REQUIRED")
    business_onboarding_enabled: bool = Field(default=True, alias="BUSINESS_ONBOARDING_ENABLED")
    min_competitors_for_collection_readiness: int = Field(
        default=1, ge=1, le=50, alias="MIN_COMPETITORS_FOR_COLLECTION_READINESS"
    )
    collection_config_schema_version: str = Field(
        default="1.0", alias="COLLECTION_CONFIG_SCHEMA_VERSION"
    )
    live_collection_enabled: bool = Field(default=False, alias="LIVE_COLLECTION_ENABLED")

    # Gemini AI & Automatic Competitor Discovery (M03 Extension)
    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-3.5-flash-lite", alias="GEMINI_MODEL")
    gemini_request_timeout_seconds: int = Field(
        default=90, ge=5, le=300, alias="GEMINI_REQUEST_TIMEOUT_SECONDS"
    )
    gemini_max_retries: int = Field(default=2, ge=0, le=5, alias="GEMINI_MAX_RETRIES")
    gemini_max_output_tokens: int = Field(
        default=8192, ge=256, le=65536, alias="GEMINI_MAX_OUTPUT_TOKENS"
    )
    gemini_search_grounding_enabled: bool = Field(
        default=True, alias="GEMINI_SEARCH_GROUNDING_ENABLED"
    )
    competitor_discovery_enabled: bool = Field(default=True, alias="COMPETITOR_DISCOVERY_ENABLED")
    competitor_auto_add_min_relevance_score: int = Field(
        default=75, ge=0, le=100, alias="COMPETITOR_AUTO_ADD_MIN_RELEVANCE_SCORE"
    )
    business_analysis_cache_ttl_hours: int = Field(
        default=168, ge=1, le=720, alias="BUSINESS_ANALYSIS_CACHE_TTL_HOURS"
    )
    competitor_discovery_max_candidates: int = Field(
        default=25, ge=1, le=50, alias="COMPETITOR_DISCOVERY_MAX_CANDIDATES"
    )
    competitor_discovery_max_search_queries: int = Field(
        default=8, ge=1, le=20, alias="COMPETITOR_DISCOVERY_MAX_SEARCH_QUERIES"
    )
    competitor_discovery_max_ai_requests: int = Field(
        default=12, ge=1, le=40, alias="COMPETITOR_DISCOVERY_MAX_AI_REQUESTS"
    )
    competitor_discovery_max_runtime_seconds: int = Field(
        default=600, ge=30, le=1800, alias="COMPETITOR_DISCOVERY_MAX_RUNTIME_SECONDS"
    )
    competitor_discovery_max_jobs_per_day: int = Field(
        default=3, ge=1, le=100, alias="COMPETITOR_DISCOVERY_MAX_JOBS_PER_DAY"
    )
    competitor_discovery_cooldown_minutes: int = Field(
        default=30, ge=0, le=1440, alias="COMPETITOR_DISCOVERY_COOLDOWN_MINUTES"
    )
    competitor_discovery_cache_ttl_hours: int = Field(
        default=24, ge=1, le=168, alias="COMPETITOR_DISCOVERY_CACHE_TTL_HOURS"
    )
    website_analysis_max_pages: int = Field(
        default=8, ge=1, le=15, alias="WEBSITE_ANALYSIS_MAX_PAGES"
    )
    website_analysis_page_timeout_seconds: int = Field(
        default=15, ge=2, le=60, alias="WEBSITE_ANALYSIS_PAGE_TIMEOUT_SECONDS"
    )
    website_analysis_max_response_bytes: int = Field(
        default=2097152, ge=65536, le=10485760, alias="WEBSITE_ANALYSIS_MAX_RESPONSE_BYTES"
    )

    # Data Collection & Intelligence Engine (Milestone 04)
    collection_engine_enabled: bool = Field(default=True, alias="COLLECTION_ENGINE_ENABLED")
    collection_default_frequency: Literal["daily", "weekly", "manual"] = Field(
        default="daily", alias="COLLECTION_DEFAULT_FREQUENCY"
    )
    collection_max_concurrent_jobs: int = Field(
        default=5, ge=1, le=50, alias="COLLECTION_MAX_CONCURRENT_JOBS"
    )
    collection_request_timeout_seconds: int = Field(
        default=30, ge=3, le=120, alias="COLLECTION_REQUEST_TIMEOUT_SECONDS"
    )
    collection_max_retries: int = Field(default=3, ge=0, le=10, alias="COLLECTION_MAX_RETRIES")
    collection_retry_backoff_seconds: int = Field(
        default=60, ge=5, le=3600, alias="COLLECTION_RETRY_BACKOFF_SECONDS"
    )
    collection_max_pages_per_source: int = Field(
        default=50, ge=1, le=200, alias="COLLECTION_MAX_PAGES_PER_SOURCE"
    )
    collection_domain_min_interval_seconds: float = Field(
        default=1.0, ge=0.0, le=60.0, alias="COLLECTION_DOMAIN_MIN_INTERVAL_SECONDS"
    )
    collection_disappearance_threshold: int = Field(
        default=2, ge=1, le=10, alias="COLLECTION_DISAPPEARANCE_THRESHOLD"
    )
    raw_observation_retention_days: int = Field(
        default=90, ge=7, le=730, alias="RAW_OBSERVATION_RETENTION_DAYS"
    )
    collection_scheduler_interval_seconds: int = Field(
        default=300, ge=30, le=86400, alias="COLLECTION_SCHEDULER_INTERVAL_SECONDS"
    )
    collection_gemini_enrichment_enabled: bool = Field(
        default=True, alias="COLLECTION_GEMINI_ENRICHMENT_ENABLED"
    )

    # AI Market Intelligence & Insights Engine (Milestone 05)
    intelligence_engine_enabled: bool = Field(default=True, alias="INTELLIGENCE_ENGINE_ENABLED")
    intelligence_max_concurrent_jobs: int = Field(
        default=2, ge=1, le=20, alias="INTELLIGENCE_MAX_CONCURRENT_JOBS"
    )
    intelligence_max_observations_per_run: int = Field(
        default=500, ge=10, le=5000, alias="INTELLIGENCE_MAX_OBSERVATIONS_PER_RUN"
    )
    intelligence_max_gemini_requests_per_run: int = Field(
        default=30, ge=1, le=200, alias="INTELLIGENCE_MAX_GEMINI_REQUESTS_PER_RUN"
    )
    intelligence_max_runtime_seconds: int = Field(
        default=900, ge=60, le=3600, alias="INTELLIGENCE_MAX_RUNTIME_SECONDS"
    )
    intelligence_default_analysis_period_days: int = Field(
        default=30, ge=1, le=365, alias="INTELLIGENCE_DEFAULT_ANALYSIS_PERIOD_DAYS"
    )
    intelligence_min_review_sample_size: int = Field(
        default=10, ge=1, le=500, alias="INTELLIGENCE_MIN_REVIEW_SAMPLE_SIZE"
    )
    intelligence_min_trend_observations: int = Field(
        default=5, ge=1, le=100, alias="INTELLIGENCE_MIN_TREND_OBSERVATIONS"
    )
    intelligence_cache_ttl_hours: int = Field(
        default=24, ge=1, le=168, alias="INTELLIGENCE_CACHE_TTL_HOURS"
    )

    # Automated Intelligence Reports & Delivery Engine (Milestone 06)
    report_engine_enabled: bool = Field(default=True, alias="REPORT_ENGINE_ENABLED")
    report_max_concurrent_jobs: int = Field(
        default=3, ge=1, le=20, alias="REPORT_MAX_CONCURRENT_JOBS"
    )
    report_max_sections: int = Field(default=20, ge=1, le=50, alias="REPORT_MAX_SECTIONS")
    report_max_pages: int = Field(default=100, ge=5, le=300, alias="REPORT_MAX_PAGES")
    report_max_pdf_size_mb: int = Field(default=25, ge=1, le=100, alias="REPORT_MAX_PDF_SIZE_MB")
    report_generation_timeout_seconds: int = Field(
        default=600, ge=30, le=1800, alias="REPORT_GENERATION_TIMEOUT_SECONDS"
    )
    report_email_enabled: bool = Field(default=False, alias="REPORT_EMAIL_ENABLED")
    report_email_max_retries: int = Field(default=3, ge=0, le=10, alias="REPORT_EMAIL_MAX_RETRIES")
    report_email_retry_delay_seconds: int = Field(
        default=300, ge=10, le=3600, alias="REPORT_EMAIL_RETRY_DELAY_SECONDS"
    )
    report_email_max_attachment_mb: int = Field(
        default=10, ge=1, le=25, alias="REPORT_EMAIL_MAX_ATTACHMENT_MB"
    )
    report_retention_days: int = Field(default=365, ge=7, le=3650, alias="REPORT_RETENTION_DAYS")
    report_signed_url_ttl_minutes: int = Field(
        default=30, ge=5, le=1440, alias="REPORT_SIGNED_URL_TTL_MINUTES"
    )
    report_storage_root: str = Field(default="./storage/reports", alias="REPORT_STORAGE_ROOT")
    report_scheduler_interval_seconds: int = Field(
        default=60, ge=10, le=3600, alias="REPORT_SCHEDULER_INTERVAL_SECONDS"
    )
    default_workspace_plan: str = Field(
        default="development_unlimited", alias="DEFAULT_WORKSPACE_PLAN"
    )

    # Subscription, Billing & SaaS Monetization Engine (Milestone 07)
    billing_enabled: bool = Field(default=False, alias="BILLING_ENABLED")
    billing_provider: Literal["mock", "stripe", "paddle"] = Field(
        default="mock", alias="BILLING_PROVIDER"
    )
    billing_mode: Literal["test", "live"] = Field(default="test", alias="BILLING_MODE")
    stripe_secret_key: str = Field(default="", alias="STRIPE_SECRET_KEY")
    stripe_publishable_key: str = Field(default="", alias="STRIPE_PUBLISHABLE_KEY")
    stripe_webhook_secret: str = Field(default="", alias="STRIPE_WEBHOOK_SECRET")
    paddle_api_key: str = Field(default="", alias="PADDLE_API_KEY")
    paddle_client_token: str = Field(default="", alias="PADDLE_CLIENT_TOKEN")
    paddle_webhook_secret: str = Field(default="", alias="PADDLE_WEBHOOK_SECRET")
    billing_currency: str = Field(default="USD", alias="BILLING_CURRENCY")
    billing_success_url: str = Field(
        default="http://localhost:3000/dashboard/billing/success", alias="BILLING_SUCCESS_URL"
    )
    billing_cancel_url: str = Field(
        default="http://localhost:3000/dashboard/billing/cancel", alias="BILLING_CANCEL_URL"
    )
    billing_portal_return_url: str = Field(
        default="http://localhost:3000/dashboard/billing", alias="BILLING_PORTAL_RETURN_URL"
    )
    billing_trial_enabled: bool = Field(default=False, alias="BILLING_TRIAL_ENABLED")
    billing_trial_days: int = Field(default=7, ge=1, le=90, alias="BILLING_TRIAL_DAYS")
    billing_grace_period_days: int = Field(
        default=3, ge=0, le=30, alias="BILLING_GRACE_PERIOD_DAYS"
    )
    billing_entitlement_cache_ttl_seconds: int = Field(
        default=60, ge=5, le=3600, alias="BILLING_ENTITLEMENT_CACHE_TTL_SECONDS"
    )
    billing_webhook_max_retries: int = Field(
        default=5, ge=1, le=20, alias="BILLING_WEBHOOK_MAX_RETRIES"
    )
    billing_reconciliation_interval_minutes: int = Field(
        default=60, ge=5, le=1440, alias="BILLING_RECONCILIATION_INTERVAL_MINUTES"
    )
    billing_usage_reservation_ttl_minutes: int = Field(
        default=30, ge=5, le=240, alias="BILLING_USAGE_RESERVATION_TTL_MINUTES"
    )
    billing_annual_plans_enabled: bool = Field(default=False, alias="BILLING_ANNUAL_PLANS_ENABLED")
    billing_promotions_enabled: bool = Field(default=False, alias="BILLING_PROMOTIONS_ENABLED")

    # Production Deployment, Object Storage, Jobs, Gemini Budget & Observability (Milestone 08)
    object_storage_provider: Literal["local", "vercel_blob"] = Field(
        default="local", alias="OBJECT_STORAGE_PROVIDER"
    )
    object_storage_token: str = Field(default="", alias="OBJECT_STORAGE_TOKEN")
    blob_read_write_token: str = Field(default="", alias="BLOB_READ_WRITE_TOKEN")
    vercel_blob_api_url: str = Field(
        default="https://blob.vercel-storage.com", alias="VERCEL_BLOB_API_URL"
    )

    job_dispatch_mode: Literal["redis", "qstash", "inline"] = Field(
        default="redis", alias="JOB_DISPATCH_MODE"
    )
    qstash_url: str = Field(
        default="https://qstash.upstash.io/v2/publish", alias="QSTASH_URL"
    )
    qstash_token: str = Field(default="", alias="QSTASH_TOKEN")
    schedule_secret: str = Field(default="", alias="SCHEDULE_SECRET")
    cron_secret: str = Field(default="", alias="CRON_SECRET")
    internal_job_secret: str = Field(default="", alias="INTERNAL_JOB_SECRET")

    gemini_max_concurrent_requests: int = Field(
        default=5, ge=1, le=50, alias="GEMINI_MAX_CONCURRENT_REQUESTS"
    )
    gemini_max_input_tokens: int = Field(
        default=32000, ge=512, le=1000000, alias="GEMINI_MAX_INPUT_TOKENS"
    )
    gemini_daily_budget_usd: float = Field(
        default=10.0, ge=0.0, le=10000.0, alias="GEMINI_DAILY_BUDGET_USD"
    )
    gemini_monthly_budget_usd: float = Field(
        default=200.0, ge=0.0, le=100000.0, alias="GEMINI_MONTHLY_BUDGET_USD"
    )
    gemini_org_daily_budget_usd: float = Field(
        default=2.0, ge=0.0, le=1000.0, alias="GEMINI_ORG_DAILY_BUDGET_USD"
    )
    gemini_input_price_per_1m_usd: float = Field(
        default=0.075, ge=0.0, le=100.0, alias="GEMINI_INPUT_PRICE_PER_1M_USD"
    )
    gemini_output_price_per_1m_usd: float = Field(
        default=0.30, ge=0.0, le=200.0, alias="GEMINI_OUTPUT_PRICE_PER_1M_USD"
    )

    sentry_dsn: str = Field(default="", alias="SENTRY_DSN")
    sentry_traces_sample_rate: float = Field(
        default=0.1, ge=0.0, le=1.0, alias="SENTRY_TRACES_SAMPLE_RATE"
    )

    # Logging
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = Field(
        default="INFO",
        alias="LOG_LEVEL",
    )

    @field_validator("log_level", mode="before")
    @classmethod
    def normalize_log_level(cls, value: str) -> str:
        if isinstance(value, str):
            return value.upper()
        return value

    @field_validator("auth_cookie_samesite", mode="before")
    @classmethod
    def normalize_samesite(cls, value: str) -> str:
        if isinstance(value, str):
            return value.lower()
        return value

    @field_validator("database_url", "database_direct_url", "database_url_unpooled", "migration_database_url")
    @classmethod
    def validate_database_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if "://" not in value:
            raise ValueError("DATABASE_URL must be a valid connection URL.")
        # Normalize Neon/Vercel Marketplace postgres:// or postgresql:// URLs to Psycopg 3 driver
        if value.startswith("postgres://"):
            return "postgresql+psycopg://" + value[len("postgres://") :]
        if value.startswith("postgresql://"):
            return "postgresql+psycopg://" + value[len("postgresql://") :]
        return value

    @field_validator("redis_url")
    @classmethod
    def validate_redis_url(cls, value: str) -> str:
        if not value.startswith(("redis://", "rediss://")):
            raise ValueError("REDIS_URL must start with redis:// or rediss://.")
        return value

    @model_validator(mode="after")
    def validate_production_security(self) -> "Settings":
        if self.app_env == "production":
            if self.jwt_secret_key.strip().lower() in _PLACEHOLDER_SECRETS or (
                "dev-only" in self.jwt_secret_key.lower()
            ):
                raise ValueError("JWT_SECRET_KEY must be a high-entropy secret in production.")
            if not self.auth_cookie_secure:
                raise ValueError("AUTH_COOKIE_SECURE must be true in production.")
            if "*" in self.allowed_origins_list or "*" in self.cors_origins_list:
                raise ValueError(
                    "Wildcard CORS/Allowed origins are forbidden with credentialed cookies."
                )
            if self.billing_enabled and self.billing_provider == "mock":
                raise ValueError(
                    "Mock payment provider cannot be activated in production "
                    "when BILLING_ENABLED=true."
                )
            if self.vercel_runtime and self.object_storage_provider == "local":
                raise ValueError(
                    "OBJECT_STORAGE_PROVIDER cannot be 'local' on Vercel production; "
                    "configure 'vercel_blob'."
                )
        if self.session_absolute_expire_days < self.refresh_token_expire_days:
            raise ValueError("SESSION_ABSOLUTE_EXPIRE_DAYS must be >= REFRESH_TOKEN_EXPIRE_DAYS.")
        return self

    @property
    def effective_blob_token(self) -> str:
        return (self.object_storage_token or self.blob_read_write_token).strip()

    @property
    def effective_schedule_secret(self) -> str:
        return (self.schedule_secret or self.cron_secret or self.internal_job_secret).strip()

    @property
    def effective_internal_job_secret(self) -> str:
        return (self.internal_job_secret or self.schedule_secret or self.cron_secret).strip()

    @property
    def cors_origins_list(self) -> list[str]:
        raw = self.allowed_origins or self.cors_origins
        return [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]

    @property
    def allowed_origins_list(self) -> list[str]:
        return [
            origin.strip().rstrip("/")
            for origin in self.allowed_origins.split(",")
            if origin.strip()
        ]

    @property
    def trusted_proxies_set(self) -> frozenset[str]:
        return frozenset(p.strip() for p in self.trusted_proxies.split(",") if p.strip())

    @property
    def effective_migration_database_url(self) -> str:
        return (
            self.migration_database_url
            or self.database_direct_url
            or self.database_url_unpooled
            or self.database_url
        )

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
