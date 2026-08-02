"""
Admin API — comprehensive CRUD for the Admin Panel.

All endpoints require ADMIN_ROLES (SYSTEM_ADMIN, HEAD_MASTER, ACADEMIC_MASTER).
Content visibility differs by exact role (enforced in the frontend panel).

Sections:
  /api/admin/health       → system health (CPU, RAM, services, devices)
  /api/admin/users        → CRUD users + role assignment
  /api/admin/timetable    → base timetable CRUD + version management
  /api/admin/overrides    → view/cancel/approve overrides
  /api/admin/classes      → list classes
  /api/admin/subjects     → list subjects
  /api/admin/assignments  → manage teaching assignments
  /api/admin/devices      → hardware devices CRUD
  /api/admin/bell         → bell slots / schedule
  /api/admin/logs         → command/audit logs
"""
from __future__ import annotations

import logging
from datetime import date, datetime

import psutil
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import ADMIN_ROLES, get_current_user, require_roles
from app.core.config import settings
from app.core.security import hash_password
from app.db.session import get_db
from app.models.db_models import (
    BellSlot,
    CommandLog,
    Conversation,
    Device,
    Message,
    Room,
    ScheduleOverride,
    SchoolClass,
    Subject,
    TeachingAssignment,
    TimetableEntry,
    TimetableVersion,
    User,
    UserSettings,
)
from app.models.enums import DeviceStatus, DeviceType, OverrideStatus, Role

log = logging.getLogger("smartbell.admin")

router = APIRouter(prefix="/api/admin", tags=["admin"])
admin_dep = Depends(require_roles(*ADMIN_ROLES))


# ════════════════════════════════════════════════════════════════
#  SYSTEM HEALTH
# ════════════════════════════════════════════════════════════════
@router.get("/health")
def system_health(user: User = admin_dep, db: Session = Depends(get_db)):
    cpu = psutil.cpu_percent(interval=0.5)
    mem = psutil.virtual_memory()
    disk = psutil.disk_usage("/")

    # ── Detect the host device (Raspberry Pi vs development machine) ──
    import platform
    model = None
    is_pi = False
    try:
        # Raspberry Pi exposes its model here; absent on laptops/servers.
        with open("/proc/device-tree/model", "rb") as fh:
            model = fh.read().decode("utf-8", "ignore").replace("\x00", "").strip()
        is_pi = "raspberry pi" in (model or "").lower()
    except Exception:
        model = None
    try:
        cores = psutil.cpu_count(logical=True) or 0
        freq = psutil.cpu_freq()
        cpu_ghz = round(freq.max / 1000, 2) if freq and freq.max else None
    except Exception:
        cores, cpu_ghz = 0, None
    if is_pi:
        device_kind = "raspberry_pi"
        device_label = model or "Raspberry Pi"
    else:
        device_kind = "development"
        device_label = f"Development · {platform.system()} {platform.machine()}"

    # Count entities
    total_users = db.scalar(select(func.count(User.id)))
    total_classes = db.scalar(select(func.count(SchoolClass.id)))
    total_overrides_today = db.scalar(
        select(func.count(ScheduleOverride.id)).where(
            ScheduleOverride.target_date == date.today(),
            ScheduleOverride.status == OverrideStatus.APPLIED,
        )
    )
    total_conversations = db.scalar(select(func.count(Conversation.id)))

    # Devices
    devices = db.scalars(select(Device)).all()
    online_devices = sum(1 for d in devices if d.status == DeviceStatus.ONLINE)
    from app.services import notifier as _ntf
    conn_snap = _ntf.connection_snapshot()

    return {
        "system": {
            "cpu_percent": cpu,
            "ram_total_gb": round(mem.total / (1024**3), 1),
            "ram_used_gb": round(mem.used / (1024**3), 1),
            "ram_percent": mem.percent,
            "disk_total_gb": round(disk.total / (1024**3), 1),
            "disk_used_percent": round(disk.percent, 1),
            "cpu_cores": cores,
            "cpu_ghz": cpu_ghz,
        },
        "device": {
            "kind": device_kind,
            "label": device_label,
            "is_pi": is_pi,
            "platform": platform.platform(),
            "python": platform.python_version(),
            "env": settings.ENV,
        },
        "services": {
            "backend": "running",
            "database": "connected",
            "database_engine": ("SQLite" if settings.is_sqlite else "PostgreSQL"),
            "llm": settings.OLLAMA_BASE_URL,
            "llm_model": settings.LLM_MODEL,
            "scheduler": "enabled" if settings.SCHEDULER_ENABLED else "disabled",
        },
        "stats": {
            "users": total_users,
            "classes": total_classes,
            "active_overrides_today": total_overrides_today,
            "conversations": total_conversations,
            "devices_total": len(devices),
            "devices_online": online_devices,
        },
        "connections": conn_snap,
        "school": {
            "name": settings.SCHOOL_NAME,
            "timezone": settings.TIMEZONE,
            "period_minutes": settings.PERIOD_MINUTES,
            "school_start": settings.SCHOOL_START,
            "school_end": settings.SCHOOL_END,
        },
    }


# ════════════════════════════════════════════════════════════════
#  USERS CRUD
# ════════════════════════════════════════════════════════════════
class UserCreateRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=60)
    email: str
    full_name: str
    title: str = ""
    role: str = "TEACHER"
    password: str = Field(default="smartbell123", min_length=6)
    phone: str | None = None
    subject_codes: list[str] = Field(default_factory=list, description="Subject codes the teacher can teach (e.g. ['MATH','PHY'])")


class UserUpdateRequest(BaseModel):
    full_name: str | None = None
    title: str | None = None
    email: str | None = None
    role: str | None = None
    phone: str | None = None
    is_active: bool | None = None


@router.get("/users")
def list_users(user: User = admin_dep, db: Session = Depends(get_db)):
    users = db.scalars(select(User).order_by(User.role, User.full_name)).all()
    result = []
    for u in users:
        # Count teaching assignments / periods
        assignments_count = db.scalar(
            select(func.count(TeachingAssignment.id)).where(TeachingAssignment.teacher_id == u.id)
        ) or 0
        # Estimate periods from timetable
        periods = db.scalar(
            select(func.count(TimetableEntry.id)).where(
                TimetableEntry.teacher_id == u.id,
                TimetableEntry.is_active == True,
            )
        ) or 0
        result.append({
            "id": u.id,
            "username": u.username,
            "email": u.email,
            "title": u.title,
            "full_name": u.full_name,
            "display_name": u.display_name,
            "role": u.role.value,
            "is_active": u.is_active,
            "phone": u.phone,
            "last_login": u.last_login.isoformat() if u.last_login else None,
            "created_at": u.created_at.isoformat() if u.created_at else None,
            "assignments_count": assignments_count,
            "periods_per_week": periods,
        })
    return result


