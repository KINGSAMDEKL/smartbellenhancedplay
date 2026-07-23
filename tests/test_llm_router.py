"""Tests for the connectivity-aware LLM router (simulate / mocked upstream)."""
from __future__ import annotations

import asyncio

import httpx
import pytest

from llm_router.config import RouterConfig
from llm_router.monitor import ConnectivityMonitor, ONLINE, OFFLINE
from llm_router.router import _forward, target_base_and_model, create_app


def _cfg(**over) -> RouterConfig:
    base = dict(
        groq_base_url="https://provider.example/v1",
        groq_api_key="test-key",
        groq_model="gpt-5.5",
        local_base_url="http://localhost:8080/v1",
        local_model="qwen2.5-3b",
        probe_interval=10.0,
        probe_timeout=5.0,
        fail_threshold=2,
        ok_threshold=2,
        request_timeout=30.0,
        keep_warm=False,
        host="127.0.0.1",
        port=4000,
    )
    base.update(over)
    return RouterConfig(**base)


# ── Hysteresis state machine (pure, no network) ─────────────────
def test_monitor_starts_online_when_key_configured():
    m = ConnectivityMonitor(_cfg())
    assert m.state == ONLINE and m.online is True


def test_monitor_starts_offline_without_key():
    m = ConnectivityMonitor(_cfg(groq_api_key=""))
    assert m.state == OFFLINE and m.online is False


def test_monitor_flips_offline_only_after_fail_threshold():
    m = ConnectivityMonitor(_cfg())          # fail_threshold=2
    m._apply(False)
    assert m.state == ONLINE                 # one failure is not enough
    m._apply(False)
    assert m.state == OFFLINE                 # second consecutive failure flips


def test_monitor_flips_online_only_after_ok_threshold():
    m = ConnectivityMonitor(_cfg(groq_api_key="k"))
    m.state = OFFLINE
    m._apply(True)
    assert m.state == OFFLINE                 # one success is not enough
    m._apply(True)
    assert m.state == ONLINE                  # second consecutive success flips


def test_monitor_success_resets_fail_streak():
    m = ConnectivityMonitor(_cfg())
    m._apply(False)
    m._apply(True)                            # resets the fail streak
    m._apply(False)
    assert m.state == ONLINE                  # not 2 consecutive failures


# ── target resolution + model pass-through (mocked upstream) ────
def test_target_base_and_model():
    cfg = _cfg()
    base, model, headers = target_base_and_model(cfg, ONLINE)
    assert base == cfg.groq_base_url and model == cfg.groq_model
    assert headers["Authorization"] == "Bearer test-key"
    base, model, headers = target_base_and_model(cfg, OFFLINE)
    assert base == cfg.local_base_url and model == cfg.local_model and headers == {}


class _FakeResp:
    status_code = 200
    def raise_for_status(self): pass
    def json(self): return {"choices": [{"message": {"content": "ok"}}], "model": "x"}


def _run_forward(cfg, target, body, monkeypatch):
    captured = {}

    async def _fake_post(self, url, json=None, headers=None, **kw):
        captured["payload"] = json
        captured["url"] = url
        return _FakeResp()

    monkeypatch.setattr(httpx.AsyncClient, "post", _fake_post)
    asyncio.run(_forward(cfg, target, body))
    return captured


def test_forward_online_auto_uses_configured_model(monkeypatch):
    cap = _run_forward(_cfg(), ONLINE, {"model": "auto", "messages": []}, monkeypatch)
    assert cap["payload"]["model"] == "gpt-5.5"


def test_forward_online_explicit_model_passthrough(monkeypatch):
    cap = _run_forward(_cfg(), ONLINE, {"model": "gpt-5.4", "messages": []}, monkeypatch)
    assert cap["payload"]["model"] == "gpt-5.4"


def test_forward_offline_uses_local_model(monkeypatch):
    cap = _run_forward(_cfg(), OFFLINE, {"model": "gpt-5.4", "messages": []}, monkeypatch)
    assert cap["payload"]["model"] == "qwen2.5-3b"


# ── /v1/models static fallback when offline (no upstream call) ──
def test_models_endpoint_offline_returns_static_list():
    from fastapi.testclient import TestClient

    app = create_app(_cfg(groq_api_key=""))   # no key → OFFLINE, no upstream proxy
    with TestClient(app) as client:
        r = client.get("/v1/models")
        assert r.status_code == 200
        ids = [m["id"] for m in r.json()["data"]]
    assert "auto" in ids
    assert "gpt-5.5" in ids          # configured groq_model
    assert "qwen2.5-3b" in ids       # local_model


