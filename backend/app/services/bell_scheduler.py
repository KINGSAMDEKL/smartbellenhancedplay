"""
Bell Scheduler Daemon — deterministic, LLM-independent.

This runs inside the FastAPI process (via APScheduler) and:
  1. At startup, reads the BellSlot table and schedules ring events for today.
  2. Every day at midnight, rebuilds the schedule for the new day.
  3. At each scheduled time, fires a "ring" event via MQTT (to ESP32 hardware)
     and logs the event.
  4. Respects school-wide overrides (early closure, late start, holiday, mute).

The bell is ALWAYS deterministic — it rings by the clock, not by the LLM.
Dynamic per-class changes do NOT affect the bell (only the displays).

For demo/development: if MQTT is disabled, it logs to console instead.
"""
from __future__ import annotations

import json
import logging
from datetime import date, datetime, time, timedelta

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import select

from app.core.config import settings
from app.models.db_models import BellSlot, ScheduleOverride
from app.models.enums import BellPattern, EventType, OverrideStatus, PeriodKind
from app.services import notifier

logger = logging.getLogger("smartbell.scheduler")

# Global scheduler instance
scheduler: BackgroundScheduler | None = None

# MQTT client (optional)
mqtt_client = None


def start_scheduler():
    """Initialize and start the bell scheduler."""
    global scheduler

    if not settings.SCHEDULER_ENABLED:
        logger.info("Bell scheduler disabled by config.")
        return

    scheduler = BackgroundScheduler(timezone=settings.TIMEZONE)

    # Schedule daily rebuild at midnight
    scheduler.add_job(
        rebuild_daily_schedule,
        trigger=CronTrigger(hour=0, minute=0, second=5, timezone=settings.TIMEZONE),
        id="daily_rebuild",
        name="Rebuild bell schedule",
        replace_existing=True,
    )

    # Build today's schedule now
    rebuild_daily_schedule()

    # Connect MQTT if enabled
    if settings.MQTT_ENABLED:
        _connect_mqtt()

    scheduler.start()
    logger.info("Bell scheduler started.")


def stop_scheduler():
    """Gracefully stop the scheduler."""
    global scheduler
    if scheduler:
        scheduler.shutdown(wait=False)
        scheduler = None
        logger.info("Bell scheduler stopped.")


def reschedule_today() -> bool:
    """Rebuild today's ring jobs immediately from the LIVE ``ActiveBellQueue``.

    Called after a mid-day bell change (modify_bell / cancel_assembly / a
    school-wide cancellation) so the new times take effect at once instead of
    waiting for the midnight cron rebuild (work item F). It is a thin, safe
    wrapper over ``rebuild_daily_schedule``: when the scheduler is not running
    (e.g. ``SCHEDULER_ENABLED`` off, or under tests) it is a no-op and returns
    ``False`` rather than raising, so callers can fire-and-forget.
    """
    if not scheduler:
        return False
    try:
        rebuild_daily_schedule()
        logger.info("Bell schedule rebuilt mid-day after a live change.")
        return True
    except Exception:
        logger.exception("Mid-day bell reschedule failed.")
        return False