@router.post("/users")
def create_user(body: UserCreateRequest, user: User = admin_dep, db: Session = Depends(get_db)):
    """
    Create a new user. If the role is TEACHER or CLASS_TEACHER and subject_codes
    are provided, the system auto-assigns the teacher to classes that need those
    subjects, respecting Tanzanian workload rules:
      - Max 24 periods per week per teacher (MOEST guideline)
      - A teacher can be assigned to teach the same subject across multiple classes
      - 9 periods per day × 5 days = 45 slots per class per week
    """
    # Check duplicates
    existing = db.scalar(
        select(User).where((User.username == body.username) | (User.email == body.email))
    )
    if existing:
        raise HTTPException(400, "Username or email already exists.")

    try:
        role = Role(body.role)
    except ValueError:
        raise HTTPException(400, f"Invalid role: {body.role}")

    new_user = User(
        username=body.username.lower().strip(),
        email=body.email.lower().strip(),
        password_hash=hash_password(body.password),
        full_name=body.full_name.strip(),
        title=body.title.strip(),
        role=role,
        phone=body.phone,
    )
    new_user.settings = UserSettings(theme="dark")
    db.add(new_user)
    db.flush()  # Get the ID before assignment

    # ── Auto-assign teacher to classes ──────────────────────────
    MAX_PERIODS_PER_WEEK = 24  # Tanzania MOEST guideline
    assignments_made = []

    if role in (Role.TEACHER, Role.CLASS_TEACHER) and body.subject_codes:
        # Resolve subject codes to subject IDs
        subjects = db.scalars(
            select(Subject).where(Subject.code.in_([c.upper() for c in body.subject_codes]))
        ).all()

        if not subjects:
            db.commit()
            db.refresh(new_user)
            return {
                "ok": True,
                "id": new_user.id,
                "message": f"User {new_user.display_name} created. No valid subjects found for auto-assignment.",
                "assignments": [],
            }

        # Get all classes
        all_classes = db.scalars(select(SchoolClass).order_by(SchoolClass.form_level, SchoolClass.stream)).all()

        # Count how many periods this new teacher already has (0 since they're new)
        teacher_period_count = 0

        for subj in subjects:
            if teacher_period_count >= MAX_PERIODS_PER_WEEK:
                break

            for cls in all_classes:
                if teacher_period_count >= MAX_PERIODS_PER_WEEK:
                    break

                # Check if this class already has a teacher assigned for this subject
                existing_assignment = db.scalar(
                    select(TeachingAssignment).where(
                        TeachingAssignment.subject_id == subj.id,
                        TeachingAssignment.class_id == cls.id,
                    )
                )
                if existing_assignment:
                    continue  # Class already has someone for this subject

                # Count how many periods per week this subject occupies in this class
                # (from base timetable). Typically 3-5 periods/week for core subjects.
                periods_for_subject = db.scalar(
                    select(func.count(TimetableEntry.id)).where(
                        TimetableEntry.class_id == cls.id,
                        TimetableEntry.subject_id == subj.id,
                        TimetableEntry.is_active == True,
                    )
                ) or 0

                # If no timetable entries exist yet, estimate 4 periods/week (average for core)
                estimated_periods = periods_for_subject if periods_for_subject > 0 else 4

                if teacher_period_count + estimated_periods > MAX_PERIODS_PER_WEEK:
                    continue  # Would exceed limit

                # Create the assignment
                new_assignment = TeachingAssignment(
                    teacher_id=new_user.id,
                    subject_id=subj.id,
                    class_id=cls.id,
                )
                db.add(new_assignment)
                teacher_period_count += estimated_periods
                assignments_made.append(f"{subj.code} → {cls.name}")

    db.commit()
    db.refresh(new_user)

    msg = f"User {new_user.display_name} created."
    if assignments_made:
        msg += f" Auto-assigned to {len(assignments_made)} class(es) ({teacher_period_count} periods/week)."

    return {
        "ok": True,
        "id": new_user.id,
        "message": msg,
        "assignments": assignments_made,
        "periods_per_week": teacher_period_count if assignments_made else 0,
        "max_periods_allowed": MAX_PERIODS_PER_WEEK,
    }


@router.put("/users/{user_id}")
def update_user(user_id: int, body: UserUpdateRequest, user: User = admin_dep, db: Session = Depends(get_db)):
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(404, "User not found.")
    if body.full_name is not None:
        target.full_name = body.full_name
    if body.title is not None:
        target.title = body.title
    if body.email is not None:
        target.email = body.email
    if body.role is not None:
        try:
            target.role = Role(body.role)
        except ValueError:
            raise HTTPException(400, f"Invalid role: {body.role}")
    if body.phone is not None:
        target.phone = body.phone
    if body.is_active is not None:
        target.is_active = body.is_active
    db.commit()
    return {"ok": True, "message": f"User {target.display_name} updated."}


@router.delete("/users/{user_id}")
def delete_user(user_id: int, user: User = admin_dep, db: Session = Depends(get_db)):
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(404, "User not found.")
    if target.id == user.id:
        raise HTTPException(400, "Cannot delete yourself.")
    db.delete(target)
    db.commit()
    return {"ok": True, "message": f"User deleted."}


@router.post("/users/{user_id}/reset-password")
def reset_user_password(user_id: int, user: User = admin_dep, db: Session = Depends(get_db)):
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(404, "User not found.")
    target.password_hash = hash_password("smartbell123")
    db.commit()
    return {"ok": True, "message": f"Password reset to default."}


# ════════════════════════════════════════════════════════════════
#  CLASSES & SUBJECTS
# ════════════════════════════════════════════════════════════════
@router.get("/classes")
def list_classes(user: User = admin_dep, db: Session = Depends(get_db)):
    classes = db.scalars(select(SchoolClass).order_by(SchoolClass.form_level, SchoolClass.stream)).all()
    return [
        {"id": c.id, "name": c.name, "form_level": c.form_level, "stream": c.stream,
         "class_teacher_id": c.class_teacher_id}
        for c in classes
    ]


@router.get("/subjects")
def list_subjects(user: User = admin_dep, db: Session = Depends(get_db)):
    subjects = db.scalars(select(Subject).order_by(Subject.name)).all()
    return [
        {"id": s.id, "name": s.name, "code": s.code, "is_core": s.is_core}
        for s in subjects
    ]


# ════════════════════════════════════════════════════════════════
#  TEACHING ASSIGNMENTS
# ════════════════════════════════════════════════════════════════
class AssignmentRequest(BaseModel):
    teacher_id: int
    subject_id: int
    class_id: int


@router.get("/assignments")
def list_assignments(user: User = admin_dep, db: Session = Depends(get_db)):
    assignments = db.scalars(select(TeachingAssignment)).all()
    return [
        {
            "id": a.id,
            "teacher_id": a.teacher_id,
            "teacher": db.get(User, a.teacher_id).display_name if db.get(User, a.teacher_id) else "?",
            "subject_id": a.subject_id,
            "subject": db.get(Subject, a.subject_id).name if db.get(Subject, a.subject_id) else "?",
            "class_id": a.class_id,
            "class": db.get(SchoolClass, a.class_id).name if db.get(SchoolClass, a.class_id) else "?",
        }
        for a in assignments
    ]


