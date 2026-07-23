"""
Timetable Operations Service — all read and write operations on the schedule.

NOW READS FROM active_week_timetable (live state with changes applied)
instead of base timetable. Actions modify the active week directly.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta

from sqlalchemy import and_, func as sqlfunc, or_, select
from sqlalchemy.orm import Session
from app.core.config import settings

from app.models.db_models import (
    ActiveBellQueue,
    ActiveWeekTimetable,
    BellSlot,
    CommandLog,
    NextWeekBellQueue,
    NextWeekTimetable,
    ScheduleOverride,
    SchoolClass,
    Subject,
    TeachingAssignment,
    TimetableEntry,
    User,
)
from app.models.enums import (
    CommandResult,
    EventType,
    OverrideStatus,
    PeriodKind,
    PeriodStatus,
    Role,
    SENSITIVE_EVENTS,
)
from app.services.validation_service import ValidationResult, validate_teacher_action

# Tanzania subject period allocations (TIE guidelines)
SUBJECT_PERIODS_MAP = {
    "MATH": 6, "ENG": 5, "KIS": 5, "PHY": 4, "CHEM": 4,
    "BIO": 4, "GEO": 4, "HIST": 3, "CIV": 3, "BK": 3, "COMM": 3, "ICT": 3,
}


# ════════════════════════════════════════════════════════════════
#  HELPER: Resolve weekday from date
# ════════════════════════════════════════════════════════════════
def _resolve_date(target_date: date | None) -> date:
    return target_date or date.today()


def _get_week_start(target_date: date | None = None) -> date:
    """Get Monday of the week for the target date."""
    d = target_date or date.today()
    return d - timedelta(days=d.weekday())


# Activity / non-academic periods that never need a per-class subject teacher.
NON_TEACHING_SUBJECT_CODES = {"REL", "SELF", "CLEAN", "SPORT"}
# Cleaning + Sports are the teacher-on-dutys job. Religion is split into Islamic +
# Christian, each with its own per-class teacher (see ensure_religion_teachers).
DUTY_SUBJECT_CODES = {"CLEAN", "SPORT"}


def get_teacher_on_duty(db: Session, week_start: date | None = None):
    """The regular teacher on duty for a week, rotating weekly and EXCLUDING
    leaders and the System Admin. Covers General Cleaning and Sports & Games only."""
    ws = week_start or _get_week_start(date.today())
    eligible = db.scalars(
        select(User).where(
            User.role.in_([Role.TEACHER, Role.CLASS_TEACHER]),
            User.is_active == True,
        ).order_by(User.id)
    ).all()
    if not eligible:
        return None
    return eligible[(ws.toordinal() // 7) % len(eligible)]


RELIGION_SUBJECTS = [("Islamic Knowledge", "IRK"), ("Christian Religious Education", "CRE")]


def ensure_religion_teachers(db: Session) -> dict:
    """Idempotently give every class TWO religion teachers - one Islamic and one
    Christian (the two main faiths in Tanzania) - as TeachingAssignment rows for the
    IRK and CRE subjects. Safe to run at every startup; only fills gaps."""
    from app.models.db_models import Subject, TeachingAssignment
    subs = {}
    for name, code in RELIGION_SUBJECTS:
        s = db.scalar(select(Subject).where(Subject.code == code))
        if s is None:
            s = Subject(name=name, code=code, is_core=False)
            db.add(s)
            db.flush()
        subs[code] = s
    teachers = db.scalars(
        select(User).where(
            User.role.in_([Role.TEACHER, Role.CLASS_TEACHER]),
            User.is_active == True,
        ).order_by(User.id)
    ).all()
    if not teachers:
        return {"ok": False, "reason": "no eligible teachers"}
    islamic = teachers[0::2] or teachers
    christian = teachers[1::2] or teachers
    classes = db.scalars(select(SchoolClass).order_by(SchoolClass.id)).all()
    created = 0
    for i, c in enumerate(classes):
        for code, pool in (("IRK", islamic), ("CRE", christian)):
            subj = subs[code]
            exists = db.scalar(select(TeachingAssignment).where(TeachingAssignment.subject_id == subj.id, TeachingAssignment.class_id == c.id))
            if exists:
                continue
            db.add(TeachingAssignment(teacher_id=pool[i % len(pool)].id, subject_id=subj.id, class_id=c.id))
            created += 1
    db.commit()
    return {"ok": True, "created": created}


def get_religion_teachers(db: Session, class_id: int) -> dict:
    """The Islamic (IRK) and Christian (CRE) religion teachers for a class."""
    from app.models.db_models import Subject, TeachingAssignment
    out = {"islamic": None, "christian": None}
    for code, key in (("IRK", "islamic"), ("CRE", "christian")):
        subj = db.scalar(select(Subject).where(Subject.code == code))
        if subj is None:
            continue
        ta = db.scalar(select(TeachingAssignment).where(TeachingAssignment.subject_id == subj.id, TeachingAssignment.class_id == class_id))
        if ta is not None:
            out[key] = db.get(User, ta.teacher_id)
    return out


def _activity_teacher_label(db: Session, class_id, subj_code, teacher, duty_teacher) -> str:
    """Display name for an activity period: the two faith teachers for Religion,
    the teacher on duty for Cleaning/Sports, else the real teacher or a dash."""
    if teacher is not None:
        return teacher.display_name
    if subj_code == "REL":
        rt = get_religion_teachers(db, class_id)
        parts = []
        if rt.get("islamic"):
            parts.append("Islamic: " + rt["islamic"].display_name)
        if rt.get("christian"):
            parts.append("Christian: " + rt["christian"].display_name)
        return " | ".join(parts) if parts else "—"
    if subj_code in DUTY_SUBJECT_CODES and duty_teacher is not None:
        return duty_teacher.display_name + " (on duty)"
    return "—"


def period_lifecycle(start: time, end: time, target_date: date, now: datetime | None = None) -> str:
    """Where a period sits relative to the live clock: upcoming | ongoing | ended.

    Future days are all 'upcoming'; past days are all 'ended'; today is judged by
    the wall clock. Lets the assistant say whether a class has finished, is on
    now, or is still to come — and stops it discussing periods that are over.
    """
    today = date.today()  # patchable in tests via the module `date` symbol
    if target_date > today:
        return "upcoming"
    if target_date < today:
        return "ended"
    t = (now or datetime.now()).time()
    if t < start:
        return "upcoming"
    if t >= end:
        return "ended"
    return "ongoing"


def is_day_reachable(target_date: date | None, today: date | None = None,
                     allow_past: bool = False) -> tuple[bool, str | None]:
    """Is ``target_date`` inside the live window the assistant may read/modify?

    The window is TODAY → next-week Friday. For WRITES, past days are closed (a
    finished day must not be changed). For READS, pass ``allow_past=True`` — a
    past this-week day can still be *viewed* (its periods are marked 'Ended'),
    but never modified. Dates beyond next week are never generated. Returns
    ``(ok, message)``. ``today`` defaults to ``date.today()`` (patchable in tests).
    """
    if target_date is None:
        return True, None
    today = today or date.today()
    this_monday = today - timedelta(days=today.weekday())
    next_friday = this_monday + timedelta(days=11)
    if not allow_past and target_date < today:
        return False, (
            "That day has already passed — I can only help with today onward "
            "(this week and next week)."
        )
    if target_date < this_monday:
        # Before this week → not in the live tables at all.
        return False, "That day is before this week — I only have this week and next week."
    if target_date > next_friday:
        return False, (
            "I can only see this week and next week "
            f"({this_monday.strftime('%a %d %b')} – {next_friday.strftime('%a %d %b')})."
        )
    return True, None


# ── This-week / next-week routing (work item I) ─────────────────────────────
# The active and next-week tables share identical columns, so a write can be
# routed to either by selecting the model class and computing the right
# week_start. Validation reads the week-agnostic base TimetableEntry and only
# applies its "already ended" check when the target date is the real today, so a
# next-week date bypasses the past-check naturally — no validation change needed.

def _is_next_week(week_start: date) -> bool:
    """True if ``week_start`` is a future week relative to the live (current) week."""
    return week_start > _get_week_start(date.today())


def _timetable_model_for(week_start: date):
    """Pick the timetable ORM model for ``week_start`` (work item I).

    The current week lives in ``ActiveWeekTimetable`` (what the LLM/displays read
    and actions modify live); any future week lives in ``NextWeekTimetable`` (for
    advance planning, rotated in later). Both tables share an identical schema, so
    every read/write keyed by ``week_start_date`` works against whichever model
    this returns.
    """
    return NextWeekTimetable if _is_next_week(week_start) else ActiveWeekTimetable


def _bell_model_for(week_start: date):
    """Pick the bell-queue ORM model for ``week_start`` (work item I).

    Mirrors ``_timetable_model_for``: the current week's live rings are in
    ``ActiveBellQueue``; a future week's plannable rings are in
    ``NextWeekBellQueue``.
    """
    return NextWeekBellQueue if _is_next_week(week_start) else ActiveBellQueue


def _normalize_class_name(name: str) -> str:
    """Normalize class name variations: 'Form one B' → 'Form 1B', 'dorm 3C' → 'Form 3C'."""
    import re
    name = name.strip()
    word_to_num = {"one": "1", "two": "2", "three": "3", "four": "4",
                   "1st": "1", "2nd": "2", "3rd": "3", "4th": "4"}
    for word, num in word_to_num.items():
        name = re.sub(rf'\b{word}\b', num, name, flags=re.IGNORECASE)
    name = re.sub(r'\b(dorm|form)\b', 'Form', name, flags=re.IGNORECASE)
    # Remove space between number and stream letter: "Form 1 B" → "Form 1B"
    name = re.sub(r'(\d)\s+([A-Ca-c])\b', r'\1\2', name)
    name = re.sub(r'\s+', ' ', name).strip()
    return name


def _get_bell_slot(db: Session, period_number: int) -> BellSlot | None:
    return db.scalar(
        select(BellSlot).where(BellSlot.period_number == period_number, BellSlot.kind == PeriodKind.LESSON)
    )


def _find_user_fuzzy(db: Session, name: str) -> User | None:
    """Fuzzy find a user by partial name, username, title+name, or role keywords."""
    name_lower = name.lower().strip()

    # Try exact username match first
    user = db.scalar(select(User).where(User.username == name_lower))
    if user:
        return user

    # Try partial full_name match
    user = db.scalar(select(User).where(User.full_name.ilike(f"%{name}%")))
    if user:
        return user

    # Try with title prefix removed (e.g. "Dr Grace" → search "Grace")
    for prefix in ("mr ", "mrs ", "ms ", "dr ", "prof "):
        if name_lower.startswith(prefix):
            cleaned = name[len(prefix):].strip()
            user = db.scalar(select(User).where(User.full_name.ilike(f"%{cleaned}%")))
            if user:
                return user

    # Try role-based keywords
    role_map = {
        "headmaster": Role.HEAD_MASTER, "head master": Role.HEAD_MASTER,
        "academic master": Role.ACADEMIC_MASTER, "academic": Role.ACADEMIC_MASTER,
        "system admin": Role.SYSTEM_ADMIN, "admin": Role.SYSTEM_ADMIN, "ict": Role.SYSTEM_ADMIN,
    }
    for keyword, role in role_map.items():
        if keyword in name_lower:
            user = db.scalar(select(User).where(User.role == role, User.is_active == True))
            if user:
                return user

    return None


# ════════════════════════════════════════════════════════════════
#  READ OPERATIONS
# ════════════════════════════════════════════════════════════════

def get_teacher_schedule(db: Session, user: User, target_date: date | None = None) -> list[dict]:
    """Get all periods for a teacher on a given date — reads from ACTIVE/NEXT WEEK."""
    day = _resolve_date(target_date)
    weekday = day.weekday()
    if weekday > 4:
        return []

    week_start = _get_week_start(day)

    # Try active week first, then next week
    entries = db.scalars(
        select(ActiveWeekTimetable).where(
            ActiveWeekTimetable.week_start_date == week_start,
            ActiveWeekTimetable.teacher_id == user.id,
            ActiveWeekTimetable.weekday == weekday,
        ).order_by(ActiveWeekTimetable.period_number)
    ).all()

    if not entries:
        # Try next week table
        entries = db.scalars(
            select(NextWeekTimetable).where(
                NextWeekTimetable.week_start_date == week_start,
                NextWeekTimetable.teacher_id == user.id,
                NextWeekTimetable.weekday == weekday,
            ).order_by(NextWeekTimetable.period_number)
        ).all()

    result = []
    for e in entries:
        school_class = db.get(SchoolClass, e.class_id)
        subject = db.get(Subject, e.subject_id)
        result.append({
            "period": e.period_number,
            "class": school_class.name if school_class else "?",
            "subject": subject.name if subject else "?",
            "start": e.actual_start_time.strftime("%H:%M"),
            "end": e.actual_end_time.strftime("%H:%M"),
            "status": e.status.value.lower(),
            "lifecycle": period_lifecycle(e.actual_start_time, e.actual_end_time, day),
            "reason": e.reason or "",
        })
    return result


def get_class_timetable(db: Session, class_name: str, target_date: date | None = None) -> list[dict]:
    """Get full day schedule for a class — reads from ACTIVE WEEK with live status."""
    day = _resolve_date(target_date)
    weekday = day.weekday()
    if weekday > 4:
        return [{"error": "Weekend — no classes scheduled. Specify a day: Monday-Friday."}]

    normalized = _normalize_class_name(class_name)
    school_class = db.scalar(select(SchoolClass).where(SchoolClass.name.ilike(f"%{normalized}%")))
    if not school_class:
        school_class = db.scalar(select(SchoolClass).where(SchoolClass.name.ilike(f"%{class_name.strip()}%")))
    if not school_class:
        all_classes = db.scalars(select(SchoolClass).order_by(SchoolClass.form_level)).all()
        return [{"error": f"No class matching '{class_name}'. Available: {', '.join(c.name for c in all_classes)}"}]

    week_start = _get_week_start(day)
    duty_teacher = get_teacher_on_duty(db, week_start)

    # Read from active week timetable
    entries = db.scalars(
        select(ActiveWeekTimetable).where(
            ActiveWeekTimetable.week_start_date == week_start,
            ActiveWeekTimetable.class_id == school_class.id,
            ActiveWeekTimetable.weekday == weekday,
        ).order_by(ActiveWeekTimetable.period_number)
    ).all()

    # Fallback to next week if active week doesn't have this date
    if not entries:
        entries = db.scalars(
            select(NextWeekTimetable).where(
                NextWeekTimetable.week_start_date == week_start,
                NextWeekTimetable.class_id == school_class.id,
                NextWeekTimetable.weekday == weekday,
            ).order_by(NextWeekTimetable.period_number)
        ).all()

    # Also get bell queue for breaks/assembly context
    bell_entries = db.scalars(
        select(ActiveBellQueue).where(
            ActiveBellQueue.week_start_date == week_start,
            ActiveBellQueue.weekday == weekday,
        ).order_by(ActiveBellQueue.sequence)
    ).all()

    # Fallback bell entries
    if not bell_entries:
        bell_entries = db.scalars(
            select(ActiveBellQueue).where(
                ActiveBellQueue.weekday == weekday,
            ).order_by(ActiveBellQueue.sequence).limit(20)
        ).all()
    # Ultimate fallback to base bell slots
    if not bell_entries:
        from app.models.db_models import BellSlot as BS
        base_bells = db.scalars(select(BS).order_by(BS.sequence)).all()
        # Create pseudo bell entries
        class PseudoBell:
            def __init__(self, s):
                self.period_number = s.period_number
                self.kind = s.kind
                self.label = s.label
                self.actual_start = s.start_time
                self.actual_end = s.end_time
                self.original_start = s.start_time
                self.sequence = s.sequence
                self.reason = None
        bell_entries = [PseudoBell(s) for s in base_bells]

    # Build a map of period_number → timetable entry
    entry_map = {e.period_number: e for e in entries}

    result = []
    for bell in bell_entries:
        if bell.kind == PeriodKind.LESSON:
            e = entry_map.get(bell.period_number)
            if e:
                subject = db.get(Subject, e.subject_id)
                teacher = db.get(User, e.teacher_id) if e.teacher_id else None
                subj_code = subject.code if subject else ""
                # Determine display type
                SPECIAL = {"SELF", "REL", "CLEAN", "SPORT"}
                ptype = subj_code.lower() if subj_code in SPECIAL else "lesson"

                row = {
                    "period": bell.period_number,
                    "type": ptype,
                    "subject": subject.name if subject else "?",
                    "teacher": _activity_teacher_label(db, school_class.id, subj_code, teacher, duty_teacher),
                    "start": e.actual_start_time.strftime("%H:%M"),
                    "end": e.actual_end_time.strftime("%H:%M"),
                    "status": e.status.value.lower(),
                    "lifecycle": period_lifecycle(e.actual_start_time, e.actual_end_time, day),
                }
                # Show changes
                if e.status != PeriodStatus.NORMAL:
                    row["original_time"] = f"{e.original_start_time.strftime('%H:%M')}-{e.original_end_time.strftime('%H:%M')}"
                    if e.reason:
                        row["reason"] = e.reason
                result.append(row)
            else:
                result.append({
                    "period": bell.period_number,
                    "type": "free",
                    "subject": "Free Period",
                    "teacher": "—",
                    "start": bell.actual_start.strftime("%H:%M"),
                    "end": bell.actual_end.strftime("%H:%M"),
                    "status": "normal",
                })
        else:
            # Assembly, break, lunch, end of day (reflect cancellation)
            b_active = getattr(bell, "is_active", True)
            row = {
                "period": "—",
                "type": bell.kind.value.lower(),
                "subject": bell.label,
                "teacher": "—",
                "start": bell.actual_start.strftime("%H:%M"),
                "end": bell.actual_end.strftime("%H:%M"),
                "status": "normal" if b_active else "cancelled",
            }
            if not b_active and getattr(bell, "reason", None):
                row["reason"] = bell.reason
            result.append(row)

    return result


def enumerate_cancelable_periods(
    db: Session,
    user: User,
    *,
    class_name: str,
    subject_code: str | None,
    after_period: int | None,
    dates: list[date],
) -> list[dict]:
    """Resolve the concrete set of lesson periods a CANCEL request targets.

    Powers batch/scoped cancellation ("cancel all my Form 2B periods today",
    "cancel all my sessions next week", admin "cancel all of Monday's events",
    "cancel everything after period 3"). Returns one entry per matching, not-yet
    -cancelled LESSON period across the supplied dates.

    Scope resolution:
      * ``class_name`` in {me, my, mine, …} → the caller's OWN periods.
      * ``class_name`` in {"", all, school, everyone, …} → every class (admins);
        teachers are always restricted to their own periods regardless.
      * a specific class name → that class (teachers still see only their own).
      * ``subject_code`` (optional) limits to one subject.
      * ``after_period`` (optional) keeps only periods numbered greater than it.
    """
    cn = (class_name or "").strip().lower()
    is_mine = cn in {"me", "my", "mine", "my periods", "my sessions", "my classes",
                     "my lessons", "i", "myself"}
    is_all = cn in {"", "all", "everyone", "school", "all classes", "whole school",
                    "everybody", "all events"}

    specific_class = None
    if not is_mine and not is_all:
        normalized = _normalize_class_name(class_name)
        specific_class = (
            db.scalar(select(SchoolClass).where(SchoolClass.name.ilike(f"%{normalized}%")))
            or db.scalar(select(SchoolClass).where(SchoolClass.name.ilike(f"%{class_name.strip()}%")))
        )
        if specific_class is None:
            return []

    # Teachers may only ever act on their own periods; "me" forces it for anyone.
    restrict_teacher = (user.role == Role.TEACHER) or is_mine

    subj_ids: set[int] | None = None
    if subject_code:
        s = subject_code.strip()
        subjects = db.scalars(
            select(Subject).where(or_(Subject.name.ilike(f"%{s}%"), Subject.code.ilike(f"%{s}%")))
        ).all()
        subj_ids = {x.id for x in subjects}
        if not subj_ids:
            return []

    targets: list[dict] = []
    seen: set[tuple] = set()
    for d in dates:
        if d.weekday() > 4:
            continue
        ws = _get_week_start(d)
        TT = _timetable_model_for(ws)
        q = select(TT).where(
            TT.week_start_date == ws,
            TT.weekday == d.weekday(),
            TT.status != PeriodStatus.CANCELLED,
        )
        if specific_class is not None:
            q = q.where(TT.class_id == specific_class.id)
        if restrict_teacher:
            q = q.where(TT.teacher_id == user.id)
        rows = db.scalars(q.order_by(TT.class_id, TT.period_number)).all()
        for r in rows:
            if after_period is not None and not (
                isinstance(r.period_number, int) and r.period_number > after_period
            ):
                continue
            if subj_ids is not None and r.subject_id not in subj_ids:
                continue
            key = (r.class_id, d, r.period_number)
            if key in seen:
                continue
            seen.add(key)
            sc = db.get(SchoolClass, r.class_id)
            subj = db.get(Subject, r.subject_id)
            targets.append({
                "class_name": sc.name if sc else "?",
                "period": r.period_number,
                "date": d,
                "subject": subj.name if subj else "?",
                "start": r.actual_start_time.strftime("%H:%M"),
                "weekday": d.strftime("%a"),
            })
    return targets


def get_period_at_time(db: Session, time_str: str, class_name: str | None = None,
                       target_date: date | None = None) -> dict:
    """What is happening at a specific clock time (HH:MM) today (or a given date).

    Answers "what's at 10:30?", "which period is 11:15?". With a class, also names
    the subject/teacher in that slot. Returns a ready ``message`` string."""
    day = _resolve_date(target_date)
    weekday = day.weekday()
    if weekday > 4:
        return {"message": f"{day.strftime('%a %d %b')} is a weekend — no classes are scheduled."}
    try:
        parts = str(time_str).strip().replace(".", ":").split(":")
        t = time(int(parts[0]), int(parts[1]) if len(parts) > 1 else 0)
    except (ValueError, IndexError, TypeError):
        return {"error": f"I couldn't read the time '{time_str}'. Please use HH:MM (e.g. 10:30)."}

    week_start = _get_week_start(day)
    slots = db.scalars(
        select(ActiveBellQueue).where(
            ActiveBellQueue.week_start_date == week_start, ActiveBellQueue.weekday == weekday,
        ).order_by(ActiveBellQueue.sequence)
    ).all()
    if not slots:
        slots = db.scalars(
            select(ActiveBellQueue).where(ActiveBellQueue.weekday == weekday)
            .order_by(ActiveBellQueue.sequence)
        ).all()

    match = next((s for s in slots if s.actual_start <= t < s.actual_end), None)
    hhmm = t.strftime("%H:%M")
    if match is None:
        return {"message": f"Nothing is scheduled at {hhmm} — it's outside school hours."}

    span = f"{match.actual_start.strftime('%H:%M')}–{match.actual_end.strftime('%H:%M')}"
    if class_name and match.kind == PeriodKind.LESSON and match.period_number:
        sc = db.scalar(select(SchoolClass).where(
            SchoolClass.name.ilike(f"%{_normalize_class_name(class_name)}%")))
        if sc:
            row = db.scalar(select(ActiveWeekTimetable).where(
                ActiveWeekTimetable.week_start_date == week_start,
                ActiveWeekTimetable.class_id == sc.id,
                ActiveWeekTimetable.weekday == weekday,
                ActiveWeekTimetable.period_number == match.period_number,
            ))
            if row:
                subj = db.get(Subject, row.subject_id)
                tea = db.get(User, row.teacher_id) if row.teacher_id else None
                status = "" if row.status == PeriodStatus.NORMAL else f" [{row.status.value.title()}]"
                return {"message": (
                    f"At {hhmm}, {sc.name} has {subj.name if subj else '?'} "
                    f"(Period {match.period_number}, {span}) with "
                    f"{tea.display_name if tea else '—'}{status}."
                )}
    return {"message": f"At {hhmm} it's {match.label} ({span})."}


def get_today_status(db: Session) -> dict:
    """School status — reads from ActiveWeekTimetable to show live changes."""
    today = date.today()
    weekday = today.weekday()
    day_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    now = datetime.now()

    if weekday > 4:
        return {
            "date": today.isoformat(),
            "day": day_names[weekday],
            "time_now": now.strftime("%H:%M"),
            "is_school_day": False,
            "message": "Weekend — school is closed. Timetables run Monday to Friday.",
        }

    week_start = _get_week_start(today)

    # Count modified periods today from ActiveWeekTimetable
    modified_periods = db.scalars(
        select(ActiveWeekTimetable).where(
            ActiveWeekTimetable.week_start_date == week_start,
            ActiveWeekTimetable.weekday == weekday,
            ActiveWeekTimetable.status != PeriodStatus.NORMAL,
        )
    ).all()

    changes = []
    for p in modified_periods[:10]:
        cls = db.get(SchoolClass, p.class_id)
        subj = db.get(Subject, p.subject_id)
        modifier = db.get(User, p.modified_by) if p.modified_by else None
        changes.append({
            "class": cls.name if cls else "?",
            "period": p.period_number,
            "subject": subj.name if subj else "?",
            "status": p.status.value,
            "reason": p.reason or "",
            "modified_by": modifier.display_name if modifier else "?",
        })

    # Current period from bell queue
    current_info = get_current_period(db)

    return {
        "date": today.isoformat(),
        "day": day_names[weekday],
        "time_now": now.strftime("%H:%M"),
        "is_school_day": True,
        "current_period": current_info.get("current"),
        "next_event": current_info.get("next"),
        "minutes_remaining": current_info.get("minutes_remaining"),
        "active_changes": len(modified_periods),
        "changes": changes,
    }


def get_active_overrides(db: Session, target_date: date | None = None) -> list[dict]:
    """List all active overrides for a date."""
    day = _resolve_date(target_date)
    overrides = db.scalars(
        select(ScheduleOverride).where(
            ScheduleOverride.target_date == day,
            ScheduleOverride.status.in_([OverrideStatus.APPLIED, OverrideStatus.PENDING]),
        )
    ).all()
    return [
        {
            "type": o.event_type.value,
            "status": o.status.value,
            "class": db.get(SchoolClass, o.class_id).name if o.class_id else "School-wide",
            "period": o.period_number,
            "message": o.message,
            "created_by": db.get(User, o.created_by).display_name if o.created_by else "?",
        }
        for o in overrides
    ]


def get_schedule_changes(
    db: Session,
    week_start: date | None = None,
    weekday: int | None = None,
    class_name: str | None = None,
) -> dict:
    """List schedule changes / events for a week (or one day), optionally for one
    class. Reads ``ScheduleOverride`` — the permanent record of applied and
    pending changes — so it answers "what changed this week / next week / for
    Form 2C". ``week_start`` selects this or next week; ``weekday`` narrows to a
    single day; ``class_name`` narrows to one class (school-wide events always
    included).
    """
    if week_start is None:
        week_start = _get_week_start(date.today())
    days = [weekday] if weekday is not None and weekday <= 4 else list(range(5))
    dates = [week_start + timedelta(days=d) for d in days]

    query = select(ScheduleOverride).where(
        ScheduleOverride.target_date.in_(dates),
        ScheduleOverride.status.in_([OverrideStatus.APPLIED, OverrideStatus.PENDING]),
    )
    if class_name:
        cls = db.scalar(
            select(SchoolClass).where(SchoolClass.name.ilike(f"%{_normalize_class_name(class_name)}%"))
        )
        if cls:
            # Include this class's changes AND school-wide ones (class_id is NULL).
            query = query.where(
                (ScheduleOverride.class_id == cls.id) | (ScheduleOverride.class_id.is_(None))
            )

    overrides = db.scalars(query.order_by(ScheduleOverride.target_date)).all()
    day_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    changes = []
    for o in overrides:
        c = db.get(SchoolClass, o.class_id) if o.class_id else None
        changes.append({
            "date": o.target_date.isoformat() if o.target_date else "",
            "day": day_names[o.target_date.weekday()] if o.target_date else "",
            "type": o.event_type.value.replace("_", " ").title() if o.event_type else "Change",
            "status": o.status.value.title(),
            "class": c.name if c else "School-wide",
            "period": o.period_number if o.period_number else "—",
            "detail": o.message or "",
        })
    return {"changes": changes, "total": len(changes)}


def get_bell_schedule(db: Session, weekday: int | None = None, week_start: date | None = None) -> dict:
    """Get the LIVE daily bell schedule.

    Defaults to today's weekday in the current week. ``weekday`` (0=Mon…4=Fri)
    and ``week_start`` (this/next Monday) let the caller ask for another day or
    next week; the correct Active/Next bell-queue table is chosen automatically.
    """
    today = date.today()
    if weekday is None:
        weekday = today.weekday()
    if weekday > 4:
        weekday = 0  # Show Monday's schedule for a weekend request

    if week_start is None:
        week_start = _get_week_start(today)
    model = _bell_model_for(week_start)
    entries = db.scalars(
        select(model).where(
            model.week_start_date == week_start,
            model.weekday == weekday,
        ).order_by(model.sequence)
    ).all()

    # Fallback to base if the queue doesn't exist yet
    if not entries:
        slots = db.scalars(select(BellSlot).order_by(BellSlot.sequence)).all()
        return {"bell_schedule": [{"label": s.label, "type": s.kind.value.replace("_", " ").title(),
                "start": s.start_time.strftime("%H:%M"), "end": s.end_time.strftime("%H:%M")} for s in slots]}

    schedule = []
    for e in entries:
        row = {
            "label": e.label,
            "type": e.kind.value.replace("_", " ").title(),
            "start": e.actual_start.strftime("%H:%M"),
            "end": e.actual_end.strftime("%H:%M"),
        }
        if e.actual_start != e.original_start:
            row["original_start"] = e.original_start.strftime("%H:%M")
            row["changed"] = True
        if e.reason:
            row["reason"] = e.reason
        schedule.append(row)

    return {"bell_schedule": schedule}


def get_teacher_info(db: Session, teacher_name: str, target_date: date | None = None) -> dict:
    """Look up a specific teacher/staff member's info, schedule, and assignments."""
    teacher = _find_user_fuzzy(db, teacher_name)
    if not teacher:
        # Return a helpful list of available names
        all_users = db.scalars(select(User).where(User.is_active == True).order_by(User.full_name)).all()
        names = [u.display_name for u in all_users]
        return {"error": f"No staff member found matching '{teacher_name}'.", "available_staff": names}

    day = _resolve_date(target_date)
    weekday = day.weekday()

    # Get all assignments
    assignments = db.scalars(
        select(TeachingAssignment).where(TeachingAssignment.teacher_id == teacher.id)
    ).all()
    assignment_list = []
    for a in assignments:
        c = db.get(SchoolClass, a.class_id)
        s = db.get(Subject, a.subject_id)
        if c and s:
            assignment_list.append({"subject": s.name, "class": c.name})

    # Get schedule for the requested day
    day_schedule = []
    if weekday <= 4:
        entries = db.scalars(
            select(TimetableEntry).where(
                TimetableEntry.teacher_id == teacher.id,
                TimetableEntry.weekday == weekday,
                TimetableEntry.is_active == True,
            ).order_by(TimetableEntry.period_number)
        ).all()
        for e in entries:
            school_class = db.get(SchoolClass, e.class_id)
            subject = db.get(Subject, e.subject_id)
            bell_slot = _get_bell_slot(db, e.period_number)
            day_schedule.append({
                "period": e.period_number,
                "class": school_class.name if school_class else "?",
                "subject": subject.name if subject else "?",
                "start": bell_slot.start_time.strftime("%H:%M") if bell_slot else "?",
                "end": bell_slot.end_time.strftime("%H:%M") if bell_slot else "?",
            })

    # Total weekly periods
    total_weekly = db.scalar(
        select(sqlfunc.count(TimetableEntry.id)).where(
            TimetableEntry.teacher_id == teacher.id, TimetableEntry.is_active == True
        )
    ) or 0

    day_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    return {
        "name": teacher.display_name,
        "role": teacher.role.value.replace("_", " ").title(),
        "email": teacher.email,
        "phone": teacher.phone or "Not provided",
        "username": teacher.username,
        "total_class_assignments": len(assignment_list),
        "assignments": assignment_list[:12],  # Limit to avoid token overflow
        "periods_per_week": total_weekly,
        "schedule_day": day_names[weekday] if weekday <= 4 else "Weekend",
        "schedule": day_schedule,
    }


