"""User settings endpoint: contract shape, validation, session facts (HTTP)."""
from __future__ import annotations
import pytest
from fastapi.testclient import TestClient

# Every key here is read by something real: font_size is applied to the document
# root, the chat keys drive ChatPage, the notification keys gate the toast
# listener, and period_reminders is honoured server-side by the bell scheduler.
EXPECTED_KEYS = {
    "theme",
    "font_size",
    "notifications",
    "stream_responses",
    "show_tool_calls",
    "send_on_enter",
    "sound_alerts",
    "period_reminders",
    "announcement_alerts",
}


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


def test_settings_expose_only_wired_preferences(client):
    """Guards against re-introducing a preference nothing consumes: the removed
    sidebar_open / voice_enabled / speech_lang / speak_replies fields were
    switches the UI saved but no code ever read."""
    s = client.get("/api/auth/settings").json()
    assert set(s) == EXPECTED_KEYS


def test_settings_roundtrip(client):
    r = client.put(
        "/api/auth/settings",
        json={"font_size": 19, "send_on_enter": False, "sound_alerts": False},
    )
    assert r.status_code == 200 and r.json()["ok"] is True
    s = client.get("/api/auth/settings").json()
    assert s["font_size"] == 19
    assert s["send_on_enter"] is False
    assert s["sound_alerts"] is False
    client.put(
        "/api/auth/settings",
        json={"font_size": 15, "send_on_enter": True, "sound_alerts": True},
    )


def test_font_size_bounds_match_the_slider(client):
    assert client.put("/api/auth/settings", json={"font_size": 11}).status_code == 400
    assert client.put("/api/auth/settings", json={"font_size": 25}).status_code == 400
    # The full 12-24 range the Appearance slider offers must be accepted.
    assert client.put("/api/auth/settings", json={"font_size": 12}).status_code == 200
    assert client.put("/api/auth/settings", json={"font_size": 24}).status_code == 200
    client.put("/api/auth/settings", json={"font_size": 15})


def test_me_exposes_session_facts(client):
    """The Settings account card reads these. last_login is stamped during login
    itself, so it marks the start of the current session."""
    me = client.get("/api/auth/me").json()
    assert me["session_minutes"] > 0
    assert me["last_login"]


def test_settings_requires_auth():
    from app.main import app
    c = TestClient(app, follow_redirects=False)
    assert c.get("/api/auth/settings").status_code in (401, 403)
