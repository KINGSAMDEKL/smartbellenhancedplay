"""Proactive autonomy - the agent acts without being asked.
Deterministic (no LLM) so it is reliable on the Pi and free of token cost. Run
by the scheduler (agent_tasks) or on demand. Each routine detects a condition
and notifies the right people via messaging + in-app push."""
from __future__ import annotations
import logging
from datetime import date, datetime
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.config import settings
from app.models.db_models import User, SchoolClass
from app.models.enums import PeriodStatus, Role
from app.services import messaging
from app.services.timetable_ops import find_conflicts, find_substitute, _get_week_start, _timetable_model_for
log = logging.getLogger("proactive")
_DAY_TO_IDX = {"Monday": 0, "Tuesday": 1, "Wednesday": 2, "Thursday": 3, "Friday": 4}


def _admins(db):
    """Recipients of proactive alerts: Academic Master + Head Master (active)."""
    return db.scalars(select(User).where(User.role.in_([Role.ACADEMIC_MASTER, Role.HEAD_MASTER]), User.is_active == True)).all() # noqa: E712


def _notify_admins(db, body):
    n = 0
    for u in _admins(db):
        messaging.send_staff_message(db, body=body, to_user=u, channel="sms")
        n += 1
    return n


def scan_gaps(db, *, weekday=None, notify=True):
    """Detect unassigned/double-booked periods and alert the admins. Read-only."""
    rep = find_conflicts(db, weekday=weekday)
    issues = rep.get("total_issues", 0)
    if issues == 0:
        return {"ran": True, "issues": 0, "notified": 0, "message": rep.get("message")}
    lines = []
    for u in rep.get("unassigned_periods", []):
        lines.append(u["class"] + " " + u["day"] + " P" + str(u["period"]) + " (" + str(u["subject"]) + ") has no teacher")
    for t in rep.get("teacher_double_booked", []):
        lines.append(t["teacher"] + " double-booked " + t["day"] + " P" + str(t["period"]))
    for r in rep.get("room_double_booked", []):
        lines.append("Room " + str(r["room"]) + " double-booked " + r["day"] + " P" + str(r["period"]))
    body = "SmartBell gap scan: " + str(issues) + " issue(s). " + "; ".join(lines[:8])
    notified = _notify_admins(db, body) if notify else 0
    return {"ran": True, "issues": issues, "notified": notified, "summary": body, "detail": rep}



def propose_substitutes_for_absences(db, *, weekday=None, notify=True):
    """For every uncovered period, suggest a free teacher (subject-matched first)."""
    rep = find_conflicts(db, weekday=weekday)
    proposals = []
    for u in rep.get("unassigned_periods", []):
        wd = _DAY_TO_IDX.get(u["day"])
        sub = find_substitute(db, class_name=u["class"], period_number=u["period"], weekday=wd, subject=u.get("subject"))
        cands = sub.get("candidates", [])
        top = cands[0]["name"] if cands else None
        proposals.append({"class": u["class"], "day": u["day"], "period": u["period"], "subject": u["subject"], "suggestion": top, "options": [c["name"] for c in cands[:3]]})
    if proposals and notify:
        parts = []
        for p in proposals[:6]:
            parts.append(p["class"] + " " + p["day"] + " P" + str(p["period"]) + " -> " + (p["suggestion"] or "none free"))
        _notify_admins(db, "Cover suggestions: " + "; ".join(parts))
    return {"ran": True, "count": len(proposals), "proposals": proposals}


def escalation_check(db, *, now=None, lead_minutes=None, notify=True):
    """Uncovered periods TODAY whose start is within lead_minutes of now."""
    now = now or datetime.now()
    lead = settings.ESCALATION_LEAD_MINUTES if lead_minutes is None else lead_minutes
    wd = now.weekday()
    if wd > 4:
        return {"ran": True, "escalations": 0, "urgent": []}
    ws = _get_week_start(date.today())
    TT = _timetable_model_for(ws)
    rows = db.scalars(select(TT).where(TT.week_start_date == ws, TT.weekday == wd, TT.teacher_id.is_(None), TT.status != PeriodStatus.CANCELLED)).all()
    urgent = []
    for r in rows:
        start = datetime.combine(now.date(), r.actual_start_time)
        delta = (start - now).total_seconds() / 60.0
        if 0 <= delta <= lead:
            c = db.get(SchoolClass, r.class_id)
            urgent.append({"class": c.name if c else str(r.class_id), "period": r.period_number, "in_minutes": int(delta)})
    if urgent and notify:
        parts = [u["class"] + " P" + str(u["period"]) + " in " + str(u["in_minutes"]) + "min" for u in urgent]
        _notify_admins(db, "URGENT - uncovered period(s) starting soon: " + "; ".join(parts))
    return {"ran": True, "escalations": len(urgent), "urgent": urgent}


def run_action(db, action, *, weekday=None):
    """Dispatch a named proactive action (used by scheduled tasks)."""
    if action == "gap_scan":
        return scan_gaps(db, weekday=weekday)
    if action == "absence_substitutes":
        return propose_substitutes_for_absences(db, weekday=weekday)
    if action == "escalation":
        return escalation_check(db)
    return {"ran": False, "reason": "Unknown action: " + str(action)}



def emergency_followup(db, *, message=None, notify=True):
    """After an emergency is triggered: log it, alert ALL staff by SMS, and push
    the announcement. Deterministic and best-effort; never blocks the alarm."""
    from app.models.db_models import User, CommandLog
    from app.models.enums import EventType, CommandResult
    msg = message or "EMERGENCY - follow staff instructions"
    notified = 0
    if notify:
        staff = db.scalars(select(User).where(User.is_active == True)).all() # noqa: E712
        for u in staff:
            messaging.send_staff_message(db, body="EMERGENCY: " + msg, to_user=u, channel="sms")
            notified += 1
    try:
        db.add(CommandLog(user_id=None, raw_text="emergency: " + msg, interpreted_tool=EventType.EMERGENCY.value, result=CommandResult.SUCCESS))
        db.commit()
    except Exception:
        db.rollback()
    try:
        from app.services import notifier
        notifier.push_all_notification(msg, emergency=True)
    except Exception:
        pass
    # Instant Telegram broadcast (no approval - it is an alarm). Linked staff get
    # the notice; admins also get an All-clear button.
    try:
        from app.services import telegram as _tg
        if _tg.enabled():
            from app.models.db_models import User as _U
            from sqlalchemy import select as _sel
            etext = "EMERGENCY: " + msg
            admins = set(_tg.admin_chat_ids())
            rows = _sel(_U).where(_U.is_active == True)
            staff_ids = [u.telegram_chat_id for u in db.scalars(rows).all() if u.telegram_chat_id]
            for cid in staff_ids:
                if cid not in admins:
                    _tg.send_message(cid, etext)
            clr = [[{"text": "All clear", "callback_data": "clear:emergency"}]]
            for cid in admins:
                _tg.send_message(cid, etext, buttons=clr)
    except Exception:
        pass
    return {"ran": True, "notified": notified, "message": msg}

