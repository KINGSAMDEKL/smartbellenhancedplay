#!/bin/sh
# SmartBell container entrypoint: start the keyless LLM router in the background,
# then run the backend (which serves the API + SPA) in the foreground.
# Add your LLM provider + key at runtime in the WebUI (Admin -> LLM); configure
# Telegram (token/proxy/relay) in Admin -> Messaging. Nothing to bake into the image.
set -e

PORT="${PORT:-8000}"
ROUTER_PORT="${ROUTER_PORT:-4000}"

echo "==> Starting LLM router on :${ROUTER_PORT} (add providers/keys in Admin -> LLM)"
( cd /srv && PYTHONPATH=/srv/src ROUTER_PORT="${ROUTER_PORT}" python -m llm_router \
    > /tmp/smartbell-router.log 2>&1 ) &
ROUTER_PID=$!

# Best-effort cleanup if we receive a stop signal before exec.
trap 'kill "${ROUTER_PID}" 2>/dev/null || true' TERM INT

# give the router a moment to bind
sleep 1

echo "==> Starting backend on :${PORT}  (UI at http://localhost:${PORT}/app)"
cd /srv/backend
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT}"
