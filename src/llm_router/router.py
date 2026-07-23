"""Connectivity-aware OpenAI-compatible router (FastAPI), multi-provider.

Online traffic goes to the ACTIVE provider (selectable at runtime via
POST /v1/active); offline goes to local llama.cpp. The backend stays keyless.

Intelligence: the monitor probes EVERY provider with its own hysteresis, and
per-request routing prefers the active provider, then any other online provider
(failover), then the local model. A provider that fails on a live request is
cooled down so it is skipped without waiting for the next probe cycle.
"""
from __future__ import annotations
import asyncio
import json
import logging
import os
from contextlib import asynccontextmanager
import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse
from .config import RouterConfig, load_config
from .monitor import ConnectivityMonitor, ONLINE, OFFLINE
log = logging.getLogger("llm_router")
_TRANSIENT_STATUSES = {429, 500, 502, 503, 504}


def _provider_by_id(cfg, pid):
    for p in cfg.providers:
        if p["id"] == pid:
            return p
    return cfg.providers[0] if cfg.providers else {"id": "freemodel", "base_url": cfg.groq_base_url, "api_key": cfg.groq_api_key, "model": cfg.groq_model, "label": "FreeModel"}


def _load_active(cfg):
    """Active {provider, model} from the state file, else the first provider."""
    default = {"provider": (cfg.providers[0]["id"] if cfg.providers else "freemodel"), "model": "auto"}
    try:
        if cfg.state_file and os.path.exists(cfg.state_file):
            with open(cfg.state_file) as f:
                d = json.load(f)
            ids = {p["id"] for p in cfg.providers}
            if d.get("provider") and d["provider"] in ids:
                return {"provider": d["provider"], "model": d.get("model", "auto")}
    except Exception:
        pass
    return default


def _save_active(cfg, provider, model):
    try:
        with open(cfg.state_file, "w") as f:
            json.dump({"provider": provider, "model": model}, f)
    except Exception as exc:
        log.warning("could not persist active provider: %s", exc)


def _online_target(cfg, active):
    """(base_url, default_model, headers) for the ACTIVE online provider."""
    p = _provider_by_id(cfg, active.get("provider"))
    headers = {"Authorization": "Bearer " + p["api_key"]} if p.get("api_key") else {}
    am = (active.get("model") or "").strip()
    model = am if (am and am.lower() != "auto") else (p.get("model") or "auto")
    return p["base_url"], model, headers


def _resolve_serving(cfg, monitor, active) -> dict:
    """Intelligent, request-time target selection with active-first failover.

    Uses the monitor's per-provider health: prefers the ACTIVE provider if it is
    online, then any other online provider, then the local model. Returns a dict
    with the resolved (base, model, headers) plus the chosen provider id (for
    request-time cooldown feedback) and the reason.
    """
    prefer = (active or {}).get("provider")
    decision = monitor.pick_target(prefer=prefer)
    if decision.get("kind") == "cloud":
        pid = decision.get("id")
        prov = _provider_by_id(cfg, pid)
        headers = {"Authorization": "Bearer " + prov["api_key"]} if prov.get("api_key") else {}
        am = (active or {}).get("model", "").strip()
        model = am if (am and am.lower() != "auto") else (prov.get("model") or "auto")
        return {
            "kind": "cloud",
            "id": pid,
            "base": prov["base_url"],
            "model": model,
            "headers": headers,
            "reason": decision.get("reason", "online"),
        }
    return {
        "kind": "local",
        "id": "local",
        "base": cfg.local_base_url,
        "model": cfg.local_model,
        "headers": {},
        "reason": decision.get("reason", "no-online-provider"),
    }


async def _forward_target(cfg, serving, body, *, retries=0):
    """Forward to an already-resolved serving target (base/model/headers)."""
    payload = dict(body)
    requested = str(body.get("model") or "").strip()
    default_model = serving["model"]
    if requested and requested.lower() != "auto":
        payload["model"] = requested
    else:
        payload["model"] = default_model if (default_model and default_model.lower() != "auto") else (default_model or requested)
    payload.setdefault("stream", False)
    attempt = 0
    while True:
        try:
            async with httpx.AsyncClient(timeout=cfg.request_timeout) as c:
                r = await c.post(serving["base"] + "/chat/completions", json=payload, headers=serving["headers"])
                r.raise_for_status()
                return r.json()
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            if attempt < retries and status in _TRANSIENT_STATUSES:
                await asyncio.sleep(0.6 * (2 ** attempt)); attempt += 1; continue
            raise
        except httpx.RequestError:
            if attempt < retries:
                await asyncio.sleep(0.6 * (2 ** attempt)); attempt += 1; continue
            raise


