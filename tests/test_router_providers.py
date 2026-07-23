"""Router provider CRUD + API-key validation (mocked upstream, no network)."""
from __future__ import annotations
import os
from fastapi.testclient import TestClient
import llm_router.router as R


def _app(monkeypatch, tmp_path):
    cfg = R.load_config()
    cfg.providers_file = os.path.join(str(tmp_path), "providers.json")
    cfg.state_file = os.path.join(str(tmp_path), "active.json")
    async def fake_validate(base, key, timeout):
        return (key == "goodkey"), ["m1", "m2"]
    monkeypatch.setattr(R, "_validate_key", fake_validate)
    return TestClient(R.create_app(cfg))


def test_add_provider_bad_key_rejected(monkeypatch, tmp_path):
    c = _app(monkeypatch, tmp_path)
    r = c.post("/v1/providers", json={"id": "openai", "base_url": "https://x/v1", "api_key": "bad"})
    assert r.status_code == 400 and r.json()["ok"] is False


def test_add_provider_good_key_persists_and_masks(monkeypatch, tmp_path):
    c = _app(monkeypatch, tmp_path)
    r = c.post("/v1/providers", json={"id": "openai", "label": "OpenAI", "base_url": "https://x/v1", "api_key": "goodkey"})
    assert r.status_code == 200 and r.json()["ok"] is True
    assert r.json()["key_hint"].startswith("****")
    prov = [p for p in c.get("/v1/providers").json()["providers"] if p["id"] == "openai"][0]
    assert prov["has_key"] is True
    assert "api_key" not in prov
    assert prov["key_hint"].startswith("****")


def test_update_and_delete_provider(monkeypatch, tmp_path):
    c = _app(monkeypatch, tmp_path)
    c.post("/v1/providers", json={"id": "openai", "base_url": "https://x/v1", "api_key": "goodkey"})
    r = c.patch("/v1/providers/openai", json={"model": "gpt-4o", "api_key": "goodkey"})
    assert r.status_code == 200 and r.json()["ok"] is True
    d = c.delete("/v1/providers/openai")
    assert d.status_code == 200 and d.json()["ok"] is True
    assert all(p["id"] != "openai" for p in c.get("/v1/providers").json()["providers"])

