"""Admin messaging-settings: masked secrets, DB persistence, MQTT mask (HTTP)."""
from __future__ import annotations
import pytest
from fastapi.testclient import TestClient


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

