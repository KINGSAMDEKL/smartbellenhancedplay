"""Connectivity monitor with per-provider hysteresis, cloud failover + local keep-warm.

Probes EVERY configured cloud provider (not just the primary) on its own
OpenAI-compatible /models endpoint. A captive LAN can answer DNS but not reach
a cloud provider, so probing the real provider endpoint (not a generic internet
ping) is what tells us the LLM is actually usable.

Each provider carries its OWN hysteresis state machine:
    ONLINE  --(fail_threshold consecutive probe failures)--> OFFLINE
    OFFLINE --(ok_threshold  consecutive probe successes)--> ONLINE
so a flaky link on one provider does not thrash routing. The aggregate monitor
state is ``online`` while AT LEAST ONE cloud provider is online; otherwise it is
``offline`` and the router falls back to the local llama.cpp model.

Routing (``current_target`` / ``pick_target``) is request-time intelligent: it
prefers the ACTIVE provider if it is online, then any other online provider
(failover), then the local model. A request-time failure on a provider also
enters a short cooldown (``mark_request_failure`` / ``mark_request_ok``) so a
provider that is reachable for ``GET /models`` but erroring on
``/chat/completions`` is skipped without waiting for the next probe cycle.

Back-compat: when ``cfg.providers`` is empty the primary provider is synthesised
from the ``groq_*`` config fields, and the legacy ``state`` / ``online`` /
``_apply(bool)`` surface describes that primary provider exactly as before, so
the existing test suite and direct callers are unaffected.
"""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass

import httpx

from .config import RouterConfig

log = logging.getLogger("llm_router.monitor")

ONLINE = "online"
OFFLINE = "offline"


def _provider_key(provider: dict) -> str:
    """Stable identity for a provider config dict."""
    return provider.get("id") or provider.get("base_url") or ""


def _synthesize_primary(cfg: RouterConfig) -> dict:
    """Build a primary provider dict from the legacy ``groq_*`` fields."""
    return {
        "id": "freemodel",
        "label": "FreeModel",
        "base_url": cfg.groq_base_url,
        "api_key": cfg.groq_api_key,
        "model": cfg.groq_model,
    }


@dataclass
class ProviderHealth:
    """Per-provider hysteresis + request-time cooldown state."""

    id: str
    base_url: str
    api_key: str
    model: str = "auto"
    label: str = ""
    state: str = OFFLINE
    ok_streak: int = 0
    fail_streak: int = 0
    last_probe_ok: bool | None = None
    last_probe_at: float = 0.0
    # Request-time cooldown (separate from probe hysteresis): a provider can be
    # reachable for /models but still 5xx on /chat/completions; cool it down so
    # failover skips it without waiting for the next probe cycle.
    cooldown_until: float = 0.0

    @property
    def has_key(self) -> bool:
        return bool(self.api_key)

    def probe_eligible(self) -> bool:
        return bool(self.api_key)

    def available(self, now: float) -> bool:
        """Online per probes AND not in request-cooldown."""
        return self.state == ONLINE and self.cooldown_until <= now

    def snapshot(self, now: float) -> dict:
        return {
            "id": self.id,
            "label": self.label or self.id,
            "state": self.state,
            "online": self.available(now),
            "ok_streak": self.ok_streak,
            "fail_streak": self.fail_streak,
            "last_probe_ok": self.last_probe_ok,
            "last_probe_age_s": round(now - self.last_probe_at, 1) if self.last_probe_at else None,
            "in_cooldown": self.cooldown_until > now,
            "has_key": self.has_key,
        }


