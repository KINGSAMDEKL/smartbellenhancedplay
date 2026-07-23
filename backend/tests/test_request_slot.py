"""Regression tests for the free-slot autonomy change to request_slot."""
from __future__ import annotations
from datetime import date
import pytest
from sqlalchemy import select
from app.models.db_models import ActiveWeekTimetable, SchoolClass, Subject, TeachingAssignment, User
from app.models.enums import PeriodStatus, Role
from app.services import timetable_ops, week_generator


@pytest.fixture
def active_db(seeded_db):
    week_generator.generate_active_week(seeded_db, force=True)
    week_generator.generate_next_week(seeded_db, force=True)
    return seeded_db


def _teacher_class_and_slots(db, username, subject_code):
    """Find (teacher, class, free_row, occupied_row_by_other) for a real assignment."""
    t = db.scalar(select(User).where(User.username == username))
    subj = db.scalar(select(Subject).where(Subject.code == subject_code))
    ta = db.scalar(select(TeachingAssignment).where(TeachingAssignment.teacher_id == t.id, TeachingAssignment.subject_id == subj.id))
    sc = db.get(SchoolClass, ta.class_id)
    monday = week_generator.get_week_start()
    rows = db.scalars(select(ActiveWeekTimetable).where(ActiveWeekTimetable.week_start_date == monday, ActiveWeekTimetable.class_id == sc.id)).all()
    free = next((r for r in rows if timetable_ops._slot_is_free(db, r)), None)
    occupied = next((r for r in rows if not timetable_ops._slot_is_free(db, r) and r.teacher_id and r.teacher_id != t.id), None)
    return t, sc, free, occupied


def test_teacher_auto_applies_claim_on_free_slot(active_db):
    t, sc, free, _ = _teacher_class_and_slots(active_db, "mussa", "PHY")
    assert free is not None, "expected at least one free slot in seeded data"
    res = timetable_ops.do_slot_request(active_db, t, mode="claim", class_name=sc.name, to_period=free.period_number, to_wd=free.weekday, subject="Physics", week="this", reason="regression")
    assert res.get("success") is True
    assert res.get("applied") is True
    assert res.get("pending") is not True


def test_teacher_gets_needs_academic_master_on_occupied_target(active_db):
    t, sc, _, occupied = _teacher_class_and_slots(active_db, "mussa", "PHY")
    assert occupied is not None, "expected at least one occupied slot in seeded data"
    res = timetable_ops.do_slot_request(active_db, t, mode="claim", class_name=sc.name, to_period=occupied.period_number, to_wd=occupied.weekday, subject="Physics", week="this", reason="regression")
    assert res.get("success") is False
    assert res.get("needs_academic_master") is True
    assert "Academic Master" in res.get("reason", "")