@router.post("/assignments")
def create_assignment(body: AssignmentRequest, user: User = admin_dep, db: Session = Depends(get_db)):
    existing = db.scalar(
        select(TeachingAssignment).where(
            TeachingAssignment.teacher_id == body.teacher_id,
            TeachingAssignment.subject_id == body.subject_id,
            TeachingAssignment.class_id == body.class_id,
        )
    )
    if existing:
        raise HTTPException(400, "This assignment already exists.")
    a = TeachingAssignment(
        teacher_id=body.teacher_id,
        subject_id=body.subject_id,
        class_id=body.class_id,
    )
    db.add(a)
    db.commit()
    return {"ok": True, "id": a.id}


@router.delete("/assignments/{assignment_id}")
def delete_assignment(assignment_id: int, user: User = admin_dep, db: Session = Depends(get_db)):
    a = db.get(TeachingAssignment, assignment_id)
    if not a:
        raise HTTPException(404, "Assignment not found.")
    db.delete(a)
    db.commit()
    return {"ok": True}


# ════════════════════════════════════════════════════════════════
#  BASE TIMETABLE
# ════════════════════════════════════════════════════════════════
@router.get("/timetable/versions")
def list_timetable_versions(user: User = admin_dep, db: Session = Depends(get_db)):
    versions = db.scalars(select(TimetableVersion).order_by(TimetableVersion.version.desc())).all()
    return [
        {
            "id": v.id,
            "version": v.version,
            "label": v.label,
            "is_active": v.is_active,
            "created_at": v.created_at.isoformat() if v.created_at else None,
            "notes": v.notes,
        }
        for v in versions
    ]


@router.get("/timetable")
def get_base_timetable(
    user: User = admin_dep,
    db: Session = Depends(get_db),
    class_id: int | None = Query(None),
    weekday: int | None = Query(None),
):
    q = select(TimetableEntry).where(TimetableEntry.is_active == True)
    if class_id:
        q = q.where(TimetableEntry.class_id == class_id)
    if weekday is not None:
        q = q.where(TimetableEntry.weekday == weekday)
    q = q.order_by(TimetableEntry.class_id, TimetableEntry.weekday, TimetableEntry.period_number)
    entries = db.scalars(q).all()
    return [
        {
            "id": e.id,
            "class_id": e.class_id,
            "class": db.get(SchoolClass, e.class_id).name if db.get(SchoolClass, e.class_id) else "?",
            "weekday": e.weekday,
            "period_number": e.period_number,
            "subject_id": e.subject_id,
            "subject": db.get(Subject, e.subject_id).name if db.get(Subject, e.subject_id) else "?",
            "teacher_id": e.teacher_id,
            "teacher": db.get(User, e.teacher_id).display_name if e.teacher_id and db.get(User, e.teacher_id) else "?",
        }
        for e in entries
    ]


class TimetableEntryRequest(BaseModel):
    class_id: int
    weekday: int = Field(..., ge=0, le=4)
    period_number: int = Field(..., ge=1, le=9)
    subject_id: int
    teacher_id: int | None = None


@router.post("/timetable")
def add_timetable_entry(body: TimetableEntryRequest, user: User = admin_dep, db: Session = Depends(get_db)):
    # Get active version
    active_ver = db.scalar(select(TimetableVersion).where(TimetableVersion.is_active == True))
    version = active_ver.version if active_ver else 1

    entry = TimetableEntry(
        version=version,
        is_active=True,
        class_id=body.class_id,
        weekday=body.weekday,
        period_number=body.period_number,
        subject_id=body.subject_id,
        teacher_id=body.teacher_id,
    )
    db.add(entry)
    db.commit()
    return {"ok": True, "id": entry.id}


@router.put("/timetable/{entry_id}")
def update_timetable_entry(entry_id: int, body: TimetableEntryRequest, user: User = admin_dep, db: Session = Depends(get_db)):
    entry = db.get(TimetableEntry, entry_id)
    if not entry:
        raise HTTPException(404, "Timetable entry not found.")
    entry.class_id = body.class_id
    entry.weekday = body.weekday
    entry.period_number = body.period_number
    entry.subject_id = body.subject_id
    entry.teacher_id = body.teacher_id
    db.commit()
    return {"ok": True}


@router.delete("/timetable/{entry_id}")
def delete_timetable_entry(entry_id: int, user: User = admin_dep, db: Session = Depends(get_db)):
    entry = db.get(TimetableEntry, entry_id)
    if not entry:
        raise HTTPException(404, "Timetable entry not found.")
    db.delete(entry)
    db.commit()
    return {"ok": True}


@router.post("/timetable/reset-base")
def reset_base_timetable(user: User = admin_dep, db: Session = Depends(get_db)):
    """Deactivate all current entries (admin can then upload/insert a new base)."""
    db.execute(
        TimetableEntry.__table__.update().where(TimetableEntry.is_active == True).values(is_active=False)
    )
    db.commit()
    return {"ok": True, "message": "Base timetable deactivated. Insert new entries to replace."}


# ════════════════════════════════════════════════════════════════
#  OVERRIDES
# ════════════════════════════════════════════════════════════════
@router.get("/overrides")
def list_overrides(
    user: User = admin_dep,
    db: Session = Depends(get_db),
    target_date: str | None = Query(None),
    status: str | None = Query(None),
):
    q = select(ScheduleOverride).order_by(ScheduleOverride.created_at.desc())
    if target_date:
        try:
            d = date.fromisoformat(target_date)
            q = q.where(ScheduleOverride.target_date == d)
        except ValueError:
            pass
    if status:
        try:
            s = OverrideStatus(status)
            q = q.where(ScheduleOverride.status == s)
        except ValueError:
            pass
    overrides = db.scalars(q.limit(100)).all()
    return [
        {
            "id": o.id,
            "event_type": o.event_type.value,
            "status": o.status.value,
            "target_date": o.target_date.isoformat(),
            "class": db.get(SchoolClass, o.class_id).name if o.class_id else "School-wide",
            "period_number": o.period_number,
            "delta_minutes": o.delta_minutes,
            "message": o.message,
            "created_by": db.get(User, o.created_by).display_name if o.created_by else "?",
            "created_at": o.created_at.isoformat() if o.created_at else None,
            "approved_by": db.get(User, o.approved_by).display_name if o.approved_by else None,
        }
        for o in overrides
    ]


@router.post("/overrides/{override_id}/cancel")
def cancel_override(override_id: str, user: User = admin_dep, db: Session = Depends(get_db)):
    o = db.get(ScheduleOverride, override_id)
    if not o:
        raise HTTPException(404, "Override not found.")
    o.status = OverrideStatus.CANCELLED
    o.cancelled_by = user.id
    o.cancelled_at = datetime.utcnow()
    db.commit()
    return {"ok": True, "message": "Override cancelled."}


@router.post("/overrides/{override_id}/approve")
def approve_override(override_id: str, user: User = admin_dep, db: Session = Depends(get_db)):
    o = db.get(ScheduleOverride, override_id)
    if not o:
        raise HTTPException(404, "Override not found.")
    if o.status != OverrideStatus.PENDING:
        raise HTTPException(400, "Only pending overrides can be approved.")
    o.status = OverrideStatus.APPLIED
    o.approved_by = user.id
    o.approved_at = datetime.utcnow()
    db.commit()
    return {"ok": True, "message": "Override approved and applied."}