def rebuild_daily_schedule():
    """
    Read from ActiveBellQueue and schedule ring events for today.
    This reads the LIVE bell queue (which may have been modified by admin).
    """
    global scheduler
    if not scheduler:
        return

    from app.db.session import session_scope
    from app.models.db_models import ActiveBellQueue

    # Remove all existing bell ring + period-reminder jobs
    existing_jobs = [j for j in scheduler.get_jobs()
                     if j.id.startswith("bell_") or j.id.startswith("remind_")]
    for job in existing_jobs:
        scheduler.remove_job(job.id)

    db = session_scope()
    try:
        today = date.today()
        weekday = today.weekday()

        if weekday > 4:
            logger.info("Weekend — no bells scheduled.")
            return

        # Check for school-wide overrides (holiday/mute)
        school_wide = db.scalars(
            select(ScheduleOverride).where(
                ScheduleOverride.target_date == today,
                ScheduleOverride.status == OverrideStatus.APPLIED,
                ScheduleOverride.event_type.in_([EventType.DECLARE_HOLIDAY, EventType.MUTE]),
                ScheduleOverride.class_id == None,
            )
        ).all()

        if school_wide:
            logger.info(f"School-wide override active ({school_wide[0].event_type.value}) — no bells today.")
            return

        # Calculate week start for this week
        week_start = today - timedelta(days=weekday)

        # Arm per-teacher "next period" reminders for today (independent of the
        # bell slots — they come from the live class timetable).
        _schedule_period_reminders(db, today, weekday, week_start)

        # Read from ActiveBellQueue (LIVE times, may be modified)
        slots = db.scalars(
            select(ActiveBellQueue).where(
                ActiveBellQueue.week_start_date == week_start,
                ActiveBellQueue.weekday == weekday,
                ActiveBellQueue.is_active == True,
            ).order_by(ActiveBellQueue.sequence)
        ).all()

        # Fallback to base BellSlot if active queue doesn't exist
        if not slots:
            base_slots = db.scalars(select(BellSlot).order_by(BellSlot.sequence)).all()
            logger.info(f"No active bell queue found — using base bell slots ({len(base_slots)} entries).")
            now = datetime.now()
            scheduled_count = 0
            for slot in base_slots:
                if not slot.rings:
                    continue
                ring_dt = datetime.combine(today, slot.start_time)
                if ring_dt <= now:
                    continue
                job_id = f"bell_{slot.sequence}_{slot.label.replace(' ', '_')}"
                scheduler.add_job(ring_bell, trigger=CronTrigger(
                    hour=slot.start_time.hour, minute=slot.start_time.minute, second=0, timezone=settings.TIMEZONE),
                    id=job_id, name=f"Ring: {slot.label} ({slot.start_time.strftime('%H:%M')})",
                    replace_existing=True, kwargs={"slot_label": slot.label, "pattern": slot.ring_pattern.value, "kind": slot.kind.value})
                scheduled_count += 1
            logger.info(f"Bell schedule (base fallback): {scheduled_count} events for {today}.")
            return

        # Schedule from ActiveBellQueue (LIVE)
        now = datetime.now()
        scheduled_count = 0

        for slot in slots:
            ring_time = slot.actual_start  # Use ACTUAL time (may differ from original)
            ring_dt = datetime.combine(today, ring_time)

            if ring_dt <= now:
                continue

            job_id = f"bell_{slot.sequence}_{slot.label.replace(' ', '_')}"
            scheduler.add_job(
                ring_bell,
                trigger=CronTrigger(
                    hour=ring_time.hour, minute=ring_time.minute, second=0, timezone=settings.TIMEZONE),
                id=job_id,
                name=f"Ring: {slot.label} ({ring_time.strftime('%H:%M')})",
                replace_existing=True,
                kwargs={"slot_label": slot.label, "pattern": slot.ring_pattern.value, "kind": slot.kind.value},
            )
            scheduled_count += 1

        logger.info(f"Bell schedule rebuilt from ActiveBellQueue: {scheduled_count} events for {today}.")

    finally:
        db.close()


# Minutes before a period starts to remind the teacher.
REMINDER_MINUTES = 5


def _schedule_period_reminders(db, today: date, weekday: int, week_start: date) -> None:
    """Arm a one-shot reminder for each of today's still-future periods.

    For every active (non-cancelled) period a teacher has today, schedule a job
    REMINDER_MINUTES before its start that notifies that teacher. Honouring the
    teacher's ``period_reminders`` preference is done at fire time. Best-effort:
    never raises (a reminder failure must not break the bell rebuild)."""
    if not scheduler:
        return
    try:
        from app.models.db_models import ActiveWeekTimetable, SchoolClass, Subject
        from app.models.enums import PeriodStatus

        rows = db.scalars(
            select(ActiveWeekTimetable).where(
                ActiveWeekTimetable.week_start_date == week_start,
                ActiveWeekTimetable.weekday == weekday,
                ActiveWeekTimetable.teacher_id != None,  # noqa: E711
                ActiveWeekTimetable.status != PeriodStatus.CANCELLED,
            )
        ).all()
        now = datetime.now()
        count = 0
        for row in rows:
            start_dt = datetime.combine(today, row.actual_start_time)
            remind_dt = start_dt - timedelta(minutes=REMINDER_MINUTES)
            if remind_dt <= now:
                continue
            subject = db.get(Subject, row.subject_id)
            klass = db.get(SchoolClass, row.class_id)
            subj_name = subject.name if subject else "your lesson"
            class_name = klass.name if klass else "your class"
            msg = (f"Reminder: {subj_name} with {class_name} (Period "
                   f"{row.period_number}) starts at {row.actual_start_time.strftime('%H:%M')}.")
            job_id = f"remind_{row.teacher_id}_{row.period_number}"
            scheduler.add_job(
                _send_period_reminder,
                trigger=CronTrigger(hour=remind_dt.hour, minute=remind_dt.minute,
                                    second=0, timezone=settings.TIMEZONE),
                id=job_id, name=f"Reminder: {subj_name} P{row.period_number}",
                replace_existing=True,
                kwargs={"teacher_id": row.teacher_id, "message": msg},
            )
            count += 1
        logger.info("Period reminders armed: %d for %s.", count, today)
    except Exception:
        logger.exception("Failed to schedule period reminders (non-fatal).")


