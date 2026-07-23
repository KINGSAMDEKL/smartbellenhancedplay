"""Tests for the per-user notification channel + period-reminder gating.

Covers the Step-3 additions: notifier.notify_user / notify_all_users
(prune-and-continue), the push_user_notification / push_broadcast_notification
sync wrappers, and the bell_scheduler period-reminder fire-time gating by the
user's ``period_reminders`` preference. Model-free, no live server.
"""
from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import select

from app.services import notifier
from app.models.db_models import User, UserSettings


@pytest.fixture(autouse=True)
def _user_conn_state():
    """Snapshot/restore the per-user registry + loop around every test."""
    saved = {k: list(v) for k, v in notifier.user_connections.items()}
    saved_loop = notifier._loop
    notifier.user_connections.clear()
    notifier._loop = None
    try:
        yield
    finally:
        notifier.user_connections.clear()
        for k, v in saved.items():
            notifier.user_connections[k] = v
        notifier._loop = saved_loop


class FakeWS:
    def __init__(self, fail: bool = False):
        self.fail = fail
        self.received: list[dict] = []

    async def send_json(self, payload: dict) -> None:
        if self.fail:
            raise RuntimeError("boom")
        self.received.append(payload)


# ── async senders ───────────────────────────────────────────────
def test_notify_user_delivers_to_that_users_connections():
    ws1, ws2 = FakeWS(), FakeWS()
    notifier.register_user(7, ws1)
    notifier.register_user(7, ws2)
    notifier.register_user(8, FakeWS())  # different user, should not receive
    asyncio.run(notifier.notify_user(7, {"type": "notification", "message": "hi"}))
    assert ws1.received and ws2.received
    assert ws1.received[0]["message"] == "hi"


def test_notify_user_prunes_dead_connections():
    good, bad = FakeWS(), FakeWS(fail=True)
    notifier.register_user(7, good)
    notifier.register_user(7, bad)
    asyncio.run(notifier.notify_user(7, {"type": "notification", "message": "x"}))
    assert good.received
    assert bad not in notifier.user_connections[7]   # pruned
    assert good in notifier.user_connections[7]


def test_notify_user_empty_is_safe():
    asyncio.run(notifier.notify_user(999, {"type": "notification"}))  # no error


def test_notify_all_users_broadcasts():
    a, b = FakeWS(), FakeWS()
    notifier.register_user(1, a)
    notifier.register_user(2, b)
    asyncio.run(notifier.notify_all_users({"type": "notification", "message": "all"}))
    assert a.received and b.received


# ── sync wrappers never raise without a bound loop ──────────────
def test_push_user_notification_without_loop_returns_false():
    assert notifier.push_user_notification(5, "hello") is False


def test_push_broadcast_notification_without_loop_returns_false():
    assert notifier.push_broadcast_notification("everyone") is False


# ── period-reminder fire-time gating ────────────────────────────
class _SettingsStub:
    def __init__(self, period_reminders):
        self.period_reminders = period_reminders


class _FakeDB:
    def __init__(self, settings_row):
        self._row = settings_row
    def get(self, model, key):
        return self._row
    def close(self):
        pass


def _patch_reminder(monkeypatch, settings_row):
    import app.db.session as dbs
    pushed = []
    monkeypatch.setattr(dbs, "session_scope", lambda: _FakeDB(settings_row))
    monkeypatch.setattr(notifier, "push_user_notification",
                        lambda uid, msg, kind="info": pushed.append((uid, msg, kind)))
    return pushed


def test_period_reminder_skipped_when_opted_out(monkeypatch):
    from app.services import bell_scheduler
    pushed = _patch_reminder(monkeypatch, _SettingsStub(False))
    bell_scheduler._send_period_reminder(4, "Reminder: Maths P3")
    assert pushed == []


def test_period_reminder_sent_when_enabled(monkeypatch):
    from app.services import bell_scheduler
    pushed = _patch_reminder(monkeypatch, _SettingsStub(True))
    bell_scheduler._send_period_reminder(4, "Reminder: Maths P3")
    assert pushed == [(4, "Reminder: Maths P3", "reminder")]


def test_period_reminder_default_enabled_when_no_settings_row(monkeypatch):
    from app.services import bell_scheduler
    pushed = _patch_reminder(monkeypatch, None)   # no UserSettings row
    bell_scheduler._send_period_reminder(9, "Reminder: Bio P5")
    assert pushed == [(9, "Reminder: Bio P5", "reminder")]
