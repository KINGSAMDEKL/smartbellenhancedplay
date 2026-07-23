"""Tests for the 3 new base tools: revert_change, find_conflicts, find_substitute.

Deterministic — no live model, no time-of-day dependence (we manipulate the live
week directly and call the ops/executor).
"""
from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy import select

from app.models.db_models import ActiveWeekTimetable, ScheduleOverride, SchoolClass, User
from app.models.enums import EventType, OverrideStatus, PeriodStatus, Role
from app.services import agent, pending_actions, timetable_ops, week_generator
from app.services.agent import execute_tool

CONV = "c-newtools"


@pytest.fixture
def active_db(seeded_db):
    week_generator.generate_active_week(seeded_db, force=True)
    week_generator.generate_next_week(seeded_db, force=True)
    return seeded_db


@pytest.fixture
def academic(active_db) -> User:
    return active_db.scalar(select(User).where(User.role == Role.ACADEMIC_MASTER))


def _monday() -> date:
    return week_generator.get_week_start()


def _row(db, period: int, weekday: int = 0):
    return db.scalar(select(ActiveWeekTimetable).where(
        ActiveWeekTimetable.week_start_date == _monday(),
        ActiveWeekTimetable.weekday == weekday,
        ActiveWeekTimetable.period_number == period,
    ))


def _apply_cancel(db, period: int, by_user: User) -> ScheduleOverride:
    """Simulate an applied cancel: mark the live row CANCELLED + add the audit override."""
    row = _row(db, period)
    assert row is not None
    row.status = PeriodStatus.CANCELLED
    row.reason = "Teacher sick"
    ov = ScheduleOverride(
        event_type=EventType.CANCEL, status=OverrideStatus.APPLIED, target_date=_monday(),
        class_id=row.class_id, period_number=period, subject_id=row.subject_id,
        message="Teacher sick", created_by=by_user.id,
    )
    db.add(ov)
    db.commit()
    return ov


# ── revert_change ────────────────────────────────────────────────
def test_revert_restores_period_and_cancels_override(active_db, academic):
    teacher = active_db.scalar(select(User).where(User.role == Role.TEACHER))
    ov = _apply_cancel(active_db, 1, teacher)
    row = _row(active_db, 1)
    cls = active_db.get(SchoolClass, row.class_id)

    res = timetable_ops.revert_override(active_db, academic, class_name=cls.name, target_date=_monday())
    assert res["success"] is True and res["reverted"] >= 1

    active_db.refresh(row)
    active_db.refresh(ov)
    assert row.status == PeriodStatus.NORMAL
    assert row.reason is None
    assert row.actual_start_time == row.original_start_time
    assert ov.status == OverrideStatus.CANCELLED
    assert ov.cancelled_by == academic.id


def test_revert_denied_for_teacher(active_db):
    teacher = active_db.scalar(select(User).where(User.role == Role.TEACHER))
    res = timetable_ops.revert_override(active_db, teacher, class_name="Form 1A", target_date=_monday())
    assert res["success"] is False
    assert "academic" in res["reason"].lower()


def test_revert_change_two_phase_via_executor(active_db, academic):
    _apply_cancel(active_db, 2, academic)
    row = _row(active_db, 2)
    cls = active_db.get(SchoolClass, row.class_id)
    pending_actions._reset()

    preview = execute_tool(active_db, academic, "revert_change",
                           {"class_name": cls.name, "day": "mon", "period": 2}, conversation_id=CONV)
    assert preview.get("status") == "needs_confirmation", preview
    commit = execute_tool(active_db, academic, "confirm_action", {}, conversation_id=CONV)
    assert commit.get("success") is True and commit.get("reverted") >= 1

    active_db.refresh(row)
    assert row.status == PeriodStatus.NORMAL


def test_revert_nothing_to_revert_is_safe(active_db, academic):
    res = timetable_ops.revert_override(active_db, academic, class_name="Form 1A", target_date=_monday())
    assert res["success"] is True and res["reverted"] == 0


# ── find_conflicts ───────────────────────────────────────────────
def test_find_conflicts_detects_double_booked_teacher(active_db):
    rows = active_db.scalars(select(ActiveWeekTimetable).where(
        ActiveWeekTimetable.week_start_date == _monday(),
        ActiveWeekTimetable.weekday == 0,
        ActiveWeekTimetable.period_number == 1,
    )).all()
    assert len(rows) >= 2
    teacher = active_db.scalar(select(User).where(User.role == Role.TEACHER))
    rows[0].teacher_id = teacher.id
    rows[1].teacher_id = teacher.id
    active_db.commit()

    res = timetable_ops.find_conflicts(active_db, weekday=0, week_start=_monday())
    clashes = res["teacher_double_booked"]
    assert any(c["period"] == 1 and c["teacher"] == teacher.display_name for c in clashes)


def test_find_conflicts_via_executor_shape(active_db):
    any_user = active_db.scalar(select(User))
    res = execute_tool(active_db, any_user, "find_conflicts", {"day": "mon"}, conversation_id=CONV)
    assert "teacher_double_booked" in res
    assert "room_double_booked" in res
    assert "unassigned_periods" in res
    assert res["scope"].startswith("Monday")


# ── find_substitute ──────────────────────────────────────────────
def test_find_substitute_excludes_busy_and_ranks_specialists(active_db):
    row = active_db.scalar(select(ActiveWeekTimetable).where(
        ActiveWeekTimetable.week_start_date == _monday(),
        ActiveWeekTimetable.weekday == 0,
        ActiveWeekTimetable.period_number == 1,
        ActiveWeekTimetable.teacher_id != None,  # noqa: E711
    ))
    assert row is not None
    cls = active_db.get(SchoolClass, row.class_id)
    busy = active_db.get(User, row.teacher_id)

    res = timetable_ops.find_substitute(active_db, class_name=cls.name, period_number=1, weekday=0)
    assert res["count"] == len(res["candidates"])
    names = [c["name"] for c in res["candidates"]]
    assert busy.display_name not in names  # the teaching teacher is busy → excluded
    flags = [c["teaches_subject"] for c in res["candidates"]]
    assert flags == sorted(flags, reverse=True)  # subject specialists ranked first


def test_find_substitute_unknown_class_lists_available(active_db):
    any_user = active_db.scalar(select(User))
    res = execute_tool(active_db, any_user, "find_substitute",
                       {"class_name": "Form 9Z", "period": 1, "day": "mon"}, conversation_id=CONV)
    assert "error" in res and res.get("available_classes")