def _resolve_serving_payload(cfg, serving, body):
    """Build (headers, payload) for an already-resolved serving target, stream on."""
    payload = dict(body)
    requested = str(body.get("model") or "").strip()
    default_model = serving["model"]
    if requested and requested.lower() != "auto":
        payload["model"] = requested
    else:
        payload["model"] = default_model if (default_model and default_model.lower() != "auto") else (default_model or requested)
    payload["stream"] = True
    return serving["headers"], payload


async def _stream_serving_once(cfg, serving, body, mark, *, retries=0):
    """Relay raw SSE bytes from one resolved serving target, with transient retries.

    A streaming request can still get a non-200 (e.g. 429) BEFORE the first byte.
    In that case we cannot retry mid-stream (bytes may have started), so we only
    retry when NO bytes have flowed yet — i.e. the error arrived before streaming
    started. Transient statuses (429/5xx) are retried with exponential backoff,
    matching the non-streaming path; a non-transient error or exhausted retries
    raises so ``_relay_serving_stream`` can fail over to the next provider.
    """
    headers, payload = _resolve_serving_payload(cfg, serving, body)
    attempt = 0
    while True:
        try:
            async with httpx.AsyncClient(timeout=cfg.request_timeout) as c:
                async with c.stream("POST", serving["base"] + "/chat/completions", json=payload, headers=headers) as r:
                    if r.status_code >= 400:
                        # Read the body so raise_for_status carries a useful message,
                        # then classify: transient + retries left -> back off & retry.
                        await r.aread()
                        status = r.status_code
                        if attempt < retries and status in _TRANSIENT_STATUSES:
                            log.info("stream %s got %s, retrying (attempt %d)", serving["id"], status, attempt + 1)
                            await asyncio.sleep(0.6 * (2 ** attempt))
                            attempt += 1
                            continue
                        r.raise_for_status()
                    async for chunk in r.aiter_bytes():
                        mark()
                        yield chunk
                    return
        except httpx.RequestError as exc:
            if attempt < retries:
                log.info("stream %s transport error (%s), retrying (attempt %d)", serving["id"], exc, attempt + 1)
                await asyncio.sleep(0.6 * (2 ** attempt))
                attempt += 1
                continue
            raise


async def _forward(cfg, target, body, active=None, *, retries=0):
    """Legacy single-target forward (kept for the existing test suite)."""
    if active is None:
        active = _load_active(cfg)
    if target == ONLINE:
        base, default_model, headers = _online_target(cfg, active)
    else:
        base, default_model, headers = cfg.local_base_url, cfg.local_model, {}
    payload = dict(body)
    requested = str(body.get("model") or "").strip()
    if target == ONLINE and requested and requested.lower() != "auto":
        payload["model"] = requested
    else:
        payload["model"] = default_model if (target == ONLINE and default_model and default_model.lower() != "auto") else (default_model or requested)
    payload.setdefault("stream", False)
    attempt = 0
    while True:
        try:
            async with httpx.AsyncClient(timeout=cfg.request_timeout) as c:
                r = await c.post(base + "/chat/completions", json=payload, headers=headers)
                r.raise_for_status()
                return r.json()
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            if attempt < retries and status in _TRANSIENT_STATUSES:
                await asyncio.sleep(0.6 * (2 ** attempt)); attempt += 1; continue
            raise
        except httpx.RequestError:
            if attempt < retries:
                await asyncio.sleep(0.6 * (2 ** attempt)); attempt += 1; continue
            raise

def _resolve_payload(cfg, target, body, active):
    """Build (base, headers, payload) for a target, forcing stream on."""
    if target == ONLINE:
        base, default_model, headers = _online_target(cfg, active)
    else:
        base, default_model, headers = cfg.local_base_url, cfg.local_model, {}
    payload = dict(body)
    requested = str(body.get("model") or "").strip()
    if target == ONLINE and requested and requested.lower() != "auto":
        payload["model"] = requested
    else:
        payload["model"] = default_model if (target == ONLINE and default_model and default_model.lower() != "auto") else (default_model or requested)
    payload["stream"] = True
    return base, headers, payload


