"""Tests for substitute outcome learning (ranking by past acceptance)."""
from __future__ import annotations
from datetime import date
import pytest
from sqlalchemy import select
from app.models.db_models import User
from app.services import timetable_ops, week_generator


@pytest.fixture
def active_db(seeded_db):
    week_generator.generate_active_week(seeded_db, force=True)
    week_generator.generate_next_week(seeded_db, force=True)
    return seeded_db


def test_record_and_count_outcomes(active_db):
    t = active_db.scalar(select(User).where(User.username == "frank"))
    timetable_ops.record_substitute_outcome(active_db, teacher_id=t.id, accepted=True)
    timetable_ops.record_substitute_outcome(active_db, teacher_id=t.id, accepted=True)
    timetable_ops.record_substitute_outcome(active_db, teacher_id=t.id, accepted=False)
    counts = timetable_ops._acceptance_counts(active_db, [t.id])
    assert counts.get(t.id) == 2


def test_find_substitute_ranks_reliable_coverer_first(active_db):
    # Among free non-specialist teachers, the one with more past covers ranks higher.
    res0 = timetable_ops.find_substitute(active_db, class_name="Form 1A", period_number=1, weekday=0)
    cands = res0["candidates"]
    assert len(cands) >= 2
    # pick two candidates with the same teaches_subject flag (use the last two, non-specialists)
    non_spec = [c for c in cands if not c["teaches_subject"]]
    assert len(non_spec) >= 2
    target_name = non_spec[-1]["name"] # currently ranked last among non-specialists
    target = active_db.scalar(select(User).where((User.title + " " + User.full_name) == target_name))
    if target is None:
        target = next(u for u in active_db.scalars(select(User)).all() if u.display_name == target_name)
    for _ in range(5):
        timetable_ops.record_substitute_outcome(active_db, teacher_id=target.id, accepted=True)
    res1 = timetable_ops.find_substitute(active_db, class_name="Form 1A", period_number=1, weekday=0)
    non_spec1 = [c for c in res1["candidates"] if not c["teaches_subject"]]
    assert non_spec1[0]["name"] == target_name
    assert non_spec1[0]["past_covers"] >= 5

