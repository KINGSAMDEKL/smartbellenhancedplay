"""Tests for the Emergency Override state machine + local-audio fallback."""
from __future__ import annotations

import time

from emergency_override.config import EmergencyConfig
from emergency_override.service import EmergencyOverride, State


def _cfg(**over) -> EmergencyConfig:
    base = dict(base_url="http://127.0.0.1:9", button_gpio=26, active_low=True,
                bounce_s=0.05, cooldown_s=0.15,
                message="EMERGENCY", mode="simulate", sounds_dir=None)
    base.update(over)
    return EmergencyConfig(**base)


def _svc(monkeypatch, post_ok: bool):
    svc = EmergencyOverride(_cfg())
    calls = {"local": []}
    monkeypatch.setattr(svc, "_post", lambda path, body: post_ok)
    monkeypatch.setattr(svc, "_local_alarm", lambda on: calls["local"].append(on))
    return svc, calls


def test_activate_uses_backend_when_reachable(monkeypatch):
    svc, calls = _svc(monkeypatch, post_ok=True)
    svc.activate()
    assert svc.state == State.ACTIVE
    assert calls["local"] == []          # backend handled it; no local fallback


def test_activate_falls_back_to_local_when_backend_down(monkeypatch):
    svc, calls = _svc(monkeypatch, post_ok=False)
    svc.activate()
    assert svc.state == State.ACTIVE
    assert calls["local"] == [True]      # rang the alarm locally


def test_clear_enters_cooldown_then_returns_to_idle(monkeypatch):
    svc, calls = _svc(monkeypatch, post_ok=True)
    svc.activate()
    svc.clear()
    assert svc.state == State.COOLDOWN
    time.sleep(_cfg().cooldown_s + 0.2)  # wait out the cooldown timer
    assert svc.state == State.IDLE


def test_activate_ignored_during_cooldown(monkeypatch):
    svc, _ = _svc(monkeypatch, post_ok=True)
    svc.activate()
    svc.clear()                          # → COOLDOWN
    svc.activate()                       # must be ignored
    assert svc.state == State.COOLDOWN


def test_double_activate_is_idempotent(monkeypatch):
    svc, calls = _svc(monkeypatch, post_ok=False)
    svc.activate()
    svc.activate()                       # already ACTIVE → no second alarm
    assert svc.state == State.ACTIVE
    assert calls["local"] == [True]


def test_toggle_activates_then_clears(monkeypatch):
    svc, _ = _svc(monkeypatch, post_ok=True)
    svc.toggle()
    assert svc.state == State.ACTIVE
    svc.toggle()
    assert svc.state == State.COOLDOWN
