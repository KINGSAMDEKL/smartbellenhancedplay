"""
Agent Engine — Redesigned for Qwen 2.5 3B Instruct.

Architecture:
  1. 15 consolidated tools (broad, smart) instead of 32 narrow ones
  2. Pure model-driven tool selection (no keyword fallback)
  3. Weekend-safe schedule lookups (named days ALWAYS work)
  4. Word-by-word streaming with 20ms delay
  5. Context overflow handling
"""
from __future__ import annotations

import asyncio
import contextvars
import json
import logging
import os
import re
from collections.abc import AsyncGenerator
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.db_models import User
from app.models.enums import EventType, Role
from app.services.context import build_system_prompt
from app.services import pending_actions
from app.services.formatting import format_query_result
# Module-attribute import (NOT `from ... import push_*`) so the push_* wrappers
# are always resolved as `notifier.push_*` at call time. This keeps push-on-
# success wiring (tasks 9.x) consistent and lets tests/monkeypatches that
# replace `notifier.push_class_update` etc. take effect (task 9.1).
from app.services import notifier
from app.services.validation_service import validate_teacher_action
from app.services.timetable_ops import (
    approve_request,
    assign_teacher_to_class,
    broadcast_announcement,
    cancel_class_day,
    deny_request,
    cancel_bell_event,
    late_start_day,
    cancel_period,
    enumerate_cancelable_periods,
    get_period_at_time,
    is_day_reachable,
    extend_period,
    find_conflicts,
    find_substitute,
    find_teacher_for_subject,
    get_available_teachers,
    get_bell_schedule,
    get_class_current_period,
    get_class_subjects,
    get_class_timetable,
    get_command_history,
    get_current_period,
    get_pending_requests,
    get_room_availability,
    get_schedule_changes,
    get_staff_directory,
    get_subject_info,
    get_teacher_info,
    get_teacher_schedule,
    get_today_status,
    get_user_details,
    get_weekly_timetable,
    list_all_teachers,
    modify_bell_time,
    postpone_period,
    request_substitute,
    revert_override,
    search_school_info,
    send_announcement,
    set_running_late,
    set_self_study,
    shorten_period,
    silence_bell,
    swap_class_days,
    swap_periods,
)


# ════════════════════════════════════════════════════════════════
#  TOOL CATALOGUE — single source of truth (Task 2.1)
# ════════════════════════════════════════════════════════════════
#
# `TOOL_DEFS` is the ONE authoritative list of tool specifications. Both the
# model-facing `TOOLS` list and the executor-facing `TOOL_SPECS` map are
# *projected* from it (see below), so the advertised `required` list and the
# validated `required` list can never drift (Requirements 2.4, 2.5, 20.4).
#
# Each entry follows the design's ToolSpec shape:
#   {
#     "name": str,
#     "description": str,            # purpose + when-to-select
#     "parameters": { JSON Schema object — explicit "type" per param,
#                     "enum" for every fixed-value param, accurate "required" },
#     "kind": "query" | "write" | "control",
#     "handler": Callable | None,    # Phase-1 / read dispatch — attached later
#     "commit":  Callable | None,    # Phase-2 commit (write tools only) — attached later
#   }
#
# Handler/commit attachment is deferred to later tasks (3.x query handlers,
# 4.x write handlers + the confirm_action commit path). They are `None`
# placeholders here. Later tasks attach the real callables by name through the
# `register_handler()` registration helper below, which mutates both TOOL_DEFS
# and the projected TOOL_SPECS in place. This keeps the module importable today
# while giving downstream tasks a single, name-keyed seam to fill in.

# Reusable enum vocabularies (kept here so they cannot drift between tools).
_DAY_ENUM = ["today", "mon", "tue", "wed", "thu", "fri"]
_WEEK_ENUM = ["this", "next"]

TOOL_DEFS: list[dict[str, Any]] = [
    # ---- Query tools (read-only, run immediately) ----
    {
        "name": "lookup_timetable",
        "kind": "query",
        "description": (
            "Class or teacher timetable for a named day or the whole week. "
            "Select when the user asks to see a schedule/timetable for a class, "
            "a teacher, or themselves. For a WHOLE week ('my periods next week', "
            "'Form 1A's week'), make ONE call with scope='week' (plus week='next' "
            "if planning) — do NOT call this once per weekday."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "who": {"type": "string", "description": "Class name (e.g. 'Form 2C'), a teacher name, or 'me'."},
                "day": {"type": "string", "enum": _DAY_ENUM, "description": "Which day. Defaults to today."},
                "scope": {"type": "string", "enum": ["day", "week"], "description": "Single day or the whole week. Defaults to day."},
                "week": {"type": "string", "enum": _WEEK_ENUM, "description": "Which week: 'this' (live) or 'next' (planning). Defaults to this."},
                "subject": {"type": "string", "description": "OPTIONAL. A specific subject to return only its period(s) (e.g. 'is there maths tomorrow?')."},
                "period": {"type": "integer", "description": "OPTIONAL. A single period number (1-9) to return only that period."},
                "date": {"type": "string", "description": "OPTIONAL. Explicit date YYYY-MM-DD; overrides day/week."},
            },
            "required": ["who"],
        },
        "handler": None,
    },
    {
        "name": "lookup_person",
        "kind": "query",
        "description": "A staff member's profile and contact details (email, phone, role, subjects, workload).",
        "parameters": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Person's name or partial name."},
            },
            "required": ["name"],
        },
        "handler": None,
    },
    {
        "name": "lookup_subject",
        "kind": "query",
        "description": "Who teaches a subject and in which classes. Select for 'who teaches X'. Add 'class_name' to ask who teaches it IN a specific class.",
        "parameters": {
            "type": "object",
            "properties": {
                "subject": {"type": "string", "description": "Subject name or code (e.g. 'Physics', 'MATH')."},
                "class_name": {"type": "string", "description": "OPTIONAL. Restrict to one class (e.g. 'Form 3A') to answer 'who teaches X in Form 3A'."},
            },
            "required": ["subject"],
        },
        "handler": None,
    },
    {
        "name": "school_status",
        "kind": "query",
        "description": "What is happening now, or at a specific time. No args: school-wide status. class_name: that class right now. at_time (HH:MM): what is scheduled then (add class_name for the subject/teacher).",
        "parameters": {
            "type": "object",
            "properties": {
                "class_name": {"type": "string", "description": "OPTIONAL. A class (e.g. 'Form 3A') to report what it is doing right now (or in the at_time slot)."},
                "at_time": {"type": "string", "description": "OPTIONAL. A clock time as HH:MM (24h, e.g. '10:30'). Set this when the user asks what is happening at a specific time rather than now."},
            },
            "required": [],
        },
        "handler": None,
    },
    {
        "name": "bell_schedule",
        "kind": "query",
        "description": "Daily bell timing: assembly, period, break, lunch, and end times. Use 'day'/'week' for another day or next week.",
        "parameters": {
            "type": "object",
            "properties": {
                "day": {"type": "string", "enum": _DAY_ENUM, "description": "Which day's bell times. Defaults to today."},
                "week": {"type": "string", "enum": _WEEK_ENUM, "description": "Which week: 'this' (live) or 'next' (planning). Defaults to this."},
            },
            "required": [],
        },
        "handler": None,
    },
    {
        "name": "list_staff",
        "kind": "query",
        "description": "Staff list with roles and workload.",
        "parameters": {
            "type": "object",
            "properties": {
                "role_filter": {
                    "type": "string",
                    "enum": ["all", "teacher", "admin", "leadership"],
                    "description": "Filter the staff list by role. Defaults to all.",
                },
            },
            "required": [],
        },
        "handler": None,
    },
    {
        "name": "search_info",
        "kind": "query",
        "description": "General school info: list classes, list subjects, school overview, or admins. Add 'class_name' to list the subjects (and their teachers) that ONE class takes.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "enum": ["classes", "subjects", "overview", "admins"],
                    "description": "What general information to retrieve.",
                },
                "class_name": {"type": "string", "description": "OPTIONAL. A class (e.g. 'Form 1A') to list the subjects it takes and who teaches each."},
            },
            "required": [],
        },
        "handler": None,
    },
    {
        "name": "check_availability",
        "kind": "query",
        "description": (
            "Report ONLY who or what is free at a period and day. Use this to SEE availability. "
            "Do NOT use it to arrange a substitute — to obtain cover use manage_request."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "period": {"type": "integer", "description": "Period number (1-9)."},
                "day": {"type": "string", "enum": _DAY_ENUM, "description": "Which day. Defaults to today."},
                "week": {"type": "string", "enum": _WEEK_ENUM, "description": "Which week: 'this' or 'next'. Defaults to this."},
                "room": {"type": "string", "description": "Optional room/class to check."},
            },
            "required": ["period"],
        },
        "handler": None,
    },
    {
        "name": "get_history",
        "kind": "query",
        "description": "Recent action / command-log records.",
        "parameters": {
            "type": "object",
            "properties": {
                "user": {"type": "string", "description": "Optional user to filter by."},
                "limit": {"type": "integer", "description": "Maximum number of records to return."},
            },
            "required": [],
        },
        "handler": None,
    },
    {
        "name": "list_changes",
        "kind": "query",
        "description": (
            "List schedule CHANGES/EVENTS (postponements, cancellations, swaps, bell changes, "
            "holidays, closures) for a week or day. Use for 'what changed', 'any changes/events'."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "week": {"type": "string", "enum": _WEEK_ENUM, "description": "Which week: 'this' (live) or 'next' (planning). Defaults to this."},
                "day": {"type": "string", "enum": _DAY_ENUM, "description": "Optional single day. Defaults to the whole week."},
                "class_name": {"type": "string", "description": "Optional class to filter by (e.g. 'Form 2C'). School-wide events are always included."},
            },
            "required": [],
        },
        "handler": None,
    },
    {
        "name": "find_conflicts",
        "kind": "query",
        "description": (
            "Check the LIVE timetable for problems: teachers double-booked, rooms double-booked, "
            "and lessons with no teacher. Use for 'any clashes?', 'is the week valid?', "
            "'who is double-booked?', 'any gaps?'. Optional day; defaults to the whole week."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "day": {"type": "string", "enum": _DAY_ENUM, "description": "Optional single day. Defaults to the whole week."},
                "week": {"type": "string", "enum": _WEEK_ENUM, "description": "Which week: 'this' or 'next'. Defaults to this."},
            },
            "required": [],
        },
        "handler": None,
    },
    {
        "name": "find_substitute",
        "kind": "query",
        "description": (
            "Suggest teachers who could COVER a class's period — teachers free at that time, "
            "with subject specialists listed first. Use for 'who can cover Form 2C period 3?', "
            "'find a substitute for the sick teacher'. This only SUGGESTS; to actually arrange "
            "cover use manage_request."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "class_name": {"type": "string", "description": "Class whose period needs cover (e.g. 'Form 2C')."},
                "period": {"type": "integer", "description": "Period number (1-9)."},
                "day": {"type": "string", "enum": _DAY_ENUM, "description": "Which day. Defaults to today."},
                "subject": {"type": "string", "description": "Optional subject to match; defaults to the period's own subject."},
            },
            "required": ["class_name", "period"],
        },
        "handler": None,
    },
    {
        "name": "device_status",
        "kind": "query",
        "description": (
            "Report which physical devices are connected to the appliance RIGHT NOW: bell "
            "players/monitors (the speaker that actually rings), class display screens (which "
            "classes have a live screen), and in-app notification clients. Use it to check whether "
            "a bell ring will truly sound or a class notice will truly show, and to tell the user "
            "exactly which classes have a connected display."
        ),
        "parameters": {"type": "object", "properties": {}, "required": []},
        "handler": None,
    },
    # ---- Write tools (assistant confirms before committing; two-phase) ----
    {
        "name": "modify_period",
        "kind": "write",
        "description": (
            "Change a numbered teaching Period (1-9) for a class: postpone, cancel, swap, extend, "
            "shorten, or set self_study. NOT for breaks/lunch/assembly (use school_event), 'running "
            "late' (use notify_class type=late), or substitute/cover (use manage_request). 'minutes' "
            "is required for postpone/extend/shorten; 'swap_with' for swap. For a batch, OMIT "
            "'period' and set class_name to a class, 'me' (your periods), or 'all' (whole school, "
            "admins), optionally narrowed by subject, day, week, or after_period=N. If a subject is "
            "named but no period number, set 'subject' and omit 'period'. Include a brief 'reason'."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["postpone", "cancel", "swap", "extend", "shorten", "self_study"], "description": "What to do to the period."},
                "class_name": {"type": "string", "description": "Class name (e.g. 'Form 2C'). For batch cancel use 'me' (your own periods) or 'all' (whole school, admins)."},
                "period": {"type": "integer", "description": "Period number (1-9). OMIT for a batch cancel of many periods."},
                "subject": {"type": "string", "description": "Subject, helps identify the period or limits a batch cancel to one subject."},
                "minutes": {"type": "integer", "description": "Minutes (required for postpone, extend, shorten)."},
                "swap_with": {"type": "integer", "description": "The other period number (required for swap)."},
                "after_period": {"type": "integer", "description": "OPTIONAL (batch cancel only). Cancel only periods numbered AFTER this one (e.g. after_period=3 cancels periods 4-9)."},
                "day": {"type": "string", "enum": _DAY_ENUM, "description": "Which day. Defaults to today."},
                "week": {"type": "string", "enum": _WEEK_ENUM, "description": "Which week to modify: 'this' (live) or 'next' (planning). Defaults to this. For a batch cancel, week='next' with no day means the whole of next week."},
                "reason": {"type": "string", "description": "Reason for the change."},
            },
            "required": ["action", "class_name"],
        },
        "handler": None,
        "commit": None,
    },
    {
        "name": "notify_class",
        "kind": "write",
        "description": (
            "Send a message to a class display. Use type=announcement for a general notice. Use "
            "type=late for 'I am running late' / 'tell the class I'm late' — this notifies the "
            "display AND records the late shift. notify_class with type=late is the SOLE owner of "
            "running-late. Set class_name to 'all' (or 'school') to announce to EVERY class."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "class_name": {"type": "string", "description": "Class name."},
                "message": {"type": "string", "description": "Text to display."},
                "type": {"type": "string", "enum": ["announcement", "late"], "description": "Kind of message. Defaults to announcement."},
            },
            "required": ["class_name", "message"],
        },
        "handler": None,
        "commit": None,
    },
    {
        "name": "ring_bell",
        "kind": "write",
        "min_rank": Role.ACADEMIC_MASTER,
        "also_allow": (Role.SYSTEM_ADMIN,),
        "description": "Manually ring the school bell with a pattern.",
        "parameters": {
            "type": "object",
            "properties": {
                "pattern": {
                    "type": "string",
                    "enum": ["SINGLE", "DOUBLE", "LONG", "MELODY", "CONTINUOUS"],
                    "description": "Bell ring pattern.",
                },
            },
            "required": ["pattern"],
        },
        "handler": None,
        "commit": None,
    },
    {
        "name": "manage_request",
        "kind": "write",
        # No blanket floor: any teacher may RAISE a cover request. Only the
        # approve/deny verbs are leadership-gated.
        "rank_by_action": {"approve": Role.ACADEMIC_MASTER, "deny": Role.ACADEMIC_MASTER},
        "description": (
            "Substitute/cover requests. action=request for any 'I need a substitute / arrange cover / "
            "cover my period' (this is NOT a cancellation — don't use modify_period). Use "
            "approve/deny/pending to manage existing requests. To only SEE who is free, use check_availability. Pass day (and week=next) so cover is requested for the right date, not just today."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["request", "approve", "deny", "pending"], "description": "Cover-request action."},
                "class_name": {"type": "string", "description": "Class name."},
                "period": {"type": "integer", "description": "Period number."},
                "day": {"type": "string", "enum": _DAY_ENUM, "description": "Day the cover is needed (e.g. mon). Defaults to today - ALWAYS pass this for a future day."},
                "week": {"type": "string", "enum": ["this", "next"], "description": "Which week: this or next. Combine with day (e.g. day=mon, week=next means next Monday)."},
                "request_id": {"type": "string", "description": "Existing request id (for approve/deny)."},
                "reason": {"type": "string", "description": "Reason."},
            },
            "required": ["action"],
        },
        "handler": None,
        "commit": None,
    },
    {
        "name": "assign_teacher",
        "kind": "write",
        "min_rank": Role.ACADEMIC_MASTER,
        "description": "Assign a teacher to a subject in a class.",
        "parameters": {
            "type": "object",
            "properties": {
                "teacher_name": {"type": "string", "description": "Teacher's name."},
                "subject": {"type": "string", "description": "Subject."},
                "class_name": {"type": "string", "description": "Class name."},
            },
            "required": ["teacher_name", "subject", "class_name"],
        },
        "handler": None,
        "commit": None,
    },
    {
        "name": "school_event",
        "kind": "write",
        "min_rank": Role.ACADEMIC_MASTER,
        "rank_by_event": {
            "holiday": Role.HEAD_MASTER,
            "early_closure": Role.HEAD_MASTER,
            "cancel_day": Role.ACADEMIC_MASTER,  # whole-school escalates to HEAD_MASTER in handler
        },
        "description": (
            "School-wide events. event_type: cancel_day (cancel a class or the whole day), "
            "modify_bell (change a break/lunch/assembly duration; cascades later slots), "
            "cancel_assembly (cancel the morning assembly), late_start (delay the whole day so "
            "the first bell rings at an absolute time via at_time, for example start lessons at "
            "08:00), stop_bell (silence a ringing bell), move_day (swap the lessons of a class "
            "between two weekdays via from_day/to_day), holiday, early_closure. The words break, "
            "lunch and assembly belong here, not modify_period. For cancel_assembly use shift: "
            "keep = silence assembly but keep every other period at its NORMAL time (a gap); "
            "compress = pull the rest of the day earlier to fill the gap. If the user does not "
            "say which, ASK whether the rest of the day should move earlier or keep normal times."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "event_type": {
                    "type": "string",
                    "enum": ["cancel_day", "modify_bell", "cancel_assembly", "late_start", "stop_bell", "move_day", "holiday", "early_closure"],
                    "description": "Which school-wide event.",
                },
                "class_name": {"type": "string", "description": "Class (for cancel_day/move_day) or bell-slot name (for modify_bell)."},
                "date": {"type": "string", "description": "Date as YYYY-MM-DD. Defaults to today."},
 "day": {"type": "string", "enum": ["today", "tomorrow", "mon", "tue", "wed", "thu", "fri"], "description": "Which day the event targets, e.g. tomorrow. Use this for relative days instead of computing a date; date (YYYY-MM-DD) overrides it."},
                "week": {"type": "string", "enum": _WEEK_ENUM, "description": "Which week for a bell/day change: this (live) or next (planning). Defaults to this."},
                "minutes": {"type": "integer", "description": "New duration in minutes (for modify_bell)."},
                "at_time": {"type": "string", "description": "Absolute start time HH:MM for late_start (for example 08:00); the first bell of the day will ring then."},
                "shift": {"type": "string", "enum": ["keep", "compress"], "description": "For cancel_assembly: keep = other periods keep their normal times (a gap); compress = pull the rest of the day earlier. Defaults to keep."},
                "from_day": {"type": "string", "enum": _DAY_ENUM, "description": "For move_day: the day to move lessons FROM."},
                "to_day": {"type": "string", "enum": _DAY_ENUM, "description": "For move_day: the day to move lessons TO (swaps the two days)."},
                "reason": {"type": "string", "description": "Reason."},
            },
            "required": ["event_type"],
        },
        "handler": None,
        "commit": None,
    },
    {
        "name": "revert_change",
        "kind": "write",
        "min_rank": Role.ACADEMIC_MASTER,
        "description": (
            "Undo a previously applied PERIOD change (cancel/postpone/swap/extend/shorten/"
            "self-study/substitute), restoring the timetable to normal. ADMINS ONLY (Academic "
            "Master and above). Target by class + day (optionally a single period, or the teacher "
            "who made the change), or by an exact change id. Use for 'undo', 'revert', 'restore', "
            "'put it back', 'reverse what X did'."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "class_name": {"type": "string", "description": "Class whose change to revert (e.g. 'Form 1B')."},
                "day": {"type": "string", "enum": _DAY_ENUM, "description": "Which day the change is on. Defaults to today."},
                "week": {"type": "string", "enum": _WEEK_ENUM, "description": "Which week: 'this' (live) or 'next'. Defaults to this."},
                "period": {"type": "integer", "description": "Optional single period to revert."},
                "by_teacher": {"type": "string", "description": "Optional: only revert changes made by this teacher."},
                "change_id": {"type": "string", "description": "Optional exact change/override id to revert."},
            },
            "required": [],
        },
        "handler": None,
        "commit": None,
    },
    {
        "name": "request_slot",
        "kind": "write",
        "description": (
            "Use a FREE / self-study slot for a lesson. action=relocate moves YOUR "
            "period to a free slot on another day (give period + day, plus target "
            "to_day and to_period); action=claim takes a free/self-study slot to teach "
            "your OWN subject in a class you are assigned to (give class_name, day, "
            "period, subject). "
            "Both teachers and Academic Master or higher apply it immediately (no approval needed for free/self-study targets); the Academic Master is notified anonymously afterwards. The target slot must be "
            "free/self-study; if the target is occupied the tool returns needs_academic_master=True and you should raise a cover request (manage_request action=request) or refer the user to the Academic Master."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["relocate", "claim"], "description": "Relocate your period to another day, or claim a free slot for your subject."},
                "class_name": {"type": "string", "description": "Class name (e.g. Form 3 Science)."},
                "period": {"type": "integer", "description": "Source period to move (relocate) or the free period to take (claim)."},
                "day": {"type": "string", "enum": _DAY_ENUM, "description": "Source day (relocate) or the free-slot day (claim). Defaults to today."},
                "to_day": {"type": "string", "enum": _DAY_ENUM, "description": "Target day to move the period to (relocate)."},
                "to_period": {"type": "integer", "description": "Target free period on to_day (relocate)."},
                "subject": {"type": "string", "description": "Subject you will teach in the free slot (claim)."},
                "week": {"type": "string", "enum": _WEEK_ENUM, "description": "this or next week. Defaults to this."},
                "reason": {"type": "string", "description": "Reason shown on the class display."},
            },
            "required": ["action", "class_name"],
        },
        "handler": None,
        "commit": None,
    },
    {
        "name": "report_absence",
        "kind": "write",
        "description": (
            "Report a teacher away and handle ALL of their periods at once (sickness, "
            "seminars, leave). By default it acts on YOURSELF; an Academic Master or higher "
            "may set teacher_name to report another teacher away. mode=cover raises a "
            "substitute/cover request for each affected period (awaiting Academic Master "
            "approval); mode=self_study sets each period to self-study immediately. Give day "
            "for a single day, or day plus to_day for an inclusive range; the range may span "
            "into next week by setting to_week=next. Defaults to today, this week."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "mode": {"type": "string", "enum": ["cover", "self_study"], "description": "cover = raise substitute requests (needs approval); self_study = set the periods to self-study now."},
                "teacher_name": {"type": "string", "description": "OPTIONAL. The teacher who is away (Academic Master or higher only). Defaults to you."},
                "day": {"type": "string", "enum": _DAY_ENUM, "description": "The day away (start of range). Defaults to today."},
                "to_day": {"type": "string", "enum": _DAY_ENUM, "description": "Optional last day of an inclusive range."},
                "week": {"type": "string", "enum": _WEEK_ENUM, "description": "Week of the start day: this or next. Defaults to this."},
                "to_week": {"type": "string", "enum": _WEEK_ENUM, "description": "Optional week of the end day, for a range that spans into next week. Defaults to the start week."},
                "reason": {"type": "string", "description": "Reason shown on the class display / recorded."},
            },
            "required": ["mode"],
        },
        "handler": None,
        "commit": None,
    },
    # ---- Control tool (commits a previously previewed write action) ----
    {
        "name": "confirm_action",
        "kind": "control",
        "description": (
            "Control tool. Commit a previously previewed write action that is awaiting "
            "confirmation. Select this only when the user explicitly confirms a pending preview "
            "(e.g. 'yes', 'go ahead', 'confirm'); the executor commits the stored pending action "
            "and triggers the push."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "pending_id": {"type": "string", "description": "The id of the pending action to commit. Optional — defaults to the most recent pending action in this chat."},
            },
            "required": [],
        },
        "handler": None,
    },
]


