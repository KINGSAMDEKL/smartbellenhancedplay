#!/usr/bin/env bash
#
# One-command deploy of the SmartBell Telegram Bot API relay as a Cloudflare
# Worker (bypasses networks that DPI-block api.telegram.org).
#
#     bash scripts/deploy_tg_worker.sh [worker-name]
#
# Requires Node.js/npm. Uses `wrangler` (installed on demand via npx). On first
# run it opens a browser to authorize YOUR Cloudflare account — deploy it on
# your own account because the Worker sees your bot token in transit.
#
# After it prints the https://<name>.<subdomain>.workers.dev URL:
#   1. Set it in the app:  Admin > Messaging > "Telegram API base" (clear the proxy field)
#      or in backend/.env:  TELEGRAM_API_BASE=https://<name>.<subdomain>.workers.dev
#   2. Restart the poller:  sudo systemctl restart smartbell-telegram
#                           (dev: re-run  bash scripts/run_telegram_poll.sh)
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$HERE"

WORKER_NAME="${1:-smartbell-tg}"
WORKER_SRC="scripts/tg_worker.js"
COMPAT_DATE="$(date +%Y-%m-%d)"

command -v npx >/dev/null 2>&1 || {
  echo "ERROR: Node.js/npm not found. Install Node.js 18+ (https://nodejs.org)."; exit 1;
}
[ -f "$WORKER_SRC" ] || { echo "ERROR: $WORKER_SRC not found."; exit 1; }

echo "==> Deploying Cloudflare Worker '$WORKER_NAME' from $WORKER_SRC"
echo "    (a browser window may open to authorize your Cloudflare account)"
echo ""

# --name/--compatibility-date let us deploy a single-file Worker without a
# wrangler.toml. npx fetches wrangler on demand if it isn't installed.
npx --yes wrangler deploy "$WORKER_SRC" \
  --name "$WORKER_NAME" \
  --compatibility-date "$COMPAT_DATE"

echo ""
echo "==> Done. Copy the workers.dev URL printed above, then:"
echo "    - Admin > Messaging > Telegram API base = that URL  (clear the proxy field), or"
echo "      backend/.env:  TELEGRAM_API_BASE=https://<name>.<subdomain>.workers.dev"
echo "    - Restart the poller:  sudo systemctl restart smartbell-telegram"
echo ""
echo "    Verify:  curl \"https://<name>.<subdomain>.workers.dev/bot<TOKEN>/getMe\""
