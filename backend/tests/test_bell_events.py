# Tests for bell/day-structure events: late_start, cancel_assembly shift, revert.
from __future__ import annotations
from datetime import date
import pytest
from sqlalchemy import select
from app.models.db_models import ActiveBellQueue, ScheduleOverride, User
from app.models.enums import EventType, OverrideStatus, Role
from app.services import pending_actions, timetable_ops, week_generator
from app.services.agent import execute_tool
CONV = "c-bellevt"


@pytest.fixture
def active_db(seeded_db):
    week_generator.generate_active_week(seeded_db, force=True)
    week_generator.generate_next_week(seeded_db, force=True)
    pending_actions._reset()
    return seeded_db


def _academic(db):
    return db.scalar(select(User).where(User.role == Role.ACADEMIC_MASTER))


def _bell(db, label, weekday=0):
    ws = week_generator.get_week_start()
    return db.scalar(select(ActiveBellQueue).where(ActiveBellQueue.week_start_date == ws, ActiveBellQueue.weekday == weekday, ActiveBellQueue.label.ilike("%" + label + "%")))


def test_late_start_shifts_first_active_to_time(active_db):
    academic = _academic(active_db)
    res = timetable_ops.late_start_day(active_db, academic, "09:00", weekday=0, reason="Staff meeting")
    assert res["success"] is True
    assert _bell(active_db, "Assembly").actual_start.strftime("%H:%M") == "09:00"
    assert _bell(active_db, "Period 1").actual_start.strftime("%H:%M") == "09:30"
    ov = active_db.scalar(select(ScheduleOverride).where(ScheduleOverride.event_type == EventType.LATE_START, ScheduleOverride.status == OverrideStatus.APPLIED))
    assert ov is not None and ov.class_id is None and ov.delta_minutes == 90


def test_late_start_rejects_earlier_time(active_db):
    academic = _academic(active_db)
    res = timetable_ops.late_start_day(active_db, academic, "07:00", weekday=0)
    assert res["success"] is False


def test_cancel_assembly_keep_silences_without_shift(active_db):
    academic = _academic(active_db)
    p1_before = _bell(active_db, "Period 1").actual_start
    res = timetable_ops.cancel_bell_event(active_db, academic, "Assembly", shift="keep", weekday=0)
    assert res["success"] is True and res["shift"] == "keep"
    assert _bell(active_db, "Assembly").is_active is False
    assert _bell(active_db, "Period 1").actual_start == p1_before
    ov = active_db.scalar(select(ScheduleOverride).where(ScheduleOverride.event_type == EventType.CANCEL_EVENT))
    assert ov is not None and ov.delta_minutes == 0


def test_cancel_assembly_compress_pulls_earlier(active_db):
    academic = _academic(active_db)
    res = timetable_ops.cancel_bell_event(active_db, academic, "Assembly", shift="compress", weekday=0)
    assert res["success"] is True and res["shift"] == "compress"
    assert _bell(active_db, "Assembly").is_active is False
    assert _bell(active_db, "Period 1").actual_start.strftime("%H:%M") == "07:30"
    ov = active_db.scalar(select(ScheduleOverride).where(ScheduleOverride.event_type == EventType.CANCEL_EVENT))
    assert ov is not None and ov.delta_minutes == -30


def test_modify_bell_writes_revertable_override(active_db):
    academic = _academic(active_db)
    res = timetable_ops.modify_bell_time(active_db, academic, "Short Break", 10, 0, "Shorten break")
    assert res["success"] is True
    ov = active_db.scalar(select(ScheduleOverride).where(ScheduleOverride.event_type == EventType.MODIFY_BELL))
    assert ov is not None and ov.class_id is None
    changes = timetable_ops.get_schedule_changes(active_db, weekday=0)
    assert any(c["type"] == "Modify Bell" for c in changes["changes"])


def test_revert_late_start_restores_times(active_db):
    academic = _academic(active_db)
    before = _bell(active_db, "Period 1").actual_start
    res = timetable_ops.late_start_day(active_db, academic, "09:00", weekday=0)
    rev = timetable_ops.revert_override(active_db, academic, override_id=res["override_id"], commit=True)
    assert rev["success"] is True and rev.get("bell_reverted") is True
    assert _bell(active_db, "Period 1").actual_start == before


def test_school_event_resolves_tomorrow():
    from datetime import timedelta
    from app.services.agent import _school_event_resolve
    err, r = _school_event_resolve({"event_type": "cancel_assembly", "day": "tomorrow", "shift": "compress"})
    assert err is None
    assert r["target_date"] == date.today() + timedelta(days=1)
    assert r["weekday"] == (date.today() + timedelta(days=1)).weekday()


def test_school_event_preview_rejects_past_date(active_db):
    from datetime import timedelta
    from app.services.agent import _h_school_event_preview
    academic = _academic(active_db)
    y = (date.today() - timedelta(days=1)).isoformat()
    res = _h_school_event_preview(active_db, academic, {"event_type": "cancel_assembly", "date": y, "shift": "keep"})
    assert res.get("success") is False
    assert "passed" in (res.get("reason") or "").lower()


def test_school_event_preview_rejects_weekend(active_db):
    from datetime import timedelta
    from app.services.agent import _h_school_event_preview
    academic = _academic(active_db)
    d = date.today()
    while d.weekday() != 5:
        d = d + timedelta(days=1)
    res = _h_school_event_preview(active_db, academic, {"event_type": "cancel_assembly", "date": d.isoformat(), "shift": "keep"})
    assert res.get("success") is False
    assert "weekend" in (res.get("reason") or "").lower()


def test_school_event_preview_tomorrow_succeeds(active_db):
    from app.services.agent import _h_school_event_preview
    academic = _academic(active_db)
    res = _h_school_event_preview(active_db, academic, {"event_type": "cancel_assembly", "day": "tomorrow", "shift": "compress", "reason": "staff meeting"})
    # tomorrow may be a weekend depending on the day this runs; accept either a
    # valid preview or the weekend guard, but never a silent blank success.
    assert res.get("preview") is True or res.get("success") is False

