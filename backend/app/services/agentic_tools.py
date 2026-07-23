"""Agentic capability tools appended to the base catalogue at startup.
Adds: notify_staff (SMS/WhatsApp/display to staff), manage_memory (persistent
notes + reminders), manage_schedule_task (recurring agent jobs), auto_fill_gaps
(plan+assign teachers to unassigned periods). install() is idempotent and is
called UNCONDITIONALLY at startup so these are permanent base capabilities."""
from __future__ import annotations
from sqlalchemy import select
from app.models.db_models import User
from app.models.enums import Role
from app.services import messaging
_BROADCAST = ("all", "all_teachers", "everyone", "all staff", "staff")


def _h_notify_staff_preview(db, user, args):
    to = (args.get("to") or "").strip()
    message = (args.get("message") or "").strip()
    if not to or not message:
        miss = [k for k in ("to", "message") if not (args.get(k) or "").strip()]
        return {"error": "missing_parameter", "tool": "notify_staff", "missing": miss, "message": "Missing required parameter(s): " + ", ".join(miss) + "."}
    is_bcast = to.lower() in _BROADCAST
    if is_bcast:
        if user.role.rank < Role.ACADEMIC_MASTER.rank:
            return {"success": False, "reason": "Only Academic Master or higher can message all staff."}
        return {"success": True, "preview": True, "summary": "Message ALL teachers: " + message[:80], "tool": "notify_staff"}
    from app.services.timetable_ops import _find_user_fuzzy
    target = _find_user_fuzzy(db, to)
    if not target:
        return {"success": False, "reason": "No staff member matching " + to + "."}
    # A teacher may always message a LEADER (Academic Master, Head Master, System
    # Admin) - e.g. to request cover; messaging a peer teacher needs Class Teacher+.
    target_is_leader = target.role.rank >= Role.ACADEMIC_MASTER.rank
    if not target_is_leader and user.role.rank < Role.CLASS_TEACHER.rank:
        return {"success": False, "reason": "You can message a school leader (Academic Master, Head Master or Admin) directly; messaging other teachers needs Class Teacher or higher."}
    summary = "Message " + target.display_name + ": " + message[:80]
    return {"success": True, "preview": True, "summary": summary, "tool": "notify_staff"}



def _do_broadcast(message, created_by=None):
    # Anonymous system broadcast to all active staff (created_by=None). Opens its
    # own DB session so it is safe when called later from the Telegram poll thread.
    from app.db.session import session_scope
    from sqlalchemy import select as _sel
    from app.models.db_models import User as _U
    db2 = session_scope()
    sent = 0
    try:
        for t in db2.scalars(_sel(_U).where(_U.is_active == True)).all():
            r = messaging.send_staff_message(db2, body=message, to_user=t, created_by=created_by, channel="sms")
            if r.get("success"):
                sent += 1
        try:
            from app.services import notifier as _n
            _n.push_broadcast_notification(message, kind="announcement")
        except Exception:
            pass
    finally:
        db2.close()
    return sent


def _h_notify_staff_commit(db, user, args):
    to = (args.get("to") or "").strip()
    message = (args.get("message") or "").strip()
    channel = (args.get("channel") or "auto").lower()
    if channel not in ("auto", "telegram", "sms", "whatsapp", "display"):
        channel = "auto"
    if to.lower() in _BROADCAST:
        # Agentic approval: a broadcast to ALL staff is high-impact, so route it
        # through an admin Approve/Reject card on Telegram. On approve the agent
        # sends it anonymously. If Telegram is off or no admins, fall through.
        from app.core.config import settings as _st
        from app.services import telegram as _tg
        if _tg.enabled() and _st.TELEGRAM_REQUIRE_APPROVAL:
            _summary = "Broadcast to ALL staff: " + message[:120]
            _tok = _tg.request_approval(summary=_summary, on_approve=lambda: _do_broadcast(message))
            if _tok:
                return {"success": True, "pending_approval": True, "message": "Proposed to admins on Telegram; it will be sent once an admin approves."}
        teachers = db.scalars(select(User).where(User.is_active == True)).all() # noqa: E712
        sent = 0
        via = {}
        for t in teachers:
            if t.id == user.id:
                continue
            r = messaging.send_staff_message(db, body=message, to_user=t, created_by=user.id, channel=channel)
            if r.get("success"):
                sent += 1
                ch = r.get("channel", channel)
                via[ch] = via.get(ch, 0) + 1
        try:
            from app.services import notifier
            notifier.push_broadcast_notification(message, kind="announcement")
        except Exception:
            pass
        bd = ", ".join(str(v) + " via " + k for k, v in via.items()) or "in-app only"
        return {"success": True, "message": "Sent to " + str(sent) + " staff (" + bd + ").", "sent": sent, "by_channel": via}
    result = messaging.notify_staff_by_name(db, teacher_name=to, body=message, created_by=user.id, channel=channel)
    if result.get("success"):
        result["message"] = "Delivered to " + str(result.get("to")) + " via " + str(result.get("channel")) + " (" + str(result.get("status")) + ")."
    elif result.get("reason"):
        result["message"] = "Not delivered: " + str(result.get("reason"))
    return result