@router.post("/overrides/cancel-all")
def cancel_all_overrides(user: User = admin_dep, db: Session = Depends(get_db)):
    """Cancel all active overrides for today (reset to base)."""
    overrides = db.scalars(
        select(ScheduleOverride).where(
            ScheduleOverride.target_date == date.today(),
            ScheduleOverride.status == OverrideStatus.APPLIED,
        )
    ).all()
    for o in overrides:
        o.status = OverrideStatus.CANCELLED
        o.cancelled_by = user.id
        o.cancelled_at = datetime.utcnow()
    db.commit()
    return {"ok": True, "message": f"{len(overrides)} override(s) cancelled."}


# ════════════════════════════════════════════════════════════════
#  DEVICES
# ════════════════════════════════════════════════════════════════
class DeviceRequest(BaseModel):
    device_uid: str
    name: str
    device_type: str  # BELL or DISPLAY
    class_id: int | None = None
    ip_address: str | None = None


@router.get("/devices")
def list_devices(user: User = admin_dep, db: Session = Depends(get_db)):
    devices = db.scalars(select(Device)).all()
    return [
        {
            "id": d.id,
            "device_uid": d.device_uid,
            "name": d.name,
            "device_type": d.device_type.value,
            "class": db.get(SchoolClass, d.class_id).name if d.class_id else None,
            "status": d.status.value,
            "last_seen": d.last_seen.isoformat() if d.last_seen else None,
            "ip_address": d.ip_address,
        }
        for d in devices
    ]


@router.post("/devices")
def add_device(body: DeviceRequest, user: User = admin_dep, db: Session = Depends(get_db)):
    try:
        dtype = DeviceType(body.device_type)
    except ValueError:
        raise HTTPException(400, "Invalid device type.")
    d = Device(
        device_uid=body.device_uid,
        name=body.name,
        device_type=dtype,
        class_id=body.class_id,
        ip_address=body.ip_address,
    )
    db.add(d)
    db.commit()
    return {"ok": True, "id": d.id}


@router.delete("/devices/{device_id}")
def delete_device(device_id: int, user: User = admin_dep, db: Session = Depends(get_db)):
    d = db.get(Device, device_id)
    if not d:
        raise HTTPException(404, "Device not found.")
    db.delete(d)
    db.commit()
    return {"ok": True}


# ════════════════════════════════════════════════════════════════
#  BELL SCHEDULE
# ════════════════════════════════════════════════════════════════
@router.get("/bell-slots")
def list_bell_slots(user: User = admin_dep, db: Session = Depends(get_db)):
    slots = db.scalars(select(BellSlot).order_by(BellSlot.sequence)).all()
    return [
        {
            "id": s.id,
            "sequence": s.sequence,
            "kind": s.kind.value,
            "label": s.label,
            "period_number": s.period_number,
            "start_time": s.start_time.strftime("%H:%M"),
            "end_time": s.end_time.strftime("%H:%M"),
            "ring_pattern": s.ring_pattern.value,
            "rings": s.rings,
        }
        for s in slots
    ]


# ════════════════════════════════════════════════════════════════
#  COMMAND / AUDIT LOGS
# ════════════════════════════════════════════════════════════════
@router.get("/logs")
def get_logs(
    user: User = admin_dep,
    db: Session = Depends(get_db),
    limit: int = Query(50, le=500),
):
    logs = db.scalars(
        select(CommandLog).order_by(CommandLog.created_at.desc()).limit(limit)
    ).all()
    return [
        {
            "id": l.id,
            "user": db.get(User, l.user_id).display_name if l.user_id and db.get(User, l.user_id) else "?",
            "raw_text": l.raw_text,
            "tool": l.interpreted_tool,
            "result": l.result.value,
            "reason": l.reason,
            "created_at": l.created_at.isoformat() if l.created_at else None,
        }
        for l in logs
    ]


# ════════════════════════════════════════════════════════════════
#  SYSTEM SETTINGS (read/write .env config at runtime)
# ════════════════════════════════════════════════════════════════
class SystemSettingsUpdate(BaseModel):
    """Partial update — only provided keys are written."""
    APP_NAME: str | None = None
    SCHOOL_NAME: str | None = None
    ASSISTANT_NAME: str | None = None
    OLLAMA_BASE_URL: str | None = None
    LLM_MODEL: str | None = None
    LLM_TEMPERATURE: float | None = None
    LLM_MAX_TOOL_ITERATIONS: int | None = None
    LLM_REQUEST_TIMEOUT: int | None = None
    CTX_SIZE: str | None = None
    MQTT_ENABLED: bool | None = None
    MQTT_HOST: str | None = None
    MQTT_PORT: int | None = None
    MQTT_USERNAME: str | None = None
    MQTT_PASSWORD: str | None = None
    MQTT_TOPIC_PREFIX: str | None = None
    SCHEDULER_ENABLED: bool | None = None
    BELL_WARNING_SECONDS: int | None = None
    TIMEZONE: str | None = None
    PERIOD_MINUTES: int | None = None
    SCHOOL_START: str | None = None
    SCHOOL_END: str | None = None
    SESSION_MINUTES: int | None = None
    AGENT_MODE: str | None = None
    LLM_STREAM: str | None = None
    MODEL_DRIVEN_CONFIRM: bool | None = None

class ConfirmAction(BaseModel):
    password: str
    action: str  # describes what is being confirmed


@router.get("/system-settings")
def get_system_settings(user: User = admin_dep):
    """Return all editable system settings (current values from config)."""
    return {
        "identity": {
            "APP_NAME": settings.APP_NAME,
            "SCHOOL_NAME": settings.SCHOOL_NAME,
            "ASSISTANT_NAME": settings.ASSISTANT_NAME,
        },
        "llm": {
            "OLLAMA_BASE_URL": settings.OLLAMA_BASE_URL,
            "LLM_MODEL": settings.LLM_MODEL,
            "LLM_TEMPERATURE": settings.LLM_TEMPERATURE,
            "LLM_MAX_TOOL_ITERATIONS": settings.LLM_MAX_TOOL_ITERATIONS,
            "LLM_REQUEST_TIMEOUT": settings.LLM_REQUEST_TIMEOUT,
        },
        "mqtt": {
            "MQTT_ENABLED": settings.MQTT_ENABLED,
            "MQTT_HOST": settings.MQTT_HOST,
            "MQTT_PORT": settings.MQTT_PORT,
            "MQTT_USERNAME": settings.MQTT_USERNAME,
            "MQTT_PASSWORD": ("****" if settings.MQTT_PASSWORD else ""), # masked - never return the raw secret
 "has_MQTT_PASSWORD": bool(settings.MQTT_PASSWORD),
            "MQTT_TOPIC_PREFIX": settings.MQTT_TOPIC_PREFIX,
        },
        "scheduler": {
            "SCHEDULER_ENABLED": settings.SCHEDULER_ENABLED,
            "BELL_WARNING_SECONDS": settings.BELL_WARNING_SECONDS,
            "TIMEZONE": settings.TIMEZONE,
        },
        "school": {
            "PERIOD_MINUTES": settings.PERIOD_MINUTES,
            "SCHOOL_START": settings.SCHOOL_START,
            "SCHOOL_END": settings.SCHOOL_END,
        },
        "agent": {
            "AGENT_MODE": getattr(settings, "AGENT_MODE", "compact"),
            "LLM_STREAM": getattr(settings, "LLM_STREAM", "auto"),
            "MODEL_DRIVEN_CONFIRM": getattr(settings, "MODEL_DRIVEN_CONFIRM", False),
        },
        "security": {
            "SESSION_MINUTES": settings.SESSION_MINUTES,
        },
    }


