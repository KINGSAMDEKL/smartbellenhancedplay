"""
Lightweight in-process rate limiting.

Used to throttle authentication attempts (brute-force defence) without adding a
Redis/other dependency — perfectly adequate for a single-school single-process
deployment. If you scale to multiple worker processes or hosts, swap this for a
shared store (Redis) so the window is enforced globally.

The limiter is a simple per-key sliding window: it records the timestamps of
recent hits and rejects once the count within ``window_seconds`` exceeds
``max_attempts``.
"""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque


class SlidingWindowRateLimiter:
    """Thread-safe per-key sliding-window counter."""

    def __init__(self, max_attempts: int, window_seconds: int) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _prune(self, key: str, now: float) -> None:
        q = self._hits[key]
        cutoff = now - self.window_seconds
        while q and q[0] < cutoff:
            q.popleft()
        if not q:
            self._hits.pop(key, None)

    def is_allowed(self, key: str) -> bool:
        """Return True and record a hit if under the limit, else False."""
        now = time.monotonic()
        with self._lock:
            self._prune(key, now)
            q = self._hits[key]
            if len(q) >= self.max_attempts:
                return False
            q.append(now)
            return True

    def retry_after(self, key: str) -> int:
        """Seconds until the oldest hit in the window expires (>=1)."""
        now = time.monotonic()
        with self._lock:
            q = self._hits.get(key)
            if not q:
                return 0
            return max(1, int(self.window_seconds - (now - q[0])))

    def reset(self, key: str) -> None:
        """Clear a key's history (e.g. after a successful login)."""
        with self._lock:
            self._hits.pop(key, None)


def client_ip(request) -> str:
    """Best-effort client IP for rate-limiting keys.

    Honours ``X-Forwarded-For`` (first hop) when present so the limiter works
    behind a reverse proxy (Caddy/nginx). Falls back to the socket peer.
    """
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    client = getattr(request, "client", None)
    return getattr(client, "host", "unknown") or "unknown"