def find_teacher_for_subject(db: Session, subject_name: str, class_name: str | None = None) -> dict:
    """Find which teacher(s) teach a given subject (optionally in one class)."""
    subject = db.scalar(
        select(Subject).where(
            (Subject.name.ilike(f"%{subject_name.strip()}%")) | (Subject.code.ilike(f"%{subject_name.strip()}%"))
        )
    )
    if not subject:
        all_subjects = db.scalars(select(Subject).order_by(Subject.name)).all()
        return {"error": f"No subject matching '{subject_name}'.", "available_subjects": [s.name for s in all_subjects]}

    q = select(TeachingAssignment).where(TeachingAssignment.subject_id == subject.id)
    target_class = None
    if class_name:
        normalized = _normalize_class_name(class_name)
        target_class = (
            db.scalar(select(SchoolClass).where(SchoolClass.name.ilike(f"%{normalized}%")))
            or db.scalar(select(SchoolClass).where(SchoolClass.name.ilike(f"%{class_name.strip()}%")))
        )
        if not target_class:
            # Never silently widen to "all classes" — say the class wasn't found
            # so the model asks/clarifies instead of fabricating a teacher.
            all_classes = db.scalars(select(SchoolClass).order_by(SchoolClass.form_level, SchoolClass.stream)).all()
            return {
                "subject": subject.name,
                "class_query": class_name,
                "error": f"No class matching '{class_name}'.",
                "available_classes": [c.name for c in all_classes],
            }
        q = q.where(TeachingAssignment.class_id == target_class.id)

    assignments = db.scalars(q).all()
    results = []
    for a in assignments:
        teacher = db.get(User, a.teacher_id)
        cls = db.get(SchoolClass, a.class_id)
        if teacher and cls:
            results.append({"teacher": teacher.display_name, "class": cls.name})

    out = {"subject": subject.name, "teachers": results, "total": len(results)}
    if target_class is not None:
        out["class"] = target_class.name
        if not results:
            # Explicit, grounded "none" so the model never invents a name.
            out["message"] = f"No teacher is assigned to {subject.name} in {target_class.name}."
    return out


