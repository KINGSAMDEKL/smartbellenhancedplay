"""Tests for persistent memory, reminders, and history compaction."""
from __future__ import annotations
from sqlalchemy import select
from app.models.db_models import User, AgentMemory, AgentReminder
from app.services.agent import execute_tool
from app.services import agentic_tools, agent_memory
agentic_tools.install()
CONV = "c_mem"


def _user(db, username):
    return db.scalar(select(User).where(User.username == username))


def _mm(db, user, args):
    return execute_tool(db, user, "manage_memory", dict(args), conversation_id=CONV)


def test_remember_then_recall(seeded_db):
    mussa = _user(seeded_db, "mussa")
    r = _mm(seeded_db, mussa, {"action": "remember", "key": "cover pref", "value": "self study when away"})
    assert r.get("success") is True, r
    got = _mm(seeded_db, mussa, {"action": "recall", "key": "cover pref"})
    assert got.get("found") is True
    assert "self study" in got.get("value", "")


def test_recall_all_and_forget(seeded_db):
    mussa = _user(seeded_db, "mussa")
    _mm(seeded_db, mussa, {"action": "remember", "key": "room", "value": "Lab 2"})
    allm = _mm(seeded_db, mussa, {"action": "recall"})
    assert allm.get("count", 0) >= 1
    _mm(seeded_db, mussa, {"action": "forget", "key": "room"})
    gone = _mm(seeded_db, mussa, {"action": "recall", "key": "room"})
    assert gone.get("found") is False


def test_memory_is_per_user(seeded_db):
    mussa = _user(seeded_db, "mussa")
    neema = _user(seeded_db, "neema")
    _mm(seeded_db, mussa, {"action": "remember", "key": "secret", "value": "mussa-only"})
    other = _mm(seeded_db, neema, {"action": "recall", "key": "secret"})
    assert other.get("found") is False


def test_reminders_lifecycle(seeded_db):
    mussa = _user(seeded_db, "mussa")
    r = _mm(seeded_db, mussa, {"action": "remind", "text": "Assign Chemistry teacher to Form 2A"})
    assert r.get("success") is True
    rid = r.get("reminder_id")
    lst = _mm(seeded_db, mussa, {"action": "reminders"})
    assert lst.get("count", 0) >= 1
    done = _mm(seeded_db, mussa, {"action": "done", "reminder_id": rid})
    assert done.get("success") is True
    lst2 = _mm(seeded_db, mussa, {"action": "reminders"})
    assert all(it["id"] != rid for it in lst2.get("reminders", []))


def test_school_memory_rbac(seeded_db):
    mussa = _user(seeded_db, "mussa") # TEACHER
    academic = _user(seeded_db, "academic")
    denied = _mm(seeded_db, mussa, {"action": "remember", "key": "policy", "value": "x", "scope": "school"})
    assert denied.get("success") is False
    ok = _mm(seeded_db, academic, {"action": "remember", "key": "policy", "value": "no phones", "scope": "school"})
    assert ok.get("success") is True
    seen = _mm(seeded_db, mussa, {"action": "recall", "key": "policy", "scope": "school"})
    assert seen.get("found") is True


def test_compact_history_summarizes_old_turns():
    hist = [{"role": "user" if i % 2 == 0 else "assistant", "content": "msg %d" % i} for i in range(40)]
    out = agent_memory.compact_history(hist, max_msgs=14)
    assert out[0]["role"] == "system"
    assert "summary" in out[0]["content"].lower()
    assert len(out) == 15


def test_compact_history_short_is_unchanged():
    hist = [{"role": "user", "content": "hi"}]
    assert agent_memory.compact_history(hist) == hist

