#!/usr/bin/env bash
# SmartBell one-shot updater: pull latest code and bring EVERY service up.
# Idempotent and safe to re-run. Run from anywhere: bash scripts/update.sh
set -euo pipefail
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_DIR"
CORE_UNITS=(smartbell-llm-router smartbell-backend smartbell-bell smartbell-display smartbell-emergency smartbell-led)
echo "==> SmartBell updater"
echo "repo: $REPO_DIR"
echo "branch: $(git rev-parse --abbrev-ref HEAD)"
OLD="$(git rev-parse HEAD)"
echo "==> Pulling latest changes"
git pull --ff-only
NEW="$(git rev-parse HEAD)"
CHANGED="$(git diff --name-only "$OLD" "$NEW" 2>/dev/null || true)"
if [ "$OLD" != "$NEW" ]; then
echo "==> Updated $OLD -> $NEW"
if echo "$CHANGED" | grep -qE "requirements.*\.txt"; then
echo "==> requirements changed -> updating Python deps"
"$REPO_DIR/.venv/bin/pip" install -r "$REPO_DIR/backend/requirements.txt" || true
fi
if echo "$CHANGED" | grep -q "^systemd/"; then
echo "==> systemd units changed -> daemon-reload"
sudo systemctl daemon-reload || true
fi
else
echo "==> Already up to date ($NEW)"
fi
sudo systemctl enable "${CORE_UNITS[@]}" >/dev/null 2>&1 || true
if [ "$OLD" != "$NEW" ]; then
echo "==> Restarting all services"
sudo systemctl restart "${CORE_UNITS[@]}" || true
else
echo "==> Ensuring all services are running"
for u in "${CORE_UNITS[@]}"; do
if ! systemctl is-active --quiet "$u"; then
echo "starting $u (was not active)"
sudo systemctl start "$u" || true
fi
done
fi
sleep 3
echo "==> Service status:"
for u in "${CORE_UNITS[@]}"; do
echo "- $u: $(systemctl is-active "$u" 2>/dev/null || true)"
done
echo "==> Health checks"
RH="$(curl -fsS --max-time 8 http://localhost:4000/health 2>/dev/null || true)"
if echo "$RH" | grep -q "\"mode\":\"online\""; then
echo "- router :4000 ONLINE"
elif echo "$RH" | grep -q "\"mode\""; then
echo "- router :4000 up but OFFLINE mode (check network / freemodel key in scripts/router.env)"
else
echo "- router :4000 FAIL (journalctl -u smartbell-llm-router -n 40)"
fi
curl -fsS --max-time 8 http://localhost:8000/healthz >/dev/null 2>&1 && echo "- backend :8000 OK" || echo "- backend :8000 FAIL (journalctl -u smartbell-backend -n 40)"
echo ""
echo "==> Done. Secrets and Telegram config untouched (.env / router.env are gitignored)."
