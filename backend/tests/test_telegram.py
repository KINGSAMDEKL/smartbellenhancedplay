"""Telegram channel tests: approval loop, callbacks, messaging preference, emergency.
No live Telegram API - telegram._call is monkeypatched to record outbound calls."""
from __future__ import annotations
import pytest
from sqlalchemy import select
from app.core.config import settings
from app.models.db_models import User
from app.services import telegram as tg
from app.services import messaging


@pytest.fixture
def tg_on(monkeypatch):
    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", "test-token")
    monkeypatch.setattr(settings, "TELEGRAM_ENABLED", True)
    monkeypatch.setattr(settings, "TELEGRAM_ADMIN_CHAT_IDS", "111,222")
    calls = []
    def fake_call(method, payload, timeout=20.0):
        calls.append((method, payload))
        if method == "sendMessage":
            return {"message_id": len(calls)}
        return {}
    monkeypatch.setattr(tg, "_call", fake_call)
    tg._approvals.clear()
    return calls


def test_enabled_and_admin_ids(tg_on):
    assert tg.enabled() is True
    assert tg.admin_chat_ids() == ["111", "222"]



def test_approval_sends_cards_and_runs_on_approve_once(tg_on):
    ran = {"n": 0}
    def on_ok():
        ran["n"] += 1
    token = tg.request_approval(summary="do it", on_approve=on_ok)
    assert token
    sends = [c for c in tg_on if c[0] == "sendMessage"]
    assert len(sends) == 2
    kb = sends[0][1]["reply_markup"]["inline_keyboard"][0]
    assert kb[0]["callback_data"] == "ok:" + token
    tg.handle_callback({"id": "cb1", "data": "ok:" + token, "from": {"username": "boss"}})
    assert ran["n"] == 1
    tg.handle_callback({"id": "cb2", "data": "ok:" + token, "from": {"username": "boss"}})
    assert ran["n"] == 1


def test_reject_does_not_run(tg_on):
    ran = {"n": 0}
    token = tg.request_approval(summary="x", on_approve=lambda: ran.__setitem__("n", ran["n"] + 1))
    tg.handle_callback({"id": "c", "data": "no:" + token, "from": {"id": 5}})
    assert ran["n"] == 0


def test_approval_needs_admins(monkeypatch):
    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", "t")
    monkeypatch.setattr(settings, "TELEGRAM_ENABLED", True)
    monkeypatch.setattr(settings, "TELEGRAM_ADMIN_CHAT_IDS", "")
    assert tg.request_approval(summary="x", on_approve=lambda: None) is None



def test_messaging_prefers_telegram(seeded_db, tg_on):
    u = seeded_db.scalar(select(User).where(User.username == "mussa"))
    u.telegram_chat_id = "999"
    seeded_db.commit()
    res = messaging.send_staff_message(seeded_db, body="hi there", to_user=u)
    assert res["success"] and res["channel"] == "telegram"
    sends = [c for c in tg_on if c[0] == "sendMessage"]
    assert any(c[1].get("chat_id") == "999" for c in sends)


def test_emergency_broadcasts_to_telegram(seeded_db, tg_on):
    users = seeded_db.scalars(select(User).where(User.is_active == True)).all()
    users[0].telegram_chat_id = "501"
    users[1].telegram_chat_id = "502"
    seeded_db.commit()
    from app.services import proactive
    proactive.emergency_followup(seeded_db, message="fire drill", notify=False)
    sends = [c for c in tg_on if c[0] == "sendMessage"]
    chat_ids = {c[1].get("chat_id") for c in sends}
    assert "501" in chat_ids and "502" in chat_ids
    assert "111" in chat_ids and "222" in chat_ids
    admin_msgs = [c for c in sends if c[1].get("chat_id") in ("111", "222")]
    assert all("reply_markup" in c[1] for c in admin_msgs)

