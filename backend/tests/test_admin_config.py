"""Admin messaging-settings: masked secrets, DB persistence, MQTT mask (HTTP)."""
from __future__ import annotations
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select


@pytest.fixture
def client():
   from app.main import app
   from app.seed import seed
   try:
       seed()
   except Exception:
       pass
   c = TestClient(app, follow_redirects=False)
   r = c.post("/api/auth/login", json={"identifier": "admin", "password": "smartbell123"})
   assert r.status_code == 200, r.text
   return c


def test_messaging_settings_masks_and_persists(client):
   r = client.put("/api/admin/messaging-settings", json={"TELEGRAM_BOT_TOKEN": "111:SUPERSECRET", "SMS_BACKEND": "http"})
   assert r.status_code == 200 and r.json()["ok"] is True
   g = client.get("/api/admin/messaging-settings").json()
   assert g["SMS_BACKEND"] == "http"
   assert g["TELEGRAM_BOT_TOKEN"].startswith("****")
   assert "SUPERSECRET" not in g["TELEGRAM_BOT_TOKEN"]
   assert g["has_TELEGRAM_BOT_TOKEN"] is True


def test_masked_resave_does_not_clobber_secret(client):
   client.put("/api/admin/messaging-settings", json={"TELEGRAM_BOT_TOKEN": "222:KEEPME"})
   masked = client.get("/api/admin/messaging-settings").json()["TELEGRAM_BOT_TOKEN"]
   client.put("/api/admin/messaging-settings", json={"TELEGRAM_BOT_TOKEN": masked})
   from app.core.config import settings
   assert settings.TELEGRAM_BOT_TOKEN == "222:KEEPME"


def test_system_settings_masks_mqtt_password(client):
   from app.core.config import settings
   settings.MQTT_PASSWORD = "topsecretpw"
   s = client.get("/api/admin/system-settings").json()
   assert s["mqtt"]["MQTT_PASSWORD"] == "****"
   assert s["mqtt"].get("has_MQTT_PASSWORD") is True


def test_messaging_settings_requires_admin():
   from app.main import app
   c = TestClient(app, follow_redirects=False)
   r = c.get("/api/admin/messaging-settings")
   assert r.status_code in (401, 403)



def test_telegram_links_add_list_unlink(client):
    r = client.post("/api/admin/telegram-links", json={"username": "mussa", "chat_id": "555111"})
    assert r.status_code == 200 and r.json()["ok"] is True
    lst = client.get("/api/admin/telegram-links").json()
    assert any(x["username"] == "mussa" and x["chat_id"] == "555111" for x in lst)
    uid = [x["id"] for x in lst if x["username"] == "mussa"][0]
    d = client.delete("/api/admin/telegram-links/" + str(uid))
    assert d.status_code == 200 and d.json()["ok"] is True
    lst2 = client.get("/api/admin/telegram-links").json()
    assert not any(x["username"] == "mussa" for x in lst2)


def test_health_reports_live_connections(client):
    h = client.get("/api/admin/health").json()
    assert "connections" in h and "bell_monitors" in h["connections"]


def test_system_settings_persists_agent_keys_to_app_settings(client):
    """AGENT_MODE/LLM_STREAM/MODEL_DRIVEN_CONFIRM live in BOTH .env and the
    app_settings table (apply_overrides replays the table at boot). A PUT to
    /system-settings must mirror into the table, or a stale DB row silently
    reverts the admin's choice on the next restart."""
    from pathlib import Path
    from app.core.config import settings as _settings
    from app.db.session import SessionLocal
    from app.models.db_models import AppSetting

    env_path = Path(_settings.model_config.get("env_file", ".env"))
    if not env_path.exists():
        env_path = Path(__file__).resolve().parent.parent / ".env"
    backup = env_path.read_text() if env_path.exists() else None
    try:
        r = client.put(
            "/api/admin/system-settings",
            json={"AGENT_MODE": "frontier", "LLM_STREAM": "true", "MODEL_DRIVEN_CONFIRM": True},
        )
        assert r.status_code == 200 and r.json()["ok"] is True, r.text

        db = SessionLocal()
        try:
            stored = {row.key: row.value for row in db.scalars(select(AppSetting)).all()}
        finally:
            db.close()
        assert stored.get("AGENT_MODE") == "frontier"
        assert stored.get("LLM_STREAM") == "true"
        assert stored.get("MODEL_DRIVEN_CONFIRM") == "true"
        # Live config applied too
        assert getattr(_settings, "AGENT_MODE") == "frontier"
    finally:
        if backup is None:
            env_path.unlink(missing_ok=True)
        else:
            env_path.write_text(backup)

