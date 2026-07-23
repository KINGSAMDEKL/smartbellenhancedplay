"""Agent-owned scheduled tasks.
Admins define recurring jobs (e.g. weekly gap scan) stored in ScheduledAgentTask.
register_all() wires them into APScheduler; each job opens its own DB session and
runs a deterministic proactive action. A default daily gap scan is ensured when
PROACTIVE_ENABLED and none exists yet."""
from __future__ import annotations
import logging
from datetime import datetime
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.config import settings
from app.db.session import session_scope
from app.models.db_models import ScheduledAgentTask
log = logging.getLogger("agent_tasks")
_VALID_ACTIONS = ("gap_scan", "absence_substitutes", "escalation")


def _when_str(t):
    dow = t.cron_dow or "daily"
    return dow + " at " + ("%02d:%02d" % (t.cron_hour, t.cron_minute))


def _run_task(task_id):
    """Job entrypoint: open a session, run the action, stamp last_run_at."""
    db = session_scope()
    try:
        from app.services import proactive
        task = db.get(ScheduledAgentTask, task_id)
        if task is None or not task.enabled:
            return
        proactive.run_action(db, task.action)
        task.last_run_at = datetime.utcnow()
        db.commit()
    except Exception:
        log.exception("Scheduled agent task %s failed", task_id)
    finally:
        db.close()


def register_task(task):
    """Add/replace one task as an APScheduler job. Needs a running scheduler."""
    from app.services import bell_scheduler
    from apscheduler.triggers.cron import CronTrigger
    sched = bell_scheduler.scheduler
    if sched is None:
        return False
    dow = task.cron_dow if task.cron_dow else None
    trigger = CronTrigger(day_of_week=dow, hour=task.cron_hour, minute=task.cron_minute, timezone=settings.TIMEZONE)
    sched.add_job(_run_task, trigger=trigger, id="agent_task_" + str(task.id), name="Agent task: " + task.name, replace_existing=True, kwargs={"task_id": task.id})
    return True


def unregister_task(task_id):
    from app.services import bell_scheduler
    sched = bell_scheduler.scheduler
    if sched is None:
        return False
    try:
        sched.remove_job("agent_task_" + str(task_id))
        return True
    except Exception:
        return False



def ensure_default_tasks(db: Session):
    """Create a daily gap-scan task on first run when proactivity is enabled."""
    if not settings.PROACTIVE_ENABLED:
        return
    if db.scalar(select(ScheduledAgentTask).where(ScheduledAgentTask.action == "gap_scan")) is not None:
        return
    t = ScheduledAgentTask(name="Daily gap scan", action="gap_scan", cron_hour=settings.PROACTIVE_GAP_HOUR, cron_minute=settings.PROACTIVE_GAP_MINUTE, cron_dow=None, enabled=True)
    db.add(t)
    db.commit()


def register_all():
    """Startup hook (after scheduler starts): ensure defaults + wire enabled tasks."""
    if not settings.PROACTIVE_ENABLED:
        return 0
    db = session_scope()
    try:
        ensure_default_tasks(db)
        tasks = db.scalars(select(ScheduledAgentTask).where(ScheduledAgentTask.enabled == True)).all() # noqa: E712
        n = 0
        for t in tasks:
            if register_task(t):
                n += 1
        return n
    finally:
        db.close()



def create_task(db, *, name, action, cron_hour=7, cron_minute=0, cron_dow=None, created_by=None):
    if action not in _VALID_ACTIONS:
        return {"success": False, "reason": "Unknown action. Use one of: " + ", ".join(_VALID_ACTIONS)}
    t = ScheduledAgentTask(name=name or action, action=action, cron_hour=int(cron_hour), cron_minute=int(cron_minute), cron_dow=cron_dow, enabled=True, created_by=created_by)
    db.add(t)
    db.commit()
    register_task(t)
    return {"success": True, "message": "Scheduled task created.", "task_id": t.id, "action": action, "when": _when_str(t)}


def list_tasks(db):
    rows = db.scalars(select(ScheduledAgentTask).order_by(ScheduledAgentTask.id)).all()
    return {"count": len(rows), "tasks": [{"id": r.id, "name": r.name, "action": r.action, "when": _when_str(r), "enabled": r.enabled, "last_run_at": (r.last_run_at.isoformat() if r.last_run_at else None)} for r in rows]}


def set_enabled(db, *, task_id, enabled):
    t = db.get(ScheduledAgentTask, task_id)
    if t is None:
        return {"success": False, "reason": "Task not found."}
    t.enabled = bool(enabled)
    db.commit()
    register_task(t) if enabled else unregister_task(task_id)
    return {"success": True, "message": ("Enabled." if enabled else "Disabled."), "task_id": task_id}


def delete_task(db, *, task_id):
    t = db.get(ScheduledAgentTask, task_id)
    if t is None:
        return {"success": False, "reason": "Task not found."}
    unregister_task(task_id)
    db.delete(t)
    db.commit()
    return {"success": True, "message": "Task deleted.", "task_id": task_id}

