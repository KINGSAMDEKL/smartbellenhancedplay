"""Tests that persisted memory and open reminders reach the system prompt.

``remember`` and ``add_reminder`` are only useful if what they store comes back
in a later session. The agent has no transcript across chats, so the prompt
builder is the sole path by which a saved fact re-enters the model's context.
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import select

from app.models.db_models import User
from app.models.enums import Role
from app.services import agent_memory
from app.services.context import (
    MAX_PROMPT_TOKENS,
    build_system_prompt,
    estimate_tokens,
)

# A Saturday — the weekend rule must survive alongside injected memory.
WEEKEND = datetime(2025, 1, 4, 9, 0)
WEEKDAY = datetime(2025, 1, 8, 9, 0)

# Match the section headers, not a bare word: the behavioural contract also
# mentions "REMEMBERED / OPEN ITEMS", so a loose substring matches even when
# nothing is stored and the absence test would never be able to fail.
MEMORY_HEADER = "REMEMBERED (facts"
REMINDER_HEADER = "OPEN ITEMS (mention"


def _teacher(db) -> User:
    return db.scalar(select(User).where(User.role == Role.TEACHER, User.is_active == True))  # noqa: E712


def test_saved_memory_appears_in_a_later_prompt(seeded_db):
    user = _teacher(seeded_db)
    agent_memory.remember(
        seeded_db, key="cover pref", value="set self study when away", user_id=user.id
    )
    prompt = build_system_prompt(seeded_db, user, now=WEEKDAY)
    assert MEMORY_HEADER in prompt
    assert "set self study when away" in prompt


def test_open_reminder_appears_and_completed_one_does_not(seeded_db):
    user = _teacher(seeded_db)
    res = agent_memory.add_reminder(seeded_db, user_id=user.id, text="submit Form 2C marks")
    prompt = build_system_prompt(seeded_db, user, now=WEEKDAY)
    assert REMINDER_HEADER in prompt
    assert "submit Form 2C marks" in prompt

    agent_memory.complete_reminder(seeded_db, reminder_id=res["reminder_id"], user_id=user.id)
    after = build_system_prompt(seeded_db, user, now=WEEKDAY)
    assert "submit Form 2C marks" not in after


def test_memory_does_not_leak_between_users(seeded_db):
    user = _teacher(seeded_db)
    other = seeded_db.scalar(
        select(User).where(User.role == Role.TEACHER, User.id != user.id, User.is_active == True)  # noqa: E712
    )
    agent_memory.remember(seeded_db, key="private", value="only-for-owner", user_id=user.id)
    assert "only-for-owner" not in build_system_prompt(seeded_db, other, now=WEEKDAY)


def test_school_scoped_memory_reaches_everyone(seeded_db):
    user = _teacher(seeded_db)
    agent_memory.remember(
        seeded_db, key="term dates", value="term ends 12 December", scope="school"
    )
    assert "term ends 12 December" in build_system_prompt(seeded_db, user, now=WEEKDAY)


def test_prompt_without_memory_omits_the_sections(seeded_db):
    """No stored state must mean no empty scaffolding in the prompt."""
    user = _teacher(seeded_db)
    prompt = build_system_prompt(seeded_db, user, now=WEEKDAY)
    assert MEMORY_HEADER not in prompt
    assert REMINDER_HEADER not in prompt


def test_budget_and_weekend_rule_hold_under_heavy_memory(seeded_db):
    """Memory must never push the prompt over budget or evict a correctness rule.

    The weekend rule prevents wrong-day writes, so it belongs to the mandatory
    core and must outrank any optional section in a budget contest.
    """
    user = _teacher(seeded_db)
    for i in range(20):
        agent_memory.remember(seeded_db, key=f"k{i}", value="v" * 300, user_id=user.id)
    for i in range(12):
        agent_memory.add_reminder(seeded_db, user_id=user.id, text="reminder " * 40)

    prompt = build_system_prompt(seeded_db, user, now=WEEKEND)
    assert estimate_tokens(prompt) <= MAX_PROMPT_TOKENS
    assert "WEEKEND" in prompt
    # The identity core survives too.
    assert user.display_name in prompt


def test_contract_no_longer_contradicts_injected_memory(seeded_db):
    """The 'no memory' rule must be scoped to schedule data, not all facts."""
    user = _teacher(seeded_db)
    prompt = build_system_prompt(seeded_db, user, now=WEEKDAY)
    assert "NO memory of SCHEDULE DATA" in prompt
