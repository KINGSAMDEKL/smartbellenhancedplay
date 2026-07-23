#!/usr/bin/env bash
# Run the SmartBell Telegram long-poll loop STANDALONE (independent of the web
# backend), streaming logs to the console so you can watch it live:
#
#     bash scripts/run_telegram_poll.sh
#
# The bot token is read from backend/.env (TELEGRAM_BOT_TOKEN) or the database
# (Admin > Messaging). Only ONE poller may run per bot token, so if the web
# backend is also polling, set TELEGRAM_POLL_IN_PROCESS=false for it first
# (the systemd backend unit already does this).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$HERE"

source .venv/bin/activate
cd backend
echo "==> Starting Telegram poller (Ctrl+C to stop)…"
exec python -m app.telegram_poller
