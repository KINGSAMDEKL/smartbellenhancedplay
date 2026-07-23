"""Connectivity-aware LLM router configuration (multi-provider)."""
from __future__ import annotations
import os
from dataclasses import dataclass, field
@dataclass
class RouterConfig:
    groq_base_url: str
    groq_api_key: str
    groq_model: str
    local_base_url: str
    local_model: str
    probe_interval: float
    probe_timeout: float
    fail_threshold: int
    ok_threshold: int
    request_timeout: float
    keep_warm: bool
    host: str
    port: int
    providers: list = field(default_factory=list)
    state_file: str = ""
    providers_file: str = ""
    provider_cooldown_seconds: float = 45.0
def _load_providers(groq_base_url, groq_api_key, groq_model):
    """Provider 1 = the primary (GROQ_* env). Providers 2..6 from PROVIDERn_* env."""
    provs = [{"id": "freemodel", "label": os.environ.get("PROVIDER1_LABEL", "FreeModel"), "base_url": groq_base_url, "api_key": groq_api_key, "model": groq_model}]
    for n in range(2, 7):
        base = os.environ.get("PROVIDER" + str(n) + "_BASE_URL", "").rstrip("/")
        if not base:
            continue
        provs.append({
            "id": os.environ.get("PROVIDER" + str(n) + "_ID", "provider" + str(n)),
            "label": os.environ.get("PROVIDER" + str(n) + "_LABEL", "Provider " + str(n)),
            "base_url": base,
            "api_key": os.environ.get("PROVIDER" + str(n) + "_API_KEY", ""),
            "model": os.environ.get("PROVIDER" + str(n) + "_MODEL", "auto"),
        })
    return provs
def load_config() -> RouterConfig:
    groq_base_url = os.environ.get("GROQ_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/")
    groq_api_key = os.environ.get("GROQ_API_KEY", "")
    groq_model = os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile")
    return RouterConfig(
        groq_base_url=groq_base_url,
        groq_api_key=groq_api_key,
        groq_model=groq_model,
        local_base_url=os.environ.get("LOCAL_BASE_URL", "http://localhost:8080/v1").rstrip("/"),
        local_model=os.environ.get("LOCAL_MODEL", "qwen2.5-3b"),
        probe_interval=float(os.environ.get("PROBE_INTERVAL", "10")),
        probe_timeout=float(os.environ.get("PROBE_TIMEOUT", "15")),
        fail_threshold=int(os.environ.get("FAIL_THRESHOLD", "2")),
        ok_threshold=int(os.environ.get("OK_THRESHOLD", "2")),
        request_timeout=float(os.environ.get("ROUTER_REQUEST_TIMEOUT", "900")),
        keep_warm=os.environ.get("KEEP_WARM", "true").lower() in ("1", "true", "yes"),
        # Bind to loopback by default: the router holds the LLM API key and has
        # unauthenticated provider-management endpoints, so it must NOT be
        # reachable from the LAN. The backend talks to it on localhost:4000.
        # Only set ROUTER_HOST=0.0.0.0 if you deliberately firewall the port.
        host=os.environ.get("ROUTER_HOST", "127.0.0.1"),
        port=int(os.environ.get("ROUTER_PORT", "4000")),
        providers=_load_providers(groq_base_url, groq_api_key, groq_model),
        provider_cooldown_seconds=float(os.environ.get("PROVIDER_COOLDOWN_SECONDS", "45")),
        state_file=os.environ.get("ROUTER_STATE_FILE", os.path.join(os.path.dirname(__file__), "active_provider.json")),
        providers_file=os.environ.get("ROUTER_PROVIDERS_FILE", os.path.join(os.path.dirname(__file__), "providers.json")),
    )

