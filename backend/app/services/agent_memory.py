"""Persistent agent memory + cross-session reminders.
AgentMemory: key/value the agent recalls across chats (per-user or school-wide).
AgentReminder: open items the agent tracks for a user until done."""
from __future__ import annotations
from datetime import datetime
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.db_models import AgentMemory, AgentReminder


def remember(db: Session, *, key: str, value: str, user_id=None, scope: str = "user") -> dict:
    """Store or update a memory. scope=user needs user_id; scope=school is shared."""
    key = (key or "").strip().lower()
    if not key or not (value or "").strip():
        return {"success": False, "reason": "Both key and value are required."}
    if scope == "user" and user_id is None:
        return {"success": False, "reason": "A user is required for personal memory."}
    q = select(AgentMemory).where(AgentMemory.scope == scope, AgentMemory.key == key)
    q = q.where(AgentMemory.user_id == user_id) if scope == "user" else q.where(AgentMemory.user_id.is_(None))
    row = db.scalar(q)
    if row is None:
        row = AgentMemory(scope=scope, user_id=(user_id if scope == "user" else None), key=key, value=value)
        db.add(row)
    else:
        row.value = value
    db.commit()
    return {"success": True, "message": "Noted.", "key": key, "scope": scope}


def recall(db: Session, *, key=None, user_id=None, scope: str = "user") -> dict:
    """Return one memory (if key given) or all memories for the scope."""
    base = select(AgentMemory).where(AgentMemory.scope == scope)
    base = base.where(AgentMemory.user_id == user_id) if scope == "user" else base.where(AgentMemory.user_id.is_(None))
    if key:
        row = db.scalar(base.where(AgentMemory.key == (key or "").strip().lower()))
        if row is None:
            return {"found": False, "key": key}
        return {"found": True, "key": row.key, "value": row.value}
    rows = db.scalars(base.order_by(AgentMemory.key)).all()
    return {"count": len(rows), "memories": [{"key": r.key, "value": r.value} for r in rows]}


def forget(db: Session, *, key: str, user_id=None, scope: str = "user") -> dict:
    base = select(AgentMemory).where(AgentMemory.scope == scope, AgentMemory.key == (key or "").strip().lower())
    base = base.where(AgentMemory.user_id == user_id) if scope == "user" else base.where(AgentMemory.user_id.is_(None))
    row = db.scalar(base)
    if row is None:
        return {"success": False, "reason": "No such memory."}
    db.delete(row); db.commit()
    return {"success": True, "message": "Forgotten.", "key": key}



def add_reminder(db: Session, *, user_id: int, text: str, due_at=None, created_by=None) -> dict:
    """Track an open item for a user across sessions."""
    if not (text or "").strip():
        return {"success": False, "reason": "Reminder text is required."}
    r = AgentReminder(user_id=user_id, text=text.strip(), due_at=due_at, created_by=created_by, status="open")
    db.add(r); db.commit()
    return {"success": True, "message": "Reminder saved.", "reminder_id": r.id}


def list_reminders(db: Session, *, user_id: int, include_done: bool = False) -> dict:
    q = select(AgentReminder).where(AgentReminder.user_id == user_id)
    if not include_done:
        q = q.where(AgentReminder.status == "open")
    rows = db.scalars(q.order_by(AgentReminder.created_at)).all()
    items = [{"id": r.id, "text": r.text, "status": r.status, "due_at": (r.due_at.isoformat() if r.due_at else None)} for r in rows]
    return {"count": len(items), "reminders": items}


def complete_reminder(db: Session, *, reminder_id: int, user_id: int) -> dict:
    r = db.get(AgentReminder, reminder_id)
    if r is None or r.user_id != user_id:
        return {"success": False, "reason": "Reminder not found."}
    r.status = "done"; r.done_at = datetime.utcnow(); db.commit()
    return {"success": True, "message": "Marked done.", "reminder_id": reminder_id}


def due_reminders(db: Session, *, now=None):
    """Open reminders whose due_at has passed - used by the proactive scheduler."""
    now = now or datetime.utcnow()
    return db.scalars(select(AgentReminder).where(AgentReminder.status == "open", AgentReminder.due_at != None, AgentReminder.due_at <= now)).all() # noqa: E711


def compact_history(history, *, max_msgs: int = 14, max_chars: int = 4000):
    """Summarize older turns into one system note so long chats keep context
    without blowing the token budget. Returns a new history list: a single
    compacted summary message (if older turns existed) + the recent tail."""
    if not history or len(history) <= max_msgs:
        return history or []
    older = history[:-max_msgs]
    recent = history[-max_msgs:]
    bits = []
    for h in older:
        role = h.get("role", "?")
        content = " ".join((h.get("content") or "").split())
        if content:
            bits.append(role + ": " + content[:200])
    summary = " | ".join(bits)[:max_chars]
    note = {"role": "system", "content": "Earlier conversation summary: " + summary}
    return [note] + recent

