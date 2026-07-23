"""
Authentication endpoints: login, logout, me, change-password.

Login accepts EITHER email or username in the single `identifier` field.
On success a short-lived JWT is set as an httpOnly cookie.
"""
from __future__ import annotations

from datetime import datetime
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.ratelimit import SlidingWindowRateLimiter, client_ip
from app.core.security import (
    create_access_token,
    hash_password,
    verify_password,
)
from app.db.session import get_db
from app.models.db_models import User

router = APIRouter(prefix="/api/auth", tags=["auth"])

# Brute-force defence: throttle login attempts per client IP (in-process; see
# app/core/ratelimit.py). A successful login clears the counter for that IP.
_login_limiter = SlidingWindowRateLimiter(
    max_attempts=settings.LOGIN_RATE_LIMIT_ATTEMPTS,
    window_seconds=settings.LOGIN_RATE_LIMIT_WINDOW_SECONDS,
)


# ── Schemas ─────────────────────────────────────────────────────
class LoginRequest(BaseModel):
    identifier: str = Field(..., description="email or username")
    password: str


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=6)


class UserOut(BaseModel):
    id: int
    username: str
    email: str
    title: str
    full_name: str
    display_name: str
    role: str
    phone: str | None = None
    avatar_url: str | None = None
    theme: str = "dark"

    @classmethod
    def from_user(cls, u: User) -> "UserOut":
        return cls(
            id=u.id,
            username=u.username,
            email=u.email,
            title=u.title,
            full_name=u.full_name,
            display_name=u.display_name,
            role=u.role.value,
            phone=u.phone,
            avatar_url=u.avatar_url,
            theme=(u.settings.theme if u.settings else "dark"),
        )


# ── Helpers ─────────────────────────────────────────────────────
def _set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=settings.COOKIE_NAME,
        value=token,
        max_age=settings.SESSION_MINUTES * 60,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
        path="/",
    )


# ── Endpoints ───────────────────────────────────────────────────
@router.post("/login", response_model=UserOut)
def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    # ── Rate limit (brute-force defence) ────────────────────────
    ip = client_ip(request)
    if not _login_limiter.is_allowed(ip):
        retry = _login_limiter.retry_after(ip)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many login attempts. Please try again shortly.",
            headers={"Retry-After": str(retry)},
        )

    ident = body.identifier.strip().lower()
    user = db.scalar(
        select(User).where(
            (func.lower(User.email) == ident) | (func.lower(User.username) == ident)
        )
    )
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email/username or password.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is disabled. Contact the administrator.",
        )

    user.last_login = datetime.utcnow()
    # Single active session: rotate this login token id so any OTHER device
    # still holding the old token for this account is kicked off next request.
    user.session_token = secrets.token_urlsafe(24)
    db.commit()

    token = create_access_token(user_id=user.id, role=user.role.value, extra={'sid': user.session_token})
    _set_session_cookie(response, token)
    # Successful auth clears this IP's throttle counter.
    _login_limiter.reset(ip)
    return UserOut.from_user(user)


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(settings.COOKIE_NAME, path="/")
    return {"ok": True}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return UserOut.from_user(user)


@router.post("/change-password")
def change_password(
    body: ChangePasswordRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )
    user.password_hash = hash_password(body.new_password)
    db.commit()
    return {"ok": True, "message": "Password updated successfully."}


# ── User Settings ───────────────────────────────────────────────
class UpdateSettingsRequest(BaseModel):
    theme: str | None = None
    font_size: int | None = None
    sidebar_open: bool | None = None
    notifications: bool | None = None
    # Chat & Voice
    voice_enabled: bool | None = None
    speech_lang: str | None = None
    stream_responses: bool | None = None
    show_tool_calls: bool | None = None
    send_on_enter: bool | None = None
    speak_replies: bool | None = None
    # Notifications
    sound_alerts: bool | None = None
    period_reminders: bool | None = None
    announcement_alerts: bool | None = None


class UpdateProfileRequest(BaseModel):
    full_name: str | None = None
    title: str | None = None
    email: str | None = None
    phone: str | None = None


@router.get("/settings")
def get_settings(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from app.models.db_models import UserSettings as US
    s = user.settings
    if not s:
        s = US(user_id=user.id, theme="dark", font_size=15, sidebar_open=True, notifications=True)
        db.add(s)
        db.commit()
        db.refresh(s)
    return {
        "theme": s.theme,
        "font_size": s.font_size,
        "sidebar_open": s.sidebar_open,
        "notifications": s.notifications,
        "voice_enabled": s.voice_enabled,
        "speech_lang": s.speech_lang,
        "stream_responses": s.stream_responses,
        "show_tool_calls": s.show_tool_calls,
        "send_on_enter": s.send_on_enter,
        "speak_replies": s.speak_replies,
        "sound_alerts": s.sound_alerts,
        "period_reminders": s.period_reminders,
        "announcement_alerts": s.announcement_alerts,
    }


@router.put("/settings")
def update_settings(
    body: UpdateSettingsRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from app.models.db_models import UserSettings as US
    s = user.settings
    if not s:
        s = US(user_id=user.id)
        db.add(s)

    if body.theme is not None:
        if body.theme not in ("light", "dark", "system", "oled"):
            raise HTTPException(400, "Invalid theme.")
        s.theme = body.theme
    if body.font_size is not None:
        if body.font_size < 12 or body.font_size > 24:
            raise HTTPException(400, "Font size must be between 12 and 24.")
        s.font_size = body.font_size
    if body.sidebar_open is not None:
        s.sidebar_open = body.sidebar_open
    if body.notifications is not None:
        s.notifications = body.notifications
    if body.voice_enabled is not None:
        s.voice_enabled = body.voice_enabled
    if body.speech_lang is not None:
        if body.speech_lang not in ("en-US", "en-GB", "sw-TZ"):
            raise HTTPException(400, "Unsupported speech language.")
        s.speech_lang = body.speech_lang
    if body.stream_responses is not None:
        s.stream_responses = body.stream_responses
    if body.show_tool_calls is not None:
        s.show_tool_calls = body.show_tool_calls
    if body.send_on_enter is not None:
        s.send_on_enter = body.send_on_enter
    if body.speak_replies is not None:
        s.speak_replies = body.speak_replies
    if body.sound_alerts is not None:
        s.sound_alerts = body.sound_alerts
    if body.period_reminders is not None:
        s.period_reminders = body.period_reminders
    if body.announcement_alerts is not None:
        s.announcement_alerts = body.announcement_alerts

    db.commit()
    return {"ok": True, "message": "Settings saved."}


@router.put("/profile")
def update_profile(
    body: UpdateProfileRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if body.full_name is not None:
        if len(body.full_name.strip()) < 2:
            raise HTTPException(400, "Name must be at least 2 characters.")
        user.full_name = body.full_name.strip()
    if body.title is not None:
        user.title = body.title.strip()
    if body.email is not None:
        existing = db.scalar(
            select(User).where(User.email == body.email.lower().strip(), User.id != user.id)
        )
        if existing:
            raise HTTPException(400, "Email already in use.")
        user.email = body.email.lower().strip()
    if body.phone is not None:
        user.phone = body.phone.strip() or None

    db.commit()
    return {"ok": True, "message": "Profile updated.", "display_name": user.display_name}