class ConnectivityMonitor:
    """Per-provider connectivity monitor with aggregate online/offline state."""

    def __init__(self, cfg: RouterConfig):
        self.cfg = cfg
        # Legacy primary-provider state machine (kept on self for back-compat
        # with tests that read/set ``monitor.state`` and call ``_apply(bool)``).
        self._ok = 0
        self._fail = 0
        self._last_probe_ok: bool | None = None
        self._last_probe_at: float = 0.0
        self._health: dict[str, ProviderHealth] = {}
        self._sync_providers()
        primary = self._primary()
        self.state = ONLINE if (primary and primary.has_key) else OFFLINE
        if primary:
            primary.state = self.state
        self._task: asyncio.Task | None = None
        self._stop = asyncio.Event()
        self._lock = asyncio.Lock()

    # -- provider registry -------------------------------------
    def _sync_providers(self) -> None:
        """Rebuild the health map from ``cfg.providers`` while preserving state.

        When ``cfg.providers`` is empty (legacy single-provider configs, e.g. the
        test suite) a primary is synthesised from the ``groq_*`` fields so the
        monitor behaves exactly like the original primary-only implementation.
        """
        src = list(self.cfg.providers or [])
        if not src:
            src = [_synthesize_primary(self.cfg)]
        new_map: dict[str, ProviderHealth] = {}
        for p in src:
            pid = _provider_key(p)
            if not pid:
                continue
            prev = self._health.get(pid)
            if prev:
                prev.base_url = p.get("base_url", prev.base_url)
                prev.api_key = p.get("api_key", prev.api_key)
                prev.model = p.get("model", prev.model)
                prev.label = p.get("label", prev.label)
                new_map[pid] = prev
            else:
                new_map[pid] = ProviderHealth(
                    id=pid,
                    base_url=p.get("base_url", ""),
                    api_key=p.get("api_key", ""),
                    model=p.get("model", "auto"),
                    label=p.get("label", pid),
                )
        self._health = new_map

    def _primary(self) -> ProviderHealth | None:
        """The first provider (the GROQ_* / provider 1) -- legacy primary view."""
        src = list(self.cfg.providers or [])
        if not src:
            src = [_synthesize_primary(self.cfg)]
        for p in src:
            pid = _provider_key(p)
            if pid and pid in self._health:
                return self._health[pid]
        return next(iter(self._health.values()), None)

    def refresh_providers(self) -> None:
        """Call after the provider list changes (add/update/delete) at runtime."""
        self._sync_providers()

    # -- public (legacy API surface, primary-provider view) ----
    @property
    def online(self) -> bool:
        return self.state == ONLINE and bool(
            (self._primary() or ProviderHealth(id="", base_url="", api_key="")).has_key
        )

    def current_target(self) -> str:
        """Which target to route to right now (any online cloud provider, else local).

        Uses per-provider availability (including request-cooldown) so failover
        and cooldown take effect immediately, not just at the next probe cycle.
        """
        return ONLINE if self._online_count(time.monotonic()) > 0 else OFFLINE

    def snapshot(self) -> dict:
        now = time.monotonic()
        primary = self._primary()
        online_count = self._online_count(now)
        return {
            "mode": self.current_target(),
            "state": self.state,
            "groq_key_configured": bool(primary and primary.has_key) if primary else False,
            "groq_model": self.cfg.groq_model,
            "local_model": self.cfg.local_model,
            "ok_streak": self._ok,
            "fail_streak": self._fail,
            "last_probe_ok": self._last_probe_ok,
            "last_probe_age_s": round(now - self._last_probe_at, 1) if self._last_probe_at else None,
            "online_providers": online_count,
            "total_providers": len(self._health),
            "any_online": online_count > 0,
            "serving_provider": self.pick_target().get("id"),
            "failover_active": self._is_failover_active(now),
            "providers": [h.snapshot(now) for h in self._health.values()],
        }

    def start(self) -> None:
        if self._task is None:
            self._stop.clear()
            self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        self._stop.set()
        if self._task:
            self._task.cancel()
            self._task = None

    # -- public (new, provider-aware) -------------------------
    def pick_target(self, prefer: str | None = None) -> dict:
        """Choose where to serve the next request from.

        Order: the ``prefer`` provider id (if online & not cooling down), then any
        other online provider, then the local model. Returns a dict describing the
        decision: ``{kind, id, base_url, model, reason}`` where kind is ``cloud``
        or ``local``. Read-only and never raises.
        """
        now = time.monotonic()
        ordered: list[ProviderHealth] = []
        if prefer and prefer in self._health and self._health[prefer].available(now):
            ordered.append(self._health[prefer])
        for h in self._health.values():
            if h.id == prefer:
                continue
            if h.available(now):
                ordered.append(h)
        if ordered:
            h = ordered[0]
            return {
                "kind": "cloud",
                "id": h.id,
                "base_url": h.base_url,
                "model": h.model,
                "reason": "active-online" if h.id == prefer else "failover",
            }
        return {
            "kind": "local",
            "id": "local",
            "base_url": self.cfg.local_base_url,
            "model": self.cfg.local_model,
            "reason": "no-online-provider",
        }

    def mark_request_failure(self, provider_id: str | None) -> None:
        """Request-time signal: a provider just failed on /chat/completions.

        Enter a short cooldown so ``pick_target`` skips it for subsequent requests
        without waiting for the next probe cycle. Failover to another online
        provider then kicks in automatically.
        """
        if not provider_id:
            return
        h = self._health.get(provider_id)
        if not h:
            return
        h.cooldown_until = time.monotonic() + getattr(self.cfg, "provider_cooldown_seconds", 45.0)
        log.info("provider %s cooled down after a request failure", provider_id)

    def mark_request_ok(self, provider_id: str | None) -> None:
        """Request-time signal: a provider just served a request successfully."""
        if not provider_id:
            return
        h = self._health.get(provider_id)
        if not h:
            return
        h.cooldown_until = 0.0

    def _online_count(self, now: float) -> int:
        return sum(1 for h in self._health.values() if h.available(now))

    def _is_failover_active(self, now: float) -> bool:
        """True when at least one provider is in request-cooldown."""
        return any(h.cooldown_until > now for h in self._health.values())

    # -- internals -------------------------------------------
    async def _probe_once(self) -> bool:
        """Probe the PRIMARY provider (legacy contract). See ``_probe_all``."""
        primary = self._primary()
        if not primary or not primary.has_key:
            return False
        return await self._probe_provider(primary)

    async def _probe_provider(self, h: ProviderHealth) -> bool:
        if not h.has_key:
            return False
        url = f"{h.base_url}/models"
        headers = {"Authorization": f"Bearer {h.api_key}"}
        try:
            async with httpx.AsyncClient(timeout=self.cfg.probe_timeout) as c:
                r = await c.get(url, headers=headers)
            return r.status_code == 200
        except Exception:
            return False

    def _apply(self, ok: bool) -> None:
        """Legacy single-bool apply: drives the PRIMARY provider hysteresis.

        The state machine lives on ``self.state`` / ``self._ok`` / ``self._fail``
        exactly as in the original implementation, so the existing test suite (which
        reads and sets ``monitor.state`` and calls ``_apply``) is unaffected. The
        primary ``ProviderHealth`` is mirrored from this state so the new
        per-provider ``pick_target`` / ``current_target`` see the same result.
        """
        self._last_probe_ok = ok
        self._last_probe_at = time.monotonic()
        if ok:
            self._ok += 1
            self._fail = 0
            if self.state == OFFLINE and self._ok >= self.cfg.ok_threshold:
                self.state = ONLINE
                log.info("connectivity -> ONLINE (primary reachable)")
        else:
            self._fail += 1
            self._ok = 0
            if self.state == ONLINE and self._fail >= self.cfg.fail_threshold:
                self.state = OFFLINE
                log.info("connectivity -> OFFLINE (primary unreachable, will failover)")
        primary = self._primary()
        if primary:
            primary.state = self.state
            primary.ok_streak = self._ok
            primary.fail_streak = self._fail
            primary.last_probe_ok = self._last_probe_ok
            primary.last_probe_at = self._last_probe_at

    async def _keep_local_warm(self) -> None:
        """Best-effort tiny request so the local model is hot when needed."""
        if not self.cfg.keep_warm:
            return
        try:
            async with httpx.AsyncClient(timeout=8.0) as c:
                await c.post(
                    f"{self.cfg.local_base_url}/chat/completions",
                    json={"model": self.cfg.local_model,
                          "messages": [{"role": "user", "content": "ping"}],
                          "max_tokens": 1, "stream": False},
                )
        except Exception:
            pass  # local not up yet -- fine

    async def _loop(self) -> None:
        """Probe every provider each cycle; fall back to primary-only if no list."""
        while not self._stop.is_set():
            await self._probe_all()
            await self._keep_local_warm()
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=self.cfg.probe_interval)
            except asyncio.TimeoutError:
                pass

    async def _probe_all(self) -> None:
        """Probe all providers concurrently; update each with hysteresis.

        The primary provider's result also drives the legacy ``self.state`` /
        ``self._ok`` / ``self._fail`` view via ``_apply`` so ``snapshot()`` and the
        test suite continue to see the primary-provider hysteresis they expect.
        """
        if not self._health:
            self._apply(await self._probe_once())
            return
        async with self._lock:
            eligible = [h for h in self._health.values() if h.probe_eligible()]
            results = await asyncio.gather(
                *(self._probe_provider(h) for h in eligible),
                return_exceptions=False,
            )
            primary = self._primary()
            for h, ok in zip(eligible, results):
                self._apply_provider(h, ok)
                if h is primary:
                    # Mirror primary result into the legacy state machine.
                    self._last_probe_ok = ok
                    self._last_probe_at = h.last_probe_at
                    self._ok = h.ok_streak
                    self._fail = h.fail_streak
                    self.state = h.state

    def _apply_provider(self, h: ProviderHealth, ok: bool) -> None:
        h.last_probe_ok = ok
        h.last_probe_at = time.monotonic()
        if ok:
            h.ok_streak += 1
            h.fail_streak = 0
            if h.state == OFFLINE and h.ok_streak >= self.cfg.ok_threshold:
                h.state = ONLINE
                log.info("provider %s -> ONLINE", h.id)
        else:
            h.fail_streak += 1
            h.ok_streak = 0
            if h.state == ONLINE and h.fail_streak >= self.cfg.fail_threshold:
                h.state = OFFLINE
                log.info("provider %s -> OFFLINE", h.id)
