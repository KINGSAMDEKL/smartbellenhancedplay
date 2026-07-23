"""
Central configuration for the SmartBell system.

All settings are environment-driven so the SAME codebase runs:
  * locally on SQLite (zero setup, great for development & demos)
  * in production on PostgreSQL

Override anything via a `.env` file (see .env.example) or real env vars.
"""
from __future__ import annotations

import logging
from functools import lru_cache
from pathlib import Path

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger("smartbell.config")

# Sentinel: the placeholder secret shipped in the repo. Refusing to boot in
# production with this value is what prevents forged admin JWTs.
_INSECURE_SECRET = "change-me-in-production-please-32-chars-min"

# backend/  (two parents up from this file: core/ -> app/ -> backend/)
BASE_DIR = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    # ── Identity / branding ─────────────────────────────────────
    APP_NAME: str = "SmartBell"
    SCHOOL_NAME: str = "CIVE Secondary School"
    ASSISTANT_NAME: str = "Kingsam"

    # ── Environment ─────────────────────────────────────────────
    ENV: str = "development"          # development | production
    DEBUG: bool = True

    # ── Database ────────────────────────────────────────────────
    # Default: a SQLite file in backend/.  In production set e.g.
    #   DATABASE_URL=postgresql+psycopg2://user:pass@host:5432/smartbell
    DATABASE_URL: str = f"sqlite:///{BASE_DIR / 'smartbell.db'}"

    # ── Security / auth ─────────────────────────────────────────
    SECRET_KEY: str = _INSECURE_SECRET
    JWT_ALGORITHM: str = "HS256"
    SESSION_MINUTES: int = 10          # 10 min INACTIVITY timeout (auto-renewed on activity)
    COOKIE_NAME: str = "smartbell_session"
    COOKIE_SECURE: bool = False        # True behind HTTPS in production
    COOKIE_SAMESITE: str = "lax"       # lax | strict | none  (use strict for tighter CSRF defence)

    # Comma-separated list of allowed CORS origins for the browser SPA/kiosk.
    # Empty = same-origin only (no cross-origin browser access). Set explicit
    # origins in production, e.g. "https://smartbell.myschool.ac.tz".
    CORS_ALLOW_ORIGINS: str = ""

    # First-boot demo seeding. Populates the CIVE demo school (classes, users,
    # timetable) ONLY when the DB is empty. MUST be false in production so the
    # demo accounts + their shared default password are never created on a real
    # deployment. Enforced by the production validator below.
    AUTO_SEED: bool = True

    # Password assigned to every seeded demo account. Overridable via env for
    # local demos; irrelevant in production because AUTO_SEED must be false.
    SEED_DEFAULT_PASSWORD: str = "smartbell123"

    # Login brute-force protection (in-process sliding window; see
    # app/core/ratelimit.py). Tune per deployment.
    LOGIN_RATE_LIMIT_ATTEMPTS: int = 5      # max failed-ish attempts ...
    LOGIN_RATE_LIMIT_WINDOW_SECONDS: int = 60  # ... per IP per this window

    # ── LLM (llama.cpp, OpenAI-compatible endpoint via the LLM router) ──
    # Legacy field name; holds an OpenAI-compatible base URL (router → llama.cpp
    # offline / Groq online). No trailing /v1 — the agent appends it.
    OLLAMA_BASE_URL: str = "http://localhost:4000"
    LLM_MODEL: str = "auto"
    LLM_TEMPERATURE: float = 0.3
    LLM_MAX_TOOL_ITERATIONS: int = 14   # safety cap on the agentic loop
    MODEL_DRIVEN_CONFIRM: bool = False # True = model calls confirm_action itself (pure agent); False = deterministic yes-shortcut
    LLM_REQUEST_TIMEOUT: int = 120
    AGENT_MODE: str = "compact" # "compact" (Qwen 3B + small online, current defaults) or "frontier" (GPT-5.x: real SSE streaming, full tool catalogue, richer history, model-driven confirm)
    LLM_STREAM: str = "auto" # "auto" (follow AGENT_MODE: stream in frontier, non-stream in compact) | "true" (force stream) | "false" (force non-stream + simulated word-by-word)

    # ── MQTT (hardware bus: ESP32 bell, etc.) ───────────────────
    MQTT_ENABLED: bool = False         # turn on when a broker is available
    MQTT_HOST: str = "localhost"
    MQTT_PORT: int = 1883
    MQTT_USERNAME: str = ""
    MQTT_PASSWORD: str = ""
    MQTT_TOPIC_PREFIX: str = "smartbell"

    # ── Scheduler / bell ────────────────────────────────────────
    SCHEDULER_ENABLED: bool = True
    BELL_WARNING_SECONDS: int = 0      # optional pre-ring warning (0 = off)
    TIMEZONE: str = "Africa/Dar_es_Salaam"

    # ── School day defaults (used by seed + scheduler) ──────────
    PERIOD_MINUTES: int = 40
    SCHOOL_START: str = "08:00"
    SCHOOL_END: str = "15:20"

    # -- Agentic layer (proactivity, messaging, scheduled tasks) --
    PROACTIVE_ENABLED: bool = True
    PROACTIVE_GAP_HOUR: int = 7
    PROACTIVE_GAP_MINUTE: int = 0
    ESCALATION_LEAD_MINUTES: int = 30
    SMS_BACKEND: str = "sim"
    SMS_GATEWAY_URL: str = ""
    SMS_API_KEY: str = ""
    SMS_SENDER_ID: str = "SmartBell"
    # -- Telegram bot (staff messaging channel + admin approve/reject + emergency) --
    TELEGRAM_ENABLED: bool = True
    TELEGRAM_BOT_TOKEN: str = "" # from @BotFather; empty = Telegram off
    TELEGRAM_ADMIN_CHAT_IDS: str = "" # comma-separated chat ids for approvals + alerts
    TELEGRAM_REQUIRE_APPROVAL: bool = True # broadcasts to all staff need an admin tap
    # ⚠️ SECRETS: never hardcode proxy credentials here. Supply via env / .env
    # (see .env.example) or set them at runtime in Admin > Messaging. Values
    # committed to source control must be treated as compromised and rotated.
    TELEGRAM_PROXY: str = "" # active Bot API proxy, e.g. socks5://host:1080 (optional; empty = direct)
    TELEGRAM_PROXIES: str = "" # comma-separated proxy fallback list (optional). Format: socks5://host:port or http://user:pass@host:port
    TELEGRAM_API_BASE: str = "" # optional relay for the Bot API (e.g. a Cloudflare Worker deployed from scripts/tg_worker.js); empty = call api.telegram.org directly


    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    @property
    def is_sqlite(self) -> bool:
        return self.DATABASE_URL.startswith("sqlite")

    @property
    def is_production(self) -> bool:
        return self.ENV.lower() == "production"

    @property
    def cors_origins(self) -> list[str]:
        """Parsed list of allowed CORS origins (empty = same-origin only)."""
        return [o.strip() for o in self.CORS_ALLOW_ORIGINS.split(",") if o.strip()]

    @model_validator(mode="after")
    def _enforce_production_security(self) -> "Settings":
        """Fail fast on insecure configuration in production.

        These checks only run when ENV=production, so development and the test
        suite (ENV=development) are unaffected. Each item here is a real
        vulnerability if shipped: a forgeable JWT secret, cookies sent over
        plain HTTP, debug stack traces leaked to clients, or the demo school
        (with its shared default password) auto-created on a live server.
        """
        if not self.is_production:
            return self

        errors: list[str] = []
        if self.SECRET_KEY == _INSECURE_SECRET or len(self.SECRET_KEY) < 32:
            errors.append(
                "SECRET_KEY must be set to a strong value (>=32 chars). "
                'Generate one: python -c "import secrets; print(secrets.token_urlsafe(48))"'
            )
        if not self.COOKIE_SECURE:
            errors.append("COOKIE_SECURE must be true in production (serve over HTTPS).")
        if self.DEBUG:
            errors.append("DEBUG must be false in production (avoid leaking stack traces).")
        if self.AUTO_SEED:
            errors.append(
                "AUTO_SEED must be false in production so the demo accounts and "
                "their shared default password are never created on a real school."
            )
        if self.COOKIE_SAMESITE.lower() == "none" and not self.COOKIE_SECURE:
            errors.append("COOKIE_SAMESITE=none requires COOKIE_SECURE=true.")

        if errors:
            raise ValueError(
                "Insecure production configuration:\n  - " + "\n  - ".join(errors)
            )
        return self


@lru_cache
def get_settings() -> Settings:
    """Cached singleton so we read the environment only once."""
    return Settings()


settings = get_settings()