@router.put("/system-settings")
def update_system_settings(
    body: SystemSettingsUpdate,
    user: User = admin_dep,
    db: Session = Depends(get_db),
):
    """
    Update system settings by writing to the .env file.
    Changes take effect on next server restart (or hot-reload in dev).
    """
    from pathlib import Path
    env_path = Path(settings.model_config.get("env_file", ".env"))
    if not env_path.exists():
        env_path = Path(__file__).resolve().parent.parent.parent / ".env"

    # Read existing .env
    existing = {}
    if env_path.exists():
        for line in env_path.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                existing[k.strip()] = v.strip()

    # Apply updates
    updates = body.model_dump(exclude_none=True)
    if not updates:
        raise HTTPException(400, "No settings provided to update.")

    # A masked or blank password means "leave the stored secret alone" — never
    # write the placeholder back to .env as if it were the real credential.
    if "MQTT_PASSWORD" in updates:
        pw = updates["MQTT_PASSWORD"]
        if pw is None or str(pw).strip() == "" or str(pw).startswith("****"):
            del updates["MQTT_PASSWORD"]

    for key, value in updates.items():
        if isinstance(value, bool):
            existing[key] = "true" if value else "false"
        else:
            existing[key] = str(value)

    # Write back
    lines = []
    for k, v in existing.items():
        lines.append(f"{k}={v}")
    env_path.write_text("\n".join(lines) + "\n")

    # Apply runtime-relevant settings IMMEDIATELY to the in-memory config so
    # changes take effect without a server restart. The agent reads these at
    # call time (e.g. LLM_MODEL is sent on every request and the router honors
    # it), so switching the model here is instant.
    for key, value in updates.items():
        if hasattr(settings, key):
            try:
                setattr(settings, key, value)
            except Exception:
                pass

    # Some keys (AGENT_MODE, LLM_STREAM, MODEL_DRIVEN_CONFIRM) are ALSO stored in
    # the app_settings table, which apply_overrides() replays onto settings at
    # every boot. Writing only .env would let a stale DB row silently revert the
    # admin's choice on the next restart, so mirror those keys into the table.
    from app.services import app_settings as _appset
    mirrored = {k: v for k, v in updates.items() if k in _appset.ALLOWED}
    if mirrored:
        try:
            _appset.set_many(db, mirrored, user_id=user.id)
        except Exception:
            log.exception("failed to mirror system settings into app_settings")

    return {
        "ok": True,
        "message": f"{len(updates)} setting(s) updated and applied.",
        "updated_keys": list(updates.keys()),
    }


@router.post("/confirm-action")
def confirm_admin_action(
    body: ConfirmAction,
    user: User = admin_dep,
    db: Session = Depends(get_db),
):
    """
    Verify admin password before critical actions.
    Returns ok:true if password is valid, 403 if not.
    """
    from app.core.security import verify_password
    if not verify_password(body.password, user.password_hash):
        raise HTTPException(403, "Invalid password. Action not authorized.")
    return {"ok": True, "message": f"Action '{body.action}' confirmed."}


@router.get("/models")
def list_available_models(user: User = admin_dep):
    """List the models the LLM router can serve (queried live from the router).

    The model is served by the connectivity-aware router (cloud or local), not a
    local GGUF file, so we ask the router's OpenAI-compatible /v1/models endpoint
    for the real, selectable list (e.g. gpt-5.5, gpt-5.4, …) plus the ``auto``
    sentinel."""
    import httpx

    base = settings.OLLAMA_BASE_URL.rstrip("/")
    ids: list[str] = []
    try:
        r = httpx.get(f"{base}/v1/models", timeout=10)
        if r.status_code == 200:
            ids = [m.get("id") for m in (r.json().get("data") or []) if m.get("id")]
    except Exception:
        pass
    if not ids:
        # Router unreachable — at least offer the configured model + auto.
        ids = ["auto", settings.LLM_MODEL]

    seen: set[str] = set()
    models = []
    for i in ids:
        if i and i not in seen:
            seen.add(i)
            models.append({"id": i, "name": i})

    return {
        "models": models,
        "current_model": settings.LLM_MODEL,
        "total": len(models),
    }


class ProviderSelect(BaseModel):
    provider: str
    model: str | None = None


@router.get("/providers")
def list_providers(user: User = admin_dep):
    """List LLM providers the router knows (freemodel + any PROVIDERn_* configured)."""
    import httpx
    base = settings.OLLAMA_BASE_URL.rstrip("/")
    try:
        r = httpx.get(base + "/v1/providers", timeout=10)
        if r.status_code == 200:
            return r.json()
    except Exception:
        pass
    return {"active": None, "active_model": settings.LLM_MODEL, "providers": []}


@router.get("/providers/{provider_id}/models")
def list_provider_models(provider_id: str, user: User = admin_dep):
    """Live model list for one provider (router fetches its /v1/models with its key)."""
    import httpx
    base = settings.OLLAMA_BASE_URL.rstrip("/")
    ids = []
    try:
        r = httpx.get(base + "/v1/models", params={"provider": provider_id}, timeout=15)
        if r.status_code == 200:
            ids = [m.get("id") for m in (r.json().get("data") or []) if m.get("id")]
    except Exception:
        pass
    if not ids:
        ids = ["auto", settings.LLM_MODEL]
    seen = set(); models = []
    for i in ids:
        if i and i not in seen:
            seen.add(i); models.append({"id": i, "name": i})
    return {"provider": provider_id, "models": models, "total": len(models)}