def _h_manage_memory(db, user, args):
    """Query/control tool: store + recall personal or school memory and reminders.
    Runs immediately (benign, no confirmation)."""
    from app.services import agent_memory as mem
    action = (args.get("action") or "").lower()
    scope = (args.get("scope") or "user").lower()
    if scope not in ("user", "school"):
        scope = "user"
    uid = user.id
    if action == "remember":
        if scope == "school" and user.role.rank < Role.ACADEMIC_MASTER.rank:
            return {"success": False, "reason": "Only Academic Master or higher can set school-wide memory."}
        return mem.remember(db, key=args.get("key", ""), value=args.get("value", ""), user_id=uid, scope=scope)
    if action == "recall":
        return mem.recall(db, key=args.get("key"), user_id=uid, scope=scope)
    if action == "forget":
        if scope == "school" and user.role.rank < Role.ACADEMIC_MASTER.rank:
            return {"success": False, "reason": "Only Academic Master or higher can change school-wide memory."}
        return mem.forget(db, key=args.get("key", ""), user_id=uid, scope=scope)
    if action == "remind":
        return mem.add_reminder(db, user_id=uid, text=args.get("text", "") or args.get("value", ""), created_by=uid)
    if action in ("reminders", "list"):
        return mem.list_reminders(db, user_id=uid)
    if action == "done":
        try:
            rid = int(args.get("reminder_id"))
        except (TypeError, ValueError):
            return {"success": False, "reason": "A numeric reminder_id is required."}
        return mem.complete_reminder(db, reminder_id=rid, user_id=uid)
    return {"error": "unknown_action", "tool": "manage_memory", "message": "Use remember, recall, forget, remind, reminders, or done."}



def _h_manage_schedule_task(db, user, args):
    """Query/control: create + manage recurring autonomous agent jobs (gap scans etc.)."""
    from app.services import agent_tasks
    action = (args.get("action") or "").lower()
    if action in ("list", "tasks"):
        return agent_tasks.list_tasks(db)
    if user.role.rank < Role.ACADEMIC_MASTER.rank:
        return {"success": False, "reason": "Only Academic Master or higher can manage scheduled tasks."}
    if action == "create":
        return agent_tasks.create_task(db, name=args.get("name"), action=(args.get("task") or "gap_scan"), cron_hour=args.get("hour", 7), cron_minute=args.get("minute", 0), cron_dow=args.get("day_of_week"), created_by=user.id)
    if action in ("enable", "disable"):
        try:
            tid = int(args.get("task_id"))
        except (TypeError, ValueError):
            return {"success": False, "reason": "A numeric task_id is required."}
        return agent_tasks.set_enabled(db, task_id=tid, enabled=(action == "enable"))
    if action == "delete":
        try:
            tid = int(args.get("task_id"))
        except (TypeError, ValueError):
            return {"success": False, "reason": "A numeric task_id is required."}
        return agent_tasks.delete_task(db, task_id=tid)
    return {"error": "unknown_action", "tool": "manage_schedule_task", "message": "Use create, list, enable, disable, or delete."}



def _h_auto_fill_gaps_preview(db, user, args):
    """Plan substitute assignments for every unassigned period this week."""
    from app.services.timetable_ops import find_conflicts, find_substitute
    from app.services.proactive import _DAY_TO_IDX
    if user.role.rank < Role.ACADEMIC_MASTER.rank:
        return {"success": False, "reason": "Only Academic Master or higher can auto-fill gaps."}
    try:
        limit = int(args.get("max") or 20)
    except (TypeError, ValueError):
        limit = 20
    rep = find_conflicts(db)
    gaps = rep.get("unassigned_periods", [])
    if not gaps:
        return {"success": False, "reason": "No unassigned periods to fill this week."}
    fillable = 0
    previews = []
    for g in gaps[:limit]:
        wd = _DAY_TO_IDX.get(g["day"])
        sub = find_substitute(db, class_name=g["class"], period_number=g["period"], weekday=wd, subject=g.get("subject"))
        cands = sub.get("candidates", [])
        who = cands[0]["name"] if cands else "no free teacher"
        if cands:
            fillable += 1
        previews.append(g["class"] + " " + g["day"] + " P" + str(g["period"]) + " -> " + who)
    summary = "Auto-fill " + str(fillable) + " of " + str(len(gaps)) + " gap(s): " + "; ".join(previews[:8])
    return {"success": True, "preview": True, "summary": summary, "tool": "auto_fill_gaps"}



