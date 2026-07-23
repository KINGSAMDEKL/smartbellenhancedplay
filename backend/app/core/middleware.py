"""
Security middleware: response hardening headers + Origin-based CSRF defence.

Why an Origin check instead of CSRF tokens?
  The app authenticates with an httpOnly session cookie. The cheapest robust
  defence against cross-site request forgery for a cookie-auth API is to reject
  state-changing requests (POST/PUT/PATCH/DELETE) whose ``Origin`` header points
  at a site we don't trust. Browsers always send ``Origin`` on cross-origin (and
  most same-origin) mutating requests, so this blocks forged form posts without
  requiring a hidden token in every template/JS fetch.

  Non-browser callers (tests, the Pi edge clients, API scripts using a Bearer
  token) send no ``Origin`` header and are unaffected. ``samesite`` cookies add
  a second, independent layer.
"""
from __future__ import annotations

from urllib.parse import urlsplit

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from app.core.config import settings

_SAFE_METHODS = {"GET", "HEAD", "OPTIONS", "TRACE"}


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach standard hardening headers to every response."""

    async def dispatch(self, request, call_next):
        response = await call_next(request)
        h = response.headers
        h.setdefault("X-Content-Type-Options", "nosniff")
        h.setdefault("X-Frame-Options", "DENY")
        h.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        h.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        h.setdefault(
            "Permissions-Policy",
            "geolocation=(), microphone=(self), camera=()",
        )
        # HSTS only makes sense once we're actually on HTTPS (production).
        if settings.is_production and settings.COOKIE_SECURE:
            h.setdefault(
                "Strict-Transport-Security",
                "max-age=31536000; includeSubDomains",
            )
        return response


class CSRFOriginMiddleware(BaseHTTPMiddleware):
    """Reject cross-site state-changing requests based on the Origin header."""

    def _host_allowed(self, origin: str, request) -> bool:
        try:
            origin_host = urlsplit(origin).netloc.lower()
        except Exception:
            return False
        if not origin_host:
            return False
        # Same host as the request → always fine.
        request_host = (request.headers.get("host") or "").lower()
        if origin_host == request_host:
            return True
        # Otherwise must be in the explicit CORS allow-list.
        allowed = {urlsplit(o).netloc.lower() for o in settings.cors_origins}
        return origin_host in allowed

    async def dispatch(self, request, call_next):
        if request.method.upper() not in _SAFE_METHODS:
            origin = request.headers.get("origin")
            # Only enforce when a browser Origin is present. Bearer-token API
            # clients and server-to-server callers omit it and are allowed.
            if origin and not self._host_allowed(origin, request):
                return JSONResponse(
                    status_code=403,
                    content={"detail": "Cross-site request blocked (CSRF protection)."},
                )
        return await call_next(request)
