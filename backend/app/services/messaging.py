"""Staff messaging - outbound notifications to teachers (SMS/WhatsApp/display).
Backends:
  * sim (default): no external call; records + logs the message. Works on a
    laptop and the Pi with no credentials, matching the appliance philosophy.
  * http: POST to a generic SMS/WhatsApp gateway (SMS_GATEWAY_URL + SMS_API_KEY).
Every message is persisted in StaffMessage for audit, and a live in-app alert
is pushed to the recipient via the notifier.
"""
from __future__ import annotations
import logging
from datetime import datetime
from sqlalchemy.orm import Session
from app.core.config import settings
from app.models.db_models import StaffMessage, User
from app.services import notifier
log = logging.getLogger("messaging")


def _dispatch_sms(to_phone: str, body: str):
    """Send via the configured backend. Returns (status, provider_ref)."""
    backend = (settings.SMS_BACKEND or "sim").lower()
    if backend == "http" and settings.SMS_GATEWAY_URL and to_phone:
        try:
            import httpx
            headers = {}
            if settings.SMS_API_KEY:
                headers["Authorization"] = "Bearer " + settings.SMS_API_KEY
            payload = {"to": to_phone, "from": settings.SMS_SENDER_ID, "text": body}
            r = httpx.post(settings.SMS_GATEWAY_URL, json=payload, headers=headers, timeout=15)
            if r.status_code < 300:
                ref = None
                try:
                    ref = (r.json() or {}).get("id")
                except Exception:
                    ref = None
                return "sent", ref
            log.warning("SMS gateway returned %s", r.status_code)
            return "failed", None
        except Exception as exc:
            log.warning("SMS gateway error: %s", exc)
            return "failed", None
    log.info("[SMS sim] to=%s :: %s", to_phone, body)
    return "simulated", None



def send_staff_message(db: Session, *, body: str, to_user=None, to_phone=None, channel: str = "sms", created_by=None):
    """Send a message to one staff member, persist it, and push an in-app alert.

    auto tries Telegram (if linked), then SMS (if a phone is on file), then the
    in-app display, so a message is never silently lost when Telegram fails."""
    if not (body or "").strip():
        return {"success": False, "reason": "Empty message body."}
    phone = to_phone or (to_user.phone if to_user is not None else None)
    uid = to_user.id if to_user is not None else None
    tg_chat = getattr(to_user, "telegram_chat_id", None) if to_user is not None else None
    from app.services import telegram as _tg
    status = None
    ref = None
    used = channel
    reason = None
    if channel in ("auto", "telegram", "sms"):
        if tg_chat and _tg.enabled():
            ok, err = _tg.send_message_result(tg_chat, body)
            if ok:
                status, used = "sent", "telegram"
            else:
                reason = err or "Telegram send failed"
                if channel == "telegram":
                    status, used = "failed", "telegram"
        elif channel == "telegram":
            status, used, reason = "failed", "telegram", "recipient has not linked Telegram (they must open the bot and /link)"
    if status is None and (channel in ("sms", "whatsapp") or channel == "auto"):
        if phone:
            status, ref = _dispatch_sms(phone, body)
            used = channel if channel in ("sms", "whatsapp") else "sms"
        elif channel == "auto":
            status, used = "sent", "in-app"
        else:
            status, used, reason = "failed", channel, "no phone number on file"
    if status is None:
        status, used = "sent", "in-app"
    sent_ts = datetime.utcnow() if status in ("sent", "simulated") else None
    msg = StaffMessage(to_user_id=uid, to_phone=phone, body=body, channel=used, status=status, provider_ref=ref, created_by=created_by, sent_at=sent_ts)
    db.add(msg)
    db.commit()
    if uid is not None:
        try:
            notifier.push_user_notification(uid, body, kind="staff_message")
        except Exception:
            pass
    to_label = to_user.display_name if to_user is not None else phone
    out = {"success": status in ("sent", "simulated"), "status": status, "to": to_label, "phone": phone, "channel": used, "message_id": msg.id}
    if reason:
        out["reason"] = reason
    return out


def notify_staff_by_name(db: Session, *, teacher_name: str, body: str, created_by=None, channel: str = "sms"):
    """Resolve a staff member by fuzzy name and message them."""
    from app.services.timetable_ops import _find_user_fuzzy
    target = _find_user_fuzzy(db, teacher_name)
    if not target:
        return {"success": False, "reason": "No staff member matching " + str(teacher_name) + "."}
    return send_staff_message(db, body=body, to_user=target, created_by=created_by, channel=channel)