def _h_auto_fill_gaps_commit(db, user, args):
    """Apply substitute assignments to all unassigned periods, then re-query to
    verify the gaps actually closed. All-or-nothing: any error rolls back."""
    from datetime import date, timedelta
    from sqlalchemy import select
    from app.models.db_models import SchoolClass, ScheduleOverride, SubstituteOutcome
    from app.models.enums import PeriodStatus, OverrideStatus, EventType, CommandResult
    from app.services.timetable_ops import (find_conflicts, find_substitute, _find_user_fuzzy, _get_week_start, _timetable_model_for, _log_command)
    from app.services.proactive import _DAY_TO_IDX
    from app.services import notifier
    try:
        limit = int(args.get("max") or 20)
    except (TypeError, ValueError):
        limit = 20
    rep_before = find_conflicts(db)
    gaps = rep_before.get("unassigned_periods", [])
    gaps_before = len(gaps)
    if gaps_before == 0:
        return {"success": False, "reason": "No unassigned periods to fill."}
    ws = _get_week_start(date.today())
    TT = _timetable_model_for(ws)
    filled = []
    unfillable = []
    try:
        for g in gaps[:limit]:
            wd = _DAY_TO_IDX.get(g["day"])
            sub = find_substitute(db, class_name=g["class"], period_number=g["period"], weekday=wd, subject=g.get("subject"))
            cands = sub.get("candidates", [])
            sc = db.scalar(select(SchoolClass).where(SchoolClass.name == g["class"]))
            teacher = _find_user_fuzzy(db, cands[0]["name"]) if cands else None
            if not cands or sc is None or teacher is None:
                unfillable.append(g)
                continue
            row = db.scalar(select(TT).where(TT.week_start_date == ws, TT.class_id == sc.id, TT.weekday == wd, TT.period_number == g["period"]))
            if row is None:
                unfillable.append(g)
                continue
            row.teacher_id = teacher.id
            row.status = PeriodStatus.SUBSTITUTE
            ov = ScheduleOverride(event_type=EventType.ASSIGN_SUBSTITUTE, status=OverrideStatus.APPLIED, target_date=ws + timedelta(days=wd), class_id=sc.id, period_number=g["period"], subject_id=row.subject_id, message="Auto-filled gap", created_by=user.id)
            db.add(ov)
            db.add(SubstituteOutcome(teacher_id=teacher.id, class_id=sc.id, subject_id=row.subject_id, weekday=wd, period_number=g["period"], accepted=True))
            _log_command(db, user, "auto-fill " + g["class"] + " P" + str(g["period"]), EventType.ASSIGN_SUBSTITUTE, CommandResult.SUCCESS, override_id=ov.id)
            filled.append({"class": g["class"], "day": g["day"], "period": g["period"], "teacher": teacher.display_name})
        db.commit()
    except Exception as exc:
        db.rollback()
        return {"success": False, "reason": "Auto-fill failed; no changes applied (" + str(exc) + ")."}
    rep_after = find_conflicts(db)
    gaps_after = len(rep_after.get("unassigned_periods", []))
    for f in filled:
        notifier.push_class_update(f["class"])
    verified = gaps_after <= gaps_before - len(filled)
    return {"success": True, "message": "Filled " + str(len(filled)) + " gap(s); " + str(gaps_after) + " remain.", "filled": filled, "filled_count": len(filled), "unfillable_count": len(unfillable), "gaps_before": gaps_before, "gaps_after": gaps_after, "verified": verified}



