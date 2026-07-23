"""
SmartBell — application entry point.

Serves:
  * the JSON API (``/api/*``) and WebSockets (``/ws/*``)
  * the React single-page app (built to ``frontend/dist``) at ``/app``
  * bell audio at ``/sounds``

The React SPA is the user interface. Legacy page URLs (``/``, ``/login``,
``/admin``, ``/settings``, ``/display/<class>``, ``/bell-monitor``) redirect to
their ``/app`` equivalents so existing links and kiosks keep working.

Security hardening: a production config validator (see app.core.config) refuses
to boot with insecure settings; security headers + Origin-based CSRF are applied
by middleware; the login endpoint is rate-limited.
"""
from __future__ import annotations

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, Response, WebSocket
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware

from app.api import admin as admin_api
from app.api import auth as auth_api
from app.api import chat as chat_api
from app.api import display as display_api
from app.core.config import settings
from app.core.logging import setup_logging
from app.core.middleware import CSRFOriginMiddleware, SecurityHeadersMiddleware
from app.db.base import Base
from app.db.session import engine

# Register all ORM models on Base.metadata.
import app.models.db_models  # noqa: F401

setup_logging()
logger = logging.getLogger("smartbell")

# Development / test convenience: auto-create the schema for a zero-setup boot
# on SQLite. PRODUCTION uses Alembic migrations — run ``alembic upgrade head``
# from backend/ (see backend/migrations/). The app never auto-creates or ALTERs
# the schema in production, so every change is explicit and versioned.
if not settings.is_production:
    Base.metadata.create_all(engine)

BASE_DIR = Path(__file__).resolve().parent
REPO_ROOT = BASE_DIR.parent.parent
# Bell audio lives at the repo root (shared with the Pi bell_player).
SOUNDS_DIR = Path(os.environ.get("BELL_SOUNDS_DIR", str(REPO_ROOT / "assets" / "sounds")))
# Built React SPA served at /app. Override the location with SPA_DIST_DIR.
SPA_DIST = Path(os.environ.get("SPA_DIST_DIR", str(REPO_ROOT / "frontend" / "dist")))


def _poll_telegram_in_process() -> bool:
    """Whether THIS process runs the Telegram long-poll loop.

    Defaults to true (single-process dev). Set TELEGRAM_POLL_IN_PROCESS=false
    when the dedicated ``smartbell-telegram`` service (or scripts/run_telegram_poll.sh)
    owns polling — only ONE poller may consume getUpdates per bot token.
    """
    return os.environ.get("TELEGRAM_POLL_IN_PROCESS", "true").lower() in ("1", "true", "yes")


# ── Lifecycle: scheduler + agent + (optional) Telegram loop ─────
@asynccontextmanager
async def lifespan(app: FastAPI):
    from app.services import notifier
    from app.services.bell_scheduler import start_scheduler
    from app.services.week_generator import ensure_weeks_exist
    from app.db.session import session_scope

    # Capture the main event loop FIRST so the sync→async push bridge is live
    # before the scheduler starts (first bell ring can be delivered).
    notifier.bind_event_loop(asyncio.get_running_loop())

    # First-boot auto-seed (dev only; AUTO_SEED must be false in production).
    if settings.AUTO_SEED and not os.environ.get("PYTEST_CURRENT_TEST"):
        try:
            from app.seed import seed as _seed
            _seed()
        except Exception:
            logger.exception("auto-seed failed")

    db = session_scope()
    try:
        ensure_weeks_exist(db)
        from app.services.timetable_ops import ensure_religion_teachers
        ensure_religion_teachers(db)
    finally:
        db.close()

    start_scheduler()

    try:
        from app.services import agentic_tools as _agentic
        _agentic.install()
    except Exception:
        logger.exception("agentic_tools.install failed")

    try:
        from app.services import agent_tasks as _agent_tasks
        _agent_tasks.register_all()
    except Exception:
        logger.exception("agent_tasks.register_all failed")

    # Apply DB-backed setting overrides (SMS/Telegram/proactive) BEFORE polling.
    try:
        from app.services import app_settings as _appset
        from app.db.session import session_scope as _ss
        _dbov = _ss()
        try:
            _appset.apply_overrides(_dbov)
        finally:
            _dbov.close()
    except Exception:
        logger.exception("app_settings.apply_overrides failed")

    # Telegram long-poll — only in-process when this process owns it.
    if _poll_telegram_in_process():
        try:
            from app.services import telegram as _telegram
            _telegram.start_polling()
        except Exception:
            logger.exception("telegram.start_polling failed")
    else:
        logger.info("in-process Telegram polling disabled (TELEGRAM_POLL_IN_PROCESS=false); "
                    "the smartbell-telegram service / scripts/run_telegram_poll.sh owns it")

    try:
        from app.services import smartbell_agent_upgrade as _upgrade
        if os.environ.get("ENABLE_AGENT_UPGRADE", "true").lower() in ("1", "true", "yes"):
            _upgrade.install()
        if os.environ.get("ENABLE_MODEL_FORMATTING", "false").lower() in ("1", "true", "yes"):
            _upgrade.enable_model_formatting()
        else:
            _upgrade.disable_model_formatting()
    except Exception:
        logger.exception("smartbell_agent_upgrade setup failed")

    asyncio.create_task(_prewarm_llm())
    logger.info("SmartBell startup complete (env=%s)", settings.ENV)

    yield

    # ── Shutdown ────────────────────────────────────────────────
    from app.services.bell_scheduler import stop_scheduler
    stop_scheduler()
    if _poll_telegram_in_process():
        try:
            from app.services import telegram as _telegram
            _telegram.stop_polling()
        except Exception:
            logger.exception("telegram.stop_polling failed")
    logger.info("SmartBell shutdown complete")


