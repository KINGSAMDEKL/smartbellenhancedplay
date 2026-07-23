"""Telegram bot channel for SmartBell.

Outbound staff messaging, an admin approve/reject loop (the agent proposes, an
admin taps a button, the agent then acts anonymously), and instant emergency
broadcast. Uses long-polling (getUpdates) so it works on a LAN behind NAT with
no public webhook. Enabled only when TELEGRAM_BOT_TOKEN is set."""
from __future__ import annotations
import logging
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Callable, Optional
import httpx
import socket as _socket
from app.core.config import settings

log = logging.getLogger("telegram")
_API = "https://api.telegram.org/bot{token}/{method}"


def _api_url(method: str) -> str:
    """Return the Bot API URL, honouring TELEGRAM_API_BASE when set (e.g. a Cloudflare Worker relay)."""
    base = (getattr(settings, "TELEGRAM_API_BASE", "") or "").rstrip("/")
    if base:
        return base + "/bot" + settings.TELEGRAM_BOT_TOKEN + "/" + method
    return _API.format(token=settings.TELEGRAM_BOT_TOKEN, method=method)


_orig_getaddrinfo = _socket.getaddrinfo
_resolver_installed = False


def _ipv4_getaddrinfo(host, *args, **kwargs):
    res = _orig_getaddrinfo(host, *args, **kwargs)
    try:
        if host and "telegram.org" in str(host):
            v4 = [r for r in res if r[0] == _socket.AF_INET]
            if v4:
                return v4
    except Exception:
        pass
    return res


def _install_ipv4_resolver():
    """Resolve api.telegram.org to IPv4 only (the Pi often has a broken IPv6 route). Idempotent, scoped to telegram.org so other hosts are unaffected; avoids binding local_address which errors on dual-stack."""
    global _resolver_installed
    if _resolver_installed:
        return
    _socket.getaddrinfo = _ipv4_getaddrinfo
    _resolver_installed = True


def enabled() -> bool:
    return bool(settings.TELEGRAM_BOT_TOKEN) and bool(settings.TELEGRAM_ENABLED)


def admin_chat_ids() -> list:
    raw = settings.TELEGRAM_ADMIN_CHAT_IDS or ""
    return [c.strip() for c in raw.replace(";", ",").split(",") if c.strip()]


_last_error = None


def _call(method: str, payload: dict, timeout: float = 20.0):
    """POST to the Bot API; returns result or None, recording the error in _last_error."""
    global _last_error
    if not settings.TELEGRAM_BOT_TOKEN:
        _last_error = "Telegram not configured"
        return None
    url = _api_url(method)
    try:
        _install_ipv4_resolver()
        # When TELEGRAM_API_BASE is set the relay itself IS the DPI bypass; adding
        # a proxy on top just re-introduces the failure modes it was meant to avoid.
        _base = (getattr(settings, "TELEGRAM_API_BASE", "") or "").strip()
        proxy = None if _base else ((getattr(settings, "TELEGRAM_PROXY", "") or "").strip() or None)
        transport = httpx.HTTPTransport(retries=2, proxy=proxy) if proxy else httpx.HTTPTransport(retries=2)
        with httpx.Client(timeout=timeout, transport=transport) as _c:
            r = _c.post(url, json=payload)
        data = r.json()
        if not data.get("ok"):
            _last_error = str(data.get("description") or data)
            log.warning("telegram %s failed: %s", method, data)
            return None
        _last_error = None
        return data.get("result")
    except Exception as exc:
        _last_error = str(exc)
        log.warning("telegram %s error: %s", method, exc)
        return None


def send_message(chat_id, text: str, buttons=None):
    payload = {"chat_id": chat_id, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True}
    if buttons:
        payload["reply_markup"] = {"inline_keyboard": buttons}
    return _call("sendMessage", payload)


def send_message_result(chat_id, text: str):
    """Send and return (ok, error_text) so callers can fall back and explain."""
    res = send_message(chat_id, text)
    if res is not None:
        return True, None
    return False, _last_error or "Telegram delivery failed"


def test_proxy(proxy_url, timeout=8.0):
    """Try reaching the Bot API through proxy_url (empty = direct). Returns {ok, latency_ms, error/bot}."""
    import time as _t
    if not settings.TELEGRAM_BOT_TOKEN:
        return {"ok": False, "error": "No bot token configured"}
    _install_ipv4_resolver()
    url = _api_url("getMe")
    p = (proxy_url or "").strip() or None
    started = _t.time()
    try:
        transport = httpx.HTTPTransport(retries=0, proxy=p) if p else httpx.HTTPTransport(retries=0)
        with httpx.Client(timeout=timeout, transport=transport) as _c:
            r = _c.get(url)
        data = r.json()
        ms = int((_t.time() - started) * 1000)
        if data.get("ok"):
            return {"ok": True, "latency_ms": ms, "bot": (data.get("result") or {}).get("username")}
        return {"ok": False, "latency_ms": ms, "error": str(data.get("description") or data)}
    except Exception as exc:
        return {"ok": False, "latency_ms": int((_t.time() - started) * 1000), "error": str(exc)}
