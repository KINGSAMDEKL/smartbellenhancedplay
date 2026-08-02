#!/usr/bin/env bash
#
# SmartBell — one-command development deployment (Linux / macOS).
#
#     ./deploy.sh
#
# Sets up the Python backend, builds the React SPA, provisions the offline local
# LLM, and serves the whole app at
#     http://localhost:8000/app
#
# Idempotent: safe to re-run. Override the port with:  PORT=9000 ./deploy.sh
#
# The first run builds llama.cpp and downloads a ~2 GB GGUF so the assistant
# still works with no internet. Skip it with:  SKIP_LOCAL_LLM=1 ./deploy.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

PORT="${PORT:-8000}"
PY="${PYTHON:-python3}"

echo "==> SmartBell dev deploy  (root: $ROOT)"

# ── Prerequisites ───────────────────────────────────────────────
command -v "$PY" >/dev/null 2>&1 || {
  echo "ERROR: python3 not found. Install Python 3.10+ (https://python.org)."; exit 1;
}
command -v npm >/dev/null 2>&1 || {
  echo "ERROR: Node.js/npm not found. Install Node.js 18+ (https://nodejs.org)."; exit 1;
}

# ── 1. Python virtualenv + backend dependencies ─────────────────
if [ ! -d .venv ]; then
  echo "==> Creating virtualenv (.venv)"
  "$PY" -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate
python -m pip install --upgrade pip >/dev/null
echo "==> Installing backend dependencies"
pip install -r backend/requirements.txt

# ── 2. Environment file (never overwrite an existing one) ───────
if [ ! -f backend/.env ]; then
  cp backend/.env.example backend/.env
  echo "==> Created backend/.env from the example"
fi
if grep -q "change-me-in-production" backend/.env 2>/dev/null; then
  KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
  python - "$KEY" <<'PY'
import re, sys, pathlib
p = pathlib.Path("backend/.env")
p.write_text(re.sub(r'^SECRET_KEY=.*$', f'SECRET_KEY={sys.argv[1]}',
                    p.read_text(), flags=re.M))
PY
  echo "==> Generated a strong SECRET_KEY in backend/.env"
fi

# ── 2b. Harden secret file permissions (owner read/write only) ─
chmod 600 backend/.env 2>/dev/null || true
[ -f scripts/router.env ] && chmod 600 scripts/router.env || true
[ -f src/llm_router/providers.json ] && chmod 600 src/llm_router/providers.json || true

# ── 3. Build the React SPA (served by the backend at /app) ──────
echo "==> Building the React SPA (frontend/)"
( cd frontend && npm install && npm run build )

# ── 4. Database migrations (if Alembic is present) ──────────────
# On the base setup the app auto-creates the schema on startup; if the Alembic
# migrations directory exists we apply it explicitly instead.
if [ -d backend/migrations ]; then
  echo "==> Applying database migrations (alembic upgrade head)"
  ( cd backend && alembic upgrade head )
fi

# ── 5. Provision the offline local LLM (llama.cpp + Qwen2.5-3B) ─
# Default-on so an internet outage degrades to a local answer instead of a 502.
# The first run builds llama.cpp and downloads ~2 GB; later runs reuse both.
# A failure here must not take the app down — it just means cloud-only.
if [ "${SKIP_LOCAL_LLM:-0}" = "1" ]; then
  echo "==> Skipping the offline model (SKIP_LOCAL_LLM=1) — cloud-only."
else
  bash scripts/install_offline_model.sh || {
    echo "WARNING: offline model provisioning failed — continuing cloud-only."
    echo "         Re-run later with: bash scripts/install_offline_model.sh"
  }
fi

# ── 6. Start the LLM router (keyless-capable) ───────────────────
# The router boots even with no provider key: add your LLM provider + key at
# runtime in the WebUI (Admin → LLM). If scripts/router.env exists its values
# are used as the default provider; otherwise the router starts keyless.
ROUTER_PORT="${ROUTER_PORT:-4000}"
ROUTER_LOG="${ROUTER_LOG:-/tmp/smartbell-router.log}"
if [ -f scripts/router.env ]; then
  set -a
  # shellcheck disable=SC1091
  source scripts/router.env
  set +a
fi
echo "==> Starting LLM router on :${ROUTER_PORT}  (add providers/keys in Admin → LLM)"
PYTHONPATH=src ROUTER_PORT="$ROUTER_PORT" python -m llm_router > "$ROUTER_LOG" 2>&1 &
ROUTER_PID=$!
LOCAL_LLM_PID=""
cleanup() {
  kill "$ROUTER_PID" 2>/dev/null || true
  [ -n "$LOCAL_LLM_PID" ] && kill "$LOCAL_LLM_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM
sleep 1

# ── 7. Start the local model (background) if it is provisioned ──
# systemd owns this on the Pi; on a dev box (and on macOS, which has no systemd)
# deploy.sh runs it alongside the router.
LOCAL_PORT="${LOCAL_PORT:-8080}"
LOCAL_LLM_LOG="${LOCAL_LLM_LOG:-/tmp/smartbell-local-llm.log}"
if bash scripts/run_local_llm.sh --check 2>/dev/null; then
  echo "==> Starting local LLM on :${LOCAL_PORT}  (offline fallback)"
  LOCAL_PORT="$LOCAL_PORT" bash scripts/run_local_llm.sh > "$LOCAL_LLM_LOG" 2>&1 &
  LOCAL_LLM_PID=$!
else
  echo "==> No local model provisioned — the router will be cloud-only."
fi

# ── 8. Run the backend (foreground) ─────────────────────────────
echo ""
echo "==> SmartBell is starting on:  http://localhost:${PORT}/app"
echo "    Default demo login: admin / smartbell123   (Ctrl+C to stop)"
echo "    LLM router log:     ${ROUTER_LOG}"
if [ -n "$LOCAL_LLM_PID" ]; then
  echo "    Local LLM log:      ${LOCAL_LLM_LOG}"
fi
echo "    Configure in the WebUI: LLM provider keys (Admin → LLM),"
echo "    Telegram bot token + proxy/relay (Admin → Messaging)."
echo ""
cd backend
uvicorn app.main:app --host 0.0.0.0 --port "$PORT"