async def _prewarm_llm():
    """Warm the llama.cpp prompt-prefix cache with the real system+tools prefix."""
    try:
        import httpx
        from sqlalchemy import select as _select
        from app.db.session import session_scope
        from app.models.db_models import User as _User
        from app.services.context import build_system_prompt

        _db = session_scope()
        try:
            user = _db.scalars(_select(_User)).first()
            if user is None:
                return
            sys_prompt = build_system_prompt(_db, user)
        finally:
            _db.close()
        from app.services.agent import _build_tool_menu
        menu_text, select_meta, _ = _build_tool_menu()
        payload = {
            "model": settings.LLM_MODEL,
            "temperature": settings.LLM_TEMPERATURE,
            "stream": False,
            "tools": [select_meta],
            "messages": [
                {"role": "system", "content": sys_prompt + "\n\n" + menu_text},
                {"role": "user", "content": "hello"},
            ],
        }
        async with httpx.AsyncClient(timeout=settings.LLM_REQUEST_TIMEOUT) as client:
            await client.post(f"{settings.OLLAMA_BASE_URL}/v1/chat/completions", json=payload)
    except Exception:
        logger.debug("LLM prewarm skipped/failed", exc_info=True)


app = FastAPI(title=f"{settings.APP_NAME} — {settings.SCHOOL_NAME}", lifespan=lifespan)


# ── Session auto-renewal middleware ─────────────────────────────
class SessionRenewalMiddleware(BaseHTTPMiddleware):
    """Renew the JWT cookie on every authenticated request (activity-based expiry)."""

    _SKIP_PATHS = {"/api/auth/logout", "/api/auth/login"}

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        if request.url.path in self._SKIP_PATHS:
            return response
        if response.status_code < 400:
            token = request.cookies.get(settings.COOKIE_NAME)
            if token:
                from app.core.security import decode_access_token, create_access_token
                payload = decode_access_token(token)
                if payload:
                    new_token = create_access_token(
                        user_id=int(payload["sub"]),
                        role=payload.get("role", ""),
                        extra=({"sid": payload.get("sid")} if payload.get("sid") else None),
                    )
                    response.set_cookie(
                        key=settings.COOKIE_NAME,
                        value=new_token,
                        max_age=settings.SESSION_MINUTES * 60,
                        httponly=True,
                        secure=settings.COOKIE_SECURE,
                        samesite=settings.COOKIE_SAMESITE,
                        path="/",
                    )
        return response


app.add_middleware(SessionRenewalMiddleware)

# ── Security middleware (added LAST so they wrap every response) ─
if settings.cors_origins:
    from fastapi.middleware.cors import CORSMiddleware

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

app.add_middleware(CSRFOriginMiddleware)
app.add_middleware(SecurityHeadersMiddleware)


if SOUNDS_DIR.exists():
    app.mount("/sounds", StaticFiles(directory=str(SOUNDS_DIR)), name="sounds")


