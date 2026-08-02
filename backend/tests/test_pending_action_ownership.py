"""Tests that a pending write preview can only be confirmed by the user who made it.

A ``conversation_id`` alone is not an identity. Without binding the preview to its
creator, a lower-privileged user's validated-but-uncommitted action could be
confirmed under a different identity that shares the conversation, which would
launder it past the RBAC gate it already passed once.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from app.services import pending_actions as pa

CONV = "c_owner"
TEACHER_ID = 10
HEAD_ID = 99


def setup_function() -> None:
    pa._reset()


def teardown_function() -> None:
    pa._reset()


def test_other_user_cannot_see_or_consume_a_preview():
    pid = pa.create(CONV, "modify_period", {"period": 3}, "Cancel Form 2C P3", user_id=TEACHER_ID)

    assert pa.has_pending(CONV, user_id=TEACHER_ID) is True
    assert pa.has_pending(CONV, user_id=HEAD_ID) is False
    assert pa.get(CONV, pid, user_id=HEAD_ID) is None
    assert pa.consume(CONV, pid, user_id=HEAD_ID) is None
    # Still intact for its real owner after the foreign attempt.
    assert pa.consume(CONV, pid, user_id=TEACHER_ID) is not None


def test_owner_consume_is_still_one_shot():
    pid = pa.create(CONV, "modify_period", {"period": 3}, "Cancel P3", user_id=TEACHER_ID)
    assert pa.consume(CONV, pid, user_id=TEACHER_ID) is not None
    assert pa.consume(CONV, pid, user_id=TEACHER_ID) is None


def test_latest_and_all_pending_are_scoped_per_user():
    pa.create(CONV, "modify_period", {"p": 1}, "teacher change", user_id=TEACHER_ID)
    pa.create(CONV, "modify_period", {"p": 2}, "head change", user_id=HEAD_ID)

    mine = pa.all_pending(CONV, user_id=TEACHER_ID)
    theirs = pa.all_pending(CONV, user_id=HEAD_ID)
    assert [a.summary for a in mine] == ["teacher change"]
    assert [a.summary for a in theirs] == ["head change"]
    assert pa.latest(CONV, user_id=TEACHER_ID).summary == "teacher change"


def test_unattributed_records_stay_open_for_back_compat():
    """A preview created without a user_id must remain consumable by any caller.

    Non-chat callers do not supply an identity; blocking them would be a
    behavioural regression, so matching only fails when BOTH sides are known.
    """
    pid = pa.create(CONV, "modify_period", {"p": 9}, "legacy preview")
    assert pa.get(CONV, pid, user_id=12345) is not None
    assert pa.consume(CONV, pid, user_id=12345) is not None


def test_caller_without_identity_is_not_blocked():
    pid = pa.create(CONV, "modify_period", {"p": 9}, "owned preview", user_id=TEACHER_ID)
    assert pa.consume(CONV, pid, user_id=None) is not None


def test_supersede_only_replaces_the_same_users_duplicate_preview():
    """Re-previewing the same change must not silently drop another user's."""
    pa.create(CONV, "modify_period", {"p": 3}, "same summary", user_id=TEACHER_ID)
    pa.create(CONV, "modify_period", {"p": 3}, "same summary", user_id=HEAD_ID)
    pa.create(CONV, "modify_period", {"p": 3}, "same summary", user_id=TEACHER_ID)

    assert len(pa.all_pending(CONV, user_id=TEACHER_ID)) == 1
    assert len(pa.all_pending(CONV, user_id=HEAD_ID)) == 1


def test_ownership_does_not_bypass_the_ttl():
    pid = pa.create(CONV, "modify_period", {"p": 3}, "expiring", user_id=TEACHER_ID)
    later = datetime.now() + timedelta(seconds=pa.DEFAULT_TTL_SECONDS + 1)
    assert pa.consume(CONV, pid, user_id=TEACHER_ID, now=later) is None