def edit_message(chat_id, message_id, text: str):
    return _call("editMessageText", {"chat_id": chat_id, "message_id": message_id, "text": text, "parse_mode": "HTML"})


def answer_callback(cbq_id: str, text: str = ""):
    _call("answerCallbackQuery", {"callback_query_id": cbq_id, "text": text})


def broadcast(chat_ids, text: str, buttons=None) -> int:
    sent = 0
    for cid in chat_ids:
        if send_message(cid, text, buttons=buttons):
            sent += 1
    return sent


# ---- Admin approve/reject registry -------------------------------------------
@dataclass
class _Approval:
    token: str
    summary: str
    on_approve: Callable
    created_at: datetime
    expires_at: datetime
    status: str = "pending"
    sent: list = field(default_factory=list)


_approvals = {}
_alock = threading.Lock()



def request_approval(*, summary: str, on_approve: Callable, ttl_seconds: int = 900):
    """Send an Approve/Reject card to every admin chat. on_approve() runs once,
    on the FIRST approve. Returns the token, or None if Telegram/admins are unset."""
    if not enabled():
        return None
    admins = admin_chat_ids()
    if not admins:
        log.warning("no TELEGRAM_ADMIN_CHAT_IDS set; cannot request approval")
        return None
    token = uuid.uuid4().hex[:12]
    now = datetime.now()
    appr = _Approval(token=token, summary=summary, on_approve=on_approve, created_at=now, expires_at=now + timedelta(seconds=ttl_seconds))
    buttons = [[{"text": "Approve", "callback_data": "ok:" + token}, {"text": "Reject", "callback_data": "no:" + token}]]
    text = "<b>SmartBell needs approval</b>" + chr(10) + summary + chr(10) + chr(10) + "Tap Approve or Reject below, or simply reply approve or reject."
    for cid in admins:
        res = send_message(cid, text, buttons=buttons)
        if res:
            appr.sent.append((cid, res.get("message_id")))
    # Mirror the request IN-APP so admins also see it in the web app, not only on
    # Telegram (they act from Telegram). Best-effort; never blocks the card.
    try:
        from app.db.session import session_scope as _ss
        from sqlalchemy import select as _sel
        from app.models.db_models import User as _U
        from app.models.enums import Role as _R
        from app.services import notifier as _ntf
        _db = _ss()
        try:
            _rows = _sel(_U).where(_U.role.in_([_R.ACADEMIC_MASTER, _R.HEAD_MASTER, _R.SYSTEM_ADMIN]), _U.is_active == True)
            for _u in _db.scalars(_rows).all():
                _ntf.push_user_notification(_u.id, "SmartBell approval needed: " + summary, kind="approval")
        finally:
            _db.close()
    except Exception:
        pass
    with _alock:
        _approvals[token] = appr
    return token


def _finish(appr, decided_by: str, approved: bool):
    verdict = "APPROVED" if approved else "REJECTED"
    for cid, mid in appr.sent:
        edit_message(cid, mid, "<b>SmartBell approval</b>" + chr(10) + appr.summary + chr(10) + chr(10) + verdict + " by " + decided_by)



def handle_callback(cbq: dict):
    """Dispatch an inline-button tap: ok:<token> / no:<token> / clear:emergency."""
    data = cbq.get("data") or ""
    cbq_id = cbq.get("id")
    frm = cbq.get("from") or {}
    who = frm.get("username") or str(frm.get("id"))
    if data == "clear:emergency":
        _clear_emergency(who)
        answer_callback(cbq_id, "Emergency cleared")
        return
    if ":" not in data:
        answer_callback(cbq_id, "Unknown action")
        return
    verb, token = data.split(":", 1)
    with _alock:
        appr = _approvals.get(token)
        if appr is None or appr.status != "pending" or datetime.now() >= appr.expires_at:
            answer_callback(cbq_id, "Expired or already handled")
            return
        appr.status = "approved" if verb == "ok" else "rejected"
    if verb == "ok":
        try:
            appr.on_approve()
        except Exception as exc:
            log.warning("approval execute failed: %s", exc)
        answer_callback(cbq_id, "Approved")
        _finish(appr, who, True)
    else:
        answer_callback(cbq_id, "Rejected")
        _finish(appr, who, False)