EXTRA_TOOL_DEFS = [
    {
        "name": "auto_fill_gaps",
        "kind": "write",
        "description": "Plan and assign substitute teachers to fill EVERY unassigned period in the live week in one batch, then re-check to confirm the gaps closed. Use to staff all uncovered periods at once. Two-phase: previews the plan, then applies and verifies on confirmation. Academic Master and above.",
        "parameters": {
            "type": "object",
            "properties": {
                "max": {"type": "integer", "description": "Maximum number of gaps to fill in one run (default 20)."},
            },
            "required": [],
        },
        "handler": None,
        "commit": None,
    },

    {
        "name": "manage_schedule_task",
        "kind": "query",
        "description": "Create and manage recurring autonomous agent jobs (the agent acting on a schedule without being asked). action=create schedules a task (gap_scan finds unassigned/double-booked periods, absence_substitutes proposes cover, escalation warns of imminent uncovered periods) at an hour/minute and optional day_of_week; list shows tasks; enable/disable/delete manage them by task_id. Academic Master+ to change; anyone may list.",
        "parameters": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["create", "list", "enable", "disable", "delete"], "description": "What to do."},
                "task": {"type": "string", "enum": ["gap_scan", "absence_substitutes", "escalation"], "description": "Which proactive action to schedule (for create)."},
                "name": {"type": "string", "description": "A friendly name for the task (for create)."},
                "hour": {"type": "integer", "description": "Hour 0-23 to run (for create)."},
                "minute": {"type": "integer", "description": "Minute 0-59 to run (for create)."},
                "day_of_week": {"type": "string", "description": "Optional day(s), e.g. fri or mon-fri; omit for daily."},
                "task_id": {"type": "integer", "description": "Task id (for enable/disable/delete)."},
            },
            "required": ["action"],
        },
        "handler": None,
    },

    {
        "name": "manage_memory",
        "kind": "query",
        "description": "Remember and recall things across chats, and track reminders / open items for the user. Use to store a preference or fact (remember), look it up later (recall), drop it (forget), set a reminder (remind), list open reminders (reminders), or mark one done (done). Personal by default; scope=school is shared and Academic Master+ only to change.",
        "parameters": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["remember", "recall", "forget", "remind", "reminders", "done"], "description": "What to do with memory/reminders."},
                "key": {"type": "string", "description": "Short label for the memory (for remember/recall/forget)."},
                "value": {"type": "string", "description": "The value to store (for remember)."},
                "text": {"type": "string", "description": "Reminder text (for remind)."},
                "reminder_id": {"type": "integer", "description": "Reminder id to mark done (for done)."},
                "scope": {"type": "string", "enum": ["user", "school"], "description": "user (personal, default) or school (shared)."},
            },
            "required": ["action"],
        },
        "handler": None,
    },

    {
        "name": "notify_staff",
        "kind": "write",
        "description": "Send a direct message to a staff member (or all teachers) over Telegram, SMS, WhatsApp, or the in-app display - e.g. to arrange cover, alert about a change, or broadcast a notice. Channels: auto (default; prefers Telegram when the person has linked their account, else SMS or in-app), telegram, sms, whatsapp, display. The result reports which channel was used and whether the message was actually delivered. A Teacher may message a school leader (Academic Master, Head Master, Admin) directly - e.g. to request cover. Two-phase: previews, then sends on confirmation.",
        "parameters": {
            "type": "object",
            "properties": {
                "to": {"type": "string", "description": "Staff member name to message, or all to message every active teacher."},
                "message": {"type": "string", "description": "The message text to send."},
                "channel": {"type": "string", "enum": ["auto", "telegram", "sms", "whatsapp", "display"], "description": "Delivery channel. auto (default) prefers Telegram when the recipient has linked, else SMS/in-app."},
            },
            "required": ["to", "message"],
        },
        "handler": None,
        "commit": None,
    },
]

_HANDLERS = {
 "auto_fill_gaps": (_h_auto_fill_gaps_preview, _h_auto_fill_gaps_commit),
 "manage_schedule_task": _h_manage_schedule_task,
 "manage_memory": _h_manage_memory,
    "notify_staff": (_h_notify_staff_preview, _h_notify_staff_commit),
}

_INSTALLED = False


def install():
    """Append the agentic tools to the live catalogue + register handlers. Idempotent."""
    from app.services import agent
    global _INSTALLED
    if _INSTALLED:
        return 0
    existing = {d["name"] for d in agent.TOOL_DEFS}
    added = [d for d in EXTRA_TOOL_DEFS if d["name"] not in existing]
    if added:
        agent.TOOL_DEFS.extend(added)
        agent.TOOLS = agent._project_tools(agent.TOOL_DEFS)
        agent.TOOL_SPECS = agent._project_specs(agent.TOOL_DEFS)
        problems = agent.validate_tool_defs(added)
        if problems:
            import logging
            logging.getLogger(__name__).warning("Agentic tool issues: %s", "; ".join(problems))
    for name, hc in _HANDLERS.items():
        if name not in agent.TOOL_SPECS:
            continue
        if isinstance(hc, tuple):
            agent.register_handler(name, hc[0], commit=hc[1])
        else:
            agent.register_handler(name, hc)
    _INSTALLED = True
    return len(added)

