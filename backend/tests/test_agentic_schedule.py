"""Tests for manage_schedule_task + agent_tasks (no live scheduler needed)."""
from __future__ import annotations
from sqlalchemy import select
from app.models.db_models import User, ScheduledAgentTask
from app.services.agent import execute_tool
from app.services import agentic_tools, agent_tasks
agentic_tools.install()
CONV = "c_sched"


def _user(db, username):
    return db.scalar(select(User).where(User.username == username))


def _mst(db, user, args):
    return execute_tool(db, user, "manage_schedule_task", dict(args), conversation_id=CONV)


def test_academic_creates_and_lists_task(seeded_db):
    academic = _user(seeded_db, "academic")
    r = _mst(seeded_db, academic, {"action": "create", "task": "gap_scan", "name": "Morning scan", "hour": 6, "minute": 30})
    assert r.get("success") is True, r
    tid = r.get("task_id")
    lst = _mst(seeded_db, academic, {"action": "list"})
    assert any(t["id"] == tid for t in lst.get("tasks", []))


def test_teacher_cannot_create_but_can_list(seeded_db):
    mussa = _user(seeded_db, "mussa")
    denied = _mst(seeded_db, mussa, {"action": "create", "task": "gap_scan"})
    assert denied.get("success") is False
    lst = _mst(seeded_db, mussa, {"action": "list"})
    assert "tasks" in lst


def test_enable_disable_delete(seeded_db):
    academic = _user(seeded_db, "academic")
    tid = _mst(seeded_db, academic, {"action": "create", "task": "escalation"}).get("task_id")
    assert _mst(seeded_db, academic, {"action": "disable", "task_id": tid}).get("success") is True
    row = seeded_db.get(ScheduledAgentTask, tid)
    assert row.enabled is False
    assert _mst(seeded_db, academic, {"action": "enable", "task_id": tid}).get("success") is True
    assert _mst(seeded_db, academic, {"action": "delete", "task_id": tid}).get("success") is True
    assert seeded_db.get(ScheduledAgentTask, tid) is None


def test_create_unknown_action_rejected(seeded_db):
    academic = _user(seeded_db, "academic")
    r = _mst(seeded_db, academic, {"action": "create", "task": "bogus"})
    assert r.get("success") is False


def test_ensure_default_tasks_creates_daily_gap_scan(seeded_db):
    agent_tasks.ensure_default_tasks(seeded_db)
    row = seeded_db.scalar(select(ScheduledAgentTask).where(ScheduledAgentTask.action == "gap_scan"))
    assert row is not None
    assert row.enabled is True