def list_all_teachers(db: Session) -> dict:
    """List all staff with their roles and workload."""
    users = db.scalars(
        select(User).where(User.is_active == True).order_by(User.role, User.full_name)
    ).all()

    result = []
    for u in users:
        assignments = db.scalar(
            select(sqlfunc.count(TeachingAssignment.id)).where(TeachingAssignment.teacher_id == u.id)
        ) or 0
        periods = db.scalar(
            select(sqlfunc.count(TimetableEntry.id)).where(
                TimetableEntry.teacher_id == u.id, TimetableEntry.is_active == True
            )
        ) or 0
        result.append({
            "name": u.display_name,
            "role": u.role.value.replace("_", " ").title(),
            "classes": assignments,
            "periods_week": periods,
        })
    return {"staff": result, "total": len(result)}


def get_weekly_timetable(db: Session, class_name: str, week_start: date | None = None) -> dict:
    """Full Mon–Fri weekly timetable for a class, read from the LIVE tables.

    Reads ``active_week_timetable`` for the current week (or ``next_week_timetable``
    for next week, chosen by ``week_start``) so every row carries the live
    ``status`` and ``reason`` — the same source as the single-day view, so a
    cancelled/postponed period shows up in the week view too. Falls back to the
    base template for any day the live table hasn't been generated for.
    """
    normalized = _normalize_class_name(class_name)
    school_class = (
        db.scalar(select(SchoolClass).where(SchoolClass.name.ilike(f"%{normalized}%")))
        or db.scalar(select(SchoolClass).where(SchoolClass.name.ilike(f"%{class_name.strip()}%")))
    )
    if not school_class:
        all_classes = db.scalars(select(SchoolClass).order_by(SchoolClass.form_level, SchoolClass.stream)).all()
        return {"error": f"No class matching '{class_name}'.", "available_classes": [c.name for c in all_classes]}

    if week_start is None:
        week_start = _get_week_start(date.today())
    TT = _timetable_model_for(week_start)
    duty_teacher = get_teacher_on_duty(db, week_start)

    day_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
    weekly: dict[str, list] = {}
    for weekday in range(5):
        entries = db.scalars(
            select(TT).where(
                TT.week_start_date == week_start,
                TT.class_id == school_class.id,
                TT.weekday == weekday,
            ).order_by(TT.period_number)
        ).all()

        day_schedule = []
        if entries:
            for e in entries:
                subject = db.get(Subject, e.subject_id)
                teacher = db.get(User, e.teacher_id) if e.teacher_id else None
                row = {
                    "period": e.period_number,
                    "subject": subject.name if subject else "?",
                    "teacher": _activity_teacher_label(db, school_class.id, subject.code if subject else "", teacher, duty_teacher),
                    "time": f"{e.actual_start_time.strftime('%H:%M')}-{e.actual_end_time.strftime('%H:%M')}",
                    "status": e.status.value.lower(),
                }
                if e.status != PeriodStatus.NORMAL:
                    row["original_time"] = (
                        f"{e.original_start_time.strftime('%H:%M')}-{e.original_end_time.strftime('%H:%M')}"
                    )
                    if e.reason:
                        row["reason"] = e.reason
                day_schedule.append(row)
        else:
            # Live table not generated for this day → fall back to the base template
            # (no live status, but the schedule is still shown).
            base = db.scalars(
                select(TimetableEntry).where(
                    TimetableEntry.class_id == school_class.id,
                    TimetableEntry.weekday == weekday,
                    TimetableEntry.is_active == True,
                ).order_by(TimetableEntry.period_number)
            ).all()
            for e in base:
                subject = db.get(Subject, e.subject_id)
                teacher = db.get(User, e.teacher_id) if e.teacher_id else None
                bell_slot = _get_bell_slot(db, e.period_number)
                day_schedule.append({
                    "period": e.period_number,
                    "subject": subject.name if subject else "?",
                    "teacher": _activity_teacher_label(db, school_class.id, subject.code if subject else "", teacher, duty_teacher),
                    "time": (
                        f"{bell_slot.start_time.strftime('%H:%M')}-{bell_slot.end_time.strftime('%H:%M')}"
                        if bell_slot else "?"
                    ),
                    "status": "normal",
                })
        weekly[day_names[weekday]] = day_schedule
    return {"class": school_class.name, "week_start": week_start.isoformat(), "timetable": weekly}


def get_current_period(db: Session) -> dict:
    """What's happening right now — reads from active bell queue."""
    now = datetime.now()
    today = now.date()
    weekday = today.weekday()
    day_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

    if weekday > 4:
        return {"message": f"Today is {day_names[weekday]}. School is closed on weekends."}

    week_start = _get_week_start(today)
    current_time = now.time()

    # Read from active bell queue
    bell_entries = db.scalars(
        select(ActiveBellQueue).where(
            ActiveBellQueue.week_start_date == week_start,
            ActiveBellQueue.weekday == weekday,
        ).order_by(ActiveBellQueue.sequence)
    ).all()

    current = None
    next_slot = None
    for i, slot in enumerate(bell_entries):
        if getattr(slot, "is_active", True) is False:
            continue
        if slot.actual_start <= current_time <= slot.actual_end:
            current = slot
        elif slot.actual_start > current_time and next_slot is None:
            next_slot = slot

    result = {
        "time_now": now.strftime("%H:%M"),
        "day": day_names[weekday],
        "date": today.isoformat(),
    }

    if current:
        result["current"] = {
            "label": current.label,
            "type": current.kind.value,
            "period_number": current.period_number,
            "ends_at": current.actual_end.strftime("%H:%M"),
        }
        end_dt = datetime.combine(today, current.actual_end)
        remaining = int((end_dt - now).total_seconds() / 60)
        result["minutes_remaining"] = remaining
    else:
        if bell_entries and current_time < bell_entries[0].actual_start:
            result["status"] = "School hasn't started yet"
        else:
            result["status"] = "School day has ended"

    if next_slot:
        result["next"] = {
            "label": next_slot.label,
            "type": next_slot.kind.value,
            "period_number": next_slot.period_number,
            "starts_at": next_slot.actual_start.strftime("%H:%M"),
        }

    return result


def get_class_current_period(db: Session, class_name: str) -> dict:
    """What a SPECIFIC class is doing right now — reads the live ActiveBellQueue
    for the current slot and the class's ActiveWeekTimetable subject/teacher for
    that period. Answers "what's the ongoing period in Form 3A"."""
    now = datetime.now()
    today = now.date()
    weekday = today.weekday()
    day_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    if weekday > 4:
        return {"message": f"It is {day_names[weekday]} — school is closed at the weekend."}

    normalized = _normalize_class_name(class_name)
    sc = db.scalar(select(SchoolClass).where(SchoolClass.name.ilike(f"%{normalized}%"))) \
        or db.scalar(select(SchoolClass).where(SchoolClass.name.ilike(f"%{class_name.strip()}%")))
    if not sc:
        all_classes = db.scalars(select(SchoolClass).order_by(SchoolClass.form_level)).all()
        return {"error": f"No class matching '{class_name}'.",
                "available_classes": [c.name for c in all_classes]}

    week_start = _get_week_start(today)
    bells = db.scalars(
        select(ActiveBellQueue).where(
            ActiveBellQueue.week_start_date == week_start,
            ActiveBellQueue.weekday == weekday,
        ).order_by(ActiveBellQueue.sequence)
    ).all()

    current = None
    next_slot = None
    t = now.time()
    for slot in bells:
        if slot.actual_start <= t <= slot.actual_end:
            current = slot
        elif slot.actual_start > t and next_slot is None:
            next_slot = slot

    def _subject_for(period_number):
        row = db.scalar(
            select(ActiveWeekTimetable).where(
                ActiveWeekTimetable.week_start_date == week_start,
                ActiveWeekTimetable.class_id == sc.id,
                ActiveWeekTimetable.weekday == weekday,
                ActiveWeekTimetable.period_number == period_number,
            )
        )
        if not row:
            return None
        subj = db.get(Subject, row.subject_id)
        teacher = db.get(User, row.teacher_id) if row.teacher_id else None
        return {
            "subject": subj.name if subj else "?",
            "teacher": teacher.display_name if teacher else "—",
            "status": row.status.value.lower(),
        }

    result = {"class": sc.name, "day": day_names[weekday], "time_now": now.strftime("%H:%M")}

    if current is None:
        result["status"] = "not_started" if (bells and t < bells[0].actual_start) else "ended"
    else:
        cur = {
            "label": current.label, "type": current.kind.value,
            "period_number": current.period_number,
            "start": current.actual_start.strftime("%H:%M"),
            "end": current.actual_end.strftime("%H:%M"),
        }
        if current.kind == PeriodKind.LESSON:
            s = _subject_for(current.period_number)
            if s:
                cur.update(s)
        end_dt = datetime.combine(today, current.actual_end)
        cur["minutes_remaining"] = max(0, int((end_dt - now).total_seconds() / 60))
        result["current"] = cur

    if next_slot:
        nxt = {
            "label": next_slot.label, "type": next_slot.kind.value,
            "period_number": next_slot.period_number,
            "start": next_slot.actual_start.strftime("%H:%M"),
        }
        if next_slot.kind == PeriodKind.LESSON:
            s = _subject_for(next_slot.period_number)
            if s:
                nxt.update(s)
        result["next"] = nxt

    return result


def get_available_teachers(db: Session, period_number: int, weekday: int | None = None) -> dict:
    """Find teachers who are free (not teaching) at a given period on a given day."""
    day = weekday if weekday is not None else date.today().weekday()
    if day > 4:
        return {"message": "Weekends have no teaching periods."}

    # Get all teachers who ARE busy at this period
    busy_ids = set(db.scalars(
        select(TimetableEntry.teacher_id).where(
            TimetableEntry.weekday == day,
            TimetableEntry.period_number == period_number,
            TimetableEntry.is_active == True,
            TimetableEntry.teacher_id != None,
        )
    ).all())

    # All active teachers
    all_teachers = db.scalars(
        select(User).where(
            User.role.in_([Role.TEACHER, Role.CLASS_TEACHER, Role.ACADEMIC_MASTER, Role.HEAD_MASTER]),
            User.is_active == True,
        )
    ).all()

    available = [t.display_name for t in all_teachers if t.id not in busy_ids]
    busy = [t.display_name for t in all_teachers if t.id in busy_ids]

    day_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
    return {
        "period": period_number,
        "day": day_names[day],
        "available_teachers": available,
        "busy_teachers": busy,
        "total_available": len(available),
    }


def search_school_info(db: Session, query: str) -> dict:
    """
    General-purpose search across the school database.
    Handles questions about classes, subjects, rooms, and general info.
    """
    query_lower = query.lower().strip()

    # Classes
    if any(kw in query_lower for kw in ["class", "form", "stream"]):
        classes = db.scalars(select(SchoolClass).order_by(SchoolClass.form_level, SchoolClass.stream)).all()
        return {
            "type": "classes",
            "classes": [{"name": c.name, "form": c.form_level, "stream": c.stream, "class_teacher": (db.get(User, c.class_teacher_id).display_name if c.class_teacher_id else None)} for c in classes],
            "total": len(classes),
        }

    # Subjects
    if any(kw in query_lower for kw in ["subject", "course", "curriculum"]):
        subjects = db.scalars(select(Subject).order_by(Subject.name)).all()
        return {
            "type": "subjects",
            "subjects": [{"name": s.name, "code": s.code, "core": s.is_core} for s in subjects],
            "total": len(subjects),
        }

    # Admins / roles
    if any(kw in query_lower for kw in ["admin", "head", "master", "leadership", "management"]):
        admins = db.scalars(
            select(User).where(User.role.in_([Role.SYSTEM_ADMIN, Role.HEAD_MASTER, Role.ACADEMIC_MASTER]))
        ).all()
        return {
            "type": "administrators",
            "admins": [{"name": u.display_name, "role": u.role.value.replace("_", " ").title(), "email": u.email} for u in admins],
        }

    # Default: return school overview
    total_users = db.scalar(select(sqlfunc.count(User.id))) or 0
    total_classes = db.scalar(select(sqlfunc.count(SchoolClass.id))) or 0
    total_subjects = db.scalar(select(sqlfunc.count(Subject.id))) or 0
    return {
        "type": "overview",
        "school": settings.SCHOOL_NAME,
        "total_staff": total_users,
        "total_classes": total_classes,
        "total_subjects": total_subjects,
        "forms": "Form 1 to Form 4",
        "streams": "A, B, C",
        "periods_per_day": 9,
        "period_duration": "40 minutes",
        "school_hours": "07:30 - 15:20",
    }


# ════════════════════════════════════════════════════════════════
#  WRITE OPERATIONS (all go through validation)
# ════════════════════════════════════════════════════════════════

def postpone_period(
    db: Session, user: User, class_name: str, subject_code: str | None,
    period_number: int | None, minutes: int, target_date: date | None = None, reason: str | None = None,
) -> dict:
    """Postpone a period — updates ActiveWeekTimetable directly."""
    v = validate_teacher_action(
        db, user, EventType.POSTPONE, class_name=class_name, subject_code=subject_code,
        period_number=period_number, target_date=target_date, delta_minutes=minutes,
    )
    if not v.ok:
        _log_command(db, user, f"postpone {class_name} {minutes}min", EventType.POSTPONE, CommandResult.REJECTED, v.reason)
        db.commit()
        return {"success": False, "reason": v.reason}

    day = target_date or date.today()
    weekday = day.weekday()
    week_start = _get_week_start(day)

    # Route to the correct week's table (work item I): live week → ActiveWeek,
    # any future week → NextWeek. Both share an identical schema.
    TT = _timetable_model_for(week_start)
    active_row = db.scalar(
        select(TT).where(
            TT.week_start_date == week_start,
            TT.class_id == v.school_class.id,
            TT.weekday == weekday,
            TT.period_number == v.timetable_entry.period_number,
        )
    )
    if active_row:
        new_start = (datetime.combine(day, active_row.original_start_time) + timedelta(minutes=minutes)).time()
        new_end = (datetime.combine(day, active_row.original_end_time) + timedelta(minutes=minutes)).time()
        active_row.actual_start_time = new_start
        active_row.actual_end_time = new_end
        active_row.status = PeriodStatus.POSTPONED
        active_row.reason = reason or f"Postponed by {minutes} minutes"
        active_row.modified_by = user.id
        active_row.modified_at = datetime.now()

    # Also create override for audit
    override = ScheduleOverride(
        event_type=EventType.POSTPONE, status=OverrideStatus.APPLIED,
        target_date=day, class_id=v.school_class.id,
        period_number=v.timetable_entry.period_number, subject_id=v.timetable_entry.subject_id,
        delta_minutes=minutes, message=reason, created_by=user.id,
    )
    db.add(override)
    _log_command(db, user, f"postpone {class_name} P{v.timetable_entry.period_number} {minutes}min",
                 EventType.POSTPONE, CommandResult.SUCCESS, override_id=override.id)
    db.commit()

    new_start_str = active_row.actual_start_time.strftime('%H:%M') if active_row else "?"
    return {"success": True, "message": f"Period {v.timetable_entry.period_number} in {v.school_class.name} postponed by {minutes} minutes. New start: {new_start_str}."}