def _clear_emergency(who: str):
    try:
        from app.services import notifier
        notifier.push_all_notification("Emergency cleared by " + who + ".", emergency=False)
    except Exception as exc:
        log.warning("clear emergency failed: %s", exc)



# ---- Text-based approval (an admin replies "approve"/"reject" in Telegram) ----
_APPROVE_WORDS = {"approve", "approved", "yes", "ok", "okay", "continue", "proceed", "confirm", "ndiyo", "sawa", "send", "accept", "agreed"}
_REJECT_WORDS = {"reject", "rejected", "no", "cancel", "deny", "denied", "stop", "decline"}


def _is_admin_chat(chat_id) -> bool:
    """True if this chat is a configured admin chat OR a linked Academic Master+ user."""
    if str(chat_id) in admin_chat_ids():
        return True
    try:
        from app.db.session import session_scope
        from sqlalchemy import select
        from app.models.db_models import User
        from app.models.enums import Role
        db = session_scope()
        try:
            u = db.scalar(select(User).where(User.telegram_chat_id == str(chat_id)))
            return bool(u and u.is_active and u.role.rank >= Role.ACADEMIC_MASTER.rank)
        finally:
            db.close()
    except Exception:
        return False


def _text_verdict(low: str):
    """Return True (approve), False (reject) or None from an admin free-text reply."""
    toks = set(low.replace("-", " ").replace("!", " ").replace(".", " ").split())
    if "go ahead" in low or "send it" in low or "do it" in low or (toks & _APPROVE_WORDS):
        return True
    if (toks & _REJECT_WORDS) or ("do not" in low):
        return False
    return None


def _pending_for(reply_mid=None):
    with _alock:
        now = datetime.now()
        live = [a for a in _approvals.values() if a.status == "pending" and now < a.expires_at]
        if reply_mid is not None:
            for a in live:
                if any(mid == reply_mid for _cid, mid in a.sent):
                    return a
        live.sort(key=lambda a: a.created_at)
        return live[-1] if live else None


def _decide_via_text(chat_id, approve: bool, who: str, reply_mid=None):
    appr = _pending_for(reply_mid)
    if appr is None:
        send_message(chat_id, "There is no pending SmartBell action to " + ("approve" if approve else "reject") + " right now.")
        return
    with _alock:
        if appr.status != "pending" or datetime.now() >= appr.expires_at:
            send_message(chat_id, "That request already expired or was handled.")
            return
        appr.status = "approved" if approve else "rejected"
    if approve:
        try:
            appr.on_approve()
        except Exception as exc:
            log.warning("approval execute failed: %s", exc)
        _finish(appr, who, True)
        send_message(chat_id, "Approved - the notice was sent anonymously to staff.")
    else:
        _finish(appr, who, False)
        send_message(chat_id, "Rejected - nothing was sent.")

# ---- Inbound commands: /start /whoami /link -----------------------------------
def _handle_message(msg: dict):
    text = (msg.get("text") or "").strip()
    chat = msg.get("chat") or {}
    chat_id = chat.get("id")
    if chat_id is None:
        return
    low = text.lower()
    if text.startswith("/start"):
        send_message(chat_id, "SmartBell assistant connected. Link your staff account with /link username password, then just chat with me here about timetables, staff, the bell, or changes. /help for more.")
        return
    if text.startswith("/whoami"):
        send_message(chat_id, "This chat id is: " + str(chat_id))
        return
    if text.startswith("/help"):
        send_message(chat_id, "I am the CIVE school assistant. After /link username password, chat naturally: what is on now, Form 1A timetable today, cancel my period 3 tomorrow, who can cover Form 2C period 4. Admins can approve a pending action by replying approve or reject.")
        return
    if text.startswith("/link"):
        parts = text.split()
        if len(parts) < 3:
            send_message(chat_id, "Usage: /link username password")
        else:
            _link_account(parts[1], parts[2], chat_id)
        return
    if not text:
        return
    reply_mid = (msg.get("reply_to_message") or {}).get("message_id")
    if _is_admin_chat(chat_id) and _pending_for(reply_mid) is not None:
        verdict = _text_verdict(low)
        if verdict is not None:
            frm = msg.get("from") or {}
            who = frm.get("username") or frm.get("first_name") or str(chat_id)
            _decide_via_text(chat_id, verdict, who, reply_mid)
            return
    _route_to_agent(chat_id, text)


_tg_history = {}


def _route_to_agent(chat_id, text):
    import threading as _th
    _th.Thread(target=_agent_reply, args=(chat_id, text), daemon=True).start()


def _send_plain(chat_id, text):
    for i in range(0, len(text), 3800):
        _call("sendMessage", {"chat_id": chat_id, "text": text[i:i+3800], "disable_web_page_preview": True})