@app.get("/api/bell-sounds")
def bell_sounds_manifest():
    """List the audio files available per ring pattern (served under /sounds)."""
    import json as _json

    out: dict[str, dict] = {}
    manifest = SOUNDS_DIR / "sounds.json"
    patterns: dict = {}
    if manifest.exists():
        try:
            patterns = (_json.loads(manifest.read_text("utf-8")).get("patterns") or {})
        except Exception:
            patterns = {}
    exts = (".wav", ".mp3", ".ogg", ".flac")
    for pat, meta in patterns.items():
        folder = (meta or {}).get("folder", pat.lower())
        d = SOUNDS_DIR / folder
        files = []
        if d.is_dir():
            files = [f"/sounds/{folder}/{p.name}" for p in sorted(d.iterdir())
                     if p.is_file() and p.suffix.lower() in exts]
        out[pat.upper()] = {
            "files": files,
            "loop": bool((meta or {}).get("loop", False)),
            "volume": float((meta or {}).get("volume", 1.0)),
        }
    return out

# ── API routers ─────────────────────────────────────────────────
app.include_router(auth_api.router)
app.include_router(chat_api.router)
app.include_router(admin_api.router)
app.include_router(display_api.router)


# ── WebSocket endpoints ─────────────────────────────────────────
@app.websocket("/ws/chat/{conversation_id}")
async def ws_chat(websocket: WebSocket, conversation_id: str):
    await chat_api.chat_websocket(websocket, conversation_id)


@app.websocket("/ws/display/{class_name}")
async def ws_display(websocket: WebSocket, class_name: str):
    await display_api.display_websocket(websocket, class_name)


@app.websocket("/ws/bell-monitor")
async def ws_bell_monitor(websocket: WebSocket):
    await display_api.bell_monitor_websocket(websocket)


@app.websocket("/ws/notifications")
async def ws_notifications(websocket: WebSocket):
    """Per-user notification channel (chat clients).

    Authenticates from the httpOnly session cookie only — never a ``?token=``
    query param, which would leak the session token into server/proxy logs.
    """
    from app.core.security import decode_access_token
    from app.services import notifier

    token = websocket.cookies.get(settings.COOKIE_NAME)
    payload = decode_access_token(token) if token else None
    if not payload:
        await websocket.close(code=4001)
        return
    user_id = int(payload.get("sub", 0))
    await websocket.accept()
    notifier.register_user(user_id, websocket)
    try:
        while True:
            await websocket.receive_text()  # ignore inbound; keep the socket open
    except Exception:
        pass
    finally:
        notifier.unregister_user(user_id, websocket)


@app.get("/healthz")
def healthz():
    return {"status": "ok", "app": settings.APP_NAME, "school": settings.SCHOOL_NAME}


# ── Legacy URL redirects → React SPA (/app) ─────────────────────
@app.get("/", include_in_schema=False)
def _root_redirect():
    return RedirectResponse(url="/app", status_code=307)


@app.get("/login", include_in_schema=False)
def _login_redirect():
    return RedirectResponse(url="/app/login", status_code=307)


@app.get("/admin", include_in_schema=False)
def _admin_redirect():
    return RedirectResponse(url="/app/admin", status_code=307)


@app.get("/settings", include_in_schema=False)
def _settings_redirect():
    return RedirectResponse(url="/app/settings", status_code=307)


@app.get("/bell-monitor", include_in_schema=False)
def _bell_monitor_redirect():
    return RedirectResponse(url="/app/bell-monitor", status_code=307)


@app.get("/display/{class_name}", include_in_schema=False)
def _display_redirect(class_name: str):
    return RedirectResponse(url=f"/app/display/{class_name}", status_code=307)


# ── React SPA (served at /app) ──────────────────────────────────
if (SPA_DIST / "index.html").exists():
    _spa_assets = SPA_DIST / "assets"
    if _spa_assets.is_dir():
        app.mount("/app/assets", StaticFiles(directory=str(_spa_assets)), name="spa-assets")

    @app.get("/app", include_in_schema=False)
    @app.get("/app/{spa_path:path}", include_in_schema=False)
    def serve_spa(spa_path: str = ""):
        """Serve a real static file if present, otherwise the SPA shell so
        React Router handles client-side navigation."""
        if spa_path:
            candidate = SPA_DIST / spa_path
            if candidate.is_file():
                return FileResponse(str(candidate))
        return FileResponse(str(SPA_DIST / "index.html"))
