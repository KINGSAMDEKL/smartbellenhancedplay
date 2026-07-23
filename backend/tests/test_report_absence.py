"""Tests for the report_absence base tool (teacher self-service absence)."""
from __future__ import annotations

from datetime import date, timedelta

import pytest
from sqlalchemy import func, select

from app.models.db_models import ActiveWeekTimetable, ScheduleOverride, User
from app.models.enums import EventType, OverrideStatus, PeriodStatus, Role
from app.services import timetable_ops, week_generator
from app.services.agent import execute_tool

CONV = "c-absence"


@pytest.fixture
def active_db(seeded_db):
    week_generator.generate_active_week(seeded_db, force=True)
    week_generator.generate_next_week(seeded_db, force=True)
    return seeded_db


def _monday():
    return week_generator.get_week_start()


def _teacher_with_monday(db):
    row = db.scalar(select(ActiveWeekTimetable).where(ActiveWeekTimetable.week_start_date == _monday(), ActiveWeekTimetable.weekday == 0, ActiveWeekTimetable.teacher_id.isnot(None)))
    assert row is not None
    return db.get(User, row.teacher_id)


def _monday_periods(db, teacher):
    return db.scalars(select(ActiveWeekTimetable).where(ActiveWeekTimetable.week_start_date == _monday(), ActiveWeekTimetable.weekday == 0, ActiveWeekTimetable.teacher_id == teacher.id)).all()


def test_self_study_marks_all_own_monday_periods(active_db):
    teacher = _teacher_with_monday(active_db)
    expected = len(_monday_periods(active_db, teacher))
    assert expected >= 1
    res = timetable_ops.do_report_absence(active_db, teacher, mode="self_study", start_wd=0, reason="Sick")
    assert res["success"] is True
    assert res.get("applied") is True
    assert res["count"] == expected
    for r in _monday_periods(active_db, teacher):
        assert r.status == PeriodStatus.SELF_STUDY
    ovs = active_db.scalars(select(ScheduleOverride).where(ScheduleOverride.event_type == EventType.SELF_STUDY, ScheduleOverride.status == OverrideStatus.APPLIED, ScheduleOverride.created_by == teacher.id)).all()
    assert len(ovs) == expected


def test_cover_raises_pending_requests_without_touching_lessons(active_db):
    teacher = _teacher_with_monday(active_db)
    expected = len(_monday_periods(active_db, teacher))
    res = timetable_ops.do_report_absence(active_db, teacher, mode="cover", start_wd=0, reason="Seminar")
    assert res["success"] is True
    assert res.get("pending") is True
    assert res["count"] == expected
    for r in _monday_periods(active_db, teacher):
        assert r.status == PeriodStatus.NORMAL
    ovs = active_db.scalars(select(ScheduleOverride).where(ScheduleOverride.event_type == EventType.REQUEST_SUBSTITUTE, ScheduleOverride.status == OverrideStatus.PENDING, ScheduleOverride.created_by == teacher.id)).all()
    assert len(ovs) == expected


def test_range_spans_multiple_days(active_db):
    teacher = _teacher_with_monday(active_db)
    res = timetable_ops.do_report_absence(active_db, teacher, mode="self_study", start_wd=0, end_wd=2, reason="Away")
    assert res["success"] is True
    total = 0
    for wd in (0, 1, 2):
        total += active_db.scalar(select(func.count(ActiveWeekTimetable.id)).where(ActiveWeekTimetable.week_start_date == _monday(), ActiveWeekTimetable.weekday == wd, ActiveWeekTimetable.teacher_id == teacher.id))
    assert res["count"] == total


def test_two_phase_via_executor(active_db):
    teacher = _teacher_with_monday(active_db)
    preview = execute_tool(active_db, teacher, "report_absence", {"mode": "self_study", "day": "mon", "reason": "Sick"}, conversation_id=CONV)
    assert preview.get("status") == "needs_confirmation", preview
    pid = preview["pending_id"]
    commit = execute_tool(active_db, teacher, "confirm_action", {"pending_id": pid}, conversation_id=CONV)
    assert commit.get("success") is True
    assert commit.get("applied") is True