def cancel_period(
    db: Session, user: User, class_name: str, subject_code: str | None,
    period_number: int | None, target_date: date | None = None, reason: str | None = None,
) -> dict:
    """Cancel a period — marks as CANCELLED in ActiveWeekTimetable."""
    v = validate_teacher_action(
        db, user, EventType.CANCEL, class_name=class_name, subject_code=subject_code,
        period_number=period_number, target_date=target_date,
    )
    if not v.ok:
        _log_command(db, user, f"cancel {class_name}", EventType.CANCEL, CommandResult.REJECTED, v.reason)
        db.commit()
        return {"success": False, "reason": v.reason}

    day = target_date or date.today()
    weekday = day.weekday()
    week_start = _get_week_start(day)

    # Route to the correct week's table (work item I).
    TT = _timetable_model_for(week_start)
    active_row = db.scalar(
        select(TT).where(
            TT.week_start_date == week_start,
            TT.class_id == v.school_class.id,
            TT.weekday == weekday,
            TT.period_number == v.timetable_entry.period_number,
        )
    )
    if active_row:
        active_row.status = PeriodStatus.CANCELLED
        active_row.reason = reason or "Period cancelled"
        active_row.modified_by = user.id
        active_row.modified_at = datetime.now()

    # Audit override
    override = ScheduleOverride(
        event_type=EventType.CANCEL, status=OverrideStatus.APPLIED,
        target_date=day, class_id=v.school_class.id,
        period_number=v.timetable_entry.period_number, subject_id=v.timetable_entry.subject_id,
        message=reason or "Period cancelled", created_by=user.id,
    )
    db.add(override)
    _log_command(db, user, f"cancel {v.school_class.name} P{v.timetable_entry.period_number}",
                 EventType.CANCEL, CommandResult.SUCCESS, override_id=override.id)
    db.commit()
    return {"success": True, "message": f"Period {v.timetable_entry.period_number} in {v.school_class.name} cancelled."}


def swap_periods(
    db: Session, user: User, class_name: str, period_a: int, period_b: int, target_date: date | None = None,
) -> dict:
    """Swap two periods — updates both rows in ActiveWeekTimetable."""
    v = validate_teacher_action(db, user, EventType.SWAP, class_name=class_name, period_number=period_a, target_date=target_date)
    if not v.ok:
        return {"success": False, "reason": v.reason}
    v2 = validate_teacher_action(db, user, EventType.SWAP, class_name=class_name, period_number=period_b, target_date=target_date)
    if not v2.ok:
        return {"success": False, "reason": v2.reason}

    day = target_date or date.today()
    weekday = day.weekday()
    week_start = _get_week_start(day)

    # Route to the correct week's table (work item I).
    TT = _timetable_model_for(week_start)
    row_a = db.scalar(select(TT).where(
        TT.week_start_date == week_start,
        TT.class_id == v.school_class.id,
        TT.weekday == weekday,
        TT.period_number == period_a,
    ))
    row_b = db.scalar(select(TT).where(
        TT.week_start_date == week_start,
        TT.class_id == v.school_class.id,
        TT.weekday == weekday,
        TT.period_number == period_b,
    ))

    if row_a and row_b:
        # Swap subjects and teachers
        row_a.subject_id, row_b.subject_id = row_b.subject_id, row_a.subject_id
        row_a.teacher_id, row_b.teacher_id = row_b.teacher_id, row_a.teacher_id
        row_a.status = PeriodStatus.SWAPPED
        row_b.status = PeriodStatus.SWAPPED
        row_a.reason = f"Swapped with Period {period_b}"
        row_b.reason = f"Swapped with Period {period_a}"
        row_a.modified_by = user.id
        row_b.modified_by = user.id
        row_a.modified_at = datetime.now()
        row_b.modified_at = datetime.now()

    # Audit
    override = ScheduleOverride(
        event_type=EventType.SWAP, status=OverrideStatus.APPLIED,
        target_date=day, class_id=v.school_class.id,
        period_number=period_a, swap_with_period=period_b,
        message=f"Swapped P{period_a} with P{period_b}", created_by=user.id,
    )
    db.add(override)
    _log_command(db, user, f"swap {class_name} P{period_a}<->P{period_b}", EventType.SWAP, CommandResult.SUCCESS, override_id=override.id)
    db.commit()
    return {"success": True, "message": f"Periods {period_a} and {period_b} in {v.school_class.name} swapped successfully."}


def _adjust_period_duration(
    db: Session, user: User, event_type: EventType, status: PeriodStatus,
    class_name: str, subject_code: str | None, period_number: int | None,
    minutes: int, target_date: date | None, reason: str | None,
) -> dict:
    """Shared core for EXTEND / SHORTEN: move a period's END time by ``minutes``
    (later for extend, earlier for shorten) in the correct week's table, set the
    status, and record the audit override. Mirrors postpone_period's routing."""
    v = validate_teacher_action(
        db, user, event_type, class_name=class_name, subject_code=subject_code,
        period_number=period_number, target_date=target_date, delta_minutes=minutes,
    )
    if not v.ok:
        _log_command(db, user, f"{event_type.value.lower()} {class_name} {minutes}min",
                     event_type, CommandResult.REJECTED, v.reason)
        db.commit()
        return {"success": False, "reason": v.reason}

    day = target_date or date.today()
    weekday = day.weekday()
    week_start = _get_week_start(day)
    TT = _timetable_model_for(week_start)
    active_row = db.scalar(
        select(TT).where(
            TT.week_start_date == week_start,
            TT.class_id == v.school_class.id,
            TT.weekday == weekday,
            TT.period_number == v.timetable_entry.period_number,
        )
    )
    delta = minutes if event_type == EventType.EXTEND else -minutes
    if active_row:
        new_end = (datetime.combine(day, active_row.original_end_time) + timedelta(minutes=delta)).time()
        active_row.actual_end_time = new_end
        active_row.status = status
        verb = "Extended" if event_type == EventType.EXTEND else "Shortened"
        active_row.reason = reason or f"{verb} by {minutes} minutes"
        active_row.modified_by = user.id
        active_row.modified_at = datetime.now()

    override = ScheduleOverride(
        event_type=event_type, status=OverrideStatus.APPLIED,
        target_date=day, class_id=v.school_class.id,
        period_number=v.timetable_entry.period_number, subject_id=v.timetable_entry.subject_id,
        delta_minutes=minutes, message=reason, created_by=user.id,
    )
    db.add(override)
    _log_command(db, user, f"{event_type.value.lower()} {v.school_class.name} P{v.timetable_entry.period_number} {minutes}min",
                 event_type, CommandResult.SUCCESS, override_id=override.id)
    db.commit()
    verb = "extended" if event_type == EventType.EXTEND else "shortened"
    new_end_str = active_row.actual_end_time.strftime('%H:%M') if active_row else "?"
    return {"success": True, "message": f"Period {v.timetable_entry.period_number} in {v.school_class.name} {verb} by {minutes} minutes. New end: {new_end_str}."}


def extend_period(
    db: Session, user: User, class_name: str, subject_code: str | None,
    period_number: int | None, minutes: int, target_date: date | None = None, reason: str | None = None,
) -> dict:
    """Extend a period's duration by ``minutes`` (status EXTENDED)."""
    return _adjust_period_duration(
        db, user, EventType.EXTEND, PeriodStatus.EXTENDED,
        class_name, subject_code, period_number, minutes, target_date, reason,
    )


def shorten_period(
    db: Session, user: User, class_name: str, subject_code: str | None,
    period_number: int | None, minutes: int, target_date: date | None = None, reason: str | None = None,
) -> dict:
    """Shorten a period's duration by ``minutes`` (status SHORTENED)."""
    return _adjust_period_duration(
        db, user, EventType.SHORTEN, PeriodStatus.SHORTENED,
        class_name, subject_code, period_number, minutes, target_date, reason,
    )


def set_self_study(
    db: Session, user: User, class_name: str, subject_code: str | None,
    period_number: int | None, target_date: date | None = None, reason: str | None = None,
) -> dict:
    """Mark a period as SELF-STUDY (times unchanged) in the correct week's table."""
    v = validate_teacher_action(
        db, user, EventType.SELF_STUDY, class_name=class_name, subject_code=subject_code,
        period_number=period_number, target_date=target_date,
    )
    if not v.ok:
        _log_command(db, user, f"self_study {class_name}", EventType.SELF_STUDY, CommandResult.REJECTED, v.reason)
        db.commit()
        return {"success": False, "reason": v.reason}

    day = target_date or date.today()
    weekday = day.weekday()
    week_start = _get_week_start(day)
    TT = _timetable_model_for(week_start)
    active_row = db.scalar(
        select(TT).where(
            TT.week_start_date == week_start,
            TT.class_id == v.school_class.id,
            TT.weekday == weekday,
            TT.period_number == v.timetable_entry.period_number,
        )
    )
    if active_row:
        active_row.status = PeriodStatus.SELF_STUDY
        active_row.reason = reason or "Self-study"
        active_row.modified_by = user.id
        active_row.modified_at = datetime.now()

    override = ScheduleOverride(
        event_type=EventType.SELF_STUDY, status=OverrideStatus.APPLIED,
        target_date=day, class_id=v.school_class.id,
        period_number=v.timetable_entry.period_number, subject_id=v.timetable_entry.subject_id,
        message=reason or "Self-study", created_by=user.id,
    )
    db.add(override)
    _log_command(db, user, f"self_study {v.school_class.name} P{v.timetable_entry.period_number}",
                 EventType.SELF_STUDY, CommandResult.SUCCESS, override_id=override.id)
    db.commit()
    return {"success": True, "message": f"Period {v.timetable_entry.period_number} in {v.school_class.name} set to Self-Study."}


def broadcast_announcement(db: Session, user: User, message: str) -> dict:
    """Send a school-wide announcement (all classes). Records a BROADCAST audit
    override (class_id=None). The caller pushes it to every display."""
    if not (message or "").strip():
        return {"success": False, "reason": "The announcement message is empty."}
    override = ScheduleOverride(
        event_type=EventType.BROADCAST, status=OverrideStatus.APPLIED,
        target_date=date.today(), class_id=None, message=message, created_by=user.id,
    )
    db.add(override)
    _log_command(db, user, f"broadcast: {message[:60]}", EventType.BROADCAST, CommandResult.SUCCESS, override_id=override.id)
    db.commit()
    return {"success": True, "message": f"Announcement sent to all classes: {message}"}


def swap_class_days(
    db: Session, user: User, class_name: str, from_weekday: int, to_weekday: int,
    week_start: date | None = None,
) -> dict:
    """Swap ALL of a class's lessons between two weekdays in the LIVE table
    (non-destructive: each period's subject/teacher swap between the two days).

    Operates on ActiveWeekTimetable / NextWeekTimetable for ``week_start`` (never
    the immutable base template), writes a RESHUFFLE audit override, and lets the
    caller push the affected class display."""
    if user.role.rank < Role.ACADEMIC_MASTER.rank:
        return {"success": False, "reason": "Only Academic Master or higher can move a whole day."}
    if not (0 <= from_weekday <= 4 and 0 <= to_weekday <= 4):
        return {"success": False, "reason": "Days must be Monday–Friday."}
    if from_weekday == to_weekday:
        return {"success": False, "reason": "The two days are the same — nothing to move."}

    sc = db.scalar(select(SchoolClass).where(SchoolClass.name.ilike(f"%{_normalize_class_name(class_name)}%"))) \
        or db.scalar(select(SchoolClass).where(SchoolClass.name.ilike(f"%{class_name.strip()}%")))
    if not sc:
        return {"success": False, "reason": f"No class found matching '{class_name}'."}

    ws = week_start or _get_week_start(date.today())
    TT = _timetable_model_for(ws)

    def _rows(wd):
        return {
            r.period_number: r
            for r in db.scalars(
                select(TT).where(
                    TT.week_start_date == ws, TT.class_id == sc.id, TT.weekday == wd,
                )
            ).all()
        }

    from_rows = _rows(from_weekday)
    to_rows = _rows(to_weekday)
    if not from_rows and not to_rows:
        return {"success": False, "reason": f"No live timetable rows for {sc.name} on those days."}

    day_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
    periods = set(from_rows) | set(to_rows)
    swapped = 0
    for p in periods:
        a_row = from_rows.get(p)
        b_row = to_rows.get(p)
        if a_row and b_row:
            a_row.subject_id, b_row.subject_id = b_row.subject_id, a_row.subject_id
            a_row.teacher_id, b_row.teacher_id = b_row.teacher_id, a_row.teacher_id
            a_row.status, b_row.status = b_row.status, a_row.status
            a_row.reason, b_row.reason = b_row.reason, a_row.reason
            a_row.modified_by = b_row.modified_by = user.id
            a_row.modified_at = b_row.modified_at = datetime.now()
            swapped += 1

    override = ScheduleOverride(
        event_type=EventType.RESHUFFLE, status=OverrideStatus.APPLIED,
        target_date=ws + timedelta(days=to_weekday), class_id=sc.id,
        message=f"Swapped {day_names[from_weekday]} and {day_names[to_weekday]}", created_by=user.id,
    )
    db.add(override)
    _log_command(db, user, f"swap days {sc.name} {day_names[from_weekday]}<->{day_names[to_weekday]}",
                 EventType.RESHUFFLE, CommandResult.SUCCESS, override_id=override.id)
    db.commit()
    return {"success": True,
            "message": f"Swapped {sc.name}'s {day_names[from_weekday]} and {day_names[to_weekday]} lessons ({swapped} periods)."}


def silence_bell(db: Session, user: User, reason: str | None = None) -> dict:
    """Record a bell STOP/MUTE audit override (class_id=None). The caller performs
    the actual stop via notifier.push_bell_stop() → the kiosk bell monitors and
    the Pi bell player (I²S speaker)."""
    override = ScheduleOverride(
        event_type=EventType.MUTE, status=OverrideStatus.APPLIED,
        target_date=date.today(), class_id=None,
        message=reason or "Bell stopped", created_by=user.id,
    )
    db.add(override)
    _log_command(db, user, "stop bell", EventType.MUTE, CommandResult.SUCCESS, override_id=override.id)
    db.commit()
    return {"success": True, "message": "The school bell has been stopped."}


def set_running_late(
    db: Session, user: User, class_name: str, minutes_late: int,
    subject_code: str | None = None, period_number: int | None = None,
) -> dict:
    """Mark teacher as running late — updates ActiveWeekTimetable status."""
    v = validate_teacher_action(db, user, EventType.RUNNING_LATE, class_name=class_name, subject_code=subject_code, period_number=period_number)
    if not v.ok:
        return {"success": False, "reason": v.reason}

    day = date.today()
    weekday = day.weekday()
    week_start = _get_week_start(day)

    # Update active row
    active_row = db.scalar(select(ActiveWeekTimetable).where(
        ActiveWeekTimetable.week_start_date == week_start,
        ActiveWeekTimetable.class_id == v.school_class.id,
        ActiveWeekTimetable.weekday == weekday,
        ActiveWeekTimetable.period_number == v.timetable_entry.period_number,
    ))
    if active_row:
        active_row.status = PeriodStatus.POSTPONED
        active_row.reason = f"{user.display_name} running late (~{minutes_late} min)"
        active_row.modified_by = user.id
        active_row.modified_at = datetime.now()

    # Audit
    override = ScheduleOverride(
        event_type=EventType.RUNNING_LATE, status=OverrideStatus.APPLIED,
        target_date=day, class_id=v.school_class.id,
        period_number=v.timetable_entry.period_number, delta_minutes=minutes_late,
        message=f"{user.display_name} arriving in ~{minutes_late} minutes", created_by=user.id,
    )
    db.add(override)
    db.commit()
    return {"success": True, "message": f"Notified {v.school_class.name}: you'll arrive in ~{minutes_late} minutes."}