def _typing_loop(chat_id, stop_ev):
    """Keep the Telegram typing indicator alive while the agent works."""
    while not stop_ev.is_set():
        try:
            _call("sendChatAction", {"chat_id": chat_id, "action": "typing"})
        except Exception:
            pass
        stop_ev.wait(4)


def _agent_reply(chat_id, text):
    import asyncio
    import threading as _th
    from sqlalchemy import select
    from app.db.session import session_scope
    from app.models.db_models import User
    from app.services.agent import run_agent_simple
    db = session_scope()
    stop_ev = _th.Event()
    _th.Thread(target=_typing_loop, args=(chat_id, stop_ev), daemon=True).start()
    try:
        user = db.scalar(select(User).where(User.telegram_chat_id == str(chat_id)))
        if user is None:
            stop_ev.set()
            send_message(chat_id, "Please link your staff account first: /link username password")
            return
        hist = _tg_history.get(str(chat_id), [])
        note = [{"role": "system", "content": "You are chatting with " + user.display_name + " over the SmartBell Telegram bot; reply concisely in plain text, no wide tables. Same actions and confirmations as the web chat."}]
        try:
            reply = asyncio.run(run_agent_simple(db, user, text, note + list(hist), conversation_id="tg:" + str(chat_id), channel="telegram"))
        except Exception as exc:
            log.warning("telegram agent error: %s", exc)
            reply = "Sorry, I could not process that right now."
        reply = (reply or "").strip() or "(no response)"
        stop_ev.set()
        _send_plain(chat_id, reply)
        _tg_history[str(chat_id)] = (hist + [{"role": "user", "content": text}, {"role": "assistant", "content": reply}])[-8:]
    finally:
        stop_ev.set()
        db.close()


def _link_account(username: str, password: str, chat_id):
    from app.db.session import session_scope
    from app.core.security import verify_password
    from sqlalchemy import select, func
    from app.models.db_models import User
    db = session_scope()
    try:
        u = db.scalar(select(User).where(func.lower(User.username) == username.lower()))
        if u is not None and u.is_active and verify_password(password, u.password_hash):
            u.telegram_chat_id = str(chat_id)
            db.commit()
            send_message(chat_id, "Linked to " + u.display_name + ". You will now receive SmartBell alerts here.")
        else:
            send_message(chat_id, "Invalid username or password.")
    except Exception as exc:
        log.warning("link failed: %s", exc)
        db.rollback()
    finally:
        db.close()



# ---- Long-poll loop -----------------------------------------------------------
_poll_thread = None
_stop = threading.Event()


_tg_fail = [0]


def _proxy_pool():
    active = (getattr(settings, "TELEGRAM_PROXY", "") or "").strip()
    raw = (getattr(settings, "TELEGRAM_PROXIES", "") or "").replace(",", "\n")
    pool = []
    for p in [active] + raw.split("\n"):
        p = p.strip()
        if p and p not in pool:
            pool.append(p)
    return pool


def _maybe_rotate_proxy():
    # Skip rotation when the API base override is set - the relay handles bypass
    # and the proxy is unused anyway.
    if (getattr(settings, "TELEGRAM_API_BASE", "") or "").strip():
        return
    if _tg_fail[0] < 2:
        return
    pool = _proxy_pool()
    if len(pool) <= 1:
        return
    cur = (getattr(settings, "TELEGRAM_PROXY", "") or "").strip()
    idx = pool.index(cur) if cur in pool else -1
    nxt = pool[(idx + 1) % len(pool)]
    settings.TELEGRAM_PROXY = nxt
    log.warning("telegram: proxy failing, rotating to %s", nxt)
    _tg_fail[0] = 0


def _poll_loop():
    offset = 0
    log.info("telegram poll loop started")
    while not _stop.is_set():
        res = _call("getUpdates", {"offset": offset, "timeout": 25}, timeout=35.0)
        if res is None:
            _tg_fail[0] += 1
            _maybe_rotate_proxy()
            time.sleep(3)
            continue
        _tg_fail[0] = 0
        for upd in res:
            offset = upd.get("update_id", offset) + 1
            if "callback_query" in upd:
                try:
                    handle_callback(upd["callback_query"])
                except Exception as exc:
                    log.warning("callback error: %s", exc)
            elif "message" in upd:
                try:
                    _handle_message(upd["message"])
                except Exception as exc:
                    log.warning("message error: %s", exc)


def start_polling():
    global _poll_thread
    if not enabled():
        log.info("telegram disabled (no token)")
        return
    if _poll_thread is not None and _poll_thread.is_alive():
        return
    _stop.clear()
    _poll_thread = threading.Thread(target=_poll_loop, name="telegram-poll", daemon=True)
    _poll_thread.start()


def stop_polling():
    _stop.set()

