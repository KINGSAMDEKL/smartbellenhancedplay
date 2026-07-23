"""Tests for the notify_staff agentic tool (simulate SMS backend, no live model)."""
from __future__ import annotations
from sqlalchemy import select
from app.models.db_models import User, StaffMessage
from app.models.enums import Role
from app.services.agent import execute_tool
from app.services import agentic_tools
agentic_tools.install()
CONV = "c_notify"


def _user(db, username):
    return db.scalar(select(User).where(User.username == username))


def _pc(db, user, tool, args):
    pv = execute_tool(db, user, tool, dict(args), conversation_id=CONV)
    assert pv.get("status") == "needs_confirmation", pv
    return execute_tool(db, user, "confirm_action", {"pending_id": pv["pending_id"]}, conversation_id=CONV)


def test_academic_messages_a_named_teacher(seeded_db):
    academic = _user(seeded_db, "academic")
    commit = _pc(seeded_db, academic, "notify_staff", {"to": "Baraka", "message": "Please cover Form 2C period 3 tomorrow."})
    assert commit.get("success") is True, commit
    row = seeded_db.scalar(select(StaffMessage).order_by(StaffMessage.id.desc()))
    assert row is not None
    assert row.status in ("simulated", "sent")
    assert "cover" in row.body.lower()


def test_plain_teacher_cannot_message_staff(seeded_db):
    mussa = _user(seeded_db, "mussa") # TEACHER rank 1
    res = execute_tool(seeded_db, mussa, "notify_staff", {"to": "Baraka", "message": "hi"}, conversation_id=CONV)
    assert res.get("success") is False
    assert res.get("status") != "needs_confirmation"



def test_class_teacher_can_message_single(seeded_db):
    neema = _user(seeded_db, "neema") # CLASS_TEACHER rank 2
    commit = _pc(seeded_db, neema, "notify_staff", {"to": "Mussa", "message": "Staff meeting at 4pm."})
    assert commit.get("success") is True, commit


def test_broadcast_requires_academic(seeded_db):
    neema = _user(seeded_db, "neema") # CLASS_TEACHER cannot broadcast
    res = execute_tool(seeded_db, neema, "notify_staff", {"to": "all", "message": "x"}, conversation_id=CONV)
    assert res.get("success") is False


def test_academic_broadcast_sends_to_many(seeded_db):
    academic = _user(seeded_db, "academic")
    before = len(seeded_db.scalars(select(StaffMessage)).all())
    commit = _pc(seeded_db, academic, "notify_staff", {"to": "all", "message": "Early closure today at 1pm."})
    assert commit.get("success") is True, commit
    assert commit.get("sent", 0) >= 2
    after = len(seeded_db.scalars(select(StaffMessage)).all())
    assert after - before >= 2


def test_missing_message_is_structured_error(seeded_db):
    academic = _user(seeded_db, "academic")
    res = execute_tool(seeded_db, academic, "notify_staff", {"to": "Baraka"}, conversation_id=CONV)
    assert res.get("error") == "missing_parameter"
    assert "message" in res.get("missing", [])