def request_substitute(
    db: Session, user: User, class_name: str,
    subject_code: str | None = None, period_number: int | None = None, reason: str | None = None, target_date: date | None = None,
) -> dict:
    """Request a substitute teacher."""
    v = validate_teacher_action(db, user, EventType.REQUEST_SUBSTITUTE, class_name=class_name, subject_code=subject_code, period_number=period_number, target_date=target_date)
    if not v.ok:
        return {"success": False, "reason": v.reason}

    override = ScheduleOverride(
        event_type=EventType.REQUEST_SUBSTITUTE, status=OverrideStatus.PENDING,
        target_date=(target_date or date.today()), class_id=v.school_class.id,
        period_number=v.timetable_entry.period_number, subject_id=v.timetable_entry.subject_id,
        message=reason or "Substitute requested", created_by=user.id,
    )
    db.add(override)
    _log_command(db, user, f"request sub {v.school_class.name} P{v.timetable_entry.period_number}",
                 EventType.REQUEST_SUBSTITUTE, CommandResult.PENDING_APPROVAL, override_id=override.id)
    db.commit()
    return {"success": True, "message": f"Substitution request submitted for {v.school_class.name} Period {v.timetable_entry.period_number}. Awaiting Academic Master approval."}


# ════════════════════════════════════════════════════════════════
#  ADVANCED QUERY TOOLS
# ════════════════════════════════════════════════════════════════

def get_class_subjects(db: Session, class_name: str) -> dict:
    """Get all subjects taught in a specific class with their teachers."""
    school_class = db.scalar(select(SchoolClass).where(SchoolClass.name.ilike(f"%{class_name.strip()}%")))
    if not school_class:
        return {"error": f"No class matching '{class_name}'."}

    assignments = db.scalars(
        select(TeachingAssignment).where(TeachingAssignment.class_id == school_class.id)
    ).all()

    subjects = []
    for a in assignments:
        subj = db.get(Subject, a.subject_id)
        teacher = db.get(User, a.teacher_id)
        if subj:
            subjects.append({
                "subject": subj.name,
                "code": subj.code,
                "teacher": teacher.display_name if teacher else "Unassigned",
                "is_core": subj.is_core,
            })

    ct = db.get(User, school_class.class_teacher_id) if school_class.class_teacher_id else None
    return {"class": school_class.name, "class_teacher": (ct.display_name if ct else None), "subjects": subjects, "total": len(subjects)}


def get_unassigned_slots(db: Session, weekday: int | None = None) -> dict:
    """Find timetable slots with no teacher assigned, or classes missing subject coverage."""
    day = weekday if weekday is not None else date.today().weekday()
    if day > 4:
        return {"message": "No teaching on weekends."}

    # Find timetable entries with no teacher
    unassigned = db.scalars(
        select(TimetableEntry).where(
            TimetableEntry.weekday == day,
            TimetableEntry.is_active == True,
            TimetableEntry.teacher_id == None,
        )
    ).all()

    result = []
    for e in unassigned:
        cls = db.get(SchoolClass, e.class_id)
        subj = db.get(Subject, e.subject_id)
        result.append({
            "class": cls.name if cls else "?",
            "subject": subj.name if subj else "?",
            "period": e.period_number,
        })

    day_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
    return {"day": day_names[day], "unassigned_slots": result, "total": len(result)}


def get_teacher_workload(db: Session, teacher_name: str) -> dict:
    """Detailed workload breakdown for a teacher — periods per day, subjects, classes."""
    teacher = _find_user_fuzzy(db, teacher_name)
    if not teacher:
        return {"error": f"No teacher matching '{teacher_name}'."}

    # Count by weekday
    day_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
    daily = {}
    for wd in range(5):
        count = db.scalar(
            select(sqlfunc.count(TimetableEntry.id)).where(
                TimetableEntry.teacher_id == teacher.id,
                TimetableEntry.weekday == wd,
                TimetableEntry.is_active == True,
            )
        ) or 0
        daily[day_names[wd]] = count

    # Subjects taught
    assignments = db.scalars(
        select(TeachingAssignment).where(TeachingAssignment.teacher_id == teacher.id)
    ).all()
    subjects = set()
    classes = set()
    for a in assignments:
        s = db.get(Subject, a.subject_id)
        c = db.get(SchoolClass, a.class_id)
        if s: subjects.add(s.name)
        if c: classes.add(c.name)

    total_weekly = sum(daily.values())
    return {
        "teacher": teacher.display_name,
        "total_periods_per_week": total_weekly,
        "max_allowed": 24,
        "utilization_percent": round((total_weekly / 24) * 100),
        "daily_breakdown": daily,
        "subjects": list(subjects),
        "classes": list(classes),
        "total_classes": len(classes),
    }


def get_pending_requests(db: Session) -> dict:
    """Get all pending substitution/approval requests."""
    pending = db.scalars(
        select(ScheduleOverride).where(ScheduleOverride.status == OverrideStatus.PENDING)
    ).all()

    result = []
    for o in pending:
        cls = db.get(SchoolClass, o.class_id) if o.class_id else None
        creator = db.get(User, o.created_by) if o.created_by else None
        subj = db.get(Subject, o.subject_id) if o.subject_id else None
        result.append({
            "id": o.id,
            "type": o.event_type.value,
            "class": cls.name if cls else "School-wide",
            "subject": subj.name if subj else "—",
            "period": o.period_number,
            "reason": o.message,
            "requested_by": creator.display_name if creator else "?",
            "requested_at": o.created_at.isoformat() if o.created_at else "?",
            "target_date": o.target_date.isoformat(),
        })

    return {"pending_requests": result, "total": len(result)}


def get_room_availability(db: Session, room_name: str, period_number: int, weekday: int | None = None) -> dict:
    """Check if a room/class is free at a given period."""
    from app.models.db_models import Room
    day = weekday if weekday is not None else date.today().weekday()
    if day > 4:
        return {"message": "No teaching on weekends."}

    # Check if any class is using this room at that period
    # Rooms are tied to classes in this system
    school_class = db.scalar(select(SchoolClass).where(SchoolClass.name.ilike(f"%{room_name.strip()}%")))

    if school_class:
        entry = db.scalar(
            select(TimetableEntry).where(
                TimetableEntry.class_id == school_class.id,
                TimetableEntry.weekday == day,
                TimetableEntry.period_number == period_number,
                TimetableEntry.is_active == True,
            )
        )
        if entry:
            teacher = db.get(User, entry.teacher_id) if entry.teacher_id else None
            subject = db.get(Subject, entry.subject_id)
            return {"room": school_class.name, "period": period_number, "available": False,
                    "occupied_by": {"subject": subject.name if subject else "?", "teacher": teacher.display_name if teacher else "?"}}
        else:
            return {"room": school_class.name, "period": period_number, "available": True}

    return {"error": f"No room/class matching '{room_name}'."}


def get_command_history(db: Session, user_name: str | None = None, limit: int = 10) -> dict:
    """Get recent command/action history.

    The ``user_name`` filter is overloaded for convenience: if it names a CLASS
    (e.g. "Form 3A") the result is that class's change audit trail (from
    ScheduleOverride, which is keyed by class); if it names a STAFF member the
    command log is filtered to that user; otherwise the most recent commands are
    returned. This is what makes "show recent history for Form 3A" work — the
    command log is keyed by the acting user, not the affected class.
    """
    filt = (user_name or "").strip()

    # 1) Class-scoped history — the audit trail of changes that affected a class.
    if filt:
        school_class = db.scalar(
            select(SchoolClass).where(SchoolClass.name.ilike(f"%{_normalize_class_name(filt)}%"))
        ) or db.scalar(select(SchoolClass).where(SchoolClass.name.ilike(f"%{filt}%")))
        if school_class is not None:
            overrides = db.scalars(
                select(ScheduleOverride)
                .where(ScheduleOverride.class_id == school_class.id)
                .order_by(ScheduleOverride.created_at.desc())
                .limit(limit)
            ).all()
            result = []
            for o in overrides:
                who = db.get(User, o.created_by) if o.created_by else None
                action = o.event_type.value.replace("_", " ").title()
                if o.period_number:
                    action += f" (Period {o.period_number})"
                result.append({
                    "user": who.display_name if who else "?",
                    "action": o.event_type.value,
                    "command": action,
                    "result": o.status.value,
                    "reason": o.message,
                    "time": o.created_at.isoformat() if o.created_at else "?",
                })
            return {"scope": school_class.name, "history": result, "total": len(result)}

    # 2) Staff-scoped or global command log.
    q = select(CommandLog).order_by(CommandLog.created_at.desc()).limit(limit)
    if filt:
        user = _find_user_fuzzy(db, filt)
        if user:
            q = select(CommandLog).where(CommandLog.user_id == user.id).order_by(CommandLog.created_at.desc()).limit(limit)

    logs = db.scalars(q).all()
    result = []
    for l in logs:
        u = db.get(User, l.user_id) if l.user_id else None
        result.append({
            "user": u.display_name if u else "?",
            "action": l.interpreted_tool or "?",
            "command": l.raw_text,
            "result": l.result.value,
            "reason": l.reason,
            "time": l.created_at.isoformat() if l.created_at else "?",
        })

    return {"history": result, "total": len(result)}


def search_timetable(db: Session, query: str, weekday: int | None = None) -> dict:
    """Flexible search across the timetable — by subject, teacher, class, or period."""
    query_lower = query.lower().strip()
    day = weekday if weekday is not None else None

    q = select(TimetableEntry).where(TimetableEntry.is_active == True)
    if day is not None:
        q = q.where(TimetableEntry.weekday == day)

    entries = db.scalars(q.limit(500)).all()
    results = []
    day_names = ["Mon", "Tue", "Wed", "Thu", "Fri"]

    for e in entries:
        cls = db.get(SchoolClass, e.class_id)
        subj = db.get(Subject, e.subject_id)
        teacher = db.get(User, e.teacher_id) if e.teacher_id else None
        bell = _get_bell_slot(db, e.period_number)

        # Match against query
        searchable = f"{cls.name if cls else ''} {subj.name if subj else ''} {subj.code if subj else ''} {teacher.full_name if teacher else ''} {teacher.display_name if teacher else ''}".lower()
        if query_lower in searchable:
            results.append({
                "class": cls.name if cls else "?",
                "day": day_names[e.weekday],
                "period": e.period_number,
                "subject": subj.name if subj else "?",
                "teacher": teacher.display_name if teacher else "Unassigned",
                "time": f"{bell.start_time.strftime('%H:%M')}-{bell.end_time.strftime('%H:%M')}" if bell else "?",
            })

    return {"query": query, "results": results[:20], "total_matches": len(results)}


# ════════════════════════════════════════════════════════════════
#  ADVANCED ACTION TOOLS
# ════════════════════════════════════════════════════════════════

def assign_teacher_to_class(db: Session, user: User, teacher_name: str, subject_name: str, class_name: str) -> dict:
    """Admin assigns a teacher to teach a subject in a class."""
    if user.role.rank < Role.ACADEMIC_MASTER.rank:
        return {"success": False, "reason": "Only Academic Master or higher can assign teachers."}

    teacher = _find_user_fuzzy(db, teacher_name)
    if not teacher:
        return {"success": False, "reason": f"No teacher found matching '{teacher_name}'."}

    subject = db.scalar(select(Subject).where(
        (Subject.name.ilike(f"%{subject_name.strip()}%")) | (Subject.code.ilike(f"%{subject_name.strip()}%"))
    ))
    if not subject:
        return {"success": False, "reason": f"No subject found matching '{subject_name}'."}

    school_class = db.scalar(select(SchoolClass).where(SchoolClass.name.ilike(f"%{class_name.strip()}%")))
    if not school_class:
        return {"success": False, "reason": f"No class found matching '{class_name}'."}

    # Check if already assigned
    existing = db.scalar(select(TeachingAssignment).where(
        TeachingAssignment.teacher_id == teacher.id,
        TeachingAssignment.subject_id == subject.id,
        TeachingAssignment.class_id == school_class.id,
    ))
    if existing:
        return {"success": False, "reason": f"{teacher.display_name} is already assigned to teach {subject.name} in {school_class.name}."}

    assignment = TeachingAssignment(teacher_id=teacher.id, subject_id=subject.id, class_id=school_class.id)
    db.add(assignment)
    db.commit()

    return {"success": True, "message": f"{teacher.display_name} assigned to teach {subject.name} in {school_class.name}."}


def cancel_class_day(db: Session, user: User, class_name: str, target_date: date | None = None, reason: str | None = None) -> dict:
    """Cancel ALL periods for a class on a given date."""
    if user.role.rank < Role.ACADEMIC_MASTER.rank:
        return {"success": False, "reason": "Only Academic Master or higher can cancel entire class days."}

    day = _resolve_date(target_date)
    weekday = day.weekday()
    if weekday > 4:
        return {"success": False, "reason": "Selected date is a weekend."}

    school_class = db.scalar(select(SchoolClass).where(SchoolClass.name.ilike(f"%{class_name.strip()}%")))
    if not school_class:
        return {"success": False, "reason": f"No class found matching '{class_name}'."}

    entries = db.scalars(
        select(TimetableEntry).where(
            TimetableEntry.class_id == school_class.id,
            TimetableEntry.weekday == weekday,
            TimetableEntry.is_active == True,
        )
    ).all()

    cancelled = 0
    for e in entries:
        override = ScheduleOverride(
            event_type=EventType.CANCEL, status=OverrideStatus.APPLIED,
            target_date=day, class_id=school_class.id,
            period_number=e.period_number, subject_id=e.subject_id,
            message=reason or "Full day cancelled", created_by=user.id,
        )
        db.add(override)
        cancelled += 1

    db.commit()
    return {"success": True, "message": f"All {cancelled} periods for {school_class.name} on {day.isoformat()} have been cancelled."}


def send_announcement(db: Session, user: User, class_name: str, message: str) -> dict:
    """Send an announcement to a class display."""
    school_class = db.scalar(select(SchoolClass).where(SchoolClass.name.ilike(f"%{class_name.strip()}%")))
    if not school_class:
        return {"success": False, "reason": f"No class found matching '{class_name}'."}

    override = ScheduleOverride(
        event_type=EventType.CLASS_ANNOUNCEMENT, status=OverrideStatus.APPLIED,
        target_date=date.today(), class_id=school_class.id,
        message=message, created_by=user.id,
    )
    db.add(override)
    db.commit()

    return {"success": True, "message": f"Announcement sent to {school_class.name} display: \"{message}\""}


def approve_request(db: Session, user: User, request_id: str) -> dict:
    """Academic Master approves a pending substitution/override request."""
    if user.role.rank < Role.ACADEMIC_MASTER.rank:
        return {"success": False, "reason": "Only Academic Master or higher can approve requests."}

    override = db.get(ScheduleOverride, request_id)
    if not override:
        return {"success": False, "reason": "Request not found."}
    if override.status != OverrideStatus.PENDING:
        return {"success": False, "reason": f"Request is not pending (status: {override.status.value})."}
    if override.event_type == EventType.RELOCATE:
        ok, msg = apply_pending_slot(db, override, actor_id=user.id)
        if not ok:
            return {"success": False, "reason": msg}

    override.status = OverrideStatus.APPLIED
    override.approved_by = user.id
    override.approved_at = datetime.utcnow()
    db.commit()

    return {"success": True, "message": "Request approved and applied."}


def bulk_reschedule(db: Session, user: User, class_name: str, from_day: int, to_day: int, target_date: date | None = None) -> dict:
    """Move all periods from one day to another for a class (e.g., swap Monday to Wednesday)."""
    if user.role.rank < Role.ACADEMIC_MASTER.rank:
        return {"success": False, "reason": "Only Academic Master or higher can bulk reschedule."}

    school_class = db.scalar(select(SchoolClass).where(SchoolClass.name.ilike(f"%{class_name.strip()}%")))
    if not school_class:
        return {"success": False, "reason": f"No class found matching '{class_name}'."}

    if from_day < 0 or from_day > 4 or to_day < 0 or to_day > 4:
        return {"success": False, "reason": "Days must be 0 (Mon) to 4 (Fri)."}

    # Get all entries for the source day
    entries = db.scalars(
        select(TimetableEntry).where(
            TimetableEntry.class_id == school_class.id,
            TimetableEntry.weekday == from_day,
            TimetableEntry.is_active == True,
        )
    ).all()

    day_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
    moved = 0
    for e in entries:
        e.weekday = to_day
        moved += 1

    db.commit()
    return {"success": True, "message": f"Moved {moved} periods for {school_class.name} from {day_names[from_day]} to {day_names[to_day]}."}


# ════════════════════════════════════════════════════════════════
#  STAFF DIRECTORY & USER QUERIES
# ════════════════════════════════════════════════════════════════

