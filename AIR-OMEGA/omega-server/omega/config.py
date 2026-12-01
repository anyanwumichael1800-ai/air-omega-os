"""Central configuration. Every secret comes from the environment — never from code."""
from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, field

log = logging.getLogger("omega.config")


def _bool(v: str | None, default: bool = False) -> bool:
    if v is None or v == "":
        return default
    return v.strip().lower() in {"1", "true", "yes", "on"}


def _int(v: str | None, default: int) -> int:
    try:
        return int(v) if v not in (None, "") else default
    except ValueError:
        return default


def _list(v: str | None) -> list[str]:
    return [x.strip() for x in (v or "").split(",") if x.strip()]


@dataclass(frozen=True)
class Settings:
    env: str = "development"            # development | production | test
    secret_key: str = ""
    base_url: str = "http://127.0.0.1:5000"
    allowed_origins: tuple[str, ...] = ()

    # Supabase / Postgres
    database_url: str = ""
    db_pool_max: int = 10
    supabase_url: str = ""
    supabase_service_key: str = ""
    storage_bucket: str = "omega-media"

    # E-mail (Resend)
    resend_api_key: str = ""
    resend_from: str = "AIR OMEGA <onboarding@resend.dev>"
    app_name: str = "AIR OMEGA"

    # Payments (Paystack)
    paystack_secret_key: str = ""
    paystack_public_key: str = ""
    paystack_currency: str = "NGN"
    plan_prices_json: str = ""

    # AI providers
    openai_api_key: str = ""
    openai_base_url: str = ""
    anthropic_api_key: str = ""
    groq_api_key: str = ""
    openrouter_api_key: str = ""
    model_chain: tuple[str, ...] = ()
    utility_model: str = "openai:gpt-4.1-mini"
    image_model: str = "gpt-image-2"
    tts_model: str = "tts-1-hd"
    tts_voice: str = "nova"
    vision_model: str = "openai:gpt-4o"
    tavily_api_key: str = ""

    # Memory
    embedding_provider: str = "openai"     # openai | fake | none
    embedding_model: str = "text-embedding-3-small"
    embedding_dim: int = 1536
    memory_context_tokens: int = 1800
    history_context_tokens: int = 6000
    summarize_after_messages: int = 24
    keep_recent_messages: int = 12
    sync_background: bool = False          # tests run background jobs inline

    # Behaviour
    session_ttl_days: int = 30
    verify_code_ttl_minutes: int = 15
    default_city: str = "Lagos"
    default_timezone: str = "Africa/Lagos"
    max_upload_mb: int = 16
    media_dir: str = "var/media"
    enable_eduai: bool = False
    enable_video_studios: bool = False

    @property
    def is_prod(self) -> bool:
        return self.env == "production"

    @property
    def cookie_secure(self) -> bool:
        return self.base_url.startswith("https://")