async def _stream_once(cfg, target, body, active, mark):
    """Relay raw SSE bytes from one target; calls mark() as chunks arrive."""
    base, headers, payload = _resolve_payload(cfg, target, body, active)
    async with httpx.AsyncClient(timeout=cfg.request_timeout) as c:
        async with c.stream("POST", base + "/chat/completions", json=payload, headers=headers) as r:
            if r.status_code >= 400:
                await r.aread()
                r.raise_for_status()
            async for chunk in r.aiter_bytes():
                mark()
                yield chunk


async def _relay_stream(cfg, target, body, active):
    """SSE pass-through with online->offline fallback before the first byte."""
    started = {"v": False}
    def mark():
        started["v"] = True
    try:
        async for chunk in _stream_once(cfg, target, body, active, mark):
            yield chunk
        return
    except Exception as exc:
        log.warning("stream call failed (%s)", exc)
    if target == ONLINE and not started["v"]:
        try:
            async for chunk in _stream_once(cfg, OFFLINE, body, active, mark):
                yield chunk
            return
        except Exception as exc2:
            log.warning("offline stream failed (%s)", exc2)
    if not started["v"]:
        err = json.dumps({"error": {"message": "All LLM backends unreachable."}})
        yield ("data: " + err + "\n\n").encode()
        yield b"data: [DONE]\n\n"


async def _relay_serving_stream(cfg, monitor, body, active):
    """SSE pass-through with intelligent active-first failover before the first byte.

    Tries the active provider, then other online providers, then local. If a
    provider fails before streaming any bytes, it is cooled down and the next
    candidate is tried. Once bytes start flowing they are passed straight through.
    """
    tried: list[str] = []
    for _ in range(max(3, len(cfg.providers) + 1)):
        serving = _resolve_serving(cfg, monitor, active)
        sid = serving["id"]
        if sid in tried:
            break
        tried.append(sid)
        started = {"v": False}
        def mark():
            started["v"] = True
        kind = serving["kind"]
        reason = serving.get("reason", "")
        if kind == "cloud":
            log.info("streaming: trying provider %s (%s)", sid, reason)
        try:
            async for chunk in _stream_serving_once(cfg, serving, body, mark, retries=3):
                yield chunk
            monitor.mark_request_ok(sid if kind == "cloud" else None)
            return
        except Exception as exc:
            log.warning("stream from %s failed (%s) - cooling down and failing over", sid, exc)
            if kind == "cloud":
                monitor.mark_request_failure(sid)
            continue
    err = json.dumps({"error": {"message": "All LLM backends unreachable."}})
    yield ("data: " + err + "\n\n").encode()
    yield b"data: [DONE]\n\n"


async def _fetch_models(base, api_key, timeout):
    """Fetch a provider OpenAI-compatible /models list -> [ids]."""
    headers = {"Authorization": "Bearer " + api_key} if api_key else {}
    async with httpx.AsyncClient(timeout=timeout) as c:
        r = await c.get(base + "/models", headers=headers)
        if r.status_code == 200:
            return [m.get("id") for m in (r.json().get("data") or []) if m.get("id")]
    return []



def _mask_key(key):
    if not key:
        return ""
    return "****" + key[-4:] if len(key) > 4 else "****"


def _load_stored_providers(cfg):
    try:
        if cfg.providers_file and os.path.exists(cfg.providers_file):
            with open(cfg.providers_file) as f:
                data = json.load(f)
            if isinstance(data, list):
                return data
    except Exception as exc:
        log.warning("could not read providers store: %s", exc)
    return []


def _save_stored_providers(cfg, provs):
    try:
        with open(cfg.providers_file, "w") as f:
            json.dump(provs, f)
        return True
    except Exception as exc:
        log.warning("could not persist providers: %s", exc)
        return False


def _merge_stored_providers(cfg):
    stored = _load_stored_providers(cfg)
    if not stored:
        return
    by_id = {p["id"]: p for p in cfg.providers}
    for sp in stored:
        pid = sp.get("id")
        if not pid:
            continue
        by_id[pid] = {"id": pid, "label": sp.get("label", pid), "base_url": (sp.get("base_url") or "").rstrip("/"), "api_key": sp.get("api_key", ""), "model": sp.get("model", "auto")}
    cfg.providers = list(by_id.values())