def get_staff_directory(db: Session, role_filter: str | None = None) -> dict:
    """
    Complete staff directory with contact information.
    Can filter by role: 'teacher', 'admin', 'class_teacher', 'all'.
    """
    q = select(User).where(User.is_active == True).order_by(User.role, User.full_name)

    if role_filter:
        rf = role_filter.lower().strip()
        role_map = {
            "teacher": [Role.TEACHER],
            "teachers": [Role.TEACHER, Role.CLASS_TEACHER],
            "class_teacher": [Role.CLASS_TEACHER],
            "admin": [Role.SYSTEM_ADMIN, Role.HEAD_MASTER, Role.ACADEMIC_MASTER],
            "admins": [Role.SYSTEM_ADMIN, Role.HEAD_MASTER, Role.ACADEMIC_MASTER],
            "leadership": [Role.HEAD_MASTER, Role.ACADEMIC_MASTER],
            "all": list(Role),
        }
        roles = role_map.get(rf, list(Role))
        q = q.where(User.role.in_(roles))

    users = db.scalars(q).all()
    result = []
    for u in users:
        # Get teaching subjects
        assignments = db.scalars(
            select(TeachingAssignment).where(TeachingAssignment.teacher_id == u.id)
        ).all()
        taught_subjects = set()
        taught_classes = set()
        for a in assignments:
            s = db.get(Subject, a.subject_id)
            c = db.get(SchoolClass, a.class_id)
            if s: taught_subjects.add(s.name)
            if c: taught_classes.add(c.name)

        result.append({
            "name": u.display_name,
            "username": u.username,
            "role": u.role.value.replace("_", " ").title(),
            "email": u.email,
            "phone": u.phone or "Not provided",
            "subjects": list(taught_subjects) if taught_subjects else [],
            "classes": list(taught_classes)[:6] if taught_classes else [],
        })

    return {"staff": result, "total": len(result)}


def get_user_details(db: Session, name: str) -> dict:
    """
    Get complete details about any user — contact info, role, subjects, classes,
    workload, recent activity. Works with partial names, usernames, or role titles.
    """
    user = _find_user_fuzzy(db, name)
    if not user:
        all_users = db.scalars(select(User).where(User.is_active == True)).all()
        return {"error": f"No user found matching '{name}'.",
                "hint": "Available staff: " + ", ".join(u.display_name for u in all_users[:10])}

    # Teaching info
    assignments = db.scalars(
        select(TeachingAssignment).where(TeachingAssignment.teacher_id == user.id)
    ).all()
    subjects_taught = []
    classes_taught = []
    for a in assignments:
        s = db.get(Subject, a.subject_id)
        c = db.get(SchoolClass, a.class_id)
        if s and s.name not in [x["subject"] for x in subjects_taught]:
            subjects_taught.append({"subject": s.name, "code": s.code})
        if c:
            classes_taught.append(c.name)

    # Weekly periods
    total_periods = db.scalar(
        select(sqlfunc.count(TimetableEntry.id)).where(
            TimetableEntry.teacher_id == user.id, TimetableEntry.is_active == True
        )
    ) or 0

    # Recent commands
    recent = db.scalars(
        select(CommandLog).where(CommandLog.user_id == user.id)
        .order_by(CommandLog.created_at.desc()).limit(5)
    ).all()
    recent_actions = [{"action": l.interpreted_tool, "text": l.raw_text, "result": l.result.value} for l in recent]
    ct_classes = [c.name for c in db.scalars(select(SchoolClass).where(SchoolClass.class_teacher_id == user.id).order_by(SchoolClass.form_level, SchoolClass.stream)).all()]

    return {
        "name": user.display_name,
        "title": user.title,
        "full_name": user.full_name,
        "username": user.username,
        "role": user.role.value.replace("_", " ").title(),
        "is_class_teacher": bool(ct_classes),
        "class_teacher_of": ct_classes,
        "email": user.email,
        "phone": user.phone or "Not provided",
        "is_active": user.is_active,
        "last_login": user.last_login.isoformat() if user.last_login else "Never",
        "subjects_taught": subjects_taught,
        "classes_assigned": classes_taught,
        "total_classes": len(classes_taught),
        "periods_per_week": total_periods,
        "recent_actions": recent_actions,
    }


def get_subject_info(db: Session, subject_name: str) -> dict:
    """Get complete info about a subject — who teaches it, which classes, how many periods."""
    subject = db.scalar(
        select(Subject).where(
            (Subject.name.ilike(f"%{subject_name.strip()}%")) | (Subject.code.ilike(f"%{subject_name.strip()}%"))
        )
    )
    if not subject:
        all_subjects = db.scalars(select(Subject).order_by(Subject.name)).all()
        return {"error": f"No subject matching '{subject_name}'.",
                "available": [{"name": s.name, "code": s.code} for s in all_subjects]}

    # Who teaches this subject
    assignments = db.scalars(
        select(TeachingAssignment).where(TeachingAssignment.subject_id == subject.id)
    ).all()
    teachers = []
    classes = []
    for a in assignments:
        t = db.get(User, a.teacher_id)
        c = db.get(SchoolClass, a.class_id)
        if t and t.display_name not in [x["teacher"] for x in teachers]:
            teachers.append({"teacher": t.display_name, "classes": []})
        if t and c:
            for td in teachers:
                if td["teacher"] == t.display_name:
                    td["classes"].append(c.name)
        if c and c.name not in classes:
            classes.append(c.name)

    return {
        "subject": subject.name,
        "code": subject.code,
        "is_core": subject.is_core,
        "periods_per_week": SUBJECT_PERIODS_MAP.get(subject.code, 3),
        "requires_double_period": subject.code in {"PHY", "CHEM", "BIO", "MATH", "ENG"},
        "teachers": teachers,
        "classes_taught_in": classes,
        "total_teachers": len(teachers),
        "total_classes": len(classes),
    }


# ════════════════════════════════════════════════════════════════
#  BELL QUEUE MODIFICATION (cascade time shifts)
# ════════════════════════════════════════════════════════════════

def modify_bell_time(db: Session, user: User, slot_label: str, new_duration_minutes: int, weekday: int | None = None, reason: str | None = None, week: str | None = None) -> dict:
    """
    Modify a bell slot duration (e.g., shorten break from 20 to 10 min).
    Cascades: all subsequent periods shift to fill the gap.
    Updates both the bell queue and the timetable times for the chosen week.

    ``week`` selects which week to modify (work item I): ``"next"`` targets next
    week's plannable tables; anything else targets the live current week.
    """
    if user.role.rank < Role.ACADEMIC_MASTER.rank:
        return {"success": False, "reason": "Only Academic Master or higher can modify bell times."}

    today = date.today()
    wd = weekday if weekday is not None else today.weekday()
    if wd > 4:
        return {"success": False, "reason": "Cannot modify weekend bell times."}

    # Route to the correct week (work item I): next week shifts the week start by
    # 7 days and uses the next-week bell + timetable tables.
    is_next = (week or "").lower() == "next"
    week_start = _get_week_start(today) + (timedelta(days=7) if is_next else timedelta(0))
    BELL = _bell_model_for(week_start)
    TT = _timetable_model_for(week_start)

    # Find the target bell slot
    target = db.scalar(
        select(BELL).where(
            BELL.week_start_date == week_start,
            BELL.weekday == wd,
            BELL.label.ilike(f"%{slot_label}%"),
        )
    )
    if not target:
        return {"success": False, "reason": f"No bell slot matching '{slot_label}'."}

    # Calculate the time difference
    old_duration = (datetime.combine(today, target.actual_end) - datetime.combine(today, target.actual_start)).total_seconds() / 60
    diff_minutes = new_duration_minutes - old_duration  # Positive = longer, negative = shorter

    # Update the target slot's end time
    new_end = (datetime.combine(today, target.actual_start) + timedelta(minutes=new_duration_minutes)).time()
    target.actual_end = new_end
    target.reason = reason or f"Duration changed from {int(old_duration)} to {new_duration_minutes} min"
    target.modified_by = user.id
    target.modified_at = datetime.now()

    # Cascade: shift all subsequent slots
    subsequent = db.scalars(
        select(BELL).where(
            BELL.week_start_date == week_start,
            BELL.weekday == wd,
            BELL.sequence > target.sequence,
        ).order_by(BELL.sequence)
    ).all()

    for slot in subsequent:
        slot.actual_start = (datetime.combine(today, slot.actual_start) + timedelta(minutes=diff_minutes)).time()
        slot.actual_end = (datetime.combine(today, slot.actual_end) + timedelta(minutes=diff_minutes)).time()
        slot.modified_at = datetime.now()

    # Also update the timetable times for affected periods on this day
    affected_periods = db.scalars(
        select(TT).where(
            TT.week_start_date == week_start,
            TT.weekday == wd,
            TT.period_number > (target.period_number or 0),
        )
    ).all()

    for row in affected_periods:
        row.actual_start_time = (datetime.combine(today, row.actual_start_time) + timedelta(minutes=diff_minutes)).time()
        row.actual_end_time = (datetime.combine(today, row.actual_end_time) + timedelta(minutes=diff_minutes)).time()
        if not row.reason:
            row.reason = f"Shifted due to {slot_label} change"
        row.modified_at = datetime.now()

    ov = ScheduleOverride(
        event_type=EventType.MODIFY_BELL, status=OverrideStatus.APPLIED,
        target_date=week_start + timedelta(days=wd), class_id=None,
        period_number=target.sequence, delta_minutes=int(diff_minutes),
        message=reason or (target.label + " set to " + str(new_duration_minutes) + " min"),
        created_by=user.id,
    )
    db.add(ov)
    _log_command(db, user, "bell modify " + str(slot_label) + " -> " + str(new_duration_minutes) + "min", EventType.MODIFY_BELL, CommandResult.SUCCESS, override_id=ov.id)
    db.commit()
    return {
        "success": True,
        "override_id": ov.id,
        "message": target.label + " changed to " + str(new_duration_minutes) + " minutes. " + str(len(subsequent)) + " subsequent bell times shifted by " + str(int(diff_minutes)) + " minutes. " + str(len(affected_periods)) + " period times updated.",
    }


# ════════════════════════════════════════════════════════════════
#  INTERNAL HELPERS
# ════════════════════════════════════════════════════════════════

def _log_command(db, user, raw, event_type, result, reason=None, override_id=None):
    db.add(CommandLog(user_id=user.id, raw_text=raw, interpreted_tool=event_type.value, result=result, reason=reason, override_id=override_id))


# ════════════════════════════════════════════════════════════════
#  REVERT / UNDO  (admins reverse applied per-period changes)
# ════════════════════════════════════════════════════════════════

# Per-period event types whose live-row effect can be undone by resetting the
# affected period(s) to the base timetable. School-wide events (holiday, bell
# changes, broadcasts) are deliberately excluded — those are not single-row.
_REVERTABLE_EVENTS = {
    EventType.POSTPONE, EventType.SHORTEN, EventType.EXTEND, EventType.CANCEL,
    EventType.SWAP, EventType.RELOCATE, EventType.SELF_STUDY,
    EventType.ASSIGN_SUBSTITUTE, EventType.REQUEST_SUBSTITUTE,
    EventType.CLASS_ANNOUNCEMENT,
}


def _reset_live_row_to_base(db: Session, row, weekday: int) -> None:
    """Reset one live timetable row to its base-timetable values: subject/teacher/
    room from the active base entry, status NORMAL, reason cleared, and the
    actual times restored to the original (bell-slot) times."""
    base = db.scalar(
        select(TimetableEntry).where(
            TimetableEntry.is_active == True,  # noqa: E712
            TimetableEntry.class_id == row.class_id,
            TimetableEntry.weekday == weekday,
            TimetableEntry.period_number == row.period_number,
        )
    )
    if base is not None:
        row.subject_id = base.subject_id
        row.teacher_id = base.teacher_id
        row.room_id = base.room_id
    row.status = PeriodStatus.NORMAL
    row.reason = None
    row.actual_start_time = row.original_start_time
    row.actual_end_time = row.original_end_time


def revert_override(
    db: Session, user: User, *, override_id: str | None = None,
    class_name: str | None = None, target_date: date | None = None,
    period_number: int | None = None, by_teacher: str | None = None,
    commit: bool = True,
) -> dict:
    """Undo applied per-period changes (admins only — Academic Master and above).

    Finds matching APPLIED ``ScheduleOverride`` rows and, when ``commit=True``,
    resets each affected live timetable row to its base values AND marks the
    override CANCELLED (recording who/when). With ``commit=False`` it only
    describes what WOULD be reverted (drives the two-phase preview).
    """
    if user.role.rank < Role.ACADEMIC_MASTER.rank:
        return {"success": False, "reason": "Only an admin (Academic Master, Head Master or System Admin) can revert changes."}

    q = select(ScheduleOverride).where(ScheduleOverride.status == OverrideStatus.APPLIED)
    label_bits: list[str] = []
    school_wide = False
    if override_id:
        q = q.where(ScheduleOverride.id == override_id)
        label_bits.append("change " + override_id[:8])
    elif class_name and class_name.strip().lower() not in ("", "all", "school", "whole school", "everyone"):
        sc = (db.scalar(select(SchoolClass).where(SchoolClass.name.ilike("%" + _normalize_class_name(class_name) + "%")))
              or db.scalar(select(SchoolClass).where(SchoolClass.name.ilike("%" + class_name.strip() + "%"))))
        if not sc:
            avail = [c.name for c in db.scalars(select(SchoolClass).order_by(SchoolClass.name)).all()]
            return {"success": False, "error": "No class matching " + str(class_name) + ".", "available_classes": avail}
        day = target_date or date.today()
        q = q.where(ScheduleOverride.class_id == sc.id, ScheduleOverride.target_date == day)
        label_bits += [sc.name, day.isoformat()]
        if period_number is not None:
            q = q.where(ScheduleOverride.period_number == period_number)
            label_bits.append("P" + str(period_number))
        if by_teacher:
            t = _find_user_fuzzy(db, by_teacher)
            if t:
                q = q.where(ScheduleOverride.created_by == t.id)
                label_bits.append("by " + t.display_name)
    else:
        school_wide = True
        day = target_date or date.today()
        q = q.where(ScheduleOverride.class_id.is_(None), ScheduleOverride.target_date == day)
        label_bits += ["school-wide", day.isoformat()]
    overrides = [o for o in db.scalars(q.order_by(ScheduleOverride.created_at.desc())).all()
                 if (o.class_id is not None and o.event_type in _REVERTABLE_EVENTS)
                 or (o.class_id is None and o.event_type in _BELL_REVERTABLE)]
    label = ", ".join(label_bits) or "that"
    if not overrides:
        return {"success": True, "reverted": 0, "message": "No applied changes to revert for " + label + "."}
    details: list[str] = []
    affected: set[tuple[int, str]] = set()
    bell_reverted = False
    for o in overrides:
        wk = _get_week_start(o.target_date)
        TT = _timetable_model_for(wk)
        weekday = o.target_date.weekday()
        cls = db.get(SchoolClass, o.class_id) if o.class_id else None
        desc = o.event_type.value.replace("_", " ").title() + " on " + o.target_date.isoformat()
        if cls:
            desc += " - " + cls.name
        if o.period_number and o.class_id is not None:
            desc += " P" + str(o.period_number)
        details.append(desc)
        if not commit:
            continue
        if o.event_type in _BELL_REVERTABLE:
            _revert_bell_override(db, o, user)
            bell_reverted = True
        elif o.period_number is not None:
            row = db.scalar(select(TT).where(TT.week_start_date == wk, TT.class_id == o.class_id, TT.weekday == weekday, TT.period_number == o.period_number))
            if row is not None:
                _reset_live_row_to_base(db, row, weekday)
                row.modified_by = user.id
                row.modified_at = datetime.now()
        else:
            for row in db.scalars(select(TT).where(TT.week_start_date == wk, TT.class_id == o.class_id, TT.weekday == weekday)).all():
                if row is None:
                    continue
                _reset_live_row_to_base(db, row, weekday)
                row.modified_by = user.id
                row.modified_at = datetime.now()
        o.status = OverrideStatus.CANCELLED
        o.cancelled_by = user.id
        o.cancelled_at = datetime.now()
        if o.class_id is not None:
            affected.add((o.class_id, o.target_date.isoformat()))
    if not commit:
        return {"success": True, "preview": True, "count": len(overrides), "details": details, "label": label}
    _log_command(db, user, "revert " + str(len(overrides)) + " change(s): " + label, EventType.REVOKE_OVERRIDE, CommandResult.SUCCESS)
    db.commit()
    return {"success": True, "reverted": len(overrides), "message": "Reverted " + str(len(overrides)) + " change(s) for " + label + ". The timetable is back to normal.", "details": details, "affected": [{"class_id": c, "date": d} for c, d in affected], "bell_reverted": bell_reverted, "school_wide": school_wide or bell_reverted}


