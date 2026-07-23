"""Tests for emergency follow-up (staff alert + audit log)."""
from __future__ import annotations
from sqlalchemy import select
from app.models.db_models import User, StaffMessage, CommandLog
from app.models.enums import EventType
from app.services import proactive


def test_emergency_followup_alerts_all_staff_and_logs(seeded_db):
    active = len(seeded_db.scalars(select(User).where(User.is_active == True)).all()) # noqa: E712
    res = proactive.emergency_followup(seeded_db, message="Fire drill - evacuate")
    assert res["ran"] is True
    assert res["notified"] == active
    msgs = seeded_db.scalars(select(StaffMessage)).all()
    assert len(msgs) >= active
    assert any("EMERGENCY" in m.body for m in msgs)
    log = seeded_db.scalar(select(CommandLog).where(CommandLog.interpreted_tool == EventType.EMERGENCY.value))
    assert log is not None


def test_emergency_followup_notify_false(seeded_db):
    res = proactive.emergency_followup(seeded_db, notify=False)
    assert res["ran"] is True
    assert res["notified"] == 0