@router.post("/provider")
def set_provider(body: ProviderSelect, user: User = admin_dep):
    """Switch the active LLM provider (+model) on the router, then READ BACK the
    router state to VERIFY the change took effect. Returns the verified provider,
    model, label and online/offline mode so the UI can confirm clearly."""
    import httpx
    base = settings.OLLAMA_BASE_URL.rstrip("/")
    model = (body.model or "auto").strip() or "auto"
    try:
        r = httpx.post(base + "/v1/active", json={"provider": body.provider, "model": model}, timeout=10)
        if r.status_code != 200:
            raise HTTPException(400, "Router rejected provider: " + r.text[:200])
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(502, "Could not reach the LLM router: " + str(exc))
    try:
        settings.LLM_MODEL = model
    except Exception:
        pass
    # Read back to VERIFY + resolve label + online mode.
    active_provider, active_model, label, online = body.provider, model, body.provider, None
    try:
        pr = httpx.get(base + "/v1/providers", timeout=10)
        if pr.status_code == 200:
            pj = pr.json()
            active_provider = pj.get("active") or active_provider
            active_model = pj.get("active_model") or active_model
            for p in pj.get("providers", []):
                if p.get("id") == active_provider:
                    label = p.get("label") or active_provider
    except Exception:
        pass
    try:
        hr = httpx.get(base + "/health", timeout=10)
        if hr.status_code == 200:
            online = (hr.json().get("mode") == "online")
    except Exception:
        pass
    verified = (active_provider == body.provider)
    if not verified:
        msg = "Switch did not take effect (router still on " + str(active_provider) + ")."
    elif online is True:
        msg = "Now using " + label + " / " + active_model + " (online)."
    elif online is False:
        msg = "Saved " + label + " / " + active_model + ". Offline now - the local model serves until internet returns."
    else:
        msg = "Now using " + label + " / " + active_model + "."
    return {"ok": verified, "verified": verified, "provider": active_provider, "model": active_model, "label": label, "online": online, "message": msg}
class ProviderCreate(BaseModel):
    id: str
    label: str | None = None
    base_url: str
    api_key: str = ""
    model: str | None = "auto"


class ProviderUpdate(BaseModel):
    label: str | None = None
    base_url: str | None = None
    api_key: str | None = None
    model: str | None = None


@router.post("/providers")
def create_provider(body: ProviderCreate, user: User = admin_dep):
    """Add + validate a new LLM provider on the router. The router validates the
    API key (a 200 from the provider /models) before persisting; the raw key is
    never returned. Backend stays keyless - the key travels backend->router only."""
    import httpx
    base = settings.OLLAMA_BASE_URL.rstrip("/")
    try:
        r = httpx.post(base + "/v1/providers", json=body.model_dump(), timeout=25)
    except Exception as exc:
        raise HTTPException(502, "Could not reach the LLM router: " + str(exc))
    data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    if r.status_code != 200 or not data.get("ok"):
        raise HTTPException(400, data.get("error") or ("Provider not added (" + str(r.status_code) + ")."))
    return data


@router.patch("/providers/{provider_id}")
def update_provider(provider_id: str, body: ProviderUpdate, user: User = admin_dep):
    """Update a provider label/base_url/model/API key. Empty api_key keeps the
    existing one. The router re-validates before saving."""
    import httpx
    base = settings.OLLAMA_BASE_URL.rstrip("/")
    payload = {k: v for k, v in body.model_dump().items() if v is not None}
    try:
        r = httpx.patch(base + "/v1/providers/" + provider_id, json=payload, timeout=25)
    except Exception as exc:
        raise HTTPException(502, "Could not reach the LLM router: " + str(exc))
    data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    if r.status_code != 200 or not data.get("ok"):
        raise HTTPException(400 if r.status_code < 500 else 502, data.get("error") or ("Update failed (" + str(r.status_code) + ")."))
    return data


@router.delete("/providers/{provider_id}")
def remove_provider(provider_id: str, user: User = admin_dep):
    """Remove a provider from the router (env-defined providers reappear on
    restart; runtime-added ones are removed permanently)."""
    import httpx
    base = settings.OLLAMA_BASE_URL.rstrip("/")
    try:
        r = httpx.delete(base + "/v1/providers/" + provider_id, timeout=15)
    except Exception as exc:
        raise HTTPException(502, "Could not reach the LLM router: " + str(exc))
    data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    if r.status_code != 200 or not data.get("ok"):
        raise HTTPException(400, data.get("error") or "Delete failed.")
    return data



@router.get("/messaging-settings")
def get_messaging_settings(user: User = admin_dep, db: Session = Depends(get_db)):
    """SMS + Telegram + proactivity config, secrets MASKED (has_<key> booleans)."""
    from app.services import app_settings as _appset
    return _appset.get_public(db)


class MessagingSettingsUpdate(BaseModel):
    SMS_BACKEND: str | None = None
    SMS_GATEWAY_URL: str | None = None
    SMS_API_KEY: str | None = None
    SMS_SENDER_ID: str | None = None
    TELEGRAM_ENABLED: bool | None = None
    TELEGRAM_BOT_TOKEN: str | None = None
    TELEGRAM_ADMIN_CHAT_IDS: str | None = None
    TELEGRAM_REQUIRE_APPROVAL: bool | None = None
    TELEGRAM_PROXY: str | None = None
    TELEGRAM_PROXIES: str | None = None
    TELEGRAM_API_BASE: str | None = None
    PROACTIVE_ENABLED: bool | None = None
    ESCALATION_LEAD_MINUTES: int | None = None


@router.put("/messaging-settings")
def update_messaging_settings(body: MessagingSettingsUpdate, user: User = admin_dep, db: Session = Depends(get_db)):
    """Persist SMS/Telegram/proactivity settings to the DB and apply live. Masked
    secret values (starting ****) are ignored so they never overwrite the stored
    secret. If Telegram settings change, the poll loop is restarted."""
    from app.services import app_settings as _appset
    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    if not updates:
        raise HTTPException(400, "No settings provided.")
    changed = _appset.set_many(db, updates, user_id=user.id)
    note = ""
    if any(k.startswith("TELEGRAM_") for k in changed):
        # Only (re)start the in-process poll loop when THIS process owns polling.
        # On the Pi the dedicated smartbell-telegram service owns getUpdates
        # (TELEGRAM_POLL_IN_PROCESS=false); starting a second poller here would
        # make two consumers fight over the same bot token. In that case the
        # admin restarts smartbell-telegram to pick up the new settings.
        import os as _os
        if _os.environ.get("TELEGRAM_POLL_IN_PROCESS", "true").lower() in ("1", "true", "yes"):
            try:
                from app.services import telegram as _tg
                _tg.stop_polling()
                _tg.start_polling()
            except Exception:
                pass
        else:
            note = " Restart the smartbell-telegram service to apply Telegram changes."
    return {"ok": True, "changed": changed, "message": str(len(changed)) + " setting(s) saved and applied." + note}




class ProxyTest(BaseModel):
    proxy: str | None = None


@router.post("/telegram-proxy/test")
def test_telegram_proxy(body: ProxyTest, user: User = admin_dep):
    """Check whether the Bot API is reachable through the given proxy (empty = direct)."""
    from app.services import telegram as _tg
    return _tg.test_proxy(body.proxy or "")


def _proxy_list(db):
    from app.services import app_settings as _appset
    _appset.apply_overrides(db)
    from app.core.config import settings as _s
    raw = (_s.TELEGRAM_PROXIES or "").replace(",", "\n")
    return [p.strip() for p in raw.split("\n") if p.strip()]