def _multi_cfg(state_file=""):
    from llm_router.router import _provider_by_id # noqa
    provs = [
        {"id": "freemodel", "label": "FreeModel", "base_url": "https://a.example/v1", "api_key": "kA", "model": "gpt-5.5"},
        {"id": "prov2", "label": "Provider 2", "base_url": "https://b.example/v1", "api_key": "kB", "model": "model-b"},
    ]
    return _cfg(providers=provs, state_file=state_file)


def test_provider_by_id_selects_and_falls_back():
    from llm_router.router import _provider_by_id
    cfg = _multi_cfg()
    assert _provider_by_id(cfg, "prov2")["base_url"] == "https://b.example/v1"
    assert _provider_by_id(cfg, "nope")["id"] == "freemodel"


def test_online_target_uses_active_provider():
    from llm_router.router import _online_target
    cfg = _multi_cfg()
    base, model, headers = _online_target(cfg, {"provider": "prov2", "model": "auto"})
    assert base == "https://b.example/v1"
    assert model == "model-b" # auto falls back to the provider default
    assert headers["Authorization"] == "Bearer kB"
    base2, model2, _ = _online_target(cfg, {"provider": "prov2", "model": "gpt-5.4"})
    assert model2 == "gpt-5.4" # explicit model wins


def test_save_load_active_roundtrip(tmp_path):
    from llm_router.router import _save_active, _load_active
    sf = str(tmp_path / "active.json")
    cfg = _multi_cfg(state_file=sf)
    _save_active(cfg, "prov2", "gpt-5.4")
    got = _load_active(cfg)
    assert got == {"provider": "prov2", "model": "gpt-5.4"}




# SSE streaming pass-through (mocked upstream)
class _FakeStreamResp:
    def __init__(self, chunks, status_code=200):
        self._chunks = chunks; self.status_code = status_code; self.request = None
    async def aread(self):
        return b"".join(self._chunks)
    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError("err", request=None, response=self)
    async def aiter_bytes(self):
        for c in self._chunks:
            yield c
class _FakeStreamCtx:
    def __init__(self, resp):
        self._resp = resp
    async def __aenter__(self):
        return self._resp
    async def __aexit__(self, *a):
        return False
def _patch_stream(monkeypatch, behavior):
    def _stream(self, method, url, json=None, headers=None, **kw):
        status, chunks = behavior(url)
        return _FakeStreamCtx(_FakeStreamResp(chunks, status))
    monkeypatch.setattr(httpx.AsyncClient, "stream", _stream)
def _collect(agen):
    async def run():
        return [c async for c in agen]
    return asyncio.run(run())
def test_relay_stream_online_relays_chunks(monkeypatch):
    from llm_router.router import _relay_stream
    chunks = [b"data: hello\n\n", b"data: [DONE]\n\n"]
    _patch_stream(monkeypatch, lambda url: (200, chunks))
    out = _collect(_relay_stream(_cfg(), ONLINE, {"model": "auto", "stream": True, "messages": []}, {}))
    assert b"".join(out) == b"".join(chunks)
def test_relay_stream_falls_back_to_offline(monkeypatch):
    from llm_router.router import _relay_stream
    good = [b"data: local\n\n"]
    def behavior(url):
        return (502, [b""]) if url.startswith("https://provider.example") else (200, good)
    _patch_stream(monkeypatch, behavior)
    out = _collect(_relay_stream(_cfg(), ONLINE, {"stream": True, "messages": []}, {}))
    assert b"".join(out) == b"".join(good)
def test_relay_stream_all_down_emits_error_event(monkeypatch):
    from llm_router.router import _relay_stream
    _patch_stream(monkeypatch, lambda url: (503, [b""]))
    out = b"".join(_collect(_relay_stream(_cfg(), ONLINE, {"stream": True, "messages": []}, {})))
    assert b"All LLM backends unreachable" in out and b"[DONE]" in out
def test_resolve_payload_forces_stream_true():
    from llm_router.router import _resolve_payload
    _, _, payload = _resolve_payload(_cfg(), ONLINE, {"model": "auto", "messages": []}, {})
    assert payload["stream"] is True and payload["model"] == "gpt-5.5"