# ════════════════════════════════════════════════════════════════
#  PROJECTIONS — derived from TOOL_DEFS so they can never drift
# ════════════════════════════════════════════════════════════════

def _normalize_parameters(params: dict[str, Any]) -> dict[str, Any]:
    """Return a standards-compliant copy of a tool's JSON-Schema ``parameters``.

    Enforces the OpenAI function-calling conventions on the MODEL-FACING schema
    without mutating the source ``TOOL_DEFS``:
      * ``type: "object"`` and a ``properties`` object always present;
      * ``additionalProperties: false`` so the model cannot pass undeclared
        arguments (also required by strict-mode function-calling validators).
    """
    p = dict(params or {})
    p.setdefault("type", "object")
    p.setdefault("properties", {})
    p.setdefault("additionalProperties", False)
    return p


def _project_tools(defs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Model-facing catalogue: list of {"type":"function","function":{...}}."""
    return [
        {
            "type": "function",
            "function": {
                "name": d["name"],
                "description": d["description"],
                "parameters": _normalize_parameters(d["parameters"]),
            },
        }
        for d in defs
    ]


# OpenAI caps a function description at 1024 characters; names must match this.
_TOOL_NAME_RE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")
_TOOL_DESC_LIMIT = 1024


def validate_tool_defs(defs: list[dict[str, Any]]) -> list[str]:
    """Return a list of standards violations across ``defs`` (empty = all clean).

    Checks the OpenAI function-calling / JSON-Schema rules that strict providers
    enforce: valid name, description length, object parameters, every property
    typed and described, and ``required`` referencing only declared properties.
    """
    problems: list[str] = []
    for d in defs:
        name = d.get("name", "?")
        if not _TOOL_NAME_RE.match(name or ""):
            problems.append(f"{name}: invalid name (must match {_TOOL_NAME_RE.pattern})")
        desc = d.get("description", "")
        if not desc:
            problems.append(f"{name}: missing description")
        elif len(desc) > _TOOL_DESC_LIMIT:
            problems.append(f"{name}: description {len(desc)} > {_TOOL_DESC_LIMIT} chars")
        params = d.get("parameters", {})
        if params.get("type") != "object":
            problems.append(f"{name}: parameters.type must be 'object'")
        props = params.get("properties", {})
        for pn, pv in props.items():
            if "type" not in pv and "enum" not in pv:
                problems.append(f"{name}.{pn}: property missing 'type'")
            if not pv.get("description"):
                problems.append(f"{name}.{pn}: property missing 'description'")
        for rq in params.get("required", []):
            if rq not in props:
                problems.append(f"{name}: required '{rq}' is not a declared property")
    return problems


def _project_specs(defs: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Executor-facing map: name -> {"required":[...], "handler":..., "commit"?:...}.

    Also carries the authorization metadata (``min_rank``, ``also_allow`` and the
    argument-sensitive ``rank_by_action`` / ``rank_by_event`` tables) so the
    centralized RBAC gate in ``execute_tool`` can enforce it before dispatch.
    """
    specs: dict[str, dict[str, Any]] = {}
    for d in defs:
        spec: dict[str, Any] = {
            "required": list(d["parameters"].get("required", [])),
            "handler": d.get("handler"),
            # Carried through so the executor can tell query / write / control
            # apart without re-deriving it (the audit log only records the
            # consequential kinds).
            "kind": d.get("kind"),
        }
        for key in ("min_rank", "also_allow", "rank_by_action", "rank_by_event"):
            if d.get(key) is not None:
                spec[key] = d[key]
        # Write tools carry a Phase-2 commit callable slot (filled by tasks 4.x).
        if d.get("kind") == "write":
            spec["commit"] = d.get("commit")
        specs[d["name"]] = spec
    return specs


# `TOOLS` is sent to the model; `TOOL_SPECS` is used by the executor. Both come
# from the same `TOOL_DEFS`, guaranteeing the advertised and validated `required`
# lists are identical (Requirements 2.4, 2.5, 20.4).
TOOLS = _project_tools(TOOL_DEFS)
TOOL_SPECS = _project_specs(TOOL_DEFS)

# Fail loud (in logs) if a base tool drifts from the function-calling standard.
_tool_problems = validate_tool_defs(TOOL_DEFS)
if _tool_problems:  # pragma: no cover - defensive
    logging.getLogger(__name__).warning(
        "Tool definition standards issues: %s", "; ".join(_tool_problems)
    )


# ════════════════════════════════════════════════════════════════
#  LAZY, MODEL-DRIVEN TOOL LOADING
# ════════════════════════════════════════════════════════════════
#
# Shipping every tool schema on every request bloats the prompt (the full
# catalogue is several thousand tokens) and can exceed an LLM endpoint's
# tokens-per-minute budget. Instead we advertise a compact MENU (tool name +
# one-line summary) and a single `load_tools` selector. The model loads only the
# tool(s) it needs for the turn; we then attach just those full schemas. This is
# built fresh per turn so it always reflects the CURRENT catalogue (the agent
# upgrade extends TOOL_DEFS / reassigns TOOLS at startup).

LOAD_TOOLS_NAME = "load_tools"

# Per-request channel for the effective tool list. run_agent sets this before
# each model call; _call_llm reads it. A ContextVar keeps concurrent chat runs
# isolated (each asyncio task has its own context). Default None means "no
# override" — legacy callers then fall back to the full TOOLS list.
_active_tools_var: contextvars.ContextVar[list | None] = contextvars.ContextVar(
    "smartbell_active_tools", default=None
)


def _short_desc(text: str, limit: int = 130) -> str:
    """First clause/sentence of a tool description, for the compact menu."""
    s = " ".join((text or "").split())
    cut = len(s)
    for sep in (". ", " — ", " - ", ": "):
        i = s.find(sep)
        if 0 < i < cut:
            cut = i
    s = s[:cut]
    if len(s) > limit:
        s = s[:limit].rsplit(" ", 1)[0] + "…"
    return s


def _build_tool_menu():
    """Return (menu_text, load_tools_selector, tools_by_name) for the CURRENT catalogue."""
    tools_by_name = {t["function"]["name"]: t for t in TOOLS}
    names = list(tools_by_name.keys())
    lines = [
        "TOOL MENU — full tool definitions are NOT provided up front. To use a "
        "tool you MUST first call load_tools with the exact name(s) you need "
        "(from this menu), then call the now-loaded tool. Load only what the "
        "request needs:",
    ]
    for d in TOOL_DEFS:
        if d["name"] in tools_by_name:
            lines.append(f"- {d['name']}: {_short_desc(d['description'])}")
    menu_text = "\n".join(lines)

    selector = {
        "type": "function",
        "function": {
            "name": LOAD_TOOLS_NAME,
            "description": (
                "Load the full definition(s) of the tool(s) you need so you can "
                "call them. Call this FIRST with the matching tool name(s) from "
                "the TOOL MENU, then call the loaded tool."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "names": {
                        "type": "array",
                        "items": {"type": "string", "enum": names},
                        "description": "Exact tool name(s) to load.",
                    }
                },
                "required": ["names"],
            },
        },
    }
    return menu_text, selector, tools_by_name


def _lazy_tools_enabled() -> bool:
    """Whether to use lazy (model-driven) tool loading.

    ON (compact default): only a compact menu + load_tools selector are sent; the
    model loads tools on demand. Best for TOKEN-limited endpoints (e.g. Groqs
    tokens-per-minute cap) - keeps each request small.
    
    OFF (frontier default): the full tool catalogue is sent in one call so the
    model can plan across ALL tools at once - no extra load_tools round-trip per
    turn. Large context and high TPM make this cheap on GPT-5.x class models.

    Priority: an EXPLICIT AGENT_LAZY_TOOLS env var always wins. Otherwise the
    default follows settings.AGENT_MODE (frontier -> off, compact -> on)."""
    env_override = os.environ.get("AGENT_LAZY_TOOLS")
    if env_override is not None:
        return env_override.lower() in ("1", "true", "yes")
    mode = (getattr(settings, "AGENT_MODE", "compact") or "compact").strip().lower()
    return mode != "frontier"
def register_handler(name: str, handler=None, *, commit=None) -> None:
    """Attach a handler (and optionally a commit callable) to a tool by name.

    Later tasks (3.x query handlers, 4.x write handlers + confirm_action commit)
    call this to fill in the `None` placeholders. It updates both `TOOL_DEFS`
    (the source of truth) and the projected `TOOL_SPECS` in place so the two
    stay consistent.
    """
    spec = TOOL_SPECS.get(name)
    if spec is None:
        raise KeyError(f"No tool named '{name}' in the catalogue.")
    for d in TOOL_DEFS:
        if d["name"] == name:
            if handler is not None:
                d["handler"] = handler
                spec["handler"] = handler
            if commit is not None:
                d["commit"] = commit
                spec["commit"] = commit
            return


# ════════════════════════════════════════════════════════════════
#  HELPERS
# ════════════════════════════════════════════════════════════════

DAY_MAP = {"mon":0,"monday":0,"tue":1,"tuesday":1,"wed":2,"wednesday":2,"thu":3,"thursday":3,"fri":4,"friday":4,"today":None}

def _day_to_weekday(day_str):
    if not day_str: return None
    d = day_str.lower().strip()
    # Handle "next monday", "this tuesday"
    d = d.replace("next ", "").replace("this ", "").replace("upcoming ", "")
    if d in DAY_MAP: return DAY_MAP[d]
    for k,v in DAY_MAP.items():
        if d.startswith(k[:3]): return v
    # Handle "tomorrow"
    if "tomorrow" in d:
        tw = (date.today() + timedelta(days=1)).weekday()
        return tw if tw <= 4 else 0
    return None

def _weekday_to_date(weekday):
    if weekday is None: return None
    today = date.today()
    diff = weekday - today.weekday()
    if diff < 0: diff += 7
    return today + timedelta(days=diff) if diff else today


def _week_anchored_date(weekday, next_week: bool = False):
    """Resolve a weekday (0=Mon … 4=Fri) to a concrete date in THIS or NEXT week.

    Unlike ``_weekday_to_date`` (which rolls forward to the *next* occurrence of
    a weekday), this anchors to the relevant week's Monday. That makes a named
    weekday stable regardless of what day it is today, and makes ``next_week``
    land EXACTLY one week ahead — fixing the bug where, mid-week, a named day was
    already rolled to next week and the extra ``+7`` for next-week then pushed it
    a whole week too far (landing on an ungenerated week → empty timetable).

    Returns ``None`` for an unknown/weekend weekday so callers can ask which day.
    """
    if weekday is None:
        return None
    today = date.today()
    monday = today - timedelta(days=today.weekday())
    if next_week:
        monday += timedelta(days=7)
    return monday + timedelta(days=weekday)

def _is_class_name(who):
    return bool(re.match(r'(?:form|f)\s*\d', who.lower().strip()))


# Light subject aliases so a casual term matches the seeded subject names
# (e.g. "maths"/"math" → "Basic Mathematics", "bio" → "Biology").
_SUBJECT_ALIASES = {
    "maths": "math", "mathematics": "math", "bio": "biology", "chem": "chemistry",
    "phy": "physics", "geo": "geography", "kis": "kiswahili", "eng": "english",
    "civics": "civic", "compute": "computer", "ict": "computer",
}


def _subject_matches(row_subject: str, query: str) -> bool:
    """True if a timetable row's subject matches the user's subject term.

    Matches on the query being contained in the subject name (after a light
    alias), e.g. "maths"→"math" in "Basic Mathematics". The reverse direction is
    deliberately NOT used, so an unrelated longer word ("astrophysics") cannot
    falsely match a real subject ("Physics").
    """
    rs = (row_subject or "").lower()
    q = (query or "").lower().strip()
    if not q or not rs:
        return False
    q = _SUBJECT_ALIASES.get(q, q)
    return q in rs


def _filter_class_timetable(rows: list[dict], subject_q: str = "", period: int | None = None) -> list[dict]:
    """Apply optional subject and/or single-period filters to day rows.

    Returns the focused subset so the assistant answers the exact question
    ('what is in period 3?', 'is there maths?') instead of dumping the whole day.
    """
    out = []
    for r in rows:
        if r.get("error"):
            continue
        if period is not None and r.get("period") != period:
            continue
        if subject_q and not (isinstance(r.get("period"), int) and _subject_matches(r.get("subject", ""), subject_q)):
            continue
        out.append(r)
    return out


# ════════════════════════════════════════════════════════════════
#  TOOL EXECUTOR
# ════════════════════════════════════════════════════════════════

log = logging.getLogger(__name__)


# Sentinel conversation id used when a caller does not supply one (e.g. some
# unit tests or non-chat call sites). The chat path (task 6.3) passes the real
# ``conversation_id`` so a preview's pending action is scoped to the chat that
# created it. The sentinel keeps such callers working: their previews are stored
# under a single shared bucket they can still confirm against.
_DEFAULT_CONVERSATION_ID = "default"


# Executor error *codes* (from execute_tool's envelope) that must never be shown
# to the user. Handler-level errors use a human string under "error" (e.g. "No
# class matching 'X'. Available: …") and are intentionally left untouched so the
# model can relay that helpful message.
_EXECUTOR_ERROR_CODES = {"missing_parameter", "unknown_tool", "not_implemented", "tool_exception"}

# Plain-language phrasing for a missing parameter, so the model asks a friendly
# question instead of ever seeing the raw field name.
_MISSING_PARAM_PHRASES = {
    "period": "which period (1\u20139)",
    "class_name": "which class",
    "who": "which class or teacher",
    "subject": "which subject",
    "day": "which day",
    "minutes": "how many minutes",
    "swap_with": "which other period to swap with",
    "teacher_name": "which teacher",
    "message": "what message to send",
    "pattern": "which bell pattern",
    "action": "what you would like to do",
    "event_type": "which kind of event",
    "name": "whose name",
}


def _sanitize_result_for_model(result: Any) -> Any:
    """Replace internal executor error envelopes with a plain instruction before
    the result is handed to the model, so technical jargon (error codes, tool
    names, parameter field names) can never leak into the user-facing reply.

    Only the executor's own error *codes* are rewritten; handler results and
    human-readable handler errors pass through unchanged (R: ambiguity is handled
    without revealing technicalities).
    """
    if not isinstance(result, dict):
        return result
    err = result.get("error")
    if err not in _EXECUTOR_ERROR_CODES:
        return result
    if err == "missing_parameter":
        wants = [
            _MISSING_PARAM_PHRASES.get(p, p.replace("_", " "))
            for p in (result.get("missing") or [])
        ]
        ask = " and ".join(wants) if wants else "a little more detail"
        return {"note": f"Politely ask the user to clarify {ask}. Do not mention any technical detail."}
    if err == "unknown_tool":
        return {"note": "Tell the user you did not quite understand and ask them to rephrase, in one friendly sentence."}
    return {"note": result.get("message") or "Tell the user the request could not be completed right now."}


# Failure text that the model CANNOT fix by retrying with different arguments:
# permission floors and the past-date rule are hard walls, so hinting a retry
# there would just burn tool iterations and confuse the user.
_TERMINAL_FAILURE_MARKERS = (
    "or higher can",
    "not assigned",
    "already passed",
    "already ended",
    "has already ended",
    "no scheduled periods on weekends",
    "beyond next week",
)


def _correction_hint(result: Any, tool_name: str) -> str | None:
    """Return a one-line retry instruction for a *recoverable* tool failure.

    Closes the agentic loop: without this, a failed call ends the turn with the
    model simply reciting the error, so a wrong class name or an out-of-range
    value needs the user to notice and restate the request. With it, the model
    receives an explicit "you may retry with corrected arguments" signal
    alongside the reason and can fix its own call within the existing iteration
    budget.

    Returns ``None`` when the failure is terminal (permission, past date) or the
    call succeeded — those must NOT invite a retry.
    """
    if not isinstance(result, dict):
        return None
    # Successes, previews and confirmations are not failures.
    if result.get("success") is True or result.get("status") == "needs_confirmation":
        return None
    err = result.get("error")
    failed = result.get("success") is False or err is not None
    if not failed:
        return None

    reason_text = " ".join(
        str(result.get(k) or "") for k in ("reason", "message", "error")
    ).lower()
    if any(m in reason_text for m in _TERMINAL_FAILURE_MARKERS):
        return None

    if err == "missing_parameter":
        # The sanitizer already turns this into a friendly "ask the user" note;
        # a retry hint would push the model to invent the missing value.
        return None
    if err in ("unknown_tool", "not_implemented"):
        return None

    # A handler-level failure that lists valid alternatives (e.g. "No class
    # matching 'Form 2Z'. Available: Form 1A, …") is the highest-value retry
    # case: the correct value is right there in the reason.
    if "available" in reason_text or "valid" in reason_text or "did you mean" in reason_text:
        return (
            f"The {tool_name} call failed but is recoverable. The reason lists the valid "
            "options — pick the closest match to what the user asked for and call the tool "
            "again with the corrected argument. Only ask the user if nothing plausibly matches."
        )
    return (
        f"The {tool_name} call failed. Read the reason: if it is something you can fix by "
        "adjusting your arguments, call the tool again with them corrected. If it needs "
        "information only the user has, ask them one short question instead."
    )


def _required_role(spec: dict, args: dict) -> Role | None:
    """Resolve the minimum role for this call, honouring argument-sensitive rules.

    A tool declares a blanket floor via ``min_rank``. Some tools escalate (or
    only gate at all) based on an argument — ``manage_request`` is open to every
    teacher for ``action=request`` but leadership-only for approve/deny, and
    ``school_event`` needs the Head Master for a holiday. The strictest
    applicable rule wins.
    """
    required: Role | None = spec.get("min_rank")
    by_action = spec.get("rank_by_action")
    if by_action:
        candidate = by_action.get((args.get("action") or "").strip().lower())
        if candidate is not None and (required is None or candidate.rank > required.rank):
            required = candidate
    by_event = spec.get("rank_by_event")
    if by_event:
        candidate = by_event.get((args.get("event_type") or "").strip().lower())
        if candidate is not None and (required is None or candidate.rank > required.rank):
            required = candidate
    return required