def load_settings(env: dict | None = None) -> Settings:
    e = os.environ if env is None else env
    g = e.get
    s = Settings(
        env=g("OMEGA_ENV", "development").lower(),
        secret_key=g("SECRET_KEY", ""),
        base_url=g("BASE_URL", "http://127.0.0.1:5000").rstrip("/"),
        allowed_origins=tuple(_list(g("ALLOWED_ORIGINS"))),
        database_url=_normalize_db_url(g("DATABASE_URL", "")),
        db_pool_max=_int(g("DB_POOL_MAX"), 10),
        supabase_url=g("SUPABASE_URL", "").rstrip("/"),
        supabase_service_key=g("SUPABASE_SERVICE_ROLE_KEY", ""),
        storage_bucket=g("SUPABASE_STORAGE_BUCKET", "omega-media"),
        resend_api_key=g("RESEND_API_KEY", ""),
        resend_from=g("RESEND_FROM", "AIR OMEGA <onboarding@resend.dev>"),
        app_name=g("APP_NAME", "AIR OMEGA"),
        paystack_secret_key=g("PAYSTACK_SECRET_KEY", ""),
        paystack_public_key=g("PAYSTACK_PUBLIC_KEY", ""),
        paystack_currency=g("PAYSTACK_CURRENCY", "NGN").upper(),
        plan_prices_json=g("PLAN_PRICES_JSON", ""),
        openai_api_key=g("OPENAI_API_KEY", ""),
        openai_base_url=g("OPENAI_BASE_URL", ""),
        anthropic_api_key=g("ANTHROPIC_API_KEY", ""),
        groq_api_key=g("GROQ_API_KEY", ""),
        openrouter_api_key=g("OPENROUTER_API_KEY", ""),
        model_chain=tuple(_list(g("OMEGA_MODEL_CHAIN"))),
        utility_model=g("OMEGA_UTILITY_MODEL", "openai:gpt-4.1-mini"),
        image_model=g("OPENAI_IMAGE_MODEL", "gpt-image-2"),
        tts_model=g("OPENAI_TTS_MODEL", "tts-1-hd"),
        tts_voice=g("OPENAI_TTS_VOICE", "nova"),
        vision_model=g("OMEGA_VISION_MODEL", "openai:gpt-4o"),
        tavily_api_key=g("TAVILY_API_KEY", ""),
        embedding_provider=g("EMBEDDING_PROVIDER", "openai").lower(),
        embedding_model=g("EMBEDDING_MODEL", "text-embedding-3-small"),
        embedding_dim=_int(g("EMBEDDING_DIM"), 1536),
        memory_context_tokens=_int(g("MEMORY_CONTEXT_TOKENS"), 1800),
        history_context_tokens=_int(g("HISTORY_CONTEXT_TOKENS"), 6000),
        summarize_after_messages=_int(g("SUMMARIZE_AFTER_MESSAGES"), 24),
        keep_recent_messages=_int(g("KEEP_RECENT_MESSAGES"), 12),
        sync_background=_bool(g("OMEGA_SYNC_BACKGROUND")),
        session_ttl_days=_int(g("SESSION_TTL_DAYS"), 30),
        verify_code_ttl_minutes=_int(g("VERIFY_CODE_TTL_MINUTES"), 15),
        default_city=g("DEFAULT_CITY", "Lagos"),
        default_timezone=g("DEFAULT_TIMEZONE", "Africa/Lagos"),
        max_upload_mb=_int(g("MAX_UPLOAD_MB"), 16),
        media_dir=g("MEDIA_DIR", "var/media"),
        enable_eduai=_bool(g("ENABLE_EDUAI")),
        enable_video_studios=_bool(g("ENABLE_VIDEO_STUDIOS")),
    )
    return s


def _normalize_db_url(url: str) -> str:
    # Supabase shows postgres://…; psycopg wants postgresql://
    if url.startswith("postgres://"):
        return "postgresql://" + url[len("postgres://"):]
    return url


def validate(s: Settings) -> list[str]:
    """Return a list of fatal problems. Warnings are logged, not returned."""
    problems: list[str] = []
    if not s.database_url:
        problems.append("DATABASE_URL is not set (use your Supabase Postgres connection string).")
    if s.is_prod:
        if len(s.secret_key) < 32:
            problems.append("SECRET_KEY must be at least 32 random characters in production.")
        if not s.base_url.startswith("https://"):
            problems.append("BASE_URL must be https:// in production.")
        if not s.allowed_origins:
            log.warning("ALLOWED_ORIGINS is empty: cross-origin browser calls will be refused.")
    if not s.secret_key and not s.is_prod:
        log.warning("SECRET_KEY not set — using an insecure development key.")
    if not s.resend_api_key:
        log.warning("RESEND_API_KEY not set — verification e-mails cannot be sent.")
    if not s.paystack_secret_key:
        log.warning("PAYSTACK_SECRET_KEY not set — checkout is disabled.")
    if not (s.openai_api_key or s.anthropic_api_key or s.groq_api_key or s.openrouter_api_key):
        log.warning("No AI provider key set — chat will not work.")
    return problems


def parse_plan_overrides(raw: str) -> dict:
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        log.error("PLAN_PRICES_JSON is not valid JSON — ignoring.")
        return {}