@router.post("/telegram-proxy/add")
def add_telegram_proxy(body: ProxyTest, user: User = admin_dep, db: Session = Depends(get_db)):
    """Test a proxy; only add it to the saved list if it actually reaches Telegram."""
    from app.services import telegram as _tg, app_settings as _appset
    p = (body.proxy or "").strip()
    if not p:
        raise HTTPException(400, "Empty proxy.")
    res = _tg.test_proxy(p)
    if not res.get("ok"):
        return {"ok": False, "added": False, "error": res.get("error") or "did not reach Telegram"}
    lst = _proxy_list(db)
    if p not in lst:
        lst.append(p)
    _appset.set_many(db, {"TELEGRAM_PROXIES": ",".join(lst)}, user_id=user.id)
    return {"ok": True, "added": True, "latency_ms": res.get("latency_ms"), "proxies": lst}


@router.post("/telegram-proxy/delete")
def delete_telegram_proxy(body: ProxyTest, user: User = admin_dep, db: Session = Depends(get_db)):
    """Remove a proxy from the saved list (and clear it if it was active)."""
    from app.services import app_settings as _appset, telegram as _tg
    from app.core.config import settings as _s
    p = (body.proxy or "").strip()
    lst = [x for x in _proxy_list(db) if x != p]
    updates = {"TELEGRAM_PROXIES": ",".join(lst)}
    if (_s.TELEGRAM_PROXY or "").strip() == p:
        updates["TELEGRAM_PROXY"] = ""
    _appset.set_many(db, updates, user_id=user.id)
    try:
        _tg.stop_polling(); _tg.start_polling()
    except Exception:
        pass
    return {"ok": True, "proxies": lst}


@router.post("/telegram-proxy/prune")
def prune_telegram_proxies(user: User = admin_dep, db: Session = Depends(get_db)):
    """Test every saved proxy and keep only the ones that reach Telegram."""
    from app.services import telegram as _tg, app_settings as _appset
    from app.core.config import settings as _s
    lst = _proxy_list(db)
    working = [p for p in lst if _tg.test_proxy(p).get("ok")]
    updates = {"TELEGRAM_PROXIES": ",".join(working)}
    cur = (_s.TELEGRAM_PROXY or "").strip()
    if cur and cur not in working:
        updates["TELEGRAM_PROXY"] = working[0] if working else ""
    _appset.set_many(db, updates, user_id=user.id)
    try:
        _tg.stop_polling(); _tg.start_polling()
    except Exception:
        pass
    return {"ok": True, "kept": working, "removed": [p for p in lst if p not in working]}

@router.get("/telegram-links")
def list_telegram_links(user: User = admin_dep, db: Session = Depends(get_db)):
    """Staff whose Telegram is linked (see connected devices)."""
    rows = db.scalars(select(User).where(User.telegram_chat_id.is_not(None)).order_by(User.role, User.full_name)).all()
    return [{"id": u.id, "name": u.display_name, "username": u.username, "role": u.role.value, "chat_id": u.telegram_chat_id} for u in rows]


class TelegramLink(BaseModel):
    username: str
    chat_id: str


@router.post("/telegram-links")
def add_telegram_link(body: TelegramLink, user: User = admin_dep, db: Session = Depends(get_db)):
    """Manually link a staff account to a Telegram chat id (admin override)."""
    u = db.scalar(select(User).where(func.lower(User.username) == body.username.strip().lower()))
    if not u:
        raise HTTPException(404, "No user with that username.")
    cid = str(body.chat_id).strip()
    if not cid.lstrip("-").isdigit():
        raise HTTPException(400, "chat_id must be a numeric Telegram id.")
    u.telegram_chat_id = cid
    db.commit()
    return {"ok": True, "id": u.id, "name": u.display_name, "chat_id": u.telegram_chat_id}


@router.delete("/telegram-links/{user_id}")
def remove_telegram_link(user_id: int, user: User = admin_dep, db: Session = Depends(get_db)):
    """Unlink a staff account from Telegram."""
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "User not found.")
    u.telegram_chat_id = None
    db.commit()
    return {"ok": True, "id": user_id}



@router.get("/llm-status")
def llm_status(user: User = admin_dep):
    """Live LLM status for the UI: online/offline mode + active provider/model."""
    import httpx
    base = settings.OLLAMA_BASE_URL.rstrip("/")
    out = {"online": None, "mode": "unknown", "active_provider": None, "active_model": settings.LLM_MODEL, "reachable": False,
           "serving_provider": None, "failover_active": False, "online_providers": 0, "total_providers": 0, "providers": []}
    try:
        hr = httpx.get(base + "/health", timeout=10)
        if hr.status_code == 200:
            j = hr.json()
            out["reachable"] = True
            out["mode"] = j.get("mode") or "unknown"
            out["online"] = (out["mode"] == "online")
            out["active_provider"] = j.get("active_provider")
            out["active_model"] = j.get("active_model") or out["active_model"]
            out["serving_provider"] = j.get("serving_provider")
            out["failover_active"] = bool(j.get("failover_active"))
            out["online_providers"] = int(j.get("online_providers") or 0)
            out["total_providers"] = int(j.get("total_providers") or 0)
            out["providers"] = j.get("providers") or []
    except Exception:
        pass
    return out




class RecalculateScheduleRequest(BaseModel):
    school_start: str = Field(..., description="HH:MM format")
    school_end: str = Field(..., description="HH:MM format")
    period_minutes: int = Field(..., ge=20, le=90)
    short_break_minutes: int = Field(default=20, ge=5, le=30)
    lunch_minutes: int = Field(default=70, ge=30, le=120)
    assembly_minutes: int = Field(default=20, ge=10, le=40)
    periods_before_break: int = Field(default=4, ge=2, le=5)
    periods_before_lunch: int = Field(default=7, ge=5, le=8)