# ════════════════════════════════════════════════════════════════
#  INTEGRITY / PLANNING  (conflict detection + substitute finder)
# ════════════════════════════════════════════════════════════════

def find_conflicts(db: Session, *, weekday: int | None = None, week_start: date | None = None) -> dict:
    """Detect problems in the live week: teachers double-booked, rooms double-
    booked, and lessons with no teacher. Read-only. Scope = one weekday (0-4) or
    the whole current week (default)."""
    ws = week_start or _get_week_start(date.today())
    TT = _timetable_model_for(ws)
    day_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
    days = [weekday] if weekday is not None and 0 <= weekday <= 4 else [0, 1, 2, 3, 4]

    rows = db.scalars(select(TT).where(
        TT.week_start_date == ws,
        TT.weekday.in_(days),
        TT.status != PeriodStatus.CANCELLED,
    )).all()

    by_teacher: dict = {}
    by_room: dict = {}
    unassigned: list = []
    for r in rows:
        slot = (r.weekday, r.period_number)
        if r.teacher_id is not None:
            by_teacher.setdefault((slot, r.teacher_id), []).append(r)
        else:
            subj = db.get(Subject, r.subject_id)
            if subj is None or subj.code not in NON_TEACHING_SUBJECT_CODES:
                unassigned.append(r)
        if r.room_id is not None:
            by_room.setdefault((slot, r.room_id), []).append(r)

    def _name(uid):
        u = db.get(User, uid); return u.display_name if u else f"#{uid}"
    def _cls(cid):
        c = db.get(SchoolClass, cid); return c.name if c else f"#{cid}"
    def _subj(sid):
        s = db.get(Subject, sid); return s.name if s else f"#{sid}"
    def _room(rid):
        from app.models.db_models import Room
        rm = db.get(Room, rid); return rm.name if rm else f"#{rid}"

    teacher_double = [
        {"teacher": _name(tid), "day": day_names[wd], "period": pnum,
         "classes": [_cls(r.class_id) for r in rs]}
        for ((wd, pnum), tid), rs in by_teacher.items() if len(rs) > 1
    ]
    room_double = [
        {"room": _room(rid), "day": day_names[wd], "period": pnum,
         "classes": [_cls(r.class_id) for r in rs]}
        for ((wd, pnum), rid), rs in by_room.items() if len(rs) > 1
    ]
    unassigned_list = [
        {"class": _cls(r.class_id), "day": day_names[r.weekday],
         "period": r.period_number, "subject": _subj(r.subject_id)}
        for r in unassigned
    ]

    total = len(teacher_double) + len(room_double) + len(unassigned_list)
    _wk = "next week" if ws > _get_week_start(date.today()) else "this week"
    if weekday is not None and 0 <= weekday <= 4:
        scope = day_names[weekday] + " (" + _wk + ")"
    else:
        scope = _wk
    return {
        "scope": scope,
        "total_issues": total,
        "teacher_double_booked": teacher_double,
        "room_double_booked": room_double,
        "unassigned_periods": unassigned_list,
        "message": "No conflicts found — the week looks clean." if total == 0 else f"Found {total} issue(s).",
    }


def _acceptance_counts(db, teacher_ids):
    """Map teacher_id -> number of accepted substitute covers (learning signal)."""
    if not teacher_ids:
        return {}
    from app.models.db_models import SubstituteOutcome
    rows = db.execute(select(SubstituteOutcome.teacher_id, sqlfunc.count(SubstituteOutcome.id)).where(SubstituteOutcome.teacher_id.in_(teacher_ids), SubstituteOutcome.accepted == True).group_by(SubstituteOutcome.teacher_id)).all() # noqa: E712
    return {tid: cnt for tid, cnt in rows}


def record_substitute_outcome(db, *, teacher_id, accepted=True, class_id=None, subject_id=None, weekday=None, period_number=None, commit=True):
    """Record that a substitute suggestion was accepted (or not) so future
    find_substitute calls can rank reliable coverers first."""
    from app.models.db_models import SubstituteOutcome
    db.add(SubstituteOutcome(teacher_id=teacher_id, class_id=class_id, subject_id=subject_id, weekday=weekday, period_number=period_number, accepted=bool(accepted)))
    if commit:
        db.commit()



def find_substitute(
    db: Session, *, class_name: str, period_number: int,
    weekday: int | None = None, subject: str | None = None,
) -> dict:
    """Suggest teachers who could cover a class's period: teachers FREE at that
    slot this week, with subject-matching teachers ranked first. Read-only."""
    sc = (db.scalar(select(SchoolClass).where(SchoolClass.name.ilike(f"%{_normalize_class_name(class_name)}%")))
          or db.scalar(select(SchoolClass).where(SchoolClass.name.ilike(f"%{class_name.strip()}%"))))
    if not sc:
        avail = [c.name for c in db.scalars(select(SchoolClass).order_by(SchoolClass.name)).all()]
        return {"error": f"No class matching '{class_name}'.", "available_classes": avail}

    wd = weekday if weekday is not None else date.today().weekday()
    if wd > 4:
        return {"message": "Weekends have no teaching periods."}
    ws = _get_week_start(date.today())
    TT = _timetable_model_for(ws)
    day_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]

    # Resolve the subject for this period (from the live row) unless overridden.
    subject_id = None
    subject_name = None
    if subject:
        subj = db.scalar(select(Subject).where(Subject.name.ilike(f"%{subject}%")))
        subject_id = subj.id if subj else None
        subject_name = subj.name if subj else subject
    else:
        row = db.scalar(select(TT).where(
            TT.week_start_date == ws, TT.class_id == sc.id,
            TT.weekday == wd, TT.period_number == period_number))
        if row is not None:
            subject_id = row.subject_id
            s = db.get(Subject, subject_id)
            subject_name = s.name if s else None

    # Teachers BUSY at this slot this week (live, excluding cancelled rows).
    busy_ids = set(db.scalars(select(TT.teacher_id).where(
        TT.week_start_date == ws, TT.weekday == wd, TT.period_number == period_number,
        TT.teacher_id != None, TT.status != PeriodStatus.CANCELLED,  # noqa: E711
    )).all())

    # Teachers who teach the subject (any class) rank first.
    subject_teacher_ids: set = set()
    if subject_id is not None:
        subject_teacher_ids = set(db.scalars(select(TeachingAssignment.teacher_id).where(
            TeachingAssignment.subject_id == subject_id)).all())

    teachers = db.scalars(select(User).where(
        User.role.in_([Role.TEACHER, Role.CLASS_TEACHER, Role.ACADEMIC_MASTER, Role.HEAD_MASTER]),
        User.is_active == True, # noqa: E712
    )).all()
    free_ids = [t.id for t in teachers if t.id not in busy_ids]
    cover_counts = _acceptance_counts(db, free_ids)
    candidates = [
        {"name": t.display_name, "role": t.role.value.replace("_", " ").title(),
         "teaches_subject": t.id in subject_teacher_ids,
         "past_covers": cover_counts.get(t.id, 0)}
        for t in teachers if t.id not in busy_ids
    ]
    candidates.sort(key=lambda c: (not c["teaches_subject"], -c["past_covers"], c["name"]))


    return {
        "class": sc.name, "period": period_number, "day": day_names[wd],
        "subject": subject_name, "candidates": candidates, "count": len(candidates),
        "message": "No teachers are free at that period." if not candidates else None,
    }



def get_named_teacher_week(db, teacher_name, next_week=False):
    """Full Mon-Fri timetable for a NAMED teacher, this or next week."""
    t = _find_user_fuzzy(db, teacher_name)
    if not t:
        return {"message": "No staff member matching " + str(teacher_name) + "."}
    monday = date.today() - timedelta(days=date.today().weekday())
    if next_week:
        monday = monday + timedelta(days=7)
    names = ["Mon", "Tue", "Wed", "Thu", "Fri"]
    weekly = {}
    for wd in range(5):
        d = monday + timedelta(days=wd)
        s = get_teacher_schedule(db, t, d)
        if s:
            weekly[names[wd]] = s
    return {"teacher": t.display_name, "weekly": weekly, "week": ("next" if next_week else "this")}


def find_free_slots(db, class_name, weekday, next_week=False):
    """Free / self-study periods for a class on a weekday (this or next week)."""
    sc = db.scalar(select(SchoolClass).where(SchoolClass.name.ilike("%" + _normalize_class_name(class_name) + "%")))
    if not sc:
        return {"error": "No class matching " + str(class_name) + "."}
    monday = date.today() - timedelta(days=date.today().weekday())
    if next_week:
        monday = monday + timedelta(days=7)
    TT = _timetable_model_for(monday)
    rows = db.scalars(select(TT).where(TT.week_start_date == monday, TT.class_id == sc.id, TT.weekday == weekday)).all()
    free = sorted(r.period_number for r in rows if _slot_is_free(db, r) and r.period_number)
    return {"class": sc.name, "weekday": weekday, "free_periods": free, "week": ("next" if next_week else "this")}


def _apply_slot_plan(db, week_start, mode, cid, from_wd, from_p, to_wd, to_p, subject_id, teacher_id, reason, actor_id=None):
    """Mutate the live timetable for a relocate/claim. Returns (ok, message)."""
    TT = _timetable_model_for(week_start)
    dst = db.scalar(select(TT).where(TT.week_start_date == week_start, TT.class_id == cid, TT.weekday == to_wd, TT.period_number == to_p))
    if not dst:
        return (False, "Target slot not found.")
    if not _slot_is_free(db, dst):
        return (False, "Target slot is no longer free.")
    if mode == "relocate":
        src = db.scalar(select(TT).where(TT.week_start_date == week_start, TT.class_id == cid, TT.weekday == from_wd, TT.period_number == from_p))
        if not src:
            return (False, "Source period not found.")
        dst.subject_id = src.subject_id
        dst.teacher_id = src.teacher_id
        dst.status = PeriodStatus.NORMAL
        dst.reason = reason or "Relocated lesson"
        self_subj = db.scalar(select(Subject).where(Subject.code == "SELF"))
        if self_subj:
            src.subject_id = self_subj.id
        src.teacher_id = None
        src.status = PeriodStatus.SELF_STUDY
        src.reason = "Moved to another day"
        src.modified_at = datetime.now()
    else:
        dst.subject_id = subject_id
        dst.teacher_id = teacher_id
        dst.status = PeriodStatus.NORMAL
        dst.reason = reason or "Extra lesson"
    dst.modified_by = actor_id
    dst.modified_at = datetime.now()
    return (True, "applied")


def apply_pending_slot(db, override, actor_id=None):
    """Apply an approved RELOCATE slot request to the live timetable. (ok, msg)."""
    week_start = _get_week_start(override.target_date)
    mode = "relocate" if override.swap_with_period is not None else "claim"
    return _apply_slot_plan(db, week_start, mode, override.class_id, override.delta_minutes, override.swap_with_period, override.target_date.weekday(), override.period_number, override.subject_id, override.new_teacher_id, override.message, actor_id)


def do_slot_request(db, user, *, mode, class_name, from_period=None, from_wd=None, to_period=None, to_wd=None, subject=None, week="this", reason=None):
    """Relocate a period to a free slot, or claim a free slot for an assigned subject. Teacher -> pending approval; admin -> applied now."""
    sc = db.scalar(select(SchoolClass).where(SchoolClass.name.ilike("%" + _normalize_class_name(class_name) + "%")))
    if not sc:
        return {"success": False, "reason": "No class matching " + str(class_name) + "."}
    next_week = (week or "this").lower() == "next"
    monday = date.today() - timedelta(days=date.today().weekday())
    if next_week:
        monday = monday + timedelta(days=7)
    week_start = monday
    TT = _timetable_model_for(week_start)
    is_admin = user.role.rank >= Role.ACADEMIC_MASTER.rank
    if mode == "relocate":
        if from_wd is None or from_period is None or to_wd is None or to_period is None:
            return {"success": False, "reason": "Need the period and the target day/period."}
        src = db.scalar(select(TT).where(TT.week_start_date == week_start, TT.class_id == sc.id, TT.weekday == from_wd, TT.period_number == from_period))
        if not src:
            return {"success": False, "reason": "Source period not found."}
        if _slot_is_free(db, src) or src.teacher_id is None:
            return {"success": False, "reason": "That period has no lesson to move."}
        if not is_admin and src.teacher_id != user.id:
            return {"success": False, "reason": "Teachers can only move their own periods."}
        tid = src.teacher_id
        subj_id = src.subject_id
        tgt_wd = to_wd
        tgt_p = to_period
    else:
        if to_wd is None or to_period is None or not subject:
            return {"success": False, "reason": "Need the day, period and subject."}
        subj = db.scalar(select(Subject).where(or_(Subject.name.ilike("%" + str(subject) + "%"), Subject.code.ilike("%" + str(subject) + "%"))))
        if not subj:
            return {"success": False, "reason": "No subject matching " + str(subject) + "."}
        if not is_admin:
            asg = db.scalar(select(TeachingAssignment).where(TeachingAssignment.teacher_id == user.id, TeachingAssignment.subject_id == subj.id, TeachingAssignment.class_id == sc.id))
            if not asg:
                return {"success": False, "reason": "You are not assigned to teach that subject in " + sc.name + "."}
        tid = user.id
        subj_id = subj.id
        tgt_wd = to_wd
        tgt_p = to_period
    dst = db.scalar(select(TT).where(TT.week_start_date == week_start, TT.class_id == sc.id, TT.weekday == tgt_wd, TT.period_number == tgt_p))
    if not dst:
        return {"success": False, "reason": "Target slot not found."}
    if not _slot_is_free(db, dst):
        occupied_name = ""
        if dst.subject_id:
            _s = db.get(Subject, dst.subject_id)
            occupied_name = _s.name if _s else ""
        return {
            "success": False,
            "needs_academic_master": True,
            "reason": "That target period is already taken" + (" (" + occupied_name + ")" if occupied_name else "") + ". Using a non-free/self-study slot means displacing another lesson - only the Academic Master can arrange a swap or substitute. Raise a cover request with manage_request (action=request) or ask the Academic Master directly.",
        }
    if tid is not None:
        clash = db.scalar(select(TT).where(TT.week_start_date == week_start, TT.weekday == tgt_wd, TT.period_number == tgt_p, TT.teacher_id == tid, TT.class_id != sc.id, TT.status != PeriodStatus.CANCELLED))
        if clash:
            return {"success": False, "reason": "That teacher already teaches another class at that time."}
    tgt_date = monday + timedelta(days=tgt_wd)
    # Free/self-study target: anyone with authority over the source (own teacher
    # or Academic Master+) may apply immediately. Teachers no longer need approval
    # to use a FREE or self-study slot as a replacement for their own periods.
    # Non-free targets were rejected above and pushed to the Academic Master.
    ok, msg = _apply_slot_plan(db, week_start, mode, sc.id, from_wd, from_period, tgt_wd, tgt_p, subj_id, tid, reason, actor_id=user.id)
    if not ok:
        return {"success": False, "reason": msg}
    ov = ScheduleOverride(event_type=EventType.RELOCATE, status=OverrideStatus.APPLIED, target_date=tgt_date, class_id=sc.id, period_number=tgt_p, subject_id=subj_id, new_teacher_id=tid, swap_with_period=(from_period if mode == "relocate" else None), delta_minutes=(from_wd if mode == "relocate" else None), message=reason or (mode + " applied"), created_by=user.id, approved_by=user.id, approved_at=datetime.utcnow())
    db.add(ov)
    _log_command(db, user, mode + " " + sc.name + " P" + str(tgt_p), EventType.RELOCATE, CommandResult.SUCCESS, override_id=ov.id)
    db.commit()
    return {"success": True, "message": (mode.title() + " applied for " + sc.name + " Period " + str(tgt_p) + "."), "applied": True, "class": sc.name}


def _slot_is_free(db, row):
    """A slot is free/claimable if it has no teacher, is self-study, or its subject is Self Study."""
    if row is None:
        return False
    if row.status == PeriodStatus.SELF_STUDY:
        return True
    subj = db.get(Subject, row.subject_id) if row.subject_id else None
    return bool(subj and subj.code == "SELF")


# ============================================================
# TEACHER ABSENCE (one action covers all of a teachers periods over a range)
# ============================================================
def _teacher_periods_on(db, teacher, target_date):
    """Live timetable ROWS for the teachers OWN active lessons on a date.
    Reads the correct weeks table; skips weekends and rows already CANCELLED
    or SELF_STUDY so the action is idempotent."""
    weekday = target_date.weekday()
    if weekday > 4:
        return []
    week_start = _get_week_start(target_date)
    TT = _timetable_model_for(week_start)
    rows = db.scalars(select(TT).where(TT.week_start_date == week_start, TT.teacher_id == teacher.id, TT.weekday == weekday).order_by(TT.period_number)).all()
    return [r for r in rows if r.status not in (PeriodStatus.CANCELLED, PeriodStatus.SELF_STUDY)]