def _authorize(spec: dict, user: User, args: dict) -> str | None:
    """Return a denial reason if ``user`` may not run this call, else ``None``."""
    required = _required_role(spec, args)
    if required is None:
        return None
    if user is None:
        return f"Only {required.value.replace('_', ' ').title()} or higher can do that."
    if user.role in (spec.get("also_allow") or ()):
        return None
    if user.role.rank >= required.rank:
        return None
    return f"Only {required.value.replace('_', ' ').title()} or higher can do that."


def _log_rbac_denial(db: Session, user: User, tool_name: str, reason: str) -> None:
    """Record a refused tool call in the audit log. Never raises."""
    try:
        from app.models.db_models import CommandLog
        from app.models.enums import CommandResult

        db.add(CommandLog(
            user_id=user.id,
            raw_text=f"tool:{tool_name}",
            interpreted_tool=tool_name,
            result=CommandResult.REJECTED,
            reason=reason,
        ))
        db.commit()
    except Exception:  # pragma: no cover - auditing must never break a request
        log.exception("failed to audit RBAC denial for %s", tool_name)
        try:
            db.rollback()
        except Exception:
            pass


def _audit_result(result: Any) -> "CommandResult":
    """Map a tool result envelope onto a ``CommandResult`` for the audit log."""
    from app.models.enums import CommandResult

    if not isinstance(result, dict):
        return CommandResult.SUCCESS
    if result.get("status") == "needs_confirmation":
        return CommandResult.PENDING_APPROVAL
    if result.get("error") is not None:
        return CommandResult.ERROR
    if result.get("success") is False:
        return CommandResult.REJECTED
    return CommandResult.SUCCESS


def _audit_reason(result: Any) -> str | None:
    """Short human reason for the audit row, or ``None``."""
    if not isinstance(result, dict):
        return None
    for key in ("reason", "action_summary", "message"):
        val = result.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()[:500]
    return None


def _log_tool_call(db: Session, user: User, tool_name: str, result: Any) -> None:
    """Record a consequential tool invocation in ``CommandLog``. Never raises.

    Scope is deliberate: only WRITE and CONTROL tools are audited. Query tools are
    read-only and high-frequency, and a row + commit per lookup would bloat the
    table and add a write to every read path without adding accountability —
    what matters for an audit trail is who changed (or tried to change) what.

    Together with ``_log_rbac_denial`` this gives every attempt to alter school
    state a durable record: refused (REJECTED), previewed (PENDING_APPROVAL),
    applied (SUCCESS), or failed (ERROR).
    """
    try:
        from app.models.db_models import CommandLog

        db.add(CommandLog(
            user_id=getattr(user, "id", None),
            raw_text=f"tool:{tool_name}",
            interpreted_tool=tool_name,
            result=_audit_result(result),
            reason=_audit_reason(result),
        ))
        db.commit()
    except Exception:  # pragma: no cover - auditing must never break a request
        log.exception("failed to audit tool call %s", tool_name)
        try:
            db.rollback()
        except Exception:
            pass


def execute_tool(
    db: Session,
    user: User,
    tool_name: str,
    args: dict,
    *,
    conversation_id: str | None = None,
) -> dict:
    """Total tool dispatcher — validates, dispatches, and NEVER raises.

    Follows the design's "Thrust 1.B — Tool Executor" pseudocode, extended with
    the two-phase preview/confirm seam (Thrust 1.B.2):

      1. Unknown tool      -> {"error": "unknown_tool", ...}        (R2.6)
      2. Missing required  -> {"error": "missing_parameter", ...}   (R2.7)
      3. Unauthorized      -> {"success": False, "reason": ...}     (R7.3)
      4. Handler is None   -> {"error": "not_implemented", ...}     (transitional)
      5. Handler raises    -> logged + {"error": "tool_exception"}  (R4.5)
      6. WRITE tool + VALID preview (handler returned preview=True, success=True)
         -> store a PendingAction and return a ``needs_confirmation`` envelope.
            Commit NOTHING, push NOTHING (R6.7, R6.10, R11.6).
      7. WRITE tool + rejection / error / direct read-only result
         -> return the handler result UNCHANGED, store NO PendingAction (R6.12).
      8. QUERY / CONTROL tool -> return the handler result unchanged.

    Step 3 is the CENTRAL authorization gate. It runs before dispatch, so an
    under-ranked caller is refused without the handler ever executing and
    without a PendingAction ever being created. Per-handler rank checks remain
    as defence in depth (and to carry action-specific wording), but the gate is
    the guarantee: a tool that declares ``min_rank`` cannot be reached by an
    under-ranked user even if its handler forgets to check.

    The function is *total*: every input path returns a structured ``dict`` and
    no exception is ever propagated to the caller (R20.1).

    ``conversation_id`` scopes a stored preview to the chat that created it. It
    is optional for backward compatibility; when ``None`` the module-level
    ``_DEFAULT_CONVERSATION_ID`` sentinel is used so non-chat callers still work.
    The chat path (task 6.3) supplies the real conversation id.

    Transitional note: handlers are attached by later tasks (3.x query handlers,
    4.x write handlers, 4.10 confirm_action commit) via ``register_handler``.
    Until a tool's handler is attached, ``spec["handler"]`` is ``None`` and we
    return a structured ``not_implemented`` error instead of crashing — this
    keeps the dispatcher total today. ``confirm_action`` (a CONTROL tool with no
    ``commit`` slot) is gated by this path until its handler arrives in task 4.10;
    it is never treated as a write-preview here.
    """
    spec = TOOL_SPECS.get(tool_name)
    if spec is None:
        return {
            "error": "unknown_tool",
            "tool": tool_name,
            "message": f"No tool named '{tool_name}'.",
        }  # R2.6

    missing = [p for p in spec["required"] if args.get(p) in (None, "")]
    if missing:
        return {
            "error": "missing_parameter",
            "tool": tool_name,
            "missing": missing,
            "message": f"Missing required parameter(s): {', '.join(missing)}.",
        }  # R2.7

    # ── AUTHORIZATION GATE (R7.3) ──────────────────────────────────────────
    # Central RBAC enforcement before dispatch. An under-ranked user is denied
    # WITHOUT the handler executing and WITHOUT a PendingAction being created.
    # Denials are audited. Per-handler checks remain as defence in depth.
    denial_reason = _authorize(spec, user, args)
    if denial_reason is not None:
        _log_rbac_denial(db, user, tool_name, denial_reason)
        return {"success": False, "reason": denial_reason}

    handler = spec.get("handler")
    if handler is None:
        # Transitional placeholder — real handler arrives in tasks 3.x/4.x/4.10.
        return {
            "error": "not_implemented",
            "tool": tool_name,
            "message": "This tool is not yet available.",
        }

    # CONTROL-tool arg injection (task 4.10): confirm_action needs the
    # conversation id to consume the right conversation's pending action, but the
    # (db, user, args) handler signature carries no such parameter. We inject the
    # resolved conversation id into the args here, before dispatch, so the handler
    # can read it back out. This keeps the seam explicit and unit-testable.
    if tool_name == "confirm_action":
        args["conversation_id"] = conversation_id or _DEFAULT_CONVERSATION_ID

    try:
        result = handler(db, user, args)
    except Exception:
        log.exception("tool %s failed", tool_name)
        return {
            "error": "tool_exception",
            "tool": tool_name,
            "message": "The action could not be completed.",
        }  # R4.5 (never raises)

    # A tool is a WRITE tool iff its spec carries a "commit" slot (only write
    # tools do — see _project_specs). CONTROL tools (confirm_action) and QUERY
    # tools have no "commit" key, so they fall straight through to the unchanged
    # return below.
    is_write = "commit" in spec

    if (
        is_write
        and isinstance(result, dict)
        and result.get("preview") is True
        and result.get("success") is True
    ):
        # Immediate-apply tools: emergency bell ring/stop are urgent and skip the
        # confirmation step - commit at once (RBAC already enforced in the preview).
        _et = (args.get("event_type") or "").strip().lower()
        if tool_name == "ring_bell" or (tool_name == "school_event" and _et == "stop_bell"):
            _commit = spec.get("commit")
            if _commit is not None:
                try:
                    _res = _commit(db, user, args)
                    _notify_leaders_of_change(db, user, tool_name, _res)
                    _log_tool_call(db, user, tool_name, _res)
                    return _res
                except Exception:
                    log.exception("immediate commit %s failed", tool_name)
                    _err = {"error": "tool_exception", "tool": tool_name, "message": "The action could not be completed."}
                    _log_tool_call(db, user, tool_name, _err)
                    return _err
        # Phase 1: a valid, uncommitted preview. Store a PendingAction and return
        # the needs_confirmation envelope. Nothing is committed; nothing is pushed
        # (R6.7, R6.10, R11.6). The Phase-2 commit happens later via confirm_action
        # (task 4.10), which consumes the stored action.
        pending_id = pending_actions.create(
            conversation_id or _DEFAULT_CONVERSATION_ID,
            tool_name,
            args,
            result["summary"],
            user_id=getattr(user, "id", None),
        )
        envelope = {
            "status": "needs_confirmation",
            "pending_id": pending_id,
            "action_summary": result["summary"],
            "next_step": "Nothing has been applied yet. In your own natural words, briefly tell the user what you are about to do and ask them to confirm; only after they agree, call confirm_action (no arguments) to apply it, and never say it is done until confirm_action has actually run this turn.",
            "tool": tool_name,
        }
        _log_tool_call(db, user, tool_name, envelope)
        return envelope

    # Write rejection / error / direct read-only result (e.g. manage_request
    # "pending" listing) and all query/control results: return UNCHANGED and
    # create NO PendingAction (R6.12). Rejected/validation-failed writes never
    # become pending and never reach commit.
    # Audit consequential tools only — a rejected or errored write is exactly the
    # kind of attempt an audit trail must retain. Query tools are not audited
    # (see _log_tool_call).
    if is_write or spec.get("kind") == "control":
        _log_tool_call(db, user, tool_name, result)
    return result


def _legacy_execute_tool(db: Session, user: User, tool_name: str, args: dict) -> dict:
    """PRESERVED legacy if/elif dispatch — NOT wired into the new executor.

    This is the original ``execute_tool`` body, kept verbatim (under a private
    name) so the per-tool mapping logic is not lost. Tasks 3.x (query handlers)
    and 4.x (write handlers + the confirm_action commit path) will extract this
    logic into thin per-tool handler functions and attach them via
    ``register_handler``. It is intentionally uncalled today and uses the old
    tool names (``lookup_schedule``, ``modify_schedule``) — the authoritative
    behavior also lives in the design doc and in version control.
    """
    try:
        if tool_name == "lookup_schedule":
            who = args.get("who", "").strip()
            day_str = args.get("day", "today")
            week = args.get("week", False)
            weekday = _day_to_weekday(day_str)
            if weekday is None:
                wd = date.today().weekday()
                weekday = wd if wd <= 4 else None
            target_date = _weekday_to_date(weekday)

            if _is_class_name(who):
                if week: return get_weekly_timetable(db, who)
                if target_date is None:
                    return {"message": "Today is a weekend. Which day would you like? (Monday-Friday)"}
                data = get_class_timetable(db, who, target_date)
                return {"timetable": data} if data else {"message": "No timetable found."}
            else:
                if who.lower() in ("me","my","mine","my schedule"):
                    if week:
                        weekly = {}
                        for wd in range(5):
                            s = get_teacher_schedule(db, user, _weekday_to_date(wd))
                            if s: weekly[["Mon","Tue","Wed","Thu","Fri"][wd]] = s
                        return {"teacher": user.display_name, "weekly": weekly}
                    if target_date is None:
                        return {"message": "Today is a weekend. Which day would you like?"}
                    data = get_teacher_schedule(db, user, target_date)
                    return {"schedule": data} if data else {"message": "No periods for this day."}
                else:
                    return get_teacher_info(db, who, target_date)

        elif tool_name == "lookup_person":
            return get_user_details(db, args.get("name", ""))

        elif tool_name == "lookup_subject":
            return get_subject_info(db, args.get("subject", ""))

        elif tool_name == "school_status":
            status = get_today_status(db)
            status["current_period_detail"] = get_current_period(db)
            return status

        elif tool_name == "bell_schedule":
            return get_bell_schedule(db)

        elif tool_name == "list_staff":
            return get_staff_directory(db, args.get("role_filter"))

        elif tool_name == "search_info":
            return search_school_info(db, args.get("query", "overview"))

        elif tool_name == "check_availability":
            period_num = args.get("period", 1)
            weekday = _day_to_weekday(args.get("day", "today"))
            if weekday is None:
                weekday = date.today().weekday()
                if weekday > 4: weekday = 0
            room = args.get("room")
            if room: return get_room_availability(db, room, period_num, weekday)
            return get_available_teachers(db, period_num, weekday)

        elif tool_name == "get_history":
            return get_command_history(db, args.get("user"), args.get("limit", 10))

        elif tool_name == "modify_schedule":
            action = args.get("action", "").lower()
            cn = args.get("class_name", "")
            pn = args.get("period")
            subj = args.get("subject")
            mins = args.get("minutes", 10)
            reason = args.get("reason")

            # Weekend check — suggest next weekday
            today = date.today()
            if today.weekday() > 4:
                day_str = args.get("day")
                if not day_str or day_str == "today":
                    return {"success": False, "reason": "Today is a weekend. Please specify which day you want to modify (e.g., 'Monday' or 'next Monday'). I can modify this week or next week's timetable."}

            if action == "postpone": return postpone_period(db, user, cn, subj, pn, mins, reason=reason)
            elif action == "cancel": return cancel_period(db, user, cn, subj, pn, reason=reason)
            elif action == "swap": return swap_periods(db, user, cn, pn or 1, args.get("swap_with", 2))
            elif action == "late": return set_running_late(db, user, cn, mins, subj, pn)
            return {"error": f"Unknown action: {action}. Use: postpone, cancel, swap, late"}

        elif tool_name == "notify_class":
            cn = args.get("class_name", "")
            msg = args.get("message", "")
            if args.get("type") == "late":
                m = re.search(r'(\d+)', msg)
                return set_running_late(db, user, cn, int(m.group(1)) if m else 5)
            return send_announcement(db, user, cn, msg)

        elif tool_name == "ring_bell":
            if user.role.rank < Role.ACADEMIC_MASTER.rank:
                return {"success": False, "reason": "Only Academic Master or higher can ring the bell."}
            return _ring_bell_manual(db, user, args.get("pattern", "single").upper())

        elif tool_name == "manage_request":
            action = args.get("action", "").lower()
            if action == "request": return request_substitute(db, user, args.get("class_name",""), period_number=args.get("period"), reason=args.get("reason"))
            elif action == "deny": return deny_request(db, user, args.get("request_id",""))
            elif action == "approve": return approve_request(db, user, args.get("request_id",""))
            elif action in ("pending","list"): return get_pending_requests(db)
            return {"error": f"Unknown action: {action}"}

        elif tool_name == "assign_teacher":
            return assign_teacher_to_class(db, user, args.get("teacher_name",""), args.get("subject",""), args.get("class_name",""))

        elif tool_name == "school_event":
            et = args.get("event_type","").lower()
            td = None
            if args.get("date"):
                try: td = date.fromisoformat(args["date"])
                except: pass
            if et == "cancel_day":
                cn = args.get("class_name", "")
                if cn.lower() in ("all", "school", "whole school", "everyone", ""):
                    # Cancel ALL classes for the day
                    return _cancel_school_day(db, user, td, args.get("reason"))
                return cancel_class_day(db, user, cn, td, args.get("reason"))
            if et == "modify_bell":
                slot_label = args.get("class_name", "")
                minutes = args.get("minutes", 10)
                weekday = td.weekday() if td else None
                return modify_bell_time(db, user, slot_label, minutes, weekday, args.get("reason"))
            if et == "cancel_assembly":
                # Cancel assembly = set its duration to 0 and shift everything earlier
                weekday = td.weekday() if td else None
                return modify_bell_time(db, user, "Assembly", 0, weekday, args.get("reason") or "Assembly cancelled")
            if et in ("holiday","early_closure","assembly_insert"):
                if user.role.rank < Role.HEAD_MASTER.rank:
                    return {"success":False,"reason":"Only Head Master can declare school-wide events."}
                return _create_school_event(db, user, et, args.get("class_name"), td, args.get("reason"))
            return {"error": f"Unknown event: {et}. Available: cancel_day, modify_bell, cancel_assembly, holiday, early_closure"}

        return {"error": f"Unknown tool: {tool_name}"}
    except Exception as e:
        return {"error": f"Error: {str(e)}"}


# ════════════════════════════════════════════════════════════════
#  QUERY-TOOL HANDLERS (Task 3.1) — thin (db, user, args) -> dict wrappers
# ════════════════════════════════════════════════════════════════
#
# Read-only handlers for the 9 query tools. Each wires a catalogue tool onto the
# corresponding `timetable_ops` read function. They run immediately — no
# confirmation, no commit, no push. All timetable reads flow through
# `timetable_ops`, which sources live state from `ActiveWeekTimetable` (R9.1).
# Behaviour is extracted verbatim from `_legacy_execute_tool` so the only change
# is the new tool names and the `scope` enum (the legacy `week` boolean maps to
# `scope == "week"`). Registered at module load via `register_handler` below so
# `execute_tool` dispatches to them.


def _h_lookup_timetable(db: Session, user: User, args: dict) -> dict:
    """Class/teacher/own timetable for a named day or the whole week (R5.1, R8.1, R8.3, R9.1).

    ``week='next'`` reads next week's plannable tables (work item I): a next-week
    target date resolves to a ``week_start`` of next Monday, so the timetable_ops
    reads fall through to the NextWeek* tables automatically.
    """
    who = (args.get("who") or "").strip()
    day_str = args.get("day", "today")
    week = args.get("scope") == "week"
    next_week = (args.get("week") or "this").lower() == "next"
    subject_q = (args.get("subject") or "").strip()
    period_arg = args.get("period")
    try:
        period_arg = int(period_arg) if period_arg not in (None, "") else None
    except (TypeError, ValueError):
        period_arg = None
    # A model sometimes supplies period=0 (or negative) when it means "no specific
    # period". Treat anything < 1 as no filter so we never answer "there is no
    # period 0".
    if period_arg is not None and period_arg < 1:
        period_arg = None

    # An explicit calendar date (YYYY-MM-DD) overrides day/week entirely.
    explicit_date = None
    if args.get("date"):
        try:
            explicit_date = date.fromisoformat(str(args["date"]).strip())
        except ValueError:
            explicit_date = None

    # Resolve a named day to a weekday; "today" (or unknown) → today's weekday,
    # which is None on weekends so we can ask the user which weekday they mean.
    weekday = _day_to_weekday(day_str)
    if weekday is None:
        wd = date.today().weekday()
        weekday = wd if wd <= 4 else None
    # Anchor the weekday to THIS (or NEXT) week's Monday. This fixes the previous
    # double-advance where a mid-week named day rolled forward AND the next-week
    # +7 pushed it a whole week past the generated next-week tables (empty read).
    if explicit_date is not None:
        target_date = explicit_date
    else:
        target_date = _week_anchored_date(weekday, next_week)

    # The target day must be inside the live window. Reads may VIEW a past
    # this-week day (its periods show as 'Ended'); only writes block the past.
    if target_date is not None:
        _ok, _msg = is_day_reachable(target_date, today=date.today(), allow_past=True)
        if not _ok:
            return {"message": _msg}

    if _is_class_name(who):
        if week:
            # Whole-week scope returns the full week from the LIVE tables for the
            # right week (this/next), so cancelled/postponed periods are included.
            wk_start = _week_anchored_date(0, next_week)  # Monday of this/next week
            return get_weekly_timetable(db, who, week_start=wk_start)
        if target_date is None:
            return {"message": "Today is a weekend. Which day would you like? (Monday-Friday)"}
        data = get_class_timetable(db, who, target_date)
        if not data or (len(data) == 1 and data[0].get("error")):
            return {"message": (data[0]["error"] if data and data[0].get("error") else "No timetable found.")}
        # Focused question → return only the matching period(s)/subject so the
        # answer is precise (not a whole-day dump). No match → a plain message
        # the model relays as a clear "No".
        if subject_q or period_arg is not None:
            matched = _filter_class_timetable(data, subject_q, period_arg)
            if matched:
                return {"timetable": matched, "subject_query": subject_q}
            what = subject_q or (f"period {period_arg}" if period_arg is not None else "that")
            return {"message": f"There is no {what} period for {who} on that day."}
        return {"timetable": data}

    # Teacher / "me" lookups
    if who.lower() in ("me", "my", "mine", "my schedule"):
        if week:
            weekly = {}
            for wd in range(5):
                d = _week_anchored_date(wd, next_week)
                s = get_teacher_schedule(db, user, d)
                if s:
                    weekly[["Mon", "Tue", "Wed", "Thu", "Fri"][wd]] = s
            return {"teacher": user.display_name, "weekly": weekly}
        if target_date is None:
            return {"message": "Today is a weekend. Which day would you like?"}
        data = get_teacher_schedule(db, user, target_date)
        return {"schedule": data} if data else {"message": "No periods for this day."}

    if week:
        from app.services.timetable_ops import get_named_teacher_week as _gntw
        return _gntw(db, who, next_week)
    return get_teacher_info(db, who, target_date)


def _h_lookup_person(db: Session, user: User, args: dict) -> dict:
    """Staff profile + contact details (R5.2)."""
    return get_user_details(db, args.get("name", ""))


