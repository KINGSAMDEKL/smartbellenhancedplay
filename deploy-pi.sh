#!/usr/bin/env bash
#
# SmartBell — one-command Raspberry Pi 5 deployment.
#
#     bash deploy-pi.sh
#
# This is the single entry point for a full appliance install:
#   1. installs Node.js (if missing) and builds the React SPA so the backend
#      serves the modern UI at /app,
#   2. runs the appliance installer (scripts/install.sh) which configures the
#      Pi (SPI display + I2S bell overlays), installs system + Python deps,
#      generates a SECRET_KEY, seeds the database, and installs + enables +
#      starts EVERY systemd service so they auto-start on boot and restart on
#      crash: backend, LLM router, Telegram poller, bell player, display,
#      emergency button, and status LED.
#
# Idempotent: safe to re-run. After it finishes, configure the rest in the WebUI
# at http://<pi-ip>:8000/app — LLM provider key (Admin → LLM) and Telegram
# token/proxy/relay (Admin → Messaging). See INSTALL.md for the full walkthrough.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

echo "==> SmartBell Raspberry Pi deploy  (root: $ROOT)"

# ── 1. Node.js (needed once, to build the SPA) ──────────────────
if ! command -v npm >/dev/null 2>&1; then
  echo "==> Installing Node.js + npm (apt)"
  sudo apt-get update
  sudo apt-get install -y nodejs npm
fi

NODE_MAJOR="$(node -p 'process.versions.node.split(".")[0]' 2>/dev/null || echo 0)"
if [ "${NODE_MAJOR:-0}" -lt 18 ]; then
  echo "WARNING: Node.js ${NODE_MAJOR}.x detected; the SPA build needs Node 18+."
  echo "         If the build fails, install a newer Node from https://nodejs.org"
fi

# ── 2. Build the React SPA (backend serves it at /app) ──────────
echo "==> Building the React SPA (frontend/)"
( cd frontend && npm install && npm run build )

# ── 3. Full appliance install (system deps, venv, seed, services) ─
echo "==> Running the appliance installer (scripts/install.sh)"
exec bash scripts/install.sh
