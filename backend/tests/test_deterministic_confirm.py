"""Tests for the deterministic-confirm + live-clock work items (B, C).

These cover the changes that let a small model commit a previewed write when the
user simply says "yes" (work item C) and that expose the latest-pending lookup
used to drive it. They run deterministically and WITHOUT a live model: the
deterministic-confirm path in ``run_agent`` returns before any model call, and
the pending-store helpers are model-free.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import select

from app.models.db_models import ActiveWeekTimetable, SchoolClass, User
from app.models.enums import PeriodStatus
from app.services import agent, pending_actions, timetable_ops, validation_service, week_generator
from app.services.agent import _is_affirmative, execute_tool, run_agent

CONV = "conv-det"


class _FixedToday:
    def __init__(self, d: date) -> None:
        self._d = d

    def today(self) -> date:
        return self._d


@contextmanager
def _simulate_today(d: date):
    targets = (agent, validation_service, timetable_ops)
    originals = [m.date for m in targets]
    fixed = _FixedToday(d)
    for m in targets:
        m.date = fixed
    try:
        yield
    finally:
        for m, orig in zip(targets, originals):
            m.date = orig


def _real_monday() -> date:
    return week_generator.get_week_start()


@pytest.fixture
def active_db(seeded_db):
    week_generator.generate_active_week(seeded_db, force=True)
    week_generator.generate_next_week(seeded_db, force=True)
    pending_actions._reset()
    return seeded_db


def _user(db, username: str) -> User:
    return db.scalar(select(User).where(User.username == username))


# ── _is_affirmative ───────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "msg",
    ["yes", "Yes", "yeah", "YEP", "ok", "okay", "confirm", "proceed",
     "go ahead", "do it", "yes please", "  yes!  ", "ndiyo", "sawa",
     "yeah just do it", "yeah proceed", "ok do it please", "go ahead and do it"],
)
def test_affirmative_matches_clear_confirmations(msg):
    assert _is_affirmative(msg) is True


@pytest.mark.parametrize(
    "msg",
    ["", "no", "not now", "yes but first show me Form 2C", "no not that",
     "cancel period 3", "what is happening now?", "maybe later", "yesterday",
     "show me the timetable", "who teaches maths"],
)
def test_affirmative_rejects_non_confirmations(msg):
    assert _is_affirmative(msg) is False


# ── pending_actions.latest / has_pending ───────────────────────────────────────
def test_latest_returns_most_recent_consumable():
    pending_actions._reset()
    base = datetime(2026, 6, 8, 9, 0, 0)
    first = pending_actions.create(CONV, "modify_period", {"a": 1}, "first", now=base)
    second = pending_actions.create(
        CONV, "modify_period", {"a": 2}, "second", now=base + timedelta(seconds=10)
    )
    assert pending_actions.has_pending(CONV, now=base + timedelta(seconds=20)) is True
    latest = pending_actions.latest(CONV, now=base + timedelta(seconds=20))
    assert latest is not None and latest.pending_id == second
    assert latest.pending_id != first


def test_latest_none_when_empty_or_expired():
    pending_actions._reset()
    base = datetime(2026, 6, 8, 9, 0, 0)
    assert pending_actions.latest("nobody") is None
    assert pending_actions.has_pending("nobody") is False
    pending_actions.create(CONV, "modify_period", {"a": 1}, "s", now=base)
    far = base + timedelta(days=3650)
    assert pending_actions.latest(CONV, now=far) is None
    assert pending_actions.has_pending(CONV, now=far) is False


# ── confirm_action defaults to the latest pending action ────────────────────────
def test_confirm_action_without_pending_id_commits_latest(active_db):
    """A confirm_action with no pending_id commits the most recent preview (R6.8 + C)."""
    pending_actions._reset()
    academic = _user(active_db, "academic")
    with _simulate_today(_real_monday()):
        preview = execute_tool(
            active_db, academic, "modify_period",
            {"action": "cancel", "class_name": "Form 1A", "period": 5, "day": "tue"},
            conversation_id=CONV,
        )
        assert preview.get("status") == "needs_confirmation", preview
        # No pending_id supplied — handler should default to the latest.
        commit = execute_tool(
            active_db, academic, "confirm_action", {}, conversation_id=CONV,
        )
    assert commit.get("success") is True, commit


def test_confirm_action_without_pending_id_and_no_pending_is_safe(active_db):
    pending_actions._reset()
    academic = _user(active_db, "academic")
    result = execute_tool(active_db, academic, "confirm_action", {}, conversation_id=CONV)
    assert result.get("error") == "no_pending_action"


# ── run_agent deterministic confirm path ────────────────────────────────────────
@pytest.mark.asyncio
async def test_run_agent_yes_commits_pending_without_model(active_db, monkeypatch):
    """When a preview is pending and the user says 'yes', run_agent commits it
    directly — without ever calling the model."""
    pending_actions._reset()
    academic = _user(active_db, "academic")

    # Guard: the model must NOT be called on the deterministic-confirm path.
    async def _boom(*a, **k):  # pragma: no cover - should never run
        raise AssertionError("model should not be called on the deterministic confirm path")

    monkeypatch.setattr(agent, "_call_llm", _boom)

    with _simulate_today(_real_monday()):
        preview = execute_tool(
            active_db, academic, "modify_period",
            {"action": "cancel", "class_name": "Form 1A", "period": 6, "day": "tue"},
            conversation_id=CONV,
        )
        assert preview.get("status") == "needs_confirmation", preview

        events = []
        async for ev in run_agent(active_db, academic, "yes", conversation_id=CONV):
            events.append(ev)

    types = [e.type for e in events]
    assert "tool_call" in types
    confirm_calls = [e for e in events if e.type == "tool_call" and e.tool_name == "confirm_action"]
    assert confirm_calls, types
    results = [e.tool_result for e in events if e.type == "tool_result"]
    assert any(r.get("success") is True for r in results), results
    assert types[-1] == "done"


# ── confirm_action (bare "yes") commits ALL pending previews ───────────────────
def test_confirm_action_commits_all_pending(active_db):
    """A bare confirm (no pending_id) commits EVERY pending preview for the chat.

    This locks in the bulk-change fix: when the model emits a multi-class request
    as several separate previews, saying 'yes' must apply them all — not just the
    most recent one (the original bug applied only the last)."""
    pending_actions._reset()
    academic = _user(active_db, "academic")
    with _simulate_today(_real_monday()):
        p1 = execute_tool(
            active_db, academic, "modify_period",
            {"action": "cancel", "class_name": "Form 1A", "period": 5, "day": "tue",
             "reason": "Seminar"},
            conversation_id=CONV,
        )
        p2 = execute_tool(
            active_db, academic, "modify_period",
            {"action": "cancel", "class_name": "Form 1B", "period": 5, "day": "tue",
             "reason": "Seminar"},
            conversation_id=CONV,
        )
        assert p1.get("status") == "needs_confirmation", p1
        assert p2.get("status") == "needs_confirmation", p2
        # Two distinct previews are pending for this conversation.
        assert len(pending_actions.all_pending(CONV)) == 2

        commit = execute_tool(active_db, academic, "confirm_action", {}, conversation_id=CONV)

    # Both pendings were consumed and committed (not just the latest).
    assert commit.get("total") == 2, commit
    assert commit.get("applied") == 2, commit
    assert pending_actions.all_pending(CONV) == []


@pytest.mark.asyncio
async def test_run_agent_yes_routes_through_model_when_flag_on(active_db, monkeypatch):
    # With MODEL_DRIVEN_CONFIRM on, run_agent does NOT short-circuit; the model is
    # called and it calls confirm_action to commit. RBAC/commit stay deterministic.
    pending_actions._reset()
    monkeypatch.setattr(agent.settings, "MODEL_DRIVEN_CONFIRM", True)
    academic = _user(active_db, "academic")
    calls = {"n": 0}
    async def _fake_llm(messages, use_tools=True):
        calls["n"] += 1
        if calls["n"] == 1:
            return {"choices": [{"message": {"content": "", "tool_calls": [{"id": "c1", "function": {"name": "confirm_action", "arguments": "{}"}}]}}]}
        return {"choices": [{"message": {"content": "Done — applied."}}]}
    monkeypatch.setattr(agent, "_call_llm", _fake_llm)
    with _simulate_today(_real_monday()):
        preview = execute_tool(active_db, academic, "modify_period", {"action": "cancel", "class_name": "Form 1A", "period": 7, "day": "tue"}, conversation_id=CONV)
        assert preview.get("status") == "needs_confirmation", preview
        events = []
        async for ev in run_agent(active_db, academic, "yes", conversation_id=CONV):
            events.append(ev)
    assert calls["n"] >= 1, "model MUST be called in model-driven mode"
    confirm_calls = [e for e in events if e.type == "tool_call" and e.tool_name == "confirm_action"]
    assert confirm_calls, [e.type for e in events]
    results = [e.tool_result for e in events if e.type == "tool_result"]
    assert any(r.get("success") is True for r in results), results


def test_continue_and_carry_on_are_affirmative():
    assert _is_affirmative("continue") is True
    assert _is_affirmative("yeah go ahead") is True
    assert _is_affirmative("carry on") is True


@pytest.mark.asyncio
async def test_model_driven_pending_awareness_surfaced(active_db, monkeypatch):
    """Pure-agentic confirm: with a preview pending in model-driven mode, run_agent
    surfaces it to the model (a PENDING CONFIRMATION note + confirm_action pre-loaded
    in the advertised tools) so the model commits itself - no deterministic auto-commit."""
    pending_actions._reset()
    monkeypatch.setattr(agent.settings, "MODEL_DRIVEN_CONFIRM", True)
    academic = _user(active_db, "academic")
    seen = {}
    calls = {"n": 0}
    async def _capture(messages, use_tools=True):
        calls["n"] += 1
        if calls["n"] == 1:
            seen["messages"] = list(messages)
            seen["tools"] = agent._active_tools_var.get()
            return {"choices": [{"message": {"content": "", "tool_calls": [{"id": "c1", "function": {"name": "confirm_action", "arguments": "{}"}}]}}]}
        return {"choices": [{"message": {"content": "Done, applied."}}]}
    monkeypatch.setattr(agent, "_call_llm", _capture)
    with _simulate_today(_real_monday()):
        preview = execute_tool(
            active_db, academic, "modify_period",
            {"action": "cancel", "class_name": "Form 1A", "period": 4, "day": "tue"},
            conversation_id=CONV,
        )
        assert preview.get("status") == "needs_confirmation", preview
        events = []
        async for ev in run_agent(active_db, academic, "continue", conversation_id=CONV):
            events.append(ev)
    joined = " ".join(m.get("content", "") for m in seen.get("messages", []))
    assert "PENDING CONFIRMATION" in joined, joined[:200]
    tool_names = [t.get("function", {}).get("name") for t in (seen.get("tools") or [])]
    assert "confirm_action" in tool_names, tool_names
    results = [e.tool_result for e in events if e.type == "tool_result"]
    assert any(r.get("success") is True for r in results), results