def _send_period_reminder(teacher_id: int, message: str) -> None:
    """Fire a period reminder to one teacher, if they have reminders enabled."""
    try:
        from app.db.session import session_scope
        from app.models.db_models import UserSettings

        db = session_scope()
        try:
            s = db.get(UserSettings, teacher_id)
            if s is not None and s.period_reminders is False:
                return  # the teacher opted out
        finally:
            db.close()
        notifier.push_user_notification(teacher_id, message, kind="reminder")
    except Exception:
        logger.exception("Period reminder push failed (non-fatal).")


def ring_bell(slot_label: str, pattern: str, kind: str):
    """
    Execute a bell ring event.

    The bell is played directly by the Pi: the bell player (MAX98357A I²S
    speaker) and the kiosk bell-monitor page both subscribe to the WebSocket and
    play the pattern. There is no MQTT/ESP32 hop.
    """
    now = datetime.now()
    logger.info(f"🔔 RING: {slot_label} | pattern={pattern} | kind={kind} | time={now.strftime('%H:%M:%S')}")

    # Push the ring to the bell players/monitors so the Pi speaker rings in real
    # time (R13.1). This fires on the APScheduler worker thread, which is safe:
    # push_bell_ring marshals onto the bound event loop (R14.4) and never raises.
    # Guard the pattern to a valid BellPattern member, defaulting to SINGLE if the
    # scheduled value is somehow unrecognised (R13.4).
    safe_pattern = pattern.upper() if isinstance(pattern, str) else "SINGLE"
    if safe_pattern not in BellPattern.__members__:
        safe_pattern = "SINGLE"
    notifier.push_bell_ring(safe_pattern)


def ring_emergency():
    """Trigger an emergency/continuous bell ring immediately on the Pi speaker."""
    logger.warning("🚨 EMERGENCY BELL TRIGGERED")
    notifier.push_bell_ring(BellPattern.CONTINUOUS.value)


def stop_bell():
    """Stop/silence the bell immediately (admin action) on the Pi speaker."""
    logger.info("🔕 BELL STOP requested")
    notifier.push_bell_stop()


def ring_manual(pattern: str = "SINGLE"):
    """Manually ring the bell (admin action) on the Pi speaker."""
    logger.info(f"🔔 MANUAL RING: pattern={pattern}")
    safe_pattern = pattern.upper() if isinstance(pattern, str) else "SINGLE"
    if safe_pattern not in BellPattern.__members__:
        safe_pattern = "SINGLE"
    notifier.push_bell_ring(safe_pattern)


# ════════════════════════════════════════════════════════════════
#  MQTT CONNECTION
# ════════════════════════════════════════════════════════════════
def _connect_mqtt():
    """Connect to the MQTT broker (Mosquitto)."""
    global mqtt_client
    try:
        import paho.mqtt.client as paho_mqtt

        mqtt_client = paho_mqtt.Client(
            paho_mqtt.CallbackAPIVersion.VERSION2,
            client_id="smartbell-scheduler",
        )
        if settings.MQTT_USERNAME:
            mqtt_client.username_pw_set(settings.MQTT_USERNAME, settings.MQTT_PASSWORD)

        mqtt_client.connect(settings.MQTT_HOST, settings.MQTT_PORT, keepalive=60)
        mqtt_client.loop_start()
        logger.info(f"MQTT connected to {settings.MQTT_HOST}:{settings.MQTT_PORT}")
    except Exception as e:
        logger.warning(f"MQTT connection failed (bell will log-only): {e}")
        mqtt_client = None
