"""Tests for proactive autonomy (deterministic, no live model)."""
from __future__ import annotations
from datetime import date, datetime, time, timedelta
import pytest
from sqlalchemy import select
from app.models.db_models import StaffMessage
from app.services import proactive
from app.services.timetable_ops import _get_week_start, _timetable_model_for
from app.services import week_generator


@pytest.fixture
def active_db(seeded_db):
    week_generator.generate_active_week(seeded_db, force=True)
    week_generator.generate_next_week(seeded_db, force=True)
    return seeded_db



def _null_one_period(db):
    ws = _get_week_start(date.today())
    TT = _timetable_model_for(ws)
    row = db.scalar(select(TT).where(TT.week_start_date == ws, TT.teacher_id != None)) # noqa: E711
    assert row is not None, "no live timetable rows to null"
    row.teacher_id = None
    db.commit()
    return row


def test_scan_gaps_detects_and_notifies(active_db):
    _null_one_period(active_db)
    before = len(active_db.scalars(select(StaffMessage)).all())
    res = proactive.scan_gaps(active_db)
    assert res["issues"] >= 1
    assert res["notified"] >= 1
    after = len(active_db.scalars(select(StaffMessage)).all())
    assert after > before


def test_scan_gaps_notify_false_suppresses_alerts(active_db):
    before = len(active_db.scalars(select(StaffMessage)).all())
    res = proactive.scan_gaps(active_db, notify=False)
    assert res["ran"] is True
    assert res["notified"] == 0
    after = len(active_db.scalars(select(StaffMessage)).all())
    assert after == before



def test_propose_substitutes_suggests_cover(active_db):
    _null_one_period(active_db)
    res = proactive.propose_substitutes_for_absences(active_db)
    assert res["count"] >= 1
    p = res["proposals"][0]
    assert "class" in p and "period" in p and "options" in p


def test_escalation_flags_imminent_uncovered_period(active_db):
    ws = _get_week_start(date.today())
    TT = _timetable_model_for(ws)
    row = active_db.scalar(select(TT).where(TT.week_start_date == ws, TT.weekday == 0))
    assert row is not None
    now = datetime.combine(ws, time(0, 0)) # Monday of the active week
    row.actual_start_time = (now + timedelta(minutes=10)).time()
    row.teacher_id = None
    active_db.commit()
    res = proactive.escalation_check(active_db, now=now)
    assert res["escalations"] >= 1



def test_run_action_dispatch(active_db):
    assert proactive.run_action(active_db, "gap_scan")["ran"] is True
    assert proactive.run_action(active_db, "bogus")["ran"] is False

