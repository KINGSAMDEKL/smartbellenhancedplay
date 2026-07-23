"""DB-backed runtime settings that override .env for a curated allowlist.

Values live in the app_settings table and are applied onto the live settings
object at boot (apply_overrides) and whenever an admin saves. Secret values are
never returned raw by the API - use mask() for display."""
from __future__ import annotations
import logging
from sqlalchemy import select
from app.core.config import settings
from app.models.db_models import AppSetting

log = logging.getLogger("app_settings")

# key -> type: str | bool | int | secret (secret is a masked str)
ALLOWED = {
    "SMS_BACKEND": "str",
    "SMS_GATEWAY_URL": "str",
    "SMS_API_KEY": "secret",
    "SMS_SENDER_ID": "str",
    "TELEGRAM_ENABLED": "bool",
    "TELEGRAM_BOT_TOKEN": "secret",
    "TELEGRAM_ADMIN_CHAT_IDS": "str",
    "TELEGRAM_REQUIRE_APPROVAL": "bool",
    "TELEGRAM_PROXY": "str",
    "TELEGRAM_PROXIES": "str",
 "TELEGRAM_API_BASE": "str",
    "PROACTIVE_ENABLED": "bool",
    "ESCALATION_LEAD_MINUTES": "int",
 "AGENT_MODE": "str",
 "LLM_STREAM": "str",
 "MODEL_DRIVEN_CONFIRM": "bool",
}
SECRET_KEYS = {k for k, t in ALLOWED.items() if t == "secret"}


def mask(value):
    if not value:
        return ""
    v = str(value)
    return "****" + v[-4:] if len(v) > 4 else "****"


def _coerce(key, raw):
    t = ALLOWED.get(key, "str")
    if t == "bool":
        return str(raw).strip().lower() in ("1", "true", "yes", "on")
    if t == "int":
        try:
            return int(raw)
        except Exception:
            return getattr(settings, key, 0)
    return raw


def apply_overrides(db):
    """Apply every stored AppSetting onto the live settings object (typed)."""
    try:
        rows = db.scalars(select(AppSetting)).all()
    except Exception as exc:
        log.warning("app_settings load skipped: %s", exc)
        return
    for row in rows:
        if row.key not in ALLOWED:
            continue
        try:
            setattr(settings, row.key, _coerce(row.key, row.value))
        except Exception:
            pass



def get_public(db):
    """Effective values for the admin UI. Secrets masked + has_<key> boolean."""
    out = {}
    stored = {r.key: r.value for r in db.scalars(select(AppSetting)).all()}
    for key, t in ALLOWED.items():
        cur = getattr(settings, key, None)
        if t == "secret":
            raw = stored.get(key, cur or "")
            out[key] = mask(raw)
            out["has_" + key] = bool(raw)
        else:
            out[key] = cur
    return out


def set_many(db, updates, user_id=None):
    """Upsert {key: value}. For secrets, empty/masked value is IGNORED (keeps the
    existing secret). Applies live. Returns the list of changed keys."""
    changed = []
    for key, value in updates.items():
        if key not in ALLOWED:
            continue
        is_secret = ALLOWED[key] == "secret"
        if is_secret and (value is None or str(value).strip() == "" or str(value).startswith("****")):
            continue
        row = db.get(AppSetting, key)
        sval = "true" if value is True else ("false" if value is False else str(value))
        if row is None:
            row = AppSetting(key=key, value=sval, is_secret=is_secret, updated_by=user_id)
            db.add(row)
        else:
            row.value = sval
            row.is_secret = is_secret
            row.updated_by = user_id
        try:
            setattr(settings, key, _coerce(key, sval))
        except Exception:
            pass
        changed.append(key)
    db.commit()
    return changed