def test_no_periods_is_safe(active_db):
    taught = [tid for (tid,) in active_db.execute(select(ActiveWeekTimetable.teacher_id).distinct()).all() if tid is not None]
    free_user = active_db.scalar(select(User).where(User.id.notin_(taught)))
    assert free_user is not None
    res = timetable_ops.do_report_absence(active_db, free_user, mode="cover", start_wd=0)
    assert res["success"] is False


def test_invalid_mode_rejected(active_db):
    teacher = _teacher_with_monday(active_db)
    res = timetable_ops.do_report_absence(active_db, teacher, mode="bogus", start_wd=0)
    assert res["success"] is False


def test_preview_invalid_mode_via_executor(active_db):
    teacher = _teacher_with_monday(active_db)
    res = execute_tool(active_db, teacher, "report_absence", {"mode": "bogus", "day": "mon"}, conversation_id=CONV)
    assert res.get("success") is False or "error" in res


def _academic(db):
    return db.scalar(select(User).where(User.role == Role.ACADEMIC_MASTER))


def test_admin_reports_absence_for_another_teacher(active_db):
    academic = _academic(active_db)
    rows = active_db.scalars(select(ActiveWeekTimetable).where(ActiveWeekTimetable.week_start_date == week_generator.get_week_start(), ActiveWeekTimetable.weekday == 0, ActiveWeekTimetable.teacher_id.isnot(None), ActiveWeekTimetable.teacher_id != academic.id)).all()
    assert rows, "seed should have a Monday lesson taught by a non-academic"
    teacher = active_db.get(User, rows[0].teacher_id)
    assert teacher.id != academic.id
    expected = len(_monday_periods(active_db, teacher))
    res = timetable_ops.do_report_absence(active_db, academic, mode="self_study", start_wd=0, teacher_name=teacher.display_name)
    assert res["success"] is True
    assert res.get("applied") is True
    assert res.get("is_self") is False
    assert res["count"] == expected
    for r in _monday_periods(active_db, teacher):
        assert r.status == PeriodStatus.SELF_STUDY
    ovs = active_db.scalars(select(ScheduleOverride).where(ScheduleOverride.event_type == EventType.SELF_STUDY, ScheduleOverride.created_by == academic.id)).all()
    assert len(ovs) == expected


def test_teacher_cannot_report_for_another(active_db):
    teachers = active_db.scalars(select(User).where(User.role == Role.TEACHER)).all()
    assert len(teachers) >= 2
    actor, other = teachers[0], teachers[1]
    res = timetable_ops.do_report_absence(active_db, actor, mode="cover", start_wd=0, teacher_name=other.display_name)
    assert res["success"] is False
    assert "Academic Master" in res["reason"]


def test_unknown_teacher_name_rejected(active_db):
    academic = _academic(active_db)
    res = timetable_ops.do_report_absence(active_db, academic, mode="cover", start_wd=0, teacher_name="Nobody Zzz")
    assert res["success"] is False
    assert "No staff member" in res["reason"]


def test_cross_week_range_spans_two_weeks(active_db):
    teacher = _teacher_with_monday(active_db)
    monday = _monday()
    plan = timetable_ops.plan_absence(active_db, teacher, start_wd=3, end_wd=1, week="this", to_week="next")
    expected_dates = [monday + timedelta(days=3), monday + timedelta(days=4), monday + timedelta(days=7), monday + timedelta(days=8)]
    assert plan["dates"] == expected_dates
    res = timetable_ops.do_report_absence(active_db, teacher, mode="self_study", start_wd=3, end_wd=1, week="this", to_week="next")
    assert res["success"] is True
    assert res["count"] == plan["count"]