@router.post("/recalculate-bell-schedule")
def recalculate_bell_schedule(
    body: RecalculateScheduleRequest,
    user: User = admin_dep,
    db: Session = Depends(get_db),
):
    """
    Regenerate the bell slots table from new school timing parameters.
    This replaces all existing bell slots with a fresh calculation.
    """
    from datetime import time as dtime, timedelta, datetime as dt_cls

    try:
        start_parts = body.school_start.split(":")
        current_time = dtime(int(start_parts[0]), int(start_parts[1]))
    except (ValueError, IndexError):
        raise HTTPException(400, "Invalid school_start format. Use HH:MM.")

    db.execute(BellSlot.__table__.delete())

    def add_minutes(t: dtime, mins: int) -> dtime:
        d = dt_cls.combine(date.today(), t) + timedelta(minutes=mins)
        return d.time()

    from app.models.enums import BellPattern, PeriodKind
    slots = []
    seq = 1

    # Assembly
    assembly_end = add_minutes(current_time, body.assembly_minutes)
    slots.append(BellSlot(sequence=seq, kind=PeriodKind.ASSEMBLY, label="Assembly",
        period_number=None, start_time=current_time, end_time=assembly_end,
        ring_pattern=BellPattern.MELODY, rings=True))
    seq += 1
    current_time = assembly_end

    period_num = 1
    total_periods = 0
    end_parts = body.school_end.split(":")
    school_end_time = dtime(int(end_parts[0]), int(end_parts[1]))

    while current_time < school_end_time and total_periods < 12:
        period_end = add_minutes(current_time, body.period_minutes)
        if period_end > school_end_time:
            break
        slots.append(BellSlot(sequence=seq, kind=PeriodKind.LESSON, label=f"Period {period_num}",
            period_number=period_num, start_time=current_time, end_time=period_end,
            ring_pattern=BellPattern.SINGLE, rings=True))
        seq += 1
        current_time = period_end
        total_periods += 1
        period_num += 1

        if current_time >= school_end_time:
            break

        # Short break
        if total_periods == body.periods_before_break:
            break_end = add_minutes(current_time, body.short_break_minutes)
            slots.append(BellSlot(sequence=seq, kind=PeriodKind.SHORT_BREAK, label="Short Break",
                period_number=None, start_time=current_time, end_time=break_end,
                ring_pattern=BellPattern.DOUBLE, rings=True))
            seq += 1
            current_time = break_end

        # Lunch
        elif total_periods == body.periods_before_lunch:
            lunch_end = add_minutes(current_time, body.lunch_minutes)
            slots.append(BellSlot(sequence=seq, kind=PeriodKind.LUNCH, label="Lunch Break",
                period_number=None, start_time=current_time, end_time=lunch_end,
                ring_pattern=BellPattern.LONG, rings=True))
            seq += 1
            current_time = lunch_end

    # End of day
    slots.append(BellSlot(sequence=seq, kind=PeriodKind.END_OF_DAY, label="End of Day",
        period_number=None, start_time=current_time, end_time=current_time,
        ring_pattern=BellPattern.DOUBLE, rings=True))

    for s in slots:
        db.add(s)
    db.commit()

    # Update .env
    from pathlib import Path
    env_path = Path(settings.model_config.get("env_file", ".env"))
    if not env_path.exists():
        env_path = Path(__file__).resolve().parent.parent.parent / ".env"
    if env_path.exists():
        existing = {}
        for line in env_path.read_text().splitlines():
            if line.strip() and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                existing[k.strip()] = v.strip()
        existing["SCHOOL_START"] = body.school_start
        existing["SCHOOL_END"] = body.school_end
        existing["PERIOD_MINUTES"] = str(body.period_minutes)
        env_path.write_text("\n".join(f"{k}={v}" for k, v in existing.items()) + "\n")

    return {
        "ok": True,
        "message": f"Bell schedule regenerated: {total_periods} periods.",
        "total_periods": total_periods,
        "slots": [{"label": s.label, "start": s.start_time.strftime("%H:%M"), "end": s.end_time.strftime("%H:%M")} for s in slots],
    }


class ModifyBellRequest(BaseModel):
    slot_label: str = Field(..., description="Bell slot label (e.g. 'Short Break', 'Lunch Break')")
    new_duration_minutes: int = Field(..., ge=5, le=120)
    weekday: int | None = Field(None, ge=0, le=4, description="0=Mon..4=Fri. Default: today.")
    reason: str | None = None


@router.post("/modify-bell-time")
def modify_bell_time_api(
    body: ModifyBellRequest,
    user: User = admin_dep,
    db: Session = Depends(get_db),
):
    """
    Modify a bell slot duration (e.g., shorten break from 20 to 10 min).
    Cascades: all subsequent periods shift automatically.
    Takes effect immediately in the active bell queue and timetable.
    """
    from app.services.timetable_ops import modify_bell_time
    result = modify_bell_time(db, user, body.slot_label, body.new_duration_minutes, body.weekday, body.reason)

    # Rebuild bell scheduler if change was successful
    if result.get("success"):
        try:
            from app.services.bell_scheduler import rebuild_daily_schedule
            rebuild_daily_schedule()
        except Exception:
            pass

    return result


@router.post("/generate-week")
def generate_week_api(
    user: User = admin_dep,
    db: Session = Depends(get_db),
    force: bool = Query(False),
):
    """Regenerate the active week timetable from base. Use force=true to overwrite."""
    from app.services.week_generator import generate_active_week, generate_next_week
    r1 = generate_active_week(db, force=force)
    r2 = generate_next_week(db, force=force)
    return {"active_week": r1, "next_week": r2}


@router.post("/apply-model")
def apply_model_change(user: User = admin_dep):
    """Confirm the active model.

    The model is served by the LLM router, so switching is immediate the moment
    LLM_MODEL is saved (the backend sends it on every request and the router
    honors it) — there is NO local server to restart. This endpoint just reports
    the model the router will actually serve.
    """
    import httpx

    base = settings.OLLAMA_BASE_URL.rstrip("/")
    configured = (settings.LLM_MODEL or "auto")
    effective = configured
    online = None
    try:
        r = httpx.get(f"{base}/health", timeout=10)
        if r.status_code == 200:
            j = r.json()
            online = j.get("state") or j.get("mode")
            # When LLM_MODEL is the "auto" sentinel, the router serves its own
            # configured default model — report that.
            if configured.lower() == "auto":
                effective = j.get("groq_model") or configured
    except Exception:
        return {
            "ok": False,
            "message": "Could not reach the LLM router. Check that it is running.",
        }

    return {
        "ok": True,
        "message": f"Active model: {effective} (router: {online or 'unknown'}).",
        "model": effective,
    }

# -- Real-time systemd service monitoring --
SMARTBELL_UNITS = [
    ("smartbell-backend", "FastAPI backend + agent + scheduler"),
    ("smartbell-llm-router", "Connectivity-aware LLM proxy"),
    ("smartbell-llama-local", "Local llama.cpp fallback"),
    ("smartbell-bell", "I2S bell audio player"),
    ("smartbell-display", "SPI kiosk display"),
    ("smartbell-emergency", "GPIO panic button"),
    ("smartbell-led", "GPIO status LED"),
    ("smartbell-kiosk", "HDMI kiosk browser"),
]


@router.get("/services")
def list_services(user: User = admin_dep):
    import shutil, subprocess
    systemctl = shutil.which("systemctl")
    units = []
    for unit, desc in SMARTBELL_UNITS:
        active, enabled, sub = "unknown", "unknown", ""
        if systemctl:
            try:
                cmd = [systemctl, "show", unit + ".service", "--no-pager",
                       "--property=ActiveState,SubState,UnitFileState,LoadState"]
                p = subprocess.run(cmd, capture_output=True, text=True, timeout=4)
                props = {}
                for ln in p.stdout.splitlines():
                    if "=" in ln:
                        k, v = ln.split("=", 1)
                        props[k] = v
                if props.get("LoadState") == "not-found":
                    active, enabled = "not-installed", "n/a"
                else:
                    active = props.get("ActiveState") or "unknown"
                    enabled = props.get("UnitFileState") or "unknown"
                    sub = props.get("SubState") or ""
            except Exception:
                active = "error"
        units.append({"unit": unit, "desc": desc, "active": active,
                      "enabled": enabled, "sub": sub, "running": active == "active"})
    return {
        "systemd_available": bool(systemctl),
        "units": units,
        "logical": {
            "backend": "running",
            "database": "connected",
            "database_engine": ("SQLite" if settings.is_sqlite else "PostgreSQL"),
            "llm": settings.OLLAMA_BASE_URL,
            "llm_model": settings.LLM_MODEL,
            "scheduler": "enabled" if settings.SCHEDULER_ENABLED else "disabled",
        },
    }