def _h_lookup_subject(db: Session, user: User, args: dict) -> dict:
    """Who teaches a subject and where (R5.3). With class_name, restrict to that
    class. If the model mistakes a CLASS for the subject (e.g. asks for a class's
    subjects via this tool), route to that class's subject list instead."""
    subject = (args.get("subject") or "").strip()
    cls = args.get("class_name") or args.get("class")
    if cls:
        return find_teacher_for_subject(db, subject, cls)
    if _is_class_name(subject):
        # "what subjects does Form 1A take" mis-routed here → answer it correctly.
        return get_class_subjects(db, subject)
    return get_subject_info(db, subject)


def _h_school_status(db: Session, user: User, args: dict) -> dict:
    """Live school status; with class_name, what that class is doing now (R5.4).
    With at_time (HH:MM), what is happening at that specific clock time (A2)."""
    cls = (args.get("class_name") or args.get("who") or "").strip()
    at_time = (args.get("at_time") or "").strip()
    if at_time:
        return get_period_at_time(db, at_time, class_name=cls if cls and _is_class_name(cls) else None)
    if cls and _is_class_name(cls):
        return get_class_current_period(db, cls)
    status = get_today_status(db)
    status["current_period_detail"] = get_current_period(db)
    return status


def _h_bell_schedule(db: Session, user: User, args: dict) -> dict:
    """Daily bell timing (R5.5), with optional day/next-week selection."""
    next_week = (args.get("week") or "this").lower() == "next"
    weekday = _day_to_weekday(args.get("day", "today"))
    if weekday is None:
        wd = date.today().weekday()
        weekday = wd if wd <= 4 else 0
    today = date.today()
    monday = today - timedelta(days=today.weekday())
    if next_week:
        monday += timedelta(days=7)
    return get_bell_schedule(db, weekday=weekday, week_start=monday)


def _h_list_staff(db: Session, user: User, args: dict) -> dict:
    """Staff directory with roles + workload (R5.6)."""
    return get_staff_directory(db, args.get("role_filter"))


def _h_search_info(db: Session, user: User, args: dict) -> dict:
    """General school info — classes/subjects/overview/admins (R5.7). With
    class_name, list the subjects (and teachers) that class takes."""
    cls = args.get("class_name") or args.get("class")
    if cls:
        return get_class_subjects(db, cls)
    return search_school_info(db, args.get("query", "overview"))


def _h_check_availability(db: Session, user: User, args: dict) -> dict:
    """Report who/what is free at a period/day — read only (R5.8)."""
    period_num = args.get("period", 1)
    weekday = _day_to_weekday(args.get("day", "today"))
    if weekday is None:
        weekday = date.today().weekday()
        if weekday > 4:
            weekday = 0  # Default a weekend "today" to Monday (legacy behaviour).
    room = args.get("room")
    if room:
        return get_room_availability(db, room, period_num, weekday)
    return get_available_teachers(db, period_num, weekday)


def _h_get_history(db: Session, user: User, args: dict) -> dict:
    """Recent command-log records (R5.9)."""
    return get_command_history(db, args.get("user"), args.get("limit", 10))


def _h_list_changes(db: Session, user: User, args: dict) -> dict:
    """Schedule changes/events for a week or day, optionally per class."""
    next_week = (args.get("week") or "this").lower() == "next"
    weekday = _day_to_weekday(args.get("day")) if args.get("day") else None
    today = date.today()
    monday = today - timedelta(days=today.weekday())
    if next_week:
        monday += timedelta(days=7)
    return get_schedule_changes(db, week_start=monday, weekday=weekday, class_name=args.get("class_name"))


# Register all 9 query handlers so `execute_tool` dispatches to them.
register_handler("lookup_timetable", _h_lookup_timetable)
register_handler("lookup_person", _h_lookup_person)
register_handler("lookup_subject", _h_lookup_subject)
register_handler("school_status", _h_school_status)
register_handler("bell_schedule", _h_bell_schedule)
register_handler("list_staff", _h_list_staff)
register_handler("search_info", _h_search_info)
register_handler("check_availability", _h_check_availability)
register_handler("get_history", _h_get_history)
register_handler("list_changes", _h_list_changes)


# ════════════════════════════════════════════════════════════════
#  WRITE-TOOL HANDLERS — modify_period (Task 4.1)
# ════════════════════════════════════════════════════════════════
#
# `modify_period` is structured as a **two-phase** write tool so the SAME logic
# backs Phase 1 (preview) and Phase 2 (commit). It is registered via
#   register_handler("modify_period", <preview>, commit=<commit>)
# so the *handler* slot holds the preview callable (the Phase-1 default that
# `execute_tool` dispatches to today) and the *commit* slot holds the DB-writing
# callable (used by `confirm_action` in task 4.10). Both share the signature
# (db, user, args) -> dict.
#
# How "validate in preview, write in commit" avoids double-applying
# -----------------------------------------------------------------
# The existing `timetable_ops` write functions (postpone_period / cancel_period
# / swap_periods) validate AND commit together: each first calls
# `validate_teacher_action(...)` (a pure, read-only RBAC + scheduling check that
# performs NO writes and NO commit) and only then mutates `ActiveWeekTimetable`
# and adds a `ScheduleOverride`.
#
#   * PREVIEW calls `validate_teacher_action(...)` DIRECTLY — exactly the same
#     read-only check the write functions use internally — to confirm RBAC /
#     conflicts and to build the human-readable summary. It never calls the
#     timetable_ops write functions, so it writes NOTHING to the DB.
#   * COMMIT calls the timetable_ops write functions, which re-run the same
#     read-only validation and then perform the single DB write.
#
# Validation therefore runs at most twice (once for the preview summary, once
# inside the commit), but the *mutation* happens exactly once (only in commit),
# so there is no double-application of the change. This is the clean split the
# design's "Thrust 1.B.2 — Two-phase preview/confirm" requires.
#
# Preview return shape (so task 4.9 can build the needs_confirmation envelope)
# ----------------------------------------------------------------------------
#   * Valid preview  -> {"success": True, "preview": True, "summary": <str>,
#                        "tool": "modify_period"}
#   * RBAC/conflict rejection (validate_teacher_action failed)
#                    -> {"success": False, "reason": <str>}   (flows back per R7.x)
#   * Missing conditional-required param
#                    -> {"error": "missing_parameter", "missing": [...], ...} (R2.7)
#   * Weekend "today" guard
#                    -> {"success": False, "reason": "...specify a weekday..."} (R8.2)
# Task 4.9 wraps the valid-preview dict into the
# {"status":"needs_confirmation","pending_id":...,"action_summary": summary,...}
# envelope and stores a PendingAction; the rejection / error shapes are returned
# to the user as-is (and must NOT create a PendingAction).


def _on_day_suffix(target_date: date | None) -> str:
    """Human-readable ' on <Weekday>' suffix, empty when the date is today/unset."""
    if target_date is None:
        return ""
    return f" on {target_date.strftime('%A')}"


def _is_next_week_target(target_date: date | None) -> bool:
    """True if ``target_date`` falls in a week after the current (live) week.

    Used for scope-correct pushes (work item J): a next-week change must commit
    to the next-week tables WITHOUT refreshing any live display, since next week
    is not on screen yet.
    """
    if target_date is None:
        return False
    today = date.today()
    this_monday = today - timedelta(days=today.weekday())
    target_monday = target_date - timedelta(days=target_date.weekday())
    return target_monday > this_monday


def _parse_iso_date(args: dict) -> date | None:
    """Parse an explicit YYYY-MM-DD ``date`` argument, or None if absent/invalid."""
    s = args.get("date")
    if not s:
        return None
    try:
        return date.fromisoformat(str(s).strip())
    except (ValueError, TypeError):
        return None


def _live_date_range() -> tuple[date, date]:
    """The window covered by the live tables: this week's Monday → next week's Friday."""
    today = date.today()
    this_monday = today - timedelta(days=today.weekday())
    next_friday = this_monday + timedelta(days=11)
    return this_monday, next_friday


def _date_out_of_range_msg(d: date | None) -> str | None:
    """Friendly message if a date is outside the this-week/next-week live window."""
    if d is None:
        return None
    lo, hi = _live_date_range()
    if d < lo or d > hi:
        return (
            f"I can only see this week and next week "
            f"({lo.strftime('%a %d %b')} – {hi.strftime('%a %d %b')}). "
            f"{d.strftime('%a %d %b %Y')} is outside that window, so I can't change it yet."
        )
    return None


def _period_label(db: Session, v) -> str:
    """'Period N (Subject)' for a validated period, or 'Period N' if unknown (UX:
    show the subject alongside the period in every preview/confirmation)."""
    te = getattr(v, "timetable_entry", None)
    n = te.period_number if te else None
    subj = ""
    try:
        from app.models.db_models import Subject
        sid = te.subject_id if te else None
        if sid:
            s = db.get(Subject, sid)
            subj = s.name if s else ""
    except Exception:
        subj = ""
    return f"Period {n} ({subj})" if subj else f"Period {n}"


def _modify_period_resolve(args: dict) -> tuple[dict | None, dict | None]:
    """Shared preview/commit resolution: weekend guard + conditional-required + day.

    Returns ``(error, None)`` if the call must stop early (weekend guard or a
    missing conditional-required parameter), else ``(None, resolved)`` where
    ``resolved`` is a normalized dict of the parameters both phases need. This
    runs in BOTH phases so the preview and the commit agree on exactly what
    would change / is changing.
    """
    action = (args.get("action") or "").lower()
    day_str = args.get("day")
    explicit_date = _parse_iso_date(args)

    # ── Explicit calendar date overrides day/week entirely (A1) ──
    # If the user named a date (YYYY-MM-DD), it must be honored for writes too —
    # and guarded against the live window (past is closed, only this/next week).
    if explicit_date is not None:
        ok, msg = is_day_reachable(explicit_date, today=date.today())
        if not ok:
            return ({"success": False, "reason": msg}, None)

    # ── Weekend guard (R8.2) ────────────────────────────────────
    # If today is Sat/Sun and the user did not name a weekday OR an explicit
    # date, refuse and change nothing — ask for an explicit weekday.
    if (
        explicit_date is None
        and date.today().weekday() > 4
        and (not day_str or day_str == "today")
    ):
        return (
            {
                "success": False,
                "reason": (
                    "Today is a weekend. Please specify which weekday "
                    "(Monday–Friday) you want to modify."
                ),
            },
            None,
        )

    # ── Conditional-required params (R2.7) ──────────────────────
    # postpone needs `minutes`; swap needs `swap_with`. (action/class_name are
    # already enforced by execute_tool from the catalogue `required` list.)
    missing: list[str] = []
    if action in ("postpone", "extend", "shorten") and args.get("minutes") in (None, ""):
        missing.append("minutes")
    if action == "swap" and args.get("swap_with") in (None, ""):
        missing.append("swap_with")
    if missing:
        return (
            {
                "error": "missing_parameter",
                "tool": "modify_period",
                "missing": missing,
                "message": f"Missing required parameter(s): {', '.join(missing)}.",
            },
            None,
        )

    # ── Resolve the target date from the named day ──────────────
    # An explicit calendar date (A1) wins; else `day` unspecified/"today" on a
    # WEEKDAY -> None -> timetable_ops defaults to today, and a named weekday
    # resolves to that weekday's date (this week, shifted +7 for next week).
    if explicit_date is not None:
        target_date = explicit_date
    else:
        weekday = _day_to_weekday(day_str) if day_str else None
        wk = (args.get("week") or "").lower()

        # ── Named weekday → anchor to the correct week (work item I) ──
        # _week_anchored_date lands EXACTLY in this/next week. Using the old
        # roll-forward + "+7 for next" double-counted on weekends (e.g. on a
        # Saturday "next Monday" became the Monday after next, falling outside
        # the next-week window).
        if weekday is not None:
            if wk == "next":
                target_date = _week_anchored_date(weekday, next_week=True)
            elif wk == "this":
                target_date = _week_anchored_date(weekday, next_week=False)
            else:
                target_date = _weekday_to_date(weekday)  # bare weekday → upcoming
        else:
            # No weekday named: default to today; for next week with no day,
            # use today's weekday in next week.
            target_date = None
            if wk == "next":
                base = _weekday_to_date(date.today().weekday())
                target_date = (base or date.today()) + timedelta(days=7)

    # Final guard: the resolved date must be inside the live window (past/closed
    # days and beyond-next-week are refused) — for named days too, not just dates.
    if target_date is not None:
        ok, msg = is_day_reachable(target_date, today=date.today())
        if not ok:
            return ({"success": False, "reason": msg}, None)

    resolved = {
        "action": action,
        "class_name": args.get("class_name", ""),
        "subject": args.get("subject"),
        "period": args.get("period"),
        "minutes": args.get("minutes"),
        "swap_with": args.get("swap_with"),
        "reason": args.get("reason"),
        "target_date": target_date,
    }
    return (None, resolved)


