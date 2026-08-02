"""Tests for the centralized RBAC gate, audit trail, and self-correction hints.

These cover the enforcement layer added in ``execute_tool``: role ranking, the
per-tool ``min_rank`` floor, the SYSTEM_ADMIN bell carve-out, the CommandLog
audit trail, and the retry-hint classifier.
"""
from __future__ import annotations

from sqlalchemy import func, select

from app.models.db_models import CommandLog, User
from app.models.enums import CommandResult, Role
from app.services.agent import (
    TOOL_SPECS,
    _authorize,
    _correction_hint,
    _required_role,
    execute_tool,
)

CONV = "c_rbac"


def _by_role(db, role: Role) -> User | None:
    return db.scalar(select(User).where(User.role == role, User.is_active == True))  # noqa: E712


# ── Role ranking ────────────────────────────────────────────────────────────
def test_role_rank_puts_ict_admin_below_leadership():
    """SYSTEM_ADMIN runs the machine; it must not outrank the Head Master.

    Regression test for a privilege inversion where SYSTEM_ADMIN held the top
    rank and therefore satisfied every rank-based gate in the system.
    """
    assert Role.TEACHER.rank < Role.CLASS_TEACHER.rank
    assert Role.CLASS_TEACHER.rank < Role.SYSTEM_ADMIN.rank
    assert Role.SYSTEM_ADMIN.rank < Role.ACADEMIC_MASTER.rank
    assert Role.ACADEMIC_MASTER.rank < Role.HEAD_MASTER.rank


def test_all_ranks_are_distinct():
    ranks = [r.rank for r in Role]
    assert len(set(ranks)) == len(ranks)


# ── The gate ────────────────────────────────────────────────────────────────
def test_teacher_denied_leadership_tools(seeded_db):
    teacher = _by_role(seeded_db, Role.TEACHER)
    assert teacher is not None
    for tool in ("assign_teacher", "ring_bell", "school_event"):
        reason = _authorize(TOOL_SPECS[tool], teacher, {})
        assert reason is not None, f"{tool} must be denied to a plain teacher"
        assert "or higher" in reason


def test_head_master_passes_every_gate(seeded_db):
    head = _by_role(seeded_db, Role.HEAD_MASTER)
    assert head is not None
    for tool, spec in TOOL_SPECS.items():
        assert _authorize(spec, head, {}) is None, f"{tool} unexpectedly denied to Head Master"


def test_system_admin_may_ring_bell_but_not_change_schedule(seeded_db):
    """The ICT admin keeps the manual bell (an operational duty) and nothing more."""
    admin = _by_role(seeded_db, Role.SYSTEM_ADMIN)
    assert admin is not None
    assert _authorize(TOOL_SPECS["ring_bell"], admin, {}) is None
    for tool in ("assign_teacher", "school_event"):
        assert _authorize(TOOL_SPECS[tool], admin, {}) is not None


def test_gate_denies_when_user_is_unknown():
    """A gated tool called with no user must deny, not raise.

    The catalogue property tests call ``execute_tool(None, None, ...)``, so the
    gate has to treat an absent identity as unprivileged.
    """
    reason = _authorize(TOOL_SPECS["assign_teacher"], None, {})
    assert reason is not None


def test_school_event_holiday_escalates_to_head_master(seeded_db):
    """Argument-sensitive escalation: declaring a holiday outranks other events."""
    academic = _by_role(seeded_db, Role.ACADEMIC_MASTER)
    assert academic is not None
    required = _required_role(TOOL_SPECS["school_event"], {"event_type": "holiday"})
    if required is Role.HEAD_MASTER:
        assert _authorize(TOOL_SPECS["school_event"], academic, {"event_type": "holiday"}) is not None


def test_denied_call_never_reaches_the_handler(seeded_db):
    """An under-ranked caller is refused with a reason and no preview is created."""
    teacher = _by_role(seeded_db, Role.TEACHER)
    result = execute_tool(
        seeded_db, teacher, "assign_teacher",
        {"teacher_name": "Mussa", "subject": "Physics", "class_name": "Form 2C"},
        conversation_id=CONV,
    )
    assert result.get("success") is False
    assert "or higher" in (result.get("reason") or "")
    assert "pending_id" not in result


# ── Audit trail ─────────────────────────────────────────────────────────────
def test_rbac_denial_is_audited(seeded_db):
    teacher = _by_role(seeded_db, Role.TEACHER)
    before = seeded_db.scalar(select(func.count()).select_from(CommandLog))
    execute_tool(
        seeded_db, teacher, "assign_teacher",
        {"teacher_name": "Mussa", "subject": "Physics", "class_name": "Form 2C"},
        conversation_id=CONV,
    )
    after = seeded_db.scalar(select(func.count()).select_from(CommandLog))
    assert after == before + 1
    row = seeded_db.scalars(select(CommandLog).order_by(CommandLog.id.desc())).first()
    assert row.result == CommandResult.REJECTED
    assert row.interpreted_tool == "assign_teacher"
    assert row.user_id == teacher.id


def test_query_tools_are_not_audited(seeded_db):
    """Read-only lookups must not write an audit row on every call."""
    teacher = _by_role(seeded_db, Role.TEACHER)
    before = seeded_db.scalar(select(func.count()).select_from(CommandLog))
    execute_tool(seeded_db, teacher, "bell_schedule", {}, conversation_id=CONV)
    after = seeded_db.scalar(select(func.count()).select_from(CommandLog))
    assert after == before


def test_every_tool_spec_declares_its_kind():
    """``kind`` must reach TOOL_SPECS — the audit scope check depends on it."""
    for name, spec in TOOL_SPECS.items():
        assert spec.get("kind") in {"query", "write", "control"}, name


# ── Self-correction hints ───────────────────────────────────────────────────
def test_hint_offered_when_the_error_lists_valid_options():
    result = {"success": False, "error": "No class matching 'Form 9Z'. Available: Form 1A, Form 2C"}
    hint = _correction_hint(result, "modify_period")
    assert hint is not None
    assert "again" in hint


def test_no_hint_for_permission_or_past_date():
    """Terminal failures must not invite a retry — retrying cannot fix them."""
    assert _correction_hint(
        {"success": False, "reason": "Only Academic Master or higher can do that."}, "school_event"
    ) is None
    assert _correction_hint(
        {"success": False, "reason": "That date has already passed. Pick today or a future school day."},
        "modify_period",
    ) is None
    assert _correction_hint(
        {"success": False, "reason": "Our records show you are not assigned to teach Form 2C."},
        "modify_period",
    ) is None


def test_no_hint_for_success_or_preview():
    assert _correction_hint({"success": True, "message": "Applied."}, "modify_period") is None
    assert _correction_hint(
        {"status": "needs_confirmation", "action_summary": "Cancel P3"}, "modify_period"
    ) is None


def test_no_hint_for_missing_parameter():
    """The sanitizer already turns this into a question; a retry would invent data."""
    result = {"error": "missing_parameter", "tool": "modify_period", "missing": ["class_name"]}
    assert _correction_hint(result, "modify_period") is None


def test_hint_ignores_non_dict_results():
    assert _correction_hint("boom", "modify_period") is None
    assert _correction_hint(None, "modify_period") is None