def _absence_range_dates(start_wd, end_wd=None, week="this", to_week=None):
    """Concrete Mon-Fri dates for the absence range. Start day = start_wd in week;
    end day = end_wd in to_week (or week when to_week is None). end_wd None means a
    single day. The range may span this->next week."""
    if start_wd is None or start_wd > 4:
        return []
    this_monday = date.today() - timedelta(days=date.today().weekday())
    start_monday = this_monday + timedelta(days=7) if (week or "this").lower() == "next" else this_monday
    end_week = (to_week or week or "this").lower()
    end_monday = this_monday + timedelta(days=7) if end_week == "next" else this_monday
    start_date = start_monday + timedelta(days=start_wd)
    if end_wd is None:
        end_date = start_date
    else:
        end_date = end_monday + timedelta(days=min(end_wd, 4))
    if end_date < start_date:
        return []
    out = []
    d = start_date
    while d <= end_date:
        if d.weekday() <= 4:
            out.append(d)
        d += timedelta(days=1)
    return out


def _resolve_absence_target(db, actor, teacher_name):
    """Return (target_user, error). Defaults to the actor. A non-self target needs
    Academic Master or higher. Returns (None, reason) on failure."""
    if not teacher_name or not str(teacher_name).strip():
        return (actor, None)
    target = _find_user_fuzzy(db, teacher_name)
    if not target:
        return (None, "No staff member matching " + str(teacher_name) + ".")
    if target.id != actor.id and actor.role.rank < Role.ACADEMIC_MASTER.rank:
        return (None, "Only Academic Master or higher can report another teachers absence.")
    return (target, None)


def plan_absence(db, user, *, start_wd, end_wd=None, week="this", to_week=None, teacher_name=None):
    """READ-ONLY: the target teachers active periods over the range, for previews.
    Returns {target, is_self, dates, items, count} or {error}."""
    target, err = _resolve_absence_target(db, user, teacher_name)
    if err:
        return {"error": err}
    dates = _absence_range_dates(start_wd, end_wd, week, to_week)
    items = []
    for d in dates:
        for r in _teacher_periods_on(db, target, d):
            sc = db.get(SchoolClass, r.class_id)
            subj = db.get(Subject, r.subject_id) if r.subject_id else None
            items.append({"date": d, "weekday": d.weekday(), "period": r.period_number, "class": sc.name if sc else "?", "class_id": r.class_id, "subject": subj.name if subj else "?"})
    return {"target": target.display_name, "is_self": target.id == user.id, "dates": dates, "items": items, "count": len(items)}


def do_report_absence(db, user, *, mode, start_wd, end_wd=None, week="this", to_week=None, reason=None, teacher_name=None):
    """Report a teacher away over a day range and handle ALL their periods at once.

    Defaults to the caller; an Academic Master or higher may pass teacher_name to
    report another teacher. mode self_study marks each affected period SELF_STUDY
    now (APPLIED); mode cover raises a substitute request per period (PENDING the
    Academic Masters approval; the live lesson is untouched). The range may span
    this->next week via to_week. created_by records the ACTOR for audit."""
    mode = (mode or "").lower()
    if mode not in ("cover", "self_study"):
        return {"success": False, "reason": "Use mode cover or self_study."}
    target, err = _resolve_absence_target(db, user, teacher_name)
    if err:
        return {"success": False, "reason": err}
    if start_wd is None or start_wd > 4:
        return {"success": False, "reason": "Tell me which weekday (Mon-Fri) the absence starts."}
    dates = _absence_range_dates(start_wd, end_wd, week, to_week)
    if not dates:
        return {"success": False, "reason": "No weekdays fall in that range."}
    is_self = target.id == user.id
    who = "your" if is_self else (target.display_name + "s")
    classes = set()
    n = 0
    for d in dates:
        for r in _teacher_periods_on(db, target, d):
            sc = db.get(SchoolClass, r.class_id)
            if mode == "self_study":
                r.status = PeriodStatus.SELF_STUDY
                r.reason = reason or "Teacher away"
                r.modified_by = user.id
                r.modified_at = datetime.now()
                ov = ScheduleOverride(event_type=EventType.SELF_STUDY, status=OverrideStatus.APPLIED, target_date=d, class_id=r.class_id, period_number=r.period_number, subject_id=r.subject_id, message=reason or "Teacher away (self-study)", created_by=user.id)
                db.add(ov)
                _log_command(db, user, "absence self_study " + (sc.name if sc else "?") + " P" + str(r.period_number) + " " + d.isoformat(), EventType.SELF_STUDY, CommandResult.SUCCESS, override_id=ov.id)
            else:
                ov = ScheduleOverride(event_type=EventType.REQUEST_SUBSTITUTE, status=OverrideStatus.PENDING, target_date=d, class_id=r.class_id, period_number=r.period_number, subject_id=r.subject_id, message=reason or "Teacher away (cover requested)", created_by=user.id)
                db.add(ov)
                _log_command(db, user, "absence cover " + (sc.name if sc else "?") + " P" + str(r.period_number) + " " + d.isoformat(), EventType.REQUEST_SUBSTITUTE, CommandResult.PENDING_APPROVAL, override_id=ov.id)
            if sc:
                classes.add(sc.name)
            n += 1
    if n == 0:
        return {"success": False, "reason": ("You have" if is_self else (target.display_name + " has")) + " no periods on those day(s)."}
    db.commit()
    if mode == "self_study":
        return {"success": True, "applied": True, "target": target.display_name, "is_self": is_self, "classes": sorted(classes), "count": n, "message": "Marked " + str(n) + " of " + who + " period(s) as self-study across " + str(len(dates)) + " day(s)."}
    return {"success": True, "pending": True, "target": target.display_name, "is_self": is_self, "classes": sorted(classes), "count": n, "message": "Raised " + str(n) + " cover request(s) for " + who + " period(s) across " + str(len(dates)) + " day(s). Awaiting Academic Master approval."}


# ============================================================
# BELL / DAY-STRUCTURE ENGINE (cancel-with/without-shift, late start, revert)
# ============================================================
def cancel_bell_event(db, user, slot_label, shift="keep", weekday=None, week=None, reason=None):
    """Cancel a bell event (e.g. Assembly) for one day. shift=keep silences the bell
    but leaves the rest of the day at its NORMAL times (a gap); shift=compress removes
    the slot and pulls every later slot earlier by its length. Writes a CANCEL_EVENT
    override (school-wide, revertable)."""
    if user.role.rank < Role.ACADEMIC_MASTER.rank:
        return {"success": False, "reason": "Only Academic Master or higher can cancel a bell event."}
    today = date.today()
    wd = weekday if weekday is not None else today.weekday()
    if wd > 4:
        return {"success": False, "reason": "Cannot change weekend bell times."}
    is_next = (week or "").lower() == "next"
    week_start = _get_week_start(today) + (timedelta(days=7) if is_next else timedelta(0))
    BELL = _bell_model_for(week_start)
    TT = _timetable_model_for(week_start)
    target = db.scalar(select(BELL).where(BELL.week_start_date == week_start, BELL.weekday == wd, BELL.label.ilike("%" + str(slot_label) + "%")))
    if not target:
        return {"success": False, "reason": "No bell slot matching " + str(slot_label) + "."}
    mode = (shift or "keep").lower()
    if mode not in ("keep", "compress"):
        mode = "keep"
    length = int((datetime.combine(today, target.actual_end) - datetime.combine(today, target.actual_start)).total_seconds() / 60)
    target.is_active = False
    target.reason = reason or "Cancelled"
    target.modified_by = user.id
    target.modified_at = datetime.now()
    diff = 0
    if mode == "compress":
        diff = -length
        for slot in db.scalars(select(BELL).where(BELL.week_start_date == week_start, BELL.weekday == wd, BELL.sequence > target.sequence).order_by(BELL.sequence)).all():
            slot.actual_start = (datetime.combine(today, slot.actual_start) + timedelta(minutes=diff)).time()
            slot.actual_end = (datetime.combine(today, slot.actual_end) + timedelta(minutes=diff)).time()
            slot.modified_at = datetime.now()
        for row in db.scalars(select(TT).where(TT.week_start_date == week_start, TT.weekday == wd, TT.period_number > (target.period_number or 0))).all():
            row.actual_start_time = (datetime.combine(today, row.actual_start_time) + timedelta(minutes=diff)).time()
            row.actual_end_time = (datetime.combine(today, row.actual_end_time) + timedelta(minutes=diff)).time()
            row.modified_at = datetime.now()
    ov = ScheduleOverride(event_type=EventType.CANCEL_EVENT, status=OverrideStatus.APPLIED, target_date=week_start + timedelta(days=wd), class_id=None, period_number=target.sequence, delta_minutes=diff, message=reason or (target.label + " cancelled"), created_by=user.id)
    db.add(ov)
    _log_command(db, user, "cancel event " + target.label + " (" + mode + ")", EventType.CANCEL_EVENT, CommandResult.SUCCESS, override_id=ov.id)
    db.commit()
    if mode == "compress":
        msg = target.label + " cancelled; the rest of the day moves " + str(length) + " min earlier."
    else:
        msg = target.label + " cancelled; other periods keep their normal times."
    return {"success": True, "override_id": ov.id, "shift": mode, "message": msg}


def late_start_day(db, user, at_time_str, weekday=None, week=None, reason=None):
    """Delay the whole day so the first ACTIVE bell slot starts at at_time (HH:MM).
    Shifts every slot and timetable row that day by the same positive delta. Writes
    a LATE_START override (school-wide, revertable)."""
    if user.role.rank < Role.ACADEMIC_MASTER.rank:
        return {"success": False, "reason": "Only Academic Master or higher can set a late start."}
    try:
        parts = str(at_time_str).strip().split(":")
        at_t = time(int(parts[0]), int(parts[1]))
    except Exception:
        return {"success": False, "reason": "Give the start time as HH:MM (for example 08:00)."}
    today = date.today()
    wd = weekday if weekday is not None else today.weekday()
    if wd > 4:
        return {"success": False, "reason": "Cannot change weekend bell times."}
    is_next = (week or "").lower() == "next"
    week_start = _get_week_start(today) + (timedelta(days=7) if is_next else timedelta(0))
    BELL = _bell_model_for(week_start)
    TT = _timetable_model_for(week_start)
    actives = db.scalars(select(BELL).where(BELL.week_start_date == week_start, BELL.weekday == wd, BELL.is_active == True).order_by(BELL.sequence)).all()
    if not actives:
        return {"success": False, "reason": "No active bell slots that day to delay."}
    first = actives[0]
    delta = int((datetime.combine(today, at_t) - datetime.combine(today, first.actual_start)).total_seconds() / 60)
    if delta <= 0:
        return {"success": False, "reason": "The late-start time must be later than the current first bell (" + first.actual_start.strftime("%H:%M") + ")."}
    for slot in db.scalars(select(BELL).where(BELL.week_start_date == week_start, BELL.weekday == wd).order_by(BELL.sequence)).all():
        slot.actual_start = (datetime.combine(today, slot.actual_start) + timedelta(minutes=delta)).time()
        slot.actual_end = (datetime.combine(today, slot.actual_end) + timedelta(minutes=delta)).time()
        slot.modified_at = datetime.now()
    for row in db.scalars(select(TT).where(TT.week_start_date == week_start, TT.weekday == wd)).all():
        row.actual_start_time = (datetime.combine(today, row.actual_start_time) + timedelta(minutes=delta)).time()
        row.actual_end_time = (datetime.combine(today, row.actual_end_time) + timedelta(minutes=delta)).time()
        row.modified_at = datetime.now()
    ov = ScheduleOverride(event_type=EventType.LATE_START, status=OverrideStatus.APPLIED, target_date=week_start + timedelta(days=wd), class_id=None, period_number=None, delta_minutes=delta, new_start_time=at_t, message=reason or ("Late start at " + at_t.strftime("%H:%M")), created_by=user.id)
    db.add(ov)
    _log_command(db, user, "late start " + at_t.strftime("%H:%M"), EventType.LATE_START, CommandResult.SUCCESS, override_id=ov.id)
    db.commit()
    return {"success": True, "override_id": ov.id, "message": "Day delayed: the first bell now rings at " + at_t.strftime("%H:%M") + " (everything shifted " + str(delta) + " min later)."}


_BELL_REVERTABLE = {EventType.MODIFY_BELL, EventType.CANCEL_EVENT, EventType.LATE_START}


def _shift_bell_and_tt(db, BELL, TT, wk, wd, pivot_seq, pivot_pn, minutes, base, all_slots=False):
    """Shift bell-queue slots and timetable rows by `minutes`. If all_slots, shift the
    whole day; else only those after the pivot sequence / pivot period_number."""
    if all_slots:
        bq = select(BELL).where(BELL.week_start_date == wk, BELL.weekday == wd)
        tq = select(TT).where(TT.week_start_date == wk, TT.weekday == wd)
    else:
        bq = select(BELL).where(BELL.week_start_date == wk, BELL.weekday == wd, BELL.sequence > pivot_seq)
        tq = select(TT).where(TT.week_start_date == wk, TT.weekday == wd, TT.period_number > pivot_pn)
    for slot in db.scalars(bq.order_by(BELL.sequence)).all():
        slot.actual_start = (datetime.combine(base, slot.actual_start) + timedelta(minutes=minutes)).time()
        slot.actual_end = (datetime.combine(base, slot.actual_end) + timedelta(minutes=minutes)).time()
        slot.modified_at = datetime.now()
    for row in db.scalars(tq).all():
        row.actual_start_time = (datetime.combine(base, row.actual_start_time) + timedelta(minutes=minutes)).time()
        row.actual_end_time = (datetime.combine(base, row.actual_end_time) + timedelta(minutes=minutes)).time()
        row.modified_at = datetime.now()


def _revert_bell_override(db, o, user):
    """Undo a school-wide bell/day-structure override via inverse-delta. Returns True if handled."""
    wk = _get_week_start(o.target_date)
    wd = o.target_date.weekday()
    BELL = _bell_model_for(wk)
    TT = _timetable_model_for(wk)
    base = date.today()
    diff = o.delta_minutes or 0
    if o.event_type == EventType.LATE_START:
        _shift_bell_and_tt(db, BELL, TT, wk, wd, 0, 0, -diff, base, all_slots=True)
        return True
    target = db.scalar(select(BELL).where(BELL.week_start_date == wk, BELL.weekday == wd, BELL.sequence == o.period_number))
    pivot_pn = (target.period_number or 0) if target is not None else 0
    if o.event_type == EventType.MODIFY_BELL:
        if target is not None:
            target.actual_end = (datetime.combine(base, target.actual_end) - timedelta(minutes=diff)).time()
            target.modified_at = datetime.now()
        _shift_bell_and_tt(db, BELL, TT, wk, wd, o.period_number, pivot_pn, -diff, base)
        return True
    if o.event_type == EventType.CANCEL_EVENT:
        if target is not None:
            target.is_active = True
            target.reason = None
            target.modified_at = datetime.now()
        if diff != 0:
            _shift_bell_and_tt(db, BELL, TT, wk, wd, o.period_number, pivot_pn, -diff, base)
        return True
    return False


def deny_request(db: Session, user: User, request_id: str) -> dict:
    """Academic Master+ denies a PENDING request (cover/relocate). Marks the override
    REJECTED and records who/when. Never applies any timetable change."""
    if user.role.rank < Role.ACADEMIC_MASTER.rank:
        return {"success": False, "reason": "Only Academic Master or higher can deny requests."}
    override = db.get(ScheduleOverride, request_id)
    if not override:
        return {"success": False, "reason": "Request not found."}
    if override.status != OverrideStatus.PENDING:
        return {"success": False, "reason": "Request is not pending (status: " + override.status.value + ")."}
    override.status = OverrideStatus.REJECTED
    override.cancelled_by = user.id
    override.cancelled_at = datetime.utcnow()
    _log_command(db, user, "deny request " + str(request_id)[:8], EventType.DENY_REQUEST, CommandResult.SUCCESS, override_id=override.id)
    db.commit()
    cls = db.get(SchoolClass, override.class_id) if override.class_id else None
    return {"success": True, "message": "Request denied.", "class": cls.name if cls else None}