def _stored_upsert(cfg, prov):
    stored = [p for p in _load_stored_providers(cfg) if p.get("id") != prov["id"]]
    stored.append(prov)
    _save_stored_providers(cfg, stored)
    by_id = {p["id"]: p for p in cfg.providers}
    by_id[prov["id"]] = prov
    cfg.providers = list(by_id.values())


def _stored_delete(cfg, pid):
    stored = [p for p in _load_stored_providers(cfg) if p.get("id") != pid]
    _save_stored_providers(cfg, stored)
    cfg.providers = [p for p in cfg.providers if p["id"] != pid]


async def _validate_key(base_url, api_key, timeout):
    headers = {"Authorization": "Bearer " + api_key} if api_key else {}
    try:
        async with httpx.AsyncClient(timeout=timeout) as c:
            r = await c.get(base_url.rstrip("/") + "/models", headers=headers)
            if r.status_code == 200:
                ids = [m.get("id") for m in (r.json().get("data") or []) if m.get("id")]
                return True, ids
            return False, []
    except Exception:
        return False, []


def create_app(cfg=None):
    cfg = cfg or load_config()
    _merge_stored_providers(cfg)
    monitor = ConnectivityMonitor(cfg)
    @asynccontextmanager
    async def lifespan(app):
        app.state.active = _load_active(cfg)
        monitor.start()
        try:
            yield
        finally:
            await monitor.stop()
    app = FastAPI(title="SmartBell LLM Router", lifespan=lifespan)
    app.state.monitor = monitor
    app.state.cfg = cfg
    app.state.active = _load_active(cfg)
    @app.get("/health")
    async def health():
        snap = monitor.snapshot()
        try:
            snap["active_provider"] = app.state.active.get("provider")
            snap["active_model"] = app.state.active.get("model")
        except Exception:
            pass
        return snap
    @app.get("/v1/providers")
    async def providers():
        act = app.state.active.get("provider")
        ids = [p["id"] for p in cfg.providers]
        if act not in ids and ids:
            act = ids[0]
            app.state.active = {"provider": act, "model": "auto"}
        return {"active": act, "active_model": app.state.active.get("model"), "providers": [{"id": p["id"], "label": p["label"], "default_model": p.get("model", "auto"), "base_url": p.get("base_url", ""), "has_key": bool(p.get("api_key")), "key_hint": _mask_key(p.get("api_key", "")), "active": p["id"] == act} for p in cfg.providers]}

    @app.post("/v1/active")
    async def set_active(request: Request):
        body = await request.json()
        pid = str(body.get("provider") or "").strip()
        model = str(body.get("model") or "auto").strip() or "auto"
        ids = [p["id"] for p in cfg.providers]
        if pid and pid not in ids:
            return JSONResponse({"error": "unknown provider", "providers": ids}, status_code=400)
        if not pid:
            pid = app.state.active.get("provider")
        app.state.active = {"provider": pid, "model": model}
        _save_active(cfg, pid, model)
        return {"ok": True, "active": pid, "model": model}

    @app.get("/v1/models")
    async def models(provider: str = ""):
        target_id = provider or app.state.active.get("provider")
        p = _provider_by_id(cfg, target_id)
        ids = []
        if p.get("api_key") or provider:
            try:
                ids = await _fetch_models(p["base_url"], p.get("api_key", ""), cfg.probe_timeout)
            except Exception as exc:
                log.warning("models fetch failed for %s (%s)", target_id, exc)
        data = [{"id": "auto", "object": "model"}]
        for i in ids:
            data.append({"id": i, "object": "model"})
        if not ids:
            data.append({"id": p.get("model", "auto"), "object": "model"})
            data.append({"id": cfg.local_model, "object": "model"})
        return {"object": "list", "provider": target_id, "data": data}
    @app.post("/v1/chat/completions")
    async def chat_completions(request: Request):
        body = await request.json()
        active = app.state.active

        if body.get("stream"):
            sse_headers = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
            return StreamingResponse(_relay_serving_stream(cfg, monitor, body, active), media_type="text/event-stream", headers=sse_headers)

        # Intelligent failover: try the active provider, then every other online
        # provider, then the local model. Each provider that fails on a request is
        # cooled down in the monitor so it is skipped on subsequent attempts.
        tried: list[str] = []
        for _ in range(max(3, len(cfg.providers) + 1)):
            serving = _resolve_serving(cfg, monitor, active)
            sid = serving["id"]
            if sid in tried:
                break
            tried.append(sid)
            if serving["kind"] == "local":
                try:
                    result = await _forward_target(cfg, serving, body)
                    monitor.mark_request_ok(None)
                    return JSONResponse(result)
                except Exception as exc:
                    return JSONResponse({"error": {"message": "Local LLM unreachable."}}, status_code=502)
            log.info("non-stream: trying provider %s (%s)", sid, serving.get("reason", ""))
            try:
                result = await _forward_target(cfg, serving, body, retries=3)
                monitor.mark_request_ok(sid)
                return JSONResponse(result)
            except Exception as exc:
                log.warning("provider %s failed (%s) - cooling down and failing over", sid, exc)
                monitor.mark_request_failure(sid)
                continue
        return JSONResponse({"error": {"message": "All LLM backends unreachable."}}, status_code=502)
    @app.post("/v1/providers")
    async def add_provider(request: Request):
        body = await request.json()
        pid = str(body.get("id") or "").strip().lower().replace(" ", "_")
        base_url = str(body.get("base_url") or "").strip().rstrip("/")
        api_key = str(body.get("api_key") or "").strip()
        label = str(body.get("label") or pid).strip()
        model = str(body.get("model") or "auto").strip() or "auto"
        if not pid or not base_url:
            return JSONResponse({"ok": False, "error": "id and base_url are required"}, status_code=400)
        ok, ids = await _validate_key(base_url, api_key, cfg.probe_timeout)
        if not ok:
            return JSONResponse({"ok": False, "error": "base URL + API key did not authenticate (no 200 from /models)"}, status_code=400)
        prov = {"id": pid, "label": label, "base_url": base_url, "api_key": api_key, "model": model}
        _stored_upsert(cfg, prov)
        monitor.refresh_providers()
        return {"ok": True, "id": pid, "label": label, "models": ids[:50], "key_hint": _mask_key(api_key)}

    @app.patch("/v1/providers/{pid}")
    async def update_provider(pid: str, request: Request):
        body = await request.json()
        cur = _provider_by_id(cfg, pid)
        if not cur or cur.get("id") != pid:
            return JSONResponse({"ok": False, "error": "unknown provider"}, status_code=404)
        base_url = str(body.get("base_url") or cur.get("base_url") or "").strip().rstrip("/")
        api_key = body.get("api_key")
        api_key = cur.get("api_key", "") if api_key in (None, "") else str(api_key).strip()
        label = str(body.get("label") or cur.get("label") or pid).strip()
        model = str(body.get("model") or cur.get("model") or "auto").strip() or "auto"
        ok, ids = await _validate_key(base_url, api_key, cfg.probe_timeout)
        if not ok:
            return JSONResponse({"ok": False, "error": "base URL + API key did not authenticate"}, status_code=400)
        prov = {"id": pid, "label": label, "base_url": base_url, "api_key": api_key, "model": model}
        _stored_upsert(cfg, prov)
        monitor.refresh_providers()
        return {"ok": True, "id": pid, "label": label, "models": ids[:50], "key_hint": _mask_key(api_key)}

    @app.delete("/v1/providers/{pid}")
    async def delete_provider(pid: str):
        if len(cfg.providers) <= 1:
            return JSONResponse({"ok": False, "error": "cannot delete the only provider"}, status_code=400)
        _stored_delete(cfg, pid)
        monitor.refresh_providers()
        if app.state.active.get("provider") == pid and cfg.providers:
            app.state.active = {"provider": cfg.providers[0]["id"], "model": "auto"}
            _save_active(cfg, cfg.providers[0]["id"], "auto")
        return {"ok": True, "deleted": pid}


    return app



def target_base_and_model(cfg, target):
    """Back-compat: (base, model, headers) for a target using the active provider."""
    if target == ONLINE:
        return _online_target(cfg, _load_active(cfg))
    return cfg.local_base_url, cfg.local_model, {}


app = create_app()