def _to_int(v) -> int | None:
    try:
        return int(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _resolve_cancel_dates(args: dict) -> list[date]:
    """Resolve which calendar dates a (possibly batch) cancel spans.

    * an explicit weekday (not "today")      -> that single date (shifted +7 if week="next")
    * no day + week="next"                    -> all 5 weekdays of NEXT week
    * no day + explicit week="this"           -> all 5 weekdays of THIS week
    * "today" / nothing                       -> today only
    Weekend "today" yields [] so callers ask for a weekday.
    """
    raw_day = args.get("day")
    raw_week = args.get("week")
    explicit_date = _parse_iso_date(args)
    if explicit_date is not None:
        return [explicit_date]
    if raw_day and raw_day != "today":
        wd = _day_to_weekday(raw_day)
        if wd is None:
            return []
        wk = (raw_week or "").lower()
        if wk == "next":
            d = _week_anchored_date(wd, next_week=True)
        elif wk == "this":
            d = _week_anchored_date(wd, next_week=False)
        else:
            d = _weekday_to_date(wd)  # bare weekday → the upcoming occurrence
        return [d] if d is not None else []
    # No specific weekday named.
    if (raw_week or "").lower() in ("this", "next"):
        today = date.today()
        monday = today - timedelta(days=today.weekday())
        if raw_week.lower() == "next":
            monday = monday + timedelta(days=7)
        return [monday + timedelta(days=i) for i in range(5)]
    # "today" or unspecified → today only (skip weekends).
    today = date.today()
    return [today] if today.weekday() <= 4 else []


# Period actions that support BULK/scoped application (period omitted). swap is
# excluded — it is inherently a pairwise operation needing two explicit periods.
_BATCH_ACTIONS = {"cancel", "postpone", "extend", "shorten", "self_study"}

# class_name values that mean "the caller's own".
_OWN_CLASS_WORDS = {"", "me", "my", "mine", "myself", "i", "my period", "my class", "my lesson"}


def _resolve_target_date_for_args(args: dict) -> date | None:
    """The calendar date a single-period change targets (mirrors _modify_period_resolve)."""
    explicit = _parse_iso_date(args)
    if explicit is not None:
        return explicit
    day_str = args.get("day")
    wd = _day_to_weekday(day_str) if day_str else None
    wk = (args.get("week") or "").lower()
    if wd is not None:
        if wk == "next":
            return _week_anchored_date(wd, next_week=True)
        if wk == "this":
            return _week_anchored_date(wd, next_week=False)
        return _weekday_to_date(wd)
    if wk == "next":
        base = _weekday_to_date(date.today().weekday())
        return (base or date.today()) + timedelta(days=7)
    return date.today() if date.today().weekday() <= 4 else None


def _maybe_resolve_own_period_class(db: Session, user: User, args: dict) -> None:
    """For 'cancel my period N', fill class_name from the caller's own timetable.

    A single-period change needs a real class, but users naturally say "my
    period 7". When class_name is 'me'/blank and a specific period is given, we
    look up the caller's own schedule for the target day and set class_name to
    the class that period belongs to — so the model needn't chain a lookup. No-op
    if it can't be resolved (validation then asks/refuses normally). Mutates args.
    """
    cn = (args.get("class_name") or "").strip().lower()
    period = args.get("period")
    if period in (None, "") or cn not in _OWN_CLASS_WORDS:
        return
    try:
        p = int(period)
    except (TypeError, ValueError):
        return
    if p < 1:
        return
    td = _resolve_target_date_for_args(args)
    if td is None:
        return
    try:
        schedule = get_teacher_schedule(db, user, td)
    except Exception:
        return
    match = next((row for row in schedule if row.get("period") == p), None)
    if match and match.get("class"):
        args["class_name"] = match["class"]


def _bulk_modify_summary(action: str, minutes: int | None, targets: list[dict]) -> str:
    """Build a concise, findings-style preview summary for a batch period change."""
    n = len(targets)
    shown = targets[:8]
    parts = [
        f"{t['class_name']} P{t['period']} ({t['subject']}, {t['weekday']} {t['start']})"
        for t in shown
    ]
    more = f" …and {n - 8} more" if n > 8 else ""
    noun = "period" if n == 1 else "periods"
    lead = {
        "cancel": f"Cancel {n} {noun}",
        "postpone": f"Postpone {n} {noun} by {minutes} minutes",
        "extend": f"Extend {n} {noun} by {minutes} minutes",
        "shorten": f"Shorten {n} {noun} by {minutes} minutes",
        "self_study": f"Set {n} {noun} to self-study",
    }.get(action, f"Update {n} {noun}")
    return f"{lead}: " + "; ".join(parts) + more + "."


def _bulk_modify_preview(db: Session, user: User, args: dict) -> dict:
    """PREVIEW for a multi-period change (period omitted): enumerate + summarize."""
    action = (args.get("action") or "").lower()
    minutes = _to_int(args.get("minutes"))
    if action in ("postpone", "extend", "shorten") and minutes is None:
        return {
            "error": "missing_parameter", "tool": "modify_period", "missing": ["minutes"],
            "message": "Missing required parameter(s): minutes.",
        }
    dates = _resolve_cancel_dates(args)
    # Drop past/out-of-window dates (closed days are not modifiable).
    reachable = [d for d in dates if is_day_reachable(d, today=date.today())[0]]
    if dates and not reachable:
        _ok, _msg = is_day_reachable(dates[0], today=date.today())
        return {"success": False, "reason": _msg or "That day is outside the window I can change."}
    dates = reachable
    if not dates:
        return {
            "success": False,
            "reason": "Today is a weekend — please tell me which weekday (Monday–Friday) to change.",
        }
    # Explicit date must be inside the live window.
    _ed = _parse_iso_date(args)
    if _ed is not None:
        _ok, _msg = is_day_reachable(_ed, today=date.today())
        if not _ok:
            return {"success": False, "reason": _msg}
    targets = enumerate_cancelable_periods(
        db, user,
        class_name=args.get("class_name", ""),
        subject_code=args.get("subject"),
        after_period=_to_int(args.get("after_period")),
        dates=dates,
    )
    if not targets:
        return {"success": False, "reason": "I couldn't find any matching periods for that request."}
    return {
        "success": True, "preview": True,
        "summary": _bulk_modify_summary(action, minutes, targets), "tool": "modify_period",
    }


def _bulk_modify_commit(db: Session, user: User, args: dict) -> dict:
    """COMMIT for a multi-period change: apply each resolved target, push per class."""
    action = (args.get("action") or "").lower()
    minutes = _to_int(args.get("minutes"))
    dates = [d for d in _resolve_cancel_dates(args) if is_day_reachable(d, today=date.today())[0]]
    targets = enumerate_cancelable_periods(
        db, user,
        class_name=args.get("class_name", ""),
        subject_code=args.get("subject"),
        after_period=_to_int(args.get("after_period")),
        dates=dates,
    )
    if not targets:
        return {"success": False, "reason": "No matching periods found to update."}

    reason = args.get("reason")
    applied = 0
    failed = 0
    current_week_classes: set[str] = set()
    touched_today = False
    for t in targets:
        cn, p, d = t["class_name"], t["period"], t["date"]
        if action == "cancel":
            res = cancel_period(db, user, cn, None, p, target_date=d, reason=reason)
        elif action == "postpone":
            res = postpone_period(db, user, cn, None, p, minutes, target_date=d, reason=reason)
        elif action == "extend":
            res = extend_period(db, user, cn, None, p, minutes, target_date=d, reason=reason)
        elif action == "shorten":
            res = shorten_period(db, user, cn, None, p, minutes, target_date=d, reason=reason)
        elif action == "self_study":
            res = set_self_study(db, user, cn, None, p, target_date=d, reason=reason)
        else:
            res = {"success": False}
        if res.get("success") is True:
            applied += 1
            if not _is_next_week_target(d):
                current_week_classes.add(cn)
                if d == date.today():
                    touched_today = True
        else:
            failed += 1

    # Scope-correct push (R11): per current-week class; one all-displays push when many.
    if len(current_week_classes) >= 4:
        notifier.push_all_update()
    else:
        for cn in current_week_classes:
            notifier.push_class_update(cn)
    # Refresh today's live ring/reminder jobs once if any change landed on today.
    if touched_today:
        try:
            from app.services import bell_scheduler
            bell_scheduler.reschedule_today()
        except Exception:
            pass

    if applied == 0:
        return {"success": False, "reason": "None of the matching periods could be updated."}
    verb = {
        "cancel": "Cancelled", "postpone": "Postponed", "extend": "Extended",
        "shorten": "Shortened", "self_study": "Set to self-study",
    }.get(action, "Updated")
    msg = f"{verb} {applied} period(s)."
    if failed:
        msg += f" {failed} could not be updated (already changed or not permitted)."
    return {"success": True, "message": msg, "applied": applied, "failed": failed}


def _h_modify_period_preview(db: Session, user: User, args: dict) -> dict:
    """PREVIEW (Phase 1): validate + summarize, commit NOTHING (R6.7, R8.2, R2.7).

    Resolves the weekend guard and conditional-required params, runs the
    read-only `validate_teacher_action` RBAC/scheduling check, and builds a
    human-readable summary of what WOULD change. Writes nothing to the DB.
    """
    # "my period 7" → resolve the caller's own class at that period first.
    _maybe_resolve_own_period_class(db, user, args)

    # Batch period change: a batch-capable action with NO single period → multi-
    # period scope ("postpone all my Form 2B periods today", "self-study all my
    # Physics periods next week", "cancel everything after period 3", admin
    # "cancel all of Monday's events"). swap is excluded (needs two periods).
    if (args.get("action") or "").lower() in _BATCH_ACTIONS and args.get("period") in (None, ""):
        return _bulk_modify_preview(db, user, args)

    err, r = _modify_period_resolve(args)
    if err is not None:
        return err

    action = r["action"]
    cn = r["class_name"]
    td = r["target_date"]

    if action == "postpone":
        v = validate_teacher_action(
            db, user, EventType.POSTPONE, class_name=cn, subject_code=r["subject"],
            period_number=r["period"], target_date=td, delta_minutes=r["minutes"],
        )
        if not v.ok:
            return {"success": False, "reason": v.reason}  # R7.1/7.2/7.3 flow back
        summary = (
            f"Postpone {_period_label(db, v)} for "
            f"{v.school_class.name} by {r['minutes']} minutes{_on_day_suffix(td)}."
        )
    elif action == "cancel":
        v = validate_teacher_action(
            db, user, EventType.CANCEL, class_name=cn, subject_code=r["subject"],
            period_number=r["period"], target_date=td,
        )
        if not v.ok:
            return {"success": False, "reason": v.reason}
        summary = (
            f"Cancel {_period_label(db, v)} for "
            f"{v.school_class.name}{_on_day_suffix(td)}."
        )
    elif action == "swap":
        period_a = r["period"] or 1
        period_b = r["swap_with"]
        v = validate_teacher_action(
            db, user, EventType.SWAP, class_name=cn, period_number=period_a, target_date=td,
        )
        if not v.ok:
            return {"success": False, "reason": v.reason}
        v2 = validate_teacher_action(
            db, user, EventType.SWAP, class_name=cn, period_number=period_b, target_date=td,
        )
        if not v2.ok:
            return {"success": False, "reason": v2.reason}
        summary = (
            f"Swap {_period_label(db, v)} with {_period_label(db, v2)} for "
            f"{v.school_class.name}{_on_day_suffix(td)}."
        )
    elif action in ("extend", "shorten"):
        ev = EventType.EXTEND if action == "extend" else EventType.SHORTEN
        v = validate_teacher_action(
            db, user, ev, class_name=cn, subject_code=r["subject"],
            period_number=r["period"], target_date=td, delta_minutes=r["minutes"],
        )
        if not v.ok:
            return {"success": False, "reason": v.reason}
        summary = (
            f"{action.title()} {_period_label(db, v)} for "
            f"{v.school_class.name} by {r['minutes']} minutes{_on_day_suffix(td)}."
        )
    elif action == "self_study":
        v = validate_teacher_action(
            db, user, EventType.SELF_STUDY, class_name=cn, subject_code=r["subject"],
            period_number=r["period"], target_date=td,
        )
        if not v.ok:
            return {"success": False, "reason": v.reason}
        summary = (
            f"Set {_period_label(db, v)} for "
            f"{v.school_class.name} to self-study{_on_day_suffix(td)}."
        )
    else:
        return {
            "error": "unknown_action",
            "tool": "modify_period",
            "message": f"Unknown action '{action}'. Use postpone, cancel, swap, extend, shorten, or self_study.",
        }

    # Valid, uncommitted preview. Task 4.9 adapts this into the
    # needs_confirmation/pending_id envelope and stores a PendingAction.
    return {"success": True, "preview": True, "summary": summary, "tool": "modify_period"}


def _announce_class(cn, message):
    """Refresh AND announce a change on one class display (board re-fetch + banner)."""
    if not cn:
        return
    notifier.push_class_update(str(cn))
    notifier.push_class_notification(str(cn), message)


def _announce_all(message):
    """Refresh AND announce a school-wide change on every class display."""
    notifier.push_all_update()
    notifier.push_all_notification(message)


def _h_modify_period_commit(db: Session, user: User, args: dict) -> dict:
    """COMMIT (Phase 2): perform the real DB write via timetable_ops (R6.9, R9.2, R9.4).

    Dispatches the resolved action to postpone_period / cancel_period /
    swap_periods and returns their result dict UNCHANGED so RBAC
    {"success": False, "reason": ...} rejections flow straight back (R7.1–7.3)
    and a success persists to ActiveWeekTimetable + ScheduleOverride.
    """
    # "my period 7" → resolve the caller's own class at that period first.
    _maybe_resolve_own_period_class(db, user, args)

    # Batch period change commit (mirrors the preview branch above).
    if (args.get("action") or "").lower() in _BATCH_ACTIONS and args.get("period") in (None, ""):
        return _bulk_modify_commit(db, user, args)

    err, r = _modify_period_resolve(args)
    if err is not None:
        return err

    action = r["action"]
    cn = r["class_name"]
    td = r["target_date"]

    if action == "postpone":
        result = postpone_period(
            db, user, cn, r["subject"], r["period"], r["minutes"],
            target_date=td, reason=r["reason"],
        )
    elif action == "cancel":
        result = cancel_period(
            db, user, cn, r["subject"], r["period"], target_date=td, reason=r["reason"],
        )
    elif action == "swap":
        result = swap_periods(db, user, cn, r["period"] or 1, r["swap_with"], target_date=td)
    elif action == "extend":
        result = extend_period(db, user, cn, r["subject"], r["period"], r["minutes"],
                               target_date=td, reason=r["reason"])
    elif action == "shorten":
        result = shorten_period(db, user, cn, r["subject"], r["period"], r["minutes"],
                                target_date=td, reason=r["reason"])
    elif action == "self_study":
        result = set_self_study(db, user, cn, r["subject"], r["period"],
                                target_date=td, reason=r["reason"])
    else:
        return {
            "error": "unknown_action",
            "tool": "modify_period",
            "message": f"Unknown action '{action}'. Use postpone, cancel, swap, extend, shorten, or self_study.",
        }

    # Push-on-success only (R11.1): a successful postpone/cancel/swap refreshes
    # the affected class's display. A falsy result (RBAC/scheduling rejection)
    # never pushes (R11.5); previews never reach this commit path (R11.6).
    # Scope-correct (work item J): a NEXT-week change is not on any live display
    # yet, so it commits to the next-week table WITHOUT a live push; only a
    # current-week change refreshes the class display.
    # Module-attribute call style (`notifier.push_class_update`) keeps tests'
    # monkeypatches effective. Fire-and-forget: never awaited, never raises.
    if result.get("success") is True and not _is_next_week_target(td):
        _announce_class(cn, result.get("message") or result.get("summary") or ("Timetable updated for " + str(cn) + "."))
        # Refresh today's live ring/reminder jobs so a cancelled period stops
        # reminding and a retimed one shifts immediately (work item F).
        try:
            from app.services import bell_scheduler
            if td is None or td == date.today():
                bell_scheduler.reschedule_today()
        except Exception:
            pass
    return result


# Register modify_period: preview is the Phase-1 handler, commit is the Phase-2
# callable used by confirm_action (task 4.10).
register_handler("modify_period", _h_modify_period_preview, commit=_h_modify_period_commit)


# ════════════════════════════════════════════════════════════════
#  WRITE-TOOL HANDLERS — remaining write tools (Task 4.5)
# ════════════════════════════════════════════════════════════════
#
# The four remaining write tools (notify_class, ring_bell, manage_request,
# assign_teacher, school_event) follow the SAME two-phase shape established for
# modify_period in task 4.1:
#
#   register_handler(name, <preview>, commit=<commit>)
#
# where the *handler* slot holds the Phase-1 PREVIEW callable (validate + build a
# human-readable summary, write NOTHING) and the *commit* slot holds the Phase-2
# COMMIT callable (perform the real DB write via timetable_ops and return its
# result UNCHANGED). Both share the (db, user, args) -> dict signature.
#
# Preview return shape — identical to 4.1, so task 4.9 can wrap every write tool
# uniformly into the needs_confirmation/pending_id envelope:
#   * Valid preview  -> {"success": True, "preview": True, "summary": <str>, "tool": <name>}
#   * Rejection      -> {"success": False, "reason": <str>}
#   * Missing param  -> {"error": "missing_parameter", "missing": [...], ...}
#
# Where a tool's underlying timetable_ops function performs its OWN validation
# (RBAC + scheduling) and commit together, the preview re-uses the read-only
# parts of that validation (e.g. `validate_teacher_action`, a fuzzy class
# lookup, or a rank comparison) so it can reject early and write nothing, while
# the authoritative validation still runs again inside the commit's
# timetable_ops call. A few tools have NO read-only validation hook of their own
# (`ring_bell`, `assign_teacher`) — for those the preview is necessarily lighter
# (it does the rank/feasibility checks it CAN and builds the summary); the
# binding validation runs in commit. Each such tool is documented inline below.


# ---- notify_class — announcement | running-late (R6.2, R6.9) ----------------
#
# notify_class is the SOLE owner of running-late. type=announcement persists a
# CLASS_ANNOUNCEMENT override; type=late records the late shift via
# `set_running_late` (which runs `validate_teacher_action` and persists a
# RUNNING_LATE override) — both write to the schedule-override history on commit
# (R6.9). For type=late we parse the minutes out of the message (first integer,
# default 5), mirroring the legacy behaviour.


def _notify_class_minutes(message: str) -> int:
    """Parse the running-late minutes from the message — first integer, default 5."""
    m = re.search(r"(\d+)", message or "")
    return int(m.group(1)) if m else 5


def _h_notify_class_preview(db: Session, user: User, args: dict) -> dict:
    """PREVIEW: validate + summarize, write NOTHING (R6.2)."""
    from sqlalchemy import select
    from app.models.db_models import SchoolClass

    cn = (args.get("class_name") or "").strip()
    msg = args.get("message") or ""
    kind = (args.get("type") or "announcement").lower()

    # School-wide announcement: class_name = all/school/everyone.
    # Broadcasting to EVERY class display is a leadership action — an ordinary
    # teacher may notify their own classes but not the whole school.
    if kind != "late" and cn and cn.lower() in _WHOLE_SCHOOL:
        if user.role.rank < Role.ACADEMIC_MASTER.rank:
            return {"success": False,
                    "reason": "Only Academic Master or higher can announce to the whole school."}
        return {"success": True, "preview": True,
                "summary": f"Announce to ALL classes: {msg}", "tool": "notify_class"}

    if kind == "late":
        # Same read-only RBAC/scheduling check set_running_late runs internally.
        minutes = _notify_class_minutes(msg)
        v = validate_teacher_action(db, user, EventType.RUNNING_LATE, class_name=cn)
        if not v.ok:
            return {"success": False, "reason": v.reason}
        summary = (
            f"Notify {v.school_class.name} you are running {minutes} minutes late."
        )
    else:
        # Announcement to a single class: the class must exist AND the sender must
        # be entitled to address it. Teachers/class teachers are limited to classes
        # they are assigned to; Academic Master and above may address any class.
        school_class = db.scalar(
            select(SchoolClass).where(SchoolClass.name.ilike(f"%{cn}%"))
        )
        if not school_class:
            return {"success": False, "reason": f"No class found matching '{cn}'."}
        if user.role.rank < Role.ACADEMIC_MASTER.rank:
            from app.models.db_models import TeachingAssignment

            assigned = db.scalar(
                select(TeachingAssignment).where(
                    TeachingAssignment.teacher_id == user.id,
                    TeachingAssignment.class_id == school_class.id,
                )
            )
            if assigned is None:
                return {
                    "success": False,
                    "reason": (
                        f"You are not assigned to {school_class.name}, so you cannot "
                        f"send it an announcement."
                    ),
                }
        summary = f"Announce to {school_class.name}: {msg}"

    return {"success": True, "preview": True, "summary": summary, "tool": "notify_class"}


def _h_notify_class_commit(db: Session, user: User, args: dict) -> dict:
    """COMMIT: perform the real DB write via timetable_ops, result unchanged (R6.2, R6.9).

    On success, push the announcement / running-late message to the class
    display so the screen shows it (R11.2). Push-on-success only: a rejected
    notification (no matching class / RBAC) never pushes (R11.5), and previews
    never reach this path (R11.6). Fire-and-forget via the module attribute.
    """
    cn = (args.get("class_name") or "").strip()
    msg = args.get("message") or ""
    kind = (args.get("type") or "announcement").lower()

    # School-wide announcement: record a BROADCAST + push to every display.
    # Re-check rank here as defence-in-depth (the preview already checked it).
    if kind != "late" and cn and cn.lower() in _WHOLE_SCHOOL:
        if user.role.rank < Role.ACADEMIC_MASTER.rank:
            return {"success": False,
                    "reason": "Only Academic Master or higher can announce to the whole school."}
        result = broadcast_announcement(db, user, msg)
        if result.get("success") is True:
            notifier.push_all_notification(msg)
            notifier.push_broadcast_notification(msg, kind="announcement")
            snap = notifier.connection_snapshot()
            classes = sorted((snap.get("display_classes") or {}).keys())
            d = snap.get("displays_total", 0)
            u = snap.get("notification_clients", 0)
            result["displays"] = d
            result["display_classes"] = classes
            result["notified_clients"] = u
            where = (" on " + ", ".join(classes)) if classes else ""
            result["message"] = str(result.get("message", "")) + " Delivered to " + str(d) + " class display(s)" + where + " and " + str(u) + " in-app client(s)."
        return result

    if kind == "late":
        result = set_running_late(db, user, cn, _notify_class_minutes(msg))
    else:
        result = send_announcement(db, user, cn, msg)

    if result.get("success") is True:
        # For type=late we push the late message text so the display shows it.
        notifier.push_class_notification(cn, msg)
        _n = notifier.display_listeners(result.get("class") or cn)
        result["displays"] = _n
        result["delivered"] = _n > 0
        if _n == 0:
            result["message"] = str(result.get("message", "")) + " (No display is connected for this class right now; it will show when a display reconnects.)"
    return result


register_handler("notify_class", _h_notify_class_preview, commit=_h_notify_class_commit)


# ---- ring_bell — manual bell ring (R6.3) ------------------------------------
#
# RBAC: only Academic Master or higher may ring the bell. `_ring_bell_manual`
# has NO internal rank check (the legacy executor gated it before calling), so
# the rank check IS the authoritative validation and must run in BOTH phases.
# The preview is otherwise light by nature — there is nothing to commit-validate
# beyond the rank and the pattern — so it does the rank check and builds the
# summary; commit re-checks rank then rings. The pattern is canonicalised to the
# uppercase `BellPattern` vocabulary.


def _ring_bell_pattern(args: dict) -> str:
    """Canonical uppercase bell pattern (defaults to SINGLE), from the BellPattern enum."""
    from app.models.enums import BellPattern

    raw = (args.get("pattern") or "SINGLE").upper()
    return raw if raw in BellPattern.__members__ else "SINGLE"


def _h_ring_bell_preview(db: Session, user: User, args: dict) -> dict:
    """PREVIEW: rank check + summary, write NOTHING (R6.3).

    Necessarily light: `_ring_bell_manual` exposes no read-only validation hook,
    so the rank check here is the authoritative gate (re-run in commit).
    
    SYSTEM_ADMIN (rank 3) holds an explicit manual-bell allowance per R3.2.
    """
    if user.role != Role.SYSTEM_ADMIN and user.role.rank < Role.ACADEMIC_MASTER.rank:
        return {"success": False, "reason": "Only Academic Master or higher can ring the bell."}
    pattern = _ring_bell_pattern(args)
    return {
        "success": True,
        "preview": True,
        "summary": f"Ring the school bell ({pattern}).",
        "tool": "ring_bell",
    }


def _h_ring_bell_commit(db: Session, user: User, args: dict) -> dict:
    """COMMIT: re-check rank (authoritative) then ring via _ring_bell_manual (R6.3).

    On success, push the canonical bell pattern to the bell monitors so the
    manual ring reaches the software bell in real time (R13.2). The pattern is
    already validated/uppercased by `_ring_bell_pattern` (a BellPattern member,
    default SINGLE — R13.4). A rejected ring (rank gate or manual failure) pushes
    nothing (R13.2). This call is independent of the scheduled-ring push, so a
    simultaneous scheduled + manual trigger produces two ring events (R13.3).
    Module-attribute call style keeps tests' monkeypatches effective; the push is
    fire-and-forget (never awaited, never raises).
    
    SYSTEM_ADMIN (rank 3) holds an explicit manual-bell allowance per R3.2.
    """
    if user.role != Role.SYSTEM_ADMIN and user.role.rank < Role.ACADEMIC_MASTER.rank:
        return {"success": False, "reason": "Only Academic Master or higher can ring the bell."}
    pattern = _ring_bell_pattern(args)
    result = _ring_bell_manual(db, user, pattern)
    if result.get("success") is True:
        notifier.push_bell_ring(pattern)
        if pattern == "CONTINUOUS":
            notifier.push_all_notification("EMERGENCY - follow staff instructions", emergency=True)
        n = notifier.bell_listeners()
        result["listeners"] = n
        result["delivered"] = n > 0
        if n > 0:
            result["message"] = "Bell ringing now (" + pattern.lower() + ") - delivered to " + str(n) + " connected bell device(s)."
        else:
            result["message"] = "Ring sent (" + pattern.lower() + "), but NO bell device is connected right now, so nothing will sound until a bell player/monitor reconnects."
    return result


register_handler("ring_bell", _h_ring_bell_preview, commit=_h_ring_bell_commit)


# ---- manage_request — request / approve / deny / pending (R6.4) -------------
#
# Owns arranging/requesting cover and managing existing requests (NOT the
# read-only availability lookup — that is check_availability).
#   * request  -> request_substitute  (validate_teacher_action + PENDING override)
#   * approve  -> approve_request      (rank >= Academic Master)
#   * deny     -> no timetable_ops deny function exists; returns a structured
#                 not-supported message in both phases.
#   * pending  -> get_pending_requests — effectively READ-ONLY listing. The
#                 preview returns the list DIRECTLY (no commit step, nothing to
#                 confirm); the commit also handles it defensively.


def _cover_target_date(args: dict):
    """Resolve the date a cover request targets from day/week args (shared by
    preview + commit). A named day anchors to this/next week; no day returns
    None so validation falls back to today."""
    weekday = _day_to_weekday(args.get("day")) if args.get("day") else None
    if weekday is None:
        return None
    next_week = (args.get("week") or "").lower() == "next"
    return _week_anchored_date(weekday, next_week)


def _h_manage_request_preview(db: Session, user: User, args: dict) -> dict:
    """PREVIEW: validate + summarize (or directly list pending), write NOTHING (R6.4)."""
    from app.models.db_models import ScheduleOverride
    from app.models.enums import OverrideStatus

    action = (args.get("action") or "").lower()

    if action == "request":
        cn = (args.get("class_name") or "").strip()
        if not cn:
            return {
                "error": "missing_parameter", "tool": "manage_request",
                "missing": ["class_name"],
                "message": "Missing required parameter(s): class_name.",
            }
        v = validate_teacher_action(
            db, user, EventType.REQUEST_SUBSTITUTE, class_name=cn,
            subject_code=None, period_number=args.get("period"), target_date=_cover_target_date(args),
        )
        if not v.ok:
            return {"success": False, "reason": v.reason}
        summary = (
            f"Request a substitute for {v.school_class.name} "
            f"{_period_label(db, v)}."
        )
        return {"success": True, "preview": True, "summary": summary, "tool": "manage_request"}

    if action == "approve":
        req_id = args.get("request_id") or ""
        if not req_id:
            return {
                "error": "missing_parameter", "tool": "manage_request",
                "missing": ["request_id"],
                "message": "Missing required parameter(s): request_id.",
            }
        if user.role.rank < Role.ACADEMIC_MASTER.rank:
            return {"success": False, "reason": "Only Academic Master or higher can approve requests."}
        override = db.get(ScheduleOverride, req_id)
        if not override:
            return {"success": False, "reason": "Request not found."}
        if override.status != OverrideStatus.PENDING:
            return {"success": False, "reason": f"Request is not pending (status: {override.status.value})."}
        return {
            "success": True, "preview": True,
            "summary": f"Approve request {req_id}.", "tool": "manage_request",
        }

    if action == "deny":
        req_id = args.get("request_id") or ""
        if not req_id:
            return {
                "error": "missing_parameter", "tool": "manage_request",
                "missing": ["request_id"],
                "message": "Missing required parameter(s): request_id.",
            }
        if user.role.rank < Role.ACADEMIC_MASTER.rank:
            return {"success": False, "reason": "Only Academic Master or higher can deny requests."}
        override = db.get(ScheduleOverride, req_id)
        if not override:
            return {"success": False, "reason": "Request not found."}
        if override.status != OverrideStatus.PENDING:
            return {"success": False, "reason": f"Request is not pending (status: {override.status.value})."}
        return {
            "success": True, "preview": True,
            "summary": f"Deny request {req_id}.", "tool": "manage_request",
        }

    if action in ("pending", "list"):
        # Read-only listing — return directly, no commit/confirmation needed.
        return get_pending_requests(db)

    return {
        "error": "unknown_action", "tool": "manage_request",
        "message": f"Unknown action '{action}'. Use request, approve, deny, or pending.",
    }


def _h_manage_request_commit(db: Session, user: User, args: dict) -> dict:
    """COMMIT: perform the real DB write via timetable_ops, result unchanged (R6.4).

    Push-on-success only (R11.3): a successful substitute *request* or *approve*
    refreshes the affected class's display via push_class_update. "deny" (not
    supported) and "pending" (read-only listing) cause no state change, so they
    never push. A rejected request/approve never pushes (R11.5); previews never
    reach this path (R11.6). Module-attribute call style keeps monkeypatches
    effective; fire-and-forget, never awaited.

    The affected class name comes from args for "request"; for "approve" it is
    derived from the approved override (request_id -> ScheduleOverride.class).
    The push is best-effort: it fires only when a class name can be resolved.
    """
    from app.models.db_models import ScheduleOverride

    action = (args.get("action") or "").lower()

    if action == "request":
        result = request_substitute(
            db, user, args.get("class_name", ""),
            period_number=args.get("period"), reason=args.get("reason"), target_date=_cover_target_date(args),
        )
        return result

    if action == "approve":
        req_id = args.get("request_id", "")
        result = approve_request(db, user, req_id)
        if result.get("success") is True:
            # Derive the affected class from the approved override (no class_name
            # in args). Best-effort: push only when the class is resolvable.
            override = db.get(ScheduleOverride, req_id) if req_id else None
            if override is not None and override.school_class is not None:
                notifier.push_class_update(override.school_class.name)
        return result

    if action == "deny":
        req_id = args.get("request_id", "")
        result = deny_request(db, user, req_id)
        return result
    if action in ("pending", "list"):
        return get_pending_requests(db)

    return {
        "error": "unknown_action", "tool": "manage_request",
        "message": f"Unknown action '{action}'. Use request, approve, deny, or pending.",
    }


register_handler("manage_request", _h_manage_request_preview, commit=_h_manage_request_commit)


# ---- assign_teacher — assign a teacher to a subject in a class (R6.5) -------
#
# `assign_teacher_to_class` performs fuzzy teacher/subject/class lookups, a
# duplicate-assignment check, AND the rank gate together with the write. Its
# only standalone read-only gate is the rank check, so the PREVIEW is
# necessarily LIGHTER: it enforces the rank gate and builds the summary from the
# requested names. The authoritative existence/duplicate validation runs inside
# the commit's `assign_teacher_to_class` call.


def _h_assign_teacher_preview(db: Session, user: User, args: dict) -> dict:
    """PREVIEW: rank check + summary, write NOTHING (R6.5). Lighter by nature."""
    if user.role.rank < Role.ACADEMIC_MASTER.rank:
        return {"success": False, "reason": "Only Academic Master or higher can assign teachers."}
    teacher = (args.get("teacher_name") or "").strip()
    subject = (args.get("subject") or "").strip()
    cn = (args.get("class_name") or "").strip()
    return {
        "success": True, "preview": True,
        "summary": f"Assign {teacher} to teach {subject} in {cn}.",
        "tool": "assign_teacher",
    }


def _h_assign_teacher_commit(db: Session, user: User, args: dict) -> dict:
    """COMMIT: perform the real DB write via timetable_ops, result unchanged (R6.5)."""
    cn = args.get("class_name", "")
    result = assign_teacher_to_class(
        db, user, args.get("teacher_name", ""), args.get("subject", ""), cn,
    )
    if result.get("success") is True:
        _announce_class(cn, result.get("message") or ("Teacher assignment updated for " + str(cn) + "."))
    return result


register_handler("assign_teacher", _h_assign_teacher_preview, commit=_h_assign_teacher_commit)


# ---- school_event — school-wide events (R6.6, R6.9) -------------------------
#
# event_type dispatch mirrors the legacy mapping:
#   * cancel_day      -> cancel_class_day (class-specific) OR _cancel_school_day
#                        (whole-school when class_name in {all,school,whole school,
#                        everyone,''}); both gate on rank internally.
#   * modify_bell     -> modify_bell_time(slot_label=class_name, minutes, weekday)
#   * cancel_assembly -> modify_bell_time("Assembly", 0, weekday)
#   * holiday /
#     early_closure   -> rank >= Head Master else reject; _create_school_event
#                        (`_create_school_event` has NO internal rank gate, so the
#                        Head-Master check runs in BOTH phases).
# Optional date parsed via date.fromisoformat. Rank checks are replicated in the
# preview so it can reject early and write nothing; the authoritative checks
# still run in commit (inside the timetable_ops functions, or — for holiday/
# early_closure — re-applied here before _create_school_event).

_WHOLE_SCHOOL = {"all", "school", "whole school", "everyone", ""}


def _event_date_suffix(target_date: date | None) -> str:
    """Human-readable ' on <full date>' suffix, empty when the date is today/unset."""
    if target_date is None:
        return ""
    return f" on {target_date.strftime('%A, %d %B %Y')}"


def _event_day_to_date(day, week):
    """Resolve a school_event day (today/tomorrow/mon-fri) to a concrete date."""
    d = (day or "").strip().lower()
    today = date.today()
    if d == "today":
        return today
    if d == "tomorrow":
        return today + timedelta(days=1)
    wd = _day_to_weekday(d)
    if wd is None:
        return None
    wk = (week or "").lower()
    if wk in ("this", "next"):
        return _week_anchored_date(wd, next_week=(wk == "next"))
    return _weekday_to_date(wd)


def _school_event_resolve(args: dict):
    """Normalize event_type and resolve the target DATE from an explicit date OR a
    relative day (today/tomorrow/mon-fri), deriving weekday + week so the change
    lands on the day the user meant (never a silent blank that defaults to today)."""
    et = (args.get("event_type") or "").lower()
    today = date.today()
    td = None
    if args.get("date"):
        try:
            td = date.fromisoformat(args["date"])
        except ValueError:
            td = None
    if td is None and args.get("day"):
        td = _event_day_to_date(args["day"], args.get("week"))
    if td is None and not (args.get("week") or "").strip():
        td = today

    if et == "modify_bell" and args.get("minutes") in (None, ""):
        return ({"error": "missing_parameter", "tool": "school_event", "missing": ["minutes"], "message": "Missing required parameter(s): minutes."}, None)
    if et == "late_start" and not (args.get("at_time") or "").strip():
        return ({"error": "missing_parameter", "tool": "school_event", "missing": ["at_time"], "message": "Missing required parameter(s): at_time (HH:MM)."}, None)
    week = (args.get("week") or "").lower()
    if week not in ("this", "next"):
        if td is not None:
            this_mon = today - timedelta(days=today.weekday())
            td_mon = td - timedelta(days=td.weekday())
            week = "next" if td_mon > this_mon else "this"
        else:
            week = "this"
    resolved = {
        "event_type": et,
        "class_name": args.get("class_name", ""),
        "minutes": args.get("minutes"),
        "at_time": (args.get("at_time") or "").strip(),
        "shift": (args.get("shift") or "keep").lower(),
        "reason": args.get("reason"),
        "target_date": td,
        "weekday": td.weekday() if td else None,
        "week": week,
        "from_day": _day_to_weekday(args.get("from_day")) if args.get("from_day") else None,
        "to_day": _day_to_weekday(args.get("to_day")) if args.get("to_day") else None,
    }
    return (None, resolved)



def _h_school_event_preview(db: Session, user: User, args: dict) -> dict:
    """PREVIEW: validate (incl. rank gates) + summarize, write NOTHING (R6.6)."""
    err, r = _school_event_resolve(args)
    if err is not None:
        return err

    et = r["event_type"]
    cn = r["class_name"] or ""
    td = r["target_date"]
    on = _event_date_suffix(td)
    if td is not None and et in ("cancel_day", "modify_bell", "cancel_assembly", "late_start"):
        if td < date.today():
            return {"success": False, "reason": "That date has already passed. Pick today or a future school day."}
        if td.weekday() > 4:
            return {"success": False, "reason": "That day is a weekend - there is no school bell to change."}


    if et == "cancel_day":
        if cn.lower() in _WHOLE_SCHOOL:
            if user.role.rank < Role.HEAD_MASTER.rank:
                return {"success": False, "reason": "Only Head Master or System Admin can cancel an entire school day."}
            return {
                "success": True, "preview": True,
                "summary": f"Cancel the entire school day{on}.", "tool": "school_event",
            }
        if user.role.rank < Role.ACADEMIC_MASTER.rank:
            return {"success": False, "reason": "Only Academic Master or higher can cancel entire class days."}
        return {
            "success": True, "preview": True,
            "summary": f"Cancel all of {cn}'s periods{on}.", "tool": "school_event",
        }

    if et == "modify_bell":
        if user.role.rank < Role.ACADEMIC_MASTER.rank:
            return {"success": False, "reason": "Only Academic Master or higher can modify bell times."}
        return {
            "success": True, "preview": True,
            "summary": f"Change the {cn} bell slot to {r['minutes']} minutes{on}.",
            "tool": "school_event",
        }

    if et == "cancel_assembly":
        if user.role.rank < Role.ACADEMIC_MASTER.rank:
            return {"success": False, "reason": "Only Academic Master or higher can modify bell times."}
        mode = r.get("shift") or "keep"
        tail = " and pull the rest of the day earlier" if mode == "compress" else " (other periods keep their normal times)"
        return {"success": True, "preview": True, "summary": "Cancel assembly" + on + tail + ".", "tool": "school_event"}

    if et == "late_start":
        if user.role.rank < Role.ACADEMIC_MASTER.rank:
            return {"success": False, "reason": "Only Academic Master or higher can set a late start."}
        return {"success": True, "preview": True, "summary": "Start the school day at " + str(r["at_time"]) + on + " (delay the first bell).", "tool": "school_event"}

    if et == "stop_bell":
        if user.role.rank < Role.ACADEMIC_MASTER.rank:
            return {"success": False, "reason": "Only Academic Master or higher can stop the bell."}
        return {
            "success": True, "preview": True,
            "summary": "Stop/silence the school bell now.", "tool": "school_event",
        }

    if et == "move_day":
        if user.role.rank < Role.ACADEMIC_MASTER.rank:
            return {"success": False, "reason": "Only Academic Master or higher can move a whole day."}
        if r["from_day"] is None or r["to_day"] is None:
            return {
                "error": "missing_parameter", "tool": "school_event",
                "missing": [d for d, v in (("from_day", r["from_day"]), ("to_day", r["to_day"])) if v is None],
                "message": "Missing required parameter(s): from_day and/or to_day.",
            }
        if not cn:
            return {
                "error": "missing_parameter", "tool": "school_event",
                "missing": ["class_name"],
                "message": "Missing required parameter(s): class_name.",
            }
        days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
        return {
            "success": True, "preview": True,
            "summary": f"Swap all of {cn}'s {days[r['from_day']]} and {days[r['to_day']]} lessons.",
            "tool": "school_event",
        }

    if et in ("holiday", "early_closure"):
        if user.role.rank < Role.HEAD_MASTER.rank:
            return {"success": False, "reason": "Only Head Master can declare school-wide events."}
        label = f" for {cn}" if cn and cn.lower() not in _WHOLE_SCHOOL else ""
        pretty = et.replace("_", " ").title()
        return {
            "success": True, "preview": True,
            "summary": f"Declare {pretty}{label}{on}.", "tool": "school_event",
        }

    return {
        "error": "unknown_event", "tool": "school_event",
        "message": (
            f"Unknown event '{et}'. Use cancel_day, modify_bell, cancel_assembly, "
            "holiday, or early_closure."
        ),
    }


def _h_school_event_commit(db: Session, user: User, args: dict) -> dict:
    """COMMIT: perform the real DB write via timetable_ops/helpers, result unchanged (R6.6, R6.9).

    Push-on-success only (R11.4, R11.6, R12.1, R12.2, R12.3): each branch emits
    its real-time push ONLY when the underlying op reports `success is True`. A
    falsy result (RBAC/scheduling rejection) never pushes (R11.5); previews never
    reach this commit path (R11.6). School-wide effects use `push_all_update`
    (whole-school cancel + bell cascade, which shifts the whole weekday across
    every class) while a single class cancel targets just that class. Holiday /
    early closure announce via `push_all_notification` carrying the emergency
    indicator (early closure is flagged emergency; a holiday is not). Pushes are
    fire-and-forget via the `notifier.push_*` module attributes (never awaited,
    never raise) so monkeypatched recorders in tests stay effective.
    """
    err, r = _school_event_resolve(args)
    if err is not None:
        return err

    et = r["event_type"]
    cn = r["class_name"] or ""
    td = r["target_date"]
    weekday = r["weekday"]
    week = r.get("week", "this")
    is_next_week = week == "next"

    # Whether this committed event changes the LIVE bell times for *today*, in
    # which case the running scheduler must rebuild today's ring jobs at once so
    # the new times fire immediately (work item F). A change dated for another
    # day — or for next week — only affects that day's midnight rebuild, so we
    # skip the live reschedule.
    def _reschedule_if_today() -> None:
        from app.services import bell_scheduler
        if is_next_week:
            return
        if td is None or td == date.today():
            bell_scheduler.reschedule_today()

    if et == "cancel_day":
        if cn.lower() in _WHOLE_SCHOOL:
            # Whole-school day cancellation affects every class (R12.1).
            result = _cancel_school_day(db, user, td, r["reason"])
            if result.get("success") is True:
                _reschedule_if_today()
                notifier.push_all_update()
                notifier.push_all_notification("All classes cancelled today" + ((" — " + r["reason"]) if r.get("reason") else ""))
            return result
        # Single class cancellation is class-targeted (R11/R12 intent).
        result = cancel_class_day(db, user, cn, td, r["reason"])
        if result.get("success") is True:
            _announce_class(cn, "Classes cancelled today for " + str(cn) + ((" — " + r["reason"]) if r.get("reason") else ""))
        return result

    if et == "modify_bell":
        # Bell-slot duration change cascades across the whole weekday, so every
        # class for that weekday is affected -> push_all_update (R11.4). The live
        # bell rings are also rescheduled immediately when the change is for today.
        # Scope-correct (work item J): a next-week change is committed to the
        # next-week tables WITHOUT a live push/reschedule.
        result = modify_bell_time(db, user, cn, r["minutes"], weekday, r["reason"], week=week)
        if result.get("success") is True and not is_next_week:
            _reschedule_if_today()
            notifier.push_all_update()
            notifier.push_bell_update()
            notifier.push_all_notification(result.get("message") or ("Bell times changed" + ((" — " + r["reason"]) if r.get("reason") else "")))
        return result

    if et == "cancel_assembly":
        result = cancel_bell_event(db, user, "Assembly", shift=r.get("shift") or "keep", weekday=weekday, week=week, reason=r["reason"])
        if result.get("success") is True and not is_next_week:
            _reschedule_if_today()
            notifier.push_all_update()
            notifier.push_bell_update()
            notifier.push_all_notification("Assembly cancelled" + ((" — " + r["reason"]) if r.get("reason") else ""))
        return result

    if et == "late_start":
        result = late_start_day(db, user, r["at_time"], weekday=weekday, week=week, reason=r["reason"])
        if result.get("success") is True and not is_next_week:
            _reschedule_if_today()
            notifier.push_all_update()
            notifier.push_bell_update()
            notifier.push_all_notification(result.get("message") or ("Late start today" + ((" — " + r["reason"]) if r.get("reason") else "")))
        return result

    if et == "stop_bell":
        if user.role.rank < Role.ACADEMIC_MASTER.rank:
            return {"success": False, "reason": "Only Academic Master or higher can stop the bell."}
        result = silence_bell(db, user, r["reason"])
        if result.get("success") is True:
            # Single stop push to the bell monitors + Pi bell player (I²S speaker).
            notifier.push_bell_stop()
            notifier.push_all_notification("", emergency=False)
        return result

    if et == "move_day":
        if user.role.rank < Role.ACADEMIC_MASTER.rank:
            return {"success": False, "reason": "Only Academic Master or higher can move a whole day."}
        today = date.today()
        ws = today - timedelta(days=today.weekday())
        if is_next_week:
            ws += timedelta(days=7)
        result = swap_class_days(db, user, cn, r["from_day"], r["to_day"], week_start=ws)
        if result.get("success") is True and not is_next_week:
            _announce_class(cn, result.get("message") or ("Timetable day moved for " + str(cn) + "."))
        return result

    if et in ("holiday", "early_closure"):
        if user.role.rank < Role.HEAD_MASTER.rank:
            return {"success": False, "reason": "Only Head Master can declare school-wide events."}
        result = _create_school_event(db, user, et, cn, td, r["reason"])
        if result.get("success") is True:
            # early_closure is an emergency; a holiday is a routine notice
            # (R12.3 — the emergency indicator is passed through). Use the
            # event's reason/message as the notification text (R12.2).
            emergency = et == "early_closure"
            message = r["reason"] or result.get("message") or et.replace("_", " ").title()
            notifier.push_all_notification(message, emergency=emergency)
            notifier.push_broadcast_notification(message, kind="announcement")
        return result

    return {
        "error": "unknown_event", "tool": "school_event",
        "message": (
            f"Unknown event '{et}'. Use cancel_day, modify_bell, cancel_assembly, "
            "holiday, or early_closure."
        ),
    }


register_handler("school_event", _h_school_event_preview, commit=_h_school_event_commit)


# ════════════════════════════════════════════════════════════════
#  CONFIRM_ACTION — Phase-2 commit path (Task 4.10)
# ════════════════════════════════════════════════════════════════
#
# `confirm_action` is the CONTROL tool that turns a stored Phase-1 preview into a
# real DB write. It follows the design's "Thrust 1.B.2 — Two-phase
# preview/confirm" `confirm_action_handler` pseudocode (R6.8, R6.9, R6.11, R6.13):
#
#   1. consume the PendingAction scoped to this conversation. `consume` is
#      one-shot and TTL-checked, so an unknown, expired, or already-applied
#      `pending_id` returns None -> we return a safe `no_pending_action` error
#      and commit NOTHING (R6.11, R6.13). This is what makes the commit
#      idempotent: a repeat confirm of the same id changes nothing.
#   2. otherwise look up the stored write tool's COMMIT callable
#      (`TOOL_SPECS[pa.tool_name]["commit"]`) and call it with the validated
#      `pa.args` to perform the single real DB write, returning its result
#      unchanged (R6.9). A missing/None commit callable is guarded defensively.
#
# confirm_action has NO `commit` slot of its own — it *is* the commit trigger —
# so `execute_tool`'s write-detection (`"commit" in spec`) already excludes it
# from the preview-storing path; it is never treated as a write-preview.
#
# Reading the right conversation's pending action: the handler needs the
# `conversation_id`, but the (db, user, args) handler signature carries no such
# parameter. `execute_tool` already accepts `conversation_id`, so the simplest,
# fully-testable approach is ARG INJECTION: for `tool_name == "confirm_action"`,
# `execute_tool` writes the resolved conversation id into `args["conversation_id"]`
# before dispatch. The handler then reads it back out. This keeps the seam
# explicit and avoids a module-level contextvar (which would be harder to test).

def _h_confirm_action(db: Session, user: User, args: dict) -> dict:
    """COMMIT (Phase 2): consume the stored preview and run its write (R6.8, R6.9).

    Signature ``(db, user, args) -> dict``. ``args`` must carry both ``pending_id``
    (the preview token) and ``conversation_id`` (injected by ``execute_tool`` so the
    correct conversation's pending action is consumed).

    Returns the committed write's result unchanged on success (R6.9). Returns a
    safe ``no_pending_action`` error — committing nothing — when the id is unknown,
    expired, or already applied (R6.11, R6.13).
    """
    conversation_id = args.get("conversation_id") or _DEFAULT_CONVERSATION_ID
    pending_id = args.get("pending_id")
    # Only the actor who created a preview may commit it — a pending action from
    # another user is invisible here, so it can never be committed under this
    # (possibly higher-privileged) identity.
    actor_id = getattr(user, "id", None)

    # ── Explicit pending_id → commit exactly that one (precise targeting). ──
    if pending_id:
        pa = pending_actions.consume(conversation_id, pending_id, user_id=actor_id)
        if pa is None:
            return {
                "error": "no_pending_action",
                "message": "That action expired or was already applied. Nothing was changed.",
            }  # R6.11, R6.13
        return _commit_pending(db, user, pa)

    # ── Bare "yes" (no id) → commit ALL still-pending actions for this chat. ──
    # The model often emits a bulk request (e.g. "cancel all my periods") as N
    # separate previews, one per class/period. Committing only the latest would
    # apply just one of them (the original bulk bug). Consume and commit every
    # pending action so the whole batch the user just previewed is applied.
    actions = pending_actions.all_pending(conversation_id, user_id=actor_id)
    if not actions:
        return {
            "error": "no_pending_action",
            "message": "That action expired or was already applied. Nothing was changed.",
        }  # R6.11, R6.13

    results = []
    for candidate in actions:
        consumed = pending_actions.consume(conversation_id, candidate.pending_id, user_id=actor_id)
        if consumed is None:
            continue  # raced/expired between listing and consuming
        results.append(_commit_pending(db, user, consumed))
    return _aggregate_commit_results(results)


_CHANGE_TOOLS_NOTIFY = {
    # IMPORTANT changes only - school-wide events + staffing (assignments, cover,
    # absences, slot claims/relocates to free periods). Routine single-period edits, bell rings and reverts
    # stay quiet so the leaders are not spammed.
    "school_event", "assign_teacher", "manage_request", "report_absence", "request_slot",
}


def _notify_leaders_of_change(db, actor, tool_name, result):
    """Fire-and-forget: anonymously inform Academic Master + Head Master of a
    committed change, in-app + Telegram (messaging channel=auto). Never raises."""
    try:
        if tool_name not in _CHANGE_TOOLS_NOTIFY:
            return
        if not isinstance(result, dict) or result.get("success") is not True:
            return
        from sqlalchemy import select as _sel
        from app.models.db_models import User as _U
        from app.models.enums import Role as _R
        from app.services import messaging as _msg
        detail = result.get("message") or result.get("summary") or (tool_name + " applied")
        actor_name = getattr(actor, "display_name", "someone")
        body = "SmartBell update: " + str(detail) + " (by " + str(actor_name) + ")"
        leaders = db.scalars(_sel(_U).where(_U.role.in_([_R.ACADEMIC_MASTER, _R.HEAD_MASTER]), _U.is_active == True)).all()
        for u in leaders:
            if actor is not None and u.id == actor.id:
                continue
            _msg.send_staff_message(db, body=body, to_user=u, created_by=None, channel="auto")
    except Exception:
        log.exception("leader change-notify failed")


def _commit_pending(db: Session, user: User, pa) -> dict:
    """Run the COMMIT callable for one consumed pending action; result unchanged."""
    spec = TOOL_SPECS.get(pa.tool_name) or {}
    commit = spec.get("commit")
    if commit is None:
        return {
            "error": "no_commit_handler",
            "tool": pa.tool_name,
            "message": "That action can no longer be completed.",
        }
    result = commit(db, user, pa.args)
    _notify_leaders_of_change(db, user, pa.tool_name, result)
    return result


def _aggregate_commit_results(results: list[dict]) -> dict:
    """Combine multiple commit results into one envelope.

    A single result is returned unchanged. Multiple results are merged into one
    message listing each applied change so the model can report the whole batch.
    """
    results = [r for r in results if isinstance(r, dict)]
    if not results:
        return {
            "error": "no_pending_action",
            "message": "That action expired or was already applied. Nothing was changed.",
        }
    if len(results) == 1:
        return results[0]
    msgs, any_success, applied = [], False, 0
    for r in results:
        if r.get("success") is True:
            any_success = True
            applied += 1
        m = r.get("message") or r.get("reason")
        if m:
            msgs.append(m)
    return {
        "success": any_success,
        "applied": applied,
        "total": len(results),
        "message": " ".join(msgs) if msgs else f"Applied {applied} of {len(results)} change(s).",
        "results": results,
    }


# confirm_action has no `commit` slot — it IS the commit trigger, registered as a
# plain control handler.
register_handler("confirm_action", _h_confirm_action)


# ════════════════════════════════════════════════════════════════
#  NEW BASE TOOLS — conflict scan · substitute finder · revert/undo
# ════════════════════════════════════════════════════════════════

def _h_find_conflicts(db: Session, user: User, args: dict) -> dict:
    """QUERY: scan the live week for double-bookings + unassigned periods."""
    weekday = _day_to_weekday(args.get("day"))
    next_week = (args.get("week") or "").lower() == "next"
    week_start = _week_anchored_date(0, next_week)  # Monday of this/next week
    return find_conflicts(db, weekday=weekday, week_start=week_start)


def _h_find_substitute(db: Session, user: User, args: dict) -> dict:
    """QUERY: suggest free, subject-matching cover teachers for a class period."""
    weekday = _day_to_weekday(args.get("day"))
    return find_substitute(
        db, class_name=args.get("class_name", ""), period_number=args.get("period"),
        weekday=weekday, subject=args.get("subject"),
    )


def _revert_target_date(args: dict):
    """Resolve the date a revert targets (shared by preview + commit so they
    can never disagree). A change id ignores the date; otherwise a named day
    anchors to this/next week, and the default is today."""
    if args.get("change_id"):
        return None
    weekday = _day_to_weekday(args.get("day"))
    next_week = (args.get("week") or "").lower() == "next"
    if weekday is not None:
        return _week_anchored_date(weekday, next_week)
    return date.today()


def _h_revert_change_preview(db: Session, user: User, args: dict) -> dict:
    """PREVIEW: describe the change(s) that WOULD be reverted; write NOTHING."""
    res = revert_override(
        db, user, override_id=args.get("change_id"), class_name=args.get("class_name"),
        target_date=_revert_target_date(args), period_number=args.get("period"),
        by_teacher=args.get("by_teacher"), commit=False,
    )
    if res.get("success") is not True:
        return res  # RBAC reject / clarify / error → relayed unchanged
    if not res.get("count"):
        return {"success": True, "message": res.get("message", "There is nothing to revert.")}
    detail = "; ".join(res.get("details", [])[:5])
    return {
        "success": True, "preview": True, "tool": "revert_change",
        "summary": f"Revert {res['count']} change(s) for {res.get('label','')} — restore to normal: {detail}",
    }


def _h_revert_change_commit(db: Session, user: User, args: dict) -> dict:
    """COMMIT: revert the matching change(s) and push the affected displays."""
    res = revert_override(
        db, user, override_id=args.get("change_id"), class_name=args.get("class_name"),
        target_date=_revert_target_date(args), period_number=args.get("period"),
        by_teacher=args.get("by_teacher"), commit=True,
    )
    if res.get("success") and res.get("reverted"):
        from app.models.db_models import SchoolClass as _SC
        for aff in res.get("affected", []):
            cid = aff.get("class_id")
            sc = db.get(_SC, cid) if cid else None
            if sc:
                _announce_class(sc.name, "A change was reverted for " + sc.name + ".")
        if res.get("bell_reverted"):
            from app.services import bell_scheduler as _bs
            _bs.reschedule_today()
            notifier.push_all_update()
            notifier.push_bell_update()
            notifier.push_all_notification("Bell schedule change reverted.")
    return res


register_handler("find_conflicts", _h_find_conflicts)
register_handler("find_substitute", _h_find_substitute)

def _h_device_status(db: Session, user: User, args: dict) -> dict:
    """QUERY: live snapshot of connected bell players, class displays and clients."""
    from app.services import notifier as _ntf
    snap = _ntf.connection_snapshot()
    classes = snap.get("display_classes") or {}
    bell = snap.get("bell_monitors", 0)
    disp = snap.get("displays_total", 0)
    clients = snap.get("notification_clients", 0)
    where = (" (" + ", ".join(sorted(classes.keys())) + ")") if classes else " (none)"
    return {
        "success": True,
        "bell_devices_connected": bell,
        "bell_will_sound": bell > 0,
        "class_displays_total": disp,
        "class_displays_by_class": classes,
        "classes_with_live_display": sorted(classes.keys()),
        "in_app_clients": clients,
        "message": "Bell devices connected: " + str(bell) + "; class display screens: " + str(disp) + where + "; in-app clients: " + str(clients) + ".",
    }

register_handler("device_status", _h_device_status)
register_handler("revert_change", _h_revert_change_preview, commit=_h_revert_change_commit)


# ════════════════════════════════════════════════════════════════
#  NEW CAPABILITIES
# ════════════════════════════════════════════════════════════════

def _ring_bell_manual(db, user, pattern):
    """Record the manual ring in the audit log and report success.

    The actual sound is produced on the Pi by the bell player (MAX98357A I²S
    speaker) and on the kiosk bell-monitor page — both driven by the WebSocket
    push that the caller (`_h_ring_bell_commit`) sends immediately after this.
    There is no MQTT/ESP32 hop: the Pi rings its own speaker directly.
    """
    from app.models.db_models import CommandLog
    from app.models.enums import CommandResult, EventType
    db.add(CommandLog(user_id=user.id, raw_text=f"manual bell ({pattern})", interpreted_tool=EventType.MANUAL_RING.value, result=CommandResult.SUCCESS))
    db.commit()
    return {"success": True, "message": f"Bell ringing now ({pattern.lower()} pattern)."}

def _create_school_event(db, user, event_type, class_name, target_date, reason):
    from app.models.db_models import ScheduleOverride, SchoolClass, CommandLog
    from app.models.enums import EventType, OverrideStatus, CommandResult
    from sqlalchemy import select
    ev_map = {"holiday":EventType.DECLARE_HOLIDAY,"early_closure":EventType.EARLY_CLOSURE,"assembly_insert":EventType.ASSEMBLY_INSERT}
    ev = ev_map.get(event_type)
    if not ev: return {"error":f"Unknown event: {event_type}"}
    day = target_date or date.today()
    cid = None
    label = "School-wide"
    if class_name:
        c = db.scalar(select(SchoolClass).where(SchoolClass.name.ilike(f"%{class_name.strip()}%")))
        if c: cid = c.id; label = c.name
    o = ScheduleOverride(event_type=ev, status=OverrideStatus.APPLIED, target_date=day, class_id=cid, message=reason or event_type.replace("_"," ").title(), created_by=user.id)
    db.add(o)
    db.add(CommandLog(user_id=user.id, raw_text=f"event:{event_type} {label} {day}", interpreted_tool=ev.value, result=CommandResult.SUCCESS))
    db.commit()
    return {"success":True,"message":f"{event_type.replace('_',' ').title()} for {label} on {day.isoformat()} — applied."}


def _cancel_school_day(db, user, target_date, reason):
    """Cancel ALL periods for ALL classes on a given date."""
    from app.models.db_models import ActiveWeekTimetable, SchoolClass, CommandLog
    from app.models.enums import CommandResult, EventType
    from app.services.timetable_ops import _get_week_start, PeriodStatus
    from sqlalchemy import select

    if user.role.rank < Role.HEAD_MASTER.rank:
        return {"success": False, "reason": "Only Head Master or System Admin can cancel an entire school day."}

    day = target_date or date.today()
    weekday = day.weekday()
    if weekday > 4:
        return {"success": False, "reason": "Selected date is a weekend — no classes to cancel."}

    week_start = _get_week_start(day)

    # Update ALL periods for this weekday to CANCELLED
    periods = db.scalars(
        select(ActiveWeekTimetable).where(
            ActiveWeekTimetable.week_start_date == week_start,
            ActiveWeekTimetable.weekday == weekday,
            ActiveWeekTimetable.status == PeriodStatus.NORMAL,
        )
    ).all()

    from datetime import datetime as dt
    cancelled = 0
    for p in periods:
        p.status = PeriodStatus.CANCELLED
        p.reason = reason or "School day cancelled"
        p.modified_by = user.id
        p.modified_at = dt.now()
        cancelled += 1

    db.add(CommandLog(user_id=user.id, raw_text=f"cancel school day {day.isoformat()}", interpreted_tool=EventType.DECLARE_HOLIDAY.value, result=CommandResult.SUCCESS))
    db.commit()

    return {"success": True, "message": f"Entire school day cancelled for {day.strftime('%A, %d %B %Y')}. {cancelled} periods marked as cancelled. Reason: {reason or 'Not specified'}"}


# ════════════════════════════════════════════════════════════════
#  STREAMING AGENTIC LOOP
# ════════════════════════════════════════════════════════════════
#
# Pure model-driven tool selection (Decision D1, R1.1/R1.2). The keyword
# fallback (`_detect_fallback_tool` / `_extract_day`) and the iteration-1
# fallback block have been DELETED — accuracy now comes solely from the tool
# catalogue + the re-engineered system prompt. The loop never routes tools by
# keyword; it dispatches exactly the tool calls the model emits.

@dataclass
class StreamEvent:
    type: str
    content: str = ""
    tool_name: str = ""
    tool_args: dict = field(default_factory=dict)
    tool_result: dict = field(default_factory=dict)


# Affirmative phrases that deterministically confirm a pending preview (work
# item C). A small model will not round-trip an opaque pending_id, so when the
# user clearly agrees and a pending action exists for the conversation, the agent
# commits the latest preview directly without another model round-trip.
_AFFIRMATIVE = {
    "yes", "yeah", "yep", "yup", "y", "ok", "okay", "sure", "confirm", "confirmed",
    "proceed", "continue", "carry on", "go ahead", "go", "do it", "apply", "approve", "approved",
    "yes please", "ok do it", "go for it", "absolutely", "correct", "right",
    "ndiyo", "sawa",  # Swahili: yes / okay (school is in Tanzania)
}

# Affirmative tokens/phrases that, when present in a SHORT message with no
# negation or fresh-command words, signal confirmation (e.g. "yeah just do it",
# "ok go ahead and do that", "yes proceed").
_AFFIRMATIVE_WORDS = {
    "yes", "yeah", "yep", "yup", "ok", "okay", "sure", "confirm", "confirmed",
    "proceed", "continue", "apply", "approve", "approved", "absolutely", "correct",
    "ndiyo", "sawa", "yebo",
}
_AFFIRMATIVE_PHRASES = ("do it", "go ahead", "go for it", "please do", "go on", "carry on", "keep going")

# Words that mean "no" / "stop" — never auto-confirm if any is present.
# (Checked inline in _is_affirmative as word/phrase matches.)

# Verbs/nouns that signal a NEW request rather than a confirmation of the pending
# preview — if present we let the model handle it instead of auto-committing.
_NEW_COMMAND_WORDS = (
    "cancel", "postpone", "swap", "extend", "shorten", "change", "move",
    "show", "list", "what", "who", "when", "where", "which", "how",
    "assign", "ring", "schedule", "timetable", "status", "history",
    "announce", "notify", "substitute", "holiday", "closure", "delay",
)


def _contains_markdown_table(content: str) -> bool:
    """True if the text contains a markdown table (≥2 lines starting with '|').

    A content-only assistant turn never legitimately contains a table — the
    deterministic formatter renders every real table in code — so a table here
    means the model fabricated schedule data without calling a tool.
    """
    if not content or "|" not in content:
        return False
    pipe_lines = [ln for ln in content.split("\n") if ln.lstrip().startswith("|")]
    return len(pipe_lines) >= 2


def _strip_history_tables(content: str) -> str:
    """Remove markdown tables from a past assistant message.

    A rendered timetable/staff/bell table is large; when it is fed back as
    conversation history (and truncated mid-table), the small model IMITATES it —
    free-typing its own (hallucinated, truncated) table instead of calling the
    tool. We DROP the table rows entirely (no placeholder marker, since the model
    would copy a marker verbatim) and keep only the surrounding prose. The model
    then calls the tool again → the deterministic formatter renders the correct
    table. Also shrinks the prompt (faster).
    """
    if not content or "|" not in content:
        return content
    kept = [ln for ln in content.split("\n") if not ln.lstrip().startswith("|")]
    # Collapse the blank lines left behind by removed tables.
    text = "\n".join(kept)
    while "\n\n\n" in text:
        text = text.replace("\n\n\n", "\n\n")
    return text.strip()


def _is_affirmative(message: str) -> bool:
    """True if the message clearly confirms a pending preview (work item C).

    Accepts both whole-message confirmations ("yes", "go ahead") and short
    natural confirmations that merely *contain* an affirmative ("yeah just do
    it", "ok proceed"). It deliberately does NOT auto-confirm when the message
    contains a negation ("no, not that") or a fresh-command word ("yes but cancel
    period 3 instead", "yes show me Form 2C") — those fall through to the model so
    a new request is never mistaken for a confirmation.
    """
    norm = re.sub(r"[^\w\s]", "", (message or "").strip().lower())
    norm = re.sub(r"\s+", " ", norm).strip()
    if not norm:
        return False
    # Exact whole-message match (handles "y", "ok", "go", etc.).
    if norm in _AFFIRMATIVE:
        return True
    words = norm.split(" ")
    # A confirmation is short; longer messages are usually fresh instructions.
    if len(words) > 6:
        return False
    neg_words = {"no", "not", "dont", "nope", "never", "abort", "undo", "wait", "stop"}
    neg_phrases = ("cancel that", "hold on", "not that", "don t")
    if any(w in neg_words for w in words) or any(p in norm for p in neg_phrases):
        return False
    if any(cmd in words for cmd in _NEW_COMMAND_WORDS):
        return False
    return any(w in _AFFIRMATIVE_WORDS for w in words) or any(p in norm for p in _AFFIRMATIVE_PHRASES)


async def run_agent(
    db: Session,
    user: User,
    message: str,
    history: list[dict] | None = None,
    *,
    conversation_id: str | None = None,
 channel: str = "web",
) -> AsyncGenerator[StreamEvent, None]:
    """Bounded, pure model-driven agent loop (Thrust 1.D).

    Keeps the async-generator / ``StreamEvent`` contract intact so ``api/chat.py``
    is untouched. There is NO keyword fallback and no in-code retry of a tool call
    (R1.1, R1.2, R4.6) — tool selection is entirely the model's. A recoverable
    tool failure is annotated with a ``hint`` (see ``_correction_hint``) so the
    MODEL may choose to re-call the tool with corrected arguments within the
    existing ``LLM_MAX_TOOL_ITERATIONS`` budget; the executor itself never
    re-dispatches, and terminal failures (permission, past date) get no hint.
    ``conversation_id``
    scopes the two-phase preview/confirm flow: it is threaded into every
    ``execute_tool`` call so a write preview's ``PendingAction`` (and the eventual
    ``confirm_action`` commit) belongs to this chat (R6.7, R6.8).

    The loop is a simple bounded dispatcher with no special confirm branch — a
    write tool call returns a ``needs_confirmation`` preview which is just a normal
    ``tool_result`` here; the model then produces assistant text asking the user to
    confirm, which streams as content (Thrust 1.B.2).

    Streaming (MR-1): when ``_use_streaming()`` returns True (frontier mode or an
    explicit ``LLM_STREAM=true``), the model is consumed via ``_call_llm_stream``
    as an async generator of SSE deltas. Content deltas are yielded live as
    ``token`` events (real per-chunk streaming, not simulated word-by-word), and
    tool-call deltas are accumulated by index and dispatched exactly the same way
    as the non-streaming path. Compact mode keeps the original request/response
    + simulated word-by-word streaming so llama.cpp and Groq work unchanged.
    """
    yield StreamEvent(type="thinking")

    # Identity of the actor driving this turn. Threaded into every pending-action
    # lookup so one user can never see or commit another user's preview, even
    # when they share a conversation_id.
    actor_id = getattr(user, "id", None)

    # ── Deterministic confirm (work item C) ─────────────────────────────
    # If the user clearly agrees and a validated preview is waiting for this
    # conversation, commit it directly. This bypasses the model entirely so the
    # 3B model never has to echo an opaque pending_id (which it cannot do
    # reliably). The commit goes through execute_tool's confirm_action path, so
    # the same one-shot/TTL/idempotency guarantees and push-on-commit wiring
    # apply.
    if (not settings.MODEL_DRIVEN_CONFIRM) and conversation_id and _is_affirmative(message) and pending_actions.has_pending(conversation_id, user_id=actor_id):
        yield StreamEvent(type="tool_call", tool_name="confirm_action", tool_args={})
        result = execute_tool(db, user, "confirm_action", {}, conversation_id=conversation_id)
        yield StreamEvent(type="tool_result", tool_name="confirm_action", tool_result=result)
        reply = result.get("message") or "Done — the change has been applied."
        words = reply.split(" ")
        for i, word in enumerate(words):
            yield StreamEvent(type="token", content=word + (" " if i < len(words) - 1 else ""))
            await asyncio.sleep(0.02)
        yield StreamEvent(type="done")
        return

    # Build a compact tool MENU (names + one-line summaries) and the load_tools
    # selector. Full tool schemas are NOT shipped up front — the model loads only
    # the tool(s) it needs, keeping each request small (avoids exceeding the LLM
    # endpoint's tokens-per-minute budget on a large tool catalogue).
    #
    # On REQUEST-limited endpoints, lazy loading can be disabled
    # (AGENT_LAZY_TOOLS=false): the full catalogue is sent in one call so a tool
    # turn costs one request instead of two (load + call).
    lazy_tools = _lazy_tools_enabled()
    menu_text, select_meta, tools_by_name = _build_tool_menu()
    # Pure-agent: drive the strong model with the agentic 'rulebook' prompt
    # (roles, school rules, identity awareness, presentation). Fall back to the
    # compact prompt only if the upgrade package is unavailable.
    try:
        from app.services.smartbell_agent_upgrade.extended_context import (
            build_agentic_system_prompt as _agentic_prompt,
        )
        system_prompt = _agentic_prompt(db, user)
    except Exception:
        system_prompt = build_system_prompt(db, user)
    if lazy_tools:
        system_prompt = system_prompt + "\n\n" + menu_text
    messages = [{"role": "system", "content": system_prompt}]
    _chan_label = "Telegram" if channel == "telegram" else "the web dashboard"
    _chan_note = "This conversation is happening over " + _chan_label + ". "
    if channel == "telegram":
        _chan_note += "Your reply is delivered to the user inside Telegram - keep it concise plain text, no wide tables. Linked staff use Telegram too, and Academic Master or higher admins can approve or reject a pending action directly from Telegram."
    else:
        _chan_note += "This is the web dashboard interface."
    messages.append({"role": "system", "content": "CHANNEL / MESSAGE ORIGIN: " + _chan_note})
    if history:
        from app.services.agent_memory import compact_history
        # Per-message truncation cap: compact = 4000 chars (Qwen 3B / small online
        # providers); frontier = 32000 chars, big enough to keep rendered tables and
        # multi-paragraph replies intact so GPT-5.x can reason back over "the
        # timetable you just showed me" without losing rows.
        _per_msg_cap = 32000 if ((getattr(settings, "AGENT_MODE", "compact") or "compact").strip().lower() == "frontier") else 4000
        for h in compact_history(history):
            # Pure-agent: pass recent history through largely intact so the model
            # keeps context of what we did (and what it already showed) and can
            # resolve back-references across turns.
            messages.append({"role": h["role"], "content": (h.get("content") or "")[:_per_msg_cap]})

    # ── Live date & time (work item B) ──────────────────────────────────
    # Inject the current clock as a short line PREPENDED to the user message —
    # i.e. AFTER the cached system+tools prefix — so the model always knows
    # "now" without the volatile minute-precision time ever entering the system
    # prompt (which would break llama.cpp's prompt-prefix cache and reintroduce
    # the ~145 s reprocess). Only ~20 uncached tail tokens are added.
    clock_line = datetime.now().strftime("Current date & time: %a, %d %b %Y %H:%M")
    _pending = pending_actions.all_pending(conversation_id, user_id=actor_id) if conversation_id else []
    if _pending:
        _psum = "; ".join((p.summary or "a change") for p in _pending[:6])
        messages.append({"role": "system", "content": "PENDING CONFIRMATION: you already previewed the following change(s), now awaiting confirmation: " + _psum + ". If the user agrees (yes / ndiyo / sawa / continue / go ahead / do it), call confirm_action NOW to apply - do not merely restate it and do not re-run the change tool to preview the same thing again. If they want something different or decline, do not confirm; handle the new request instead."})
    # Proactive turn-1 heads-up (frontier mode only). On the FIRST turn of a fresh
    # conversation, run a cheap read-only scan and prefix the user message with a
    # HEADS-UP note so the model can volunteer fixes ("2 unassigned periods this
    # week - want me to auto-fill?") without being asked. Bounded: one DB read.
    _agent_mode = (getattr(settings, "AGENT_MODE", "compact") or "compact").strip().lower()
    if _agent_mode == "frontier" and not history:
        try:
            from app.services.timetable_ops import find_conflicts as _fc, _get_week_start
            _rep = _fc(db, week_start=_get_week_start(date.today()))
            if _rep.get("total_issues", 0):
                messages.append({"role": "system", "content": "HEADS-UP for this new conversation: " + str(_rep.get("total_issues")) + " conflict(s) or unassigned period(s) this week. Summary: " + str(_rep.get("message", "")) + ". Volunteer this proactively if the user asks about status, planning or the week; otherwise keep it in mind while answering."})
        except Exception:
            pass
    messages.append({"role": "user", "content": f"[{clock_line}]\n{message}"})

    loaded: set[str] = set()
    # Pure-agentic confirm awareness: when a preview is waiting, pre-load the
    # confirm_action schema so the model can commit directly the moment the
    # user agrees (no load_tools round-trip). No deterministic auto-commit -
    # the model decides, guided by the PENDING CONFIRMATION note above.
    if _pending:
        loaded.add("confirm_action")
    for _ in range(settings.LLM_MAX_TOOL_ITERATIONS):
        # Advertise either the full catalogue (request-limited mode) or just the
        # load_tools selector plus already-loaded tool schemas (lazy mode) —
        # published via the ContextVar that _call_llm reads.
        if lazy_tools:
            effective_tools = [select_meta] + [tools_by_name[n] for n in loaded if n in tools_by_name]
        else:
            effective_tools = TOOLS
        _active_tools_var.set(effective_tools)
        # Robustness (Phase 5): a single transient provider hiccup must not
        # dead-end the turn. Retry the model call a couple of times with a short
        # backoff before surfacing an error. The router also retries transient
        # upstream errors, so this is a thin extra safety net.
        _stream_used = False
        streamed_content = ""
        streamed_tool_calls_by_idx: dict[int, dict] = {}
        msg = None
        response = None
        if _use_streaming():
            _stream_used = True
            _fatal = None
            try:
                async for delta in _call_llm_stream(messages, use_tools=True):
                    dt = delta.get("type")
                    if dt == "content_delta":
                        text_chunk = delta.get("text", "")
                        streamed_content += text_chunk
                        yield StreamEvent(type="token", content=text_chunk)
                    elif dt == "tool_call_delta":
                        idx = delta.get("index", 0)
                        acc = streamed_tool_calls_by_idx.setdefault(idx, {"id": "", "type": "function", "function": {"name": "", "arguments": ""}})
                        if delta.get("id"):
                            acc["id"] = delta["id"]
                        if delta.get("name"):
                            acc["function"]["name"] = delta["name"]
                        if delta.get("arguments"):
                            acc["function"]["arguments"] += delta["arguments"]
                    elif dt == "finish":
                        break
                    elif dt == "error":
                        _fatal = delta
                        break
            except Exception as exc:
                _fatal = {"kind": "context_overflow" if _is_context_overflow(str(exc)) else "generic", "detail": str(exc)[:200]}
            if _fatal is not None:
                if _fatal.get("kind") == "context_overflow":
                    yield StreamEvent(type="error", content="Conversation too long. Please start a new chat.")
                else:
                    yield StreamEvent(type="error", content="Could not reach the language model. Please try again.")
                return
            ordered_tcs = [streamed_tool_calls_by_idx[i] for i in sorted(streamed_tool_calls_by_idx.keys())]
            msg = {"content": streamed_content, "tool_calls": ordered_tcs}
        else:
            for attempt in range(3):
                try:
                    response = await _call_llm(messages, use_tools=True)
                    break
                except ContextOverflowError:
                    yield StreamEvent(type="error", content="Conversation too long. Please start a new chat.")
                    return
                except Exception:
                    if attempt < 2:
                        await asyncio.sleep(0.8 * (attempt + 1))
            if response is None:
                yield StreamEvent(type="error", content="Could not reach the language model. Please try again.")
                return
            choice = (response.get("choices") or [{}])[0] if response else {}
            msg = choice.get("message") if isinstance(choice, dict) else None
            if not msg:
                yield StreamEvent(type="error", content="Could not reach the language model. Please try again.")
                return
        tool_calls = msg.get("tool_calls") or []
        tool_calls = msg.get("tool_calls") or []
        if tool_calls:
            for tc in tool_calls:
                fn = tc.get("function", {})
                tn = fn.get("name", "")
                try:
                    ta = json.loads(fn.get("arguments", "{}"))
                except Exception:
                    ta = {}

                # ── Lazy tool loading: the model asks for a tool's full schema ──
                if tn == LOAD_TOOLS_NAME:
                    req = ta.get("names") or []
                    if isinstance(req, str):
                        req = [req]
                    valid = [n for n in req if n in tools_by_name]
                    loaded.update(valid)
                    messages.append({"role": "assistant", "content": msg.get("content", ""), "tool_calls": [tc]})
                    if valid:
                        ack = {"loaded": valid, "status": "ready — now call the loaded tool"}
                    else:
                        ack = {"error": f"Unknown tool(s): {req}", "available": list(tools_by_name.keys())}
                    messages.append({"role": "tool", "tool_call_id": tc.get("id", ""), "content": json.dumps(ack)})
                    continue

                # ── Real tool: execute and hand the RAW structured result back to
                # the model. The model interprets, formats and explains it — there
                # is no in-code rendering and no short-circuit (pure agent).
                yield StreamEvent(type="tool_call", tool_name=tn, tool_args=ta)
                result = execute_tool(db, user, tn, ta, conversation_id=conversation_id)
                if isinstance(result, dict) and result.get("status") == "needs_confirmation":
                    loaded.add("confirm_action")
                yield StreamEvent(type="tool_result", tool_name=tn, tool_result=result)

                # Self-correction hint: if the result is a structured failure with a
                # reason, prepend a short instruction so the model knows to try again
                # with corrected arguments instead of just relaying the error verbatim.
                # This is what makes small models autonomously correct class-name typos,
                # missing parameters, and invalid ranges without an explicit user retry.
                hint = _correction_hint(result, tn)
                result_for_model = _sanitize_result_for_model(result)
                if hint:
                    result_for_model = {"hint": hint, "detail": result_for_model}

                messages.append({"role": "assistant", "content": msg.get("content", ""), "tool_calls": [tc]})
                messages.append({"role": "tool", "tool_call_id": tc.get("id", ""), "content": json.dumps(result_for_model, default=str)})

            continue  # feed tool results back; the model interprets & formats them

        content = msg.get("content", "")
        if _stream_used:
            # Content was already emitted live as token events by the streaming
            # consumer; do not re-emit. Only surface the fallback if nothing came.
            if not content:
                yield StreamEvent(type="token", content="I wasn't able to process that. Could you rephrase?")
        elif content:
            words = content.split(" ")
            for i, word in enumerate(words):
                yield StreamEvent(type="token", content=word + (" " if i < len(words) - 1 else ""))
                await asyncio.sleep(0.02)
        else:
            yield StreamEvent(type="token", content="I wasn't able to process that. Could you rephrase?")
        yield StreamEvent(type="done")
        return

    # Iteration cap reached — exactly ONE error event, no final response, no retry
    # (R4.1, R4.2, R4.6).
    yield StreamEvent(type="error", content="I couldn't complete that in time. Please rephrase or try again.")


async def run_agent_simple(
    db: Session,
    user: User,
    message: str,
    history: list[dict] | None = None,
    *,
    conversation_id: str | None = None,
 channel: str = "web",
) -> str:
    full = ""
    async for ev in run_agent(db, user, message, history, conversation_id=conversation_id, channel=channel):
        if ev.type == "token": full += ev.content
        elif ev.type == "error": return f"Error: {ev.content}"
    return full.strip()


class ContextOverflowError(Exception):
    """Raised when a model call fails because the conversation exceeds the
    model's context window.

    Classified inside ``_call_llm`` (Thrust 1.D) from the response body / error
    text so ``run_agent`` can branch on the exception TYPE rather than
    string-sniffing the message (R4.3 vs R4.4).
    """


# Substrings that mark a context-window/overflow failure (case-insensitive).
_CONTEXT_OVERFLOW_MARKERS = ("context", "exceed", "too long", "n_ctx", "maximum context")


def _is_context_overflow(text: str) -> bool:
    """True if ``text`` looks like a context-length/overflow error."""
    low = (text or "").lower()
    return any(marker in low for marker in _CONTEXT_OVERFLOW_MARKERS)


async def _call_llm(messages, use_tools=True):
    """Call the configured OpenAI-compatible chat endpoint.

    Reads ``settings.LLM_MODEL`` and ``settings.LLM_TEMPERATURE`` AT CALL TIME on
    every invocation so an admin Model_Registry switch takes effect immediately
    (R10.1, R10.3, R10.4).

    Failure classification (R4.3/R4.4): on a non-200 response, or any transport /
    JSON decoding failure, the error text is inspected — if it mentions a
    context-length/overflow condition a ``ContextOverflowError`` is raised,
    otherwise a generic ``Exception`` is raised. This keeps the overflow-vs-generic
    decision OUT of ``run_agent``.
    """
    url = f"{settings.OLLAMA_BASE_URL}/v1/chat/completions"
    payload: dict[str, Any] = {"model": settings.LLM_MODEL, "messages": messages, "temperature": settings.LLM_TEMPERATURE, "stream": False}
    # Lazy tool loading: run_agent publishes the effective tool list (the
    # load_tools selector + any schemas the model has loaded) via a ContextVar so
    # we send a small set instead of the entire catalogue. When unset (None),
    # fall back to legacy behaviour (full TOOLS) for any non-run_agent caller.
    active = _active_tools_var.get()
    if active is not None:
        if active:
            payload["tools"] = active
    elif use_tools:
        payload["tools"] = TOOLS
    try:
        async with httpx.AsyncClient(timeout=settings.LLM_REQUEST_TIMEOUT) as client:
            resp = await client.post(url, json=payload)
            if resp.status_code != 200:
                body = resp.text[:500]
                detail = f"LLM returned {resp.status_code}: {body[:200]}"
                if _is_context_overflow(body):
                    raise ContextOverflowError(detail)
                raise Exception(detail)
            return resp.json()
    except ContextOverflowError:
        raise
    except Exception as exc:
        # Transport error (connection refused/timeout) or JSON decode failure.
        # Re-classify by message text so an overflow surfaced as a transport-ish
        # error still maps to ContextOverflowError (R4.3); everything else is
        # generic (R4.4).
        if _is_context_overflow(str(exc)):
            raise ContextOverflowError(str(exc)) from exc
        raise


def _use_streaming() -> bool:
    """Decide whether to consume the model via real SSE streaming.
    
    Reads settings AT CALL TIME so an admin toggle takes effect immediately.
    - LLM_STREAM=true / yes / 1 -> stream regardless of AGENT_MODE.
    - LLM_STREAM=false / no / 0 -> never stream (simulated word-by-word).
    - LLM_STREAM=auto (default) -> stream when AGENT_MODE=frontier.
    """
    mode = (getattr(settings, "LLM_STREAM", "auto") or "auto").strip().lower()
    if mode in ("true", "yes", "1", "on"):
        return True
    if mode in ("false", "no", "0", "off"):
        return False
    return (getattr(settings, "AGENT_MODE", "compact") or "compact").strip().lower() == "frontier"

async def _call_llm_stream(messages, use_tools=True):
    """Async generator that streams SSE deltas from the LLM endpoint.
    
    Yields normalized delta dicts so run_agent does not touch raw OpenAI chunks:
     {"type": "content_delta", "text": "..."}
     {"type": "tool_call_delta", "index": int, "id": str, "name": str, "arguments": str}
     {"type": "finish", "reason": "stop"|"tool_calls"|"length"|None}
     {"type": "error", "detail": "...", "kind": "context_overflow"|"generic"}
    
    Each tool_call_delta carries whichever fields the chunk actually populated;
    the consumer accumulates by index. Matches the OpenAI Chat Completions
    streaming shape used by the LLM router / freemodel / any OpenAI-compat provider."""
    url = f"{settings.OLLAMA_BASE_URL}/v1/chat/completions"
    payload: dict[str, Any] = {"model": settings.LLM_MODEL, "messages": messages, "temperature": settings.LLM_TEMPERATURE, "stream": True}
    active = _active_tools_var.get()
    if active is not None:
        if active:
            payload["tools"] = active
    elif use_tools:
        payload["tools"] = TOOLS
    try:
        async with httpx.AsyncClient(timeout=settings.LLM_REQUEST_TIMEOUT) as client:
            async with client.stream("POST", url, json=payload) as resp:
                if resp.status_code != 200:
                    body = (await resp.aread()).decode("utf-8", "ignore")[:500]
                    kind = "context_overflow" if _is_context_overflow(body) else "generic"
                    yield {"type": "error", "detail": f"LLM returned {resp.status_code}: {body[:200]}", "kind": kind}
                    return
                async for line in resp.aiter_lines():
                    if not line or not line.startswith("data:"):
                        continue
                    payload_str = line[5:].strip()
                    if payload_str == "[DONE]":
                        return
                    try:
                        chunk = json.loads(payload_str)
                    except Exception:
                        continue
                    choices = chunk.get("choices") or []
                    if not choices:
                        continue
                    ch0 = choices[0] or {}
                    delta = (ch0.get("delta") or {})
                    content = delta.get("content")
                    if content:
                        yield {"type": "content_delta", "text": content}
                    for tc in (delta.get("tool_calls") or []):
                        idx = tc.get("index", 0)
                        fn = tc.get("function") or {}
                        yield {
                            "type": "tool_call_delta",
                            "index": idx,
                            "id": tc.get("id") or "",
                            "name": fn.get("name") or "",
                            "arguments": fn.get("arguments") or "",
                        }
                    fr = ch0.get("finish_reason")
                    if fr:
                        yield {"type": "finish", "reason": fr}
                        return
    except Exception as exc:
        kind = "context_overflow" if _is_context_overflow(str(exc)) else "generic"
        yield {"type": "error", "detail": str(exc)[:300], "kind": kind}

def _h_request_slot_preview(db, user, args):
    """PREVIEW: light validation + summary; full validation runs on commit."""
    mode = (args.get("action") or "").lower()
    cn = (args.get("class_name") or "").strip()
    if mode not in ("relocate", "claim"):
        return {"error": "unknown_action", "tool": "request_slot", "message": "Use action relocate or claim."}
    if not cn:
        return {"error": "missing_parameter", "tool": "request_slot", "missing": ["class_name"], "message": "Missing required parameter(s): class_name."}
    is_admin = user.role.rank >= Role.ACADEMIC_MASTER.rank
    lead = "Apply now: " # free/self-study targets auto-apply for both teachers and admins; non-free targets are rejected with a message to the Academic Master
    if mode == "relocate":
        summary = lead + "relocate " + cn + " Period " + str(args.get("period")) + " to a free slot."
    else:
        summary = lead + "claim a free slot in " + cn + " Period " + str(args.get("period")) + " for " + str(args.get("subject")) + "."
    return {"success": True, "preview": True, "summary": summary, "tool": "request_slot"}

def _h_request_slot_commit(db, user, args):
    """COMMIT: admin applies now; teacher creates a pending request. Push on apply."""
    from app.services.timetable_ops import do_slot_request
    mode = (args.get("action") or "").lower()
    dwd = _day_to_weekday(args.get("day"))
    if dwd is None:
        _t = date.today().weekday(); dwd = _t if _t <= 4 else 0
    if mode == "relocate":
        twd = _day_to_weekday(args.get("to_day"))
        res = do_slot_request(db, user, mode="relocate", class_name=args.get("class_name", ""), from_period=args.get("period"), from_wd=dwd, to_period=args.get("to_period"), to_wd=twd, week=(args.get("week") or "this"), reason=args.get("reason"))
    else:
        res = do_slot_request(db, user, mode="claim", class_name=args.get("class_name", ""), to_period=args.get("period"), to_wd=dwd, subject=args.get("subject"), week=(args.get("week") or "this"), reason=args.get("reason"))
    if isinstance(res, dict) and res.get("success") and res.get("applied") and res.get("class"):
        _announce_class(res["class"], "Timetable slot updated for " + str(res["class"]) + ".")
    if isinstance(res, dict) and res.get("success") and res.get("pending"):
        notifier.push_broadcast_notification("A timetable slot request awaits Academic Master approval.", kind="announcement")
    return res

register_handler("request_slot", _h_request_slot_preview, commit=_h_request_slot_commit)


def _h_report_absence_preview(db, user, args):
    """PREVIEW: validate mode, resolve target + range, summarise. Writes nothing."""
    mode = (args.get("mode") or "").lower()
    if mode not in ("cover", "self_study"):
        return {"error": "unknown_action", "tool": "report_absence", "message": "Use mode cover or self_study."}
    start_wd = _day_to_weekday(args.get("day"))
    if start_wd is None:
        _t = date.today().weekday()
        start_wd = _t if _t <= 4 else 0
    end_wd = _day_to_weekday(args.get("to_day"))
    from app.services.timetable_ops import plan_absence as _plan
    plan = _plan(db, user, start_wd=start_wd, end_wd=end_wd, week=(args.get("week") or "this"), to_week=args.get("to_week"), teacher_name=args.get("teacher_name"))
    if plan.get("error"):
        return {"success": False, "reason": plan["error"]}
    if plan.get("count", 0) == 0:
        whose = "You have" if plan.get("is_self") else (str(plan.get("target")) + " has")
        return {"success": False, "reason": whose + " no periods on those day(s)."}
    classes = sorted({it["class"] for it in plan["items"]})
    verb = "request cover for" if mode == "cover" else "set to self-study"
    ndays = len(plan["dates"])
    who = "you" if plan.get("is_self") else str(plan.get("target"))
    summary = "Report " + who + " away: " + verb + " " + str(plan["count"]) + " period(s) across " + str(ndays) + " day(s) (" + ", ".join(classes) + ")."
    return {"success": True, "preview": True, "summary": summary, "tool": "report_absence"}


def _h_report_absence_commit(db, user, args):
    """COMMIT: apply self-study now, or raise cover requests (pending). Push classes."""
    from app.services.timetable_ops import do_report_absence as _do
    mode = (args.get("mode") or "").lower()
    start_wd = _day_to_weekday(args.get("day"))
    if start_wd is None:
        _t = date.today().weekday()
        start_wd = _t if _t <= 4 else 0
    end_wd = _day_to_weekday(args.get("to_day"))
    res = _do(db, user, mode=mode, start_wd=start_wd, end_wd=end_wd, week=(args.get("week") or "this"), to_week=args.get("to_week"), reason=args.get("reason"), teacher_name=args.get("teacher_name"))
    if isinstance(res, dict) and res.get("success"):
        for cn in res.get("classes", []):
            _announce_class(cn, "Teacher absence — this period was updated for " + str(cn) + ".")
        if res.get("pending"):
            notifier.push_broadcast_notification("A teacher absence cover request awaits Academic Master approval.", kind="announcement")
    return res


register_handler("report_absence", _h_report_absence_preview, commit=_h_report_absence_commit)
