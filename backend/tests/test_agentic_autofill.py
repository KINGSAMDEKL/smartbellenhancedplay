"""Tests for auto_fill_gaps (plan -> commit -> verify; no live model)."""
from __future__ import annotations
from datetime import date
import pytest
from sqlalchemy import select
from app.models.db_models import User
from app.models.enums import PeriodStatus
from app.services.agent import execute_tool
from app.services import agentic_tools, week_generator
from app.services.timetable_ops import find_conflicts, _get_week_start, _timetable_model_for
agentic_tools.install()
CONV = "c_autofill"


@pytest.fixture
def active_db(seeded_db):
    week_generator.generate_active_week(seeded_db, force=True)
    week_generator.generate_next_week(seeded_db, force=True)
    return seeded_db


def _user(db, username):
    return db.scalar(select(User).where(User.username == username))


def _pc(db, user, tool, args):
    pv = execute_tool(db, user, tool, dict(args), conversation_id=CONV)
    assert pv.get("status") == "needs_confirmation", pv
    return execute_tool(db, user, "confirm_action", {"pending_id": pv["pending_id"]}, conversation_id=CONV)


def _null_one(db):
    ws = _get_week_start(date.today())
    TT = _timetable_model_for(ws)
    row = db.scalar(select(TT).where(TT.week_start_date == ws, TT.teacher_id != None)) # noqa: E711
    row.teacher_id = None
    row.status = PeriodStatus.NORMAL
    db.commit()
    return (ws, row.class_id, row.weekday, row.period_number)


def test_auto_fill_assigns_and_verifies(active_db):
    ws, cid, wd, pnum = _null_one(active_db)
    before = len(find_conflicts(active_db).get("unassigned_periods", []))
    academic = _user(active_db, "academic")
    commit = _pc(active_db, academic, "auto_fill_gaps", {})
    assert commit.get("success") is True, commit
    assert commit.get("verified") is True
    assert commit.get("gaps_after") <= before
    TT = _timetable_model_for(ws)
    row = active_db.scalar(select(TT).where(TT.week_start_date == ws, TT.class_id == cid, TT.weekday == wd, TT.period_number == pnum))
    assert row.teacher_id is not None


def test_auto_fill_rbac(active_db):
    _null_one(active_db)
    mussa = _user(active_db, "mussa")
    res = execute_tool(active_db, mussa, "auto_fill_gaps", {}, conversation_id=CONV)
    assert res.get("success") is False
    assert res.get("status") != "needs_confirmation"

