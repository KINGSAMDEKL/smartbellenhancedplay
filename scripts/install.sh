#!/usr/bin/env bash
#
# One-shot installer for the WHOLE SmartBell appliance on a Raspberry Pi 5
# (Raspberry Pi OS Bookworm, 64-bit). Run from the repository root:
#
#     bash scripts/install.sh
#
# It is idempotent — safe to re-run. It:
# 0. sets the OS timezone to Africa/Dar_es_Salaam (+ NTP time sync)
#   1. enables SPI (2.8" ILI9341 panel) and the I2S audio overlay (MAX98357A bell)
#   2. installs system packages (audio players, Pillow + lgpio build deps)
#   3. creates the .venv and installs Python deps (backend + Pi edge)
#   4. seeds the two .env files if missing (root display .env + backend/.env)
#   5. installs + enables the systemd units, auto-substituting THIS repo path
#      and the current user, so everything starts on boot.
#   6. provisions the OFFLINE local LLM (builds llama.cpp, downloads the
#      Qwen2.5-3B GGUF, enables smartbell-llama-local) so the assistant keeps
#      answering with no internet. Skip with SKIP_LOCAL_LLM=1.
#
# It seeds the DB, auto-generates SECRET_KEY, and STARTS every service. The only
# manual step left is the LLM key (a secret) in scripts/router.env.
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUN_USER="${SUDO_USER:-$(whoami)}"
cd "$REPO_DIR"

echo "==> SmartBell Pi-5 installer"
echo "    repo: $REPO_DIR"
echo "    user: $RUN_USER"

# -- 0. System timezone (Tanzania) -------------------------------------------
# The bell scheduler pins its cron triggers to Africa/Dar_es_Salaam, but naive
# datetime.now() calls read the OS clock. A fresh Pi defaults to UTC (3h behind),
# so set the OS timezone + enable NTP so wall-clock time matches the schedule.
if command -v timedatectl >/dev/null 2>&1; then
 echo "==> Setting timezone to Africa/Dar_es_Salaam + enabling NTP"
 sudo timedatectl set-timezone Africa/Dar_es_Salaam || true
 sudo timedatectl set-ntp true || true
fi

# Resolve the boot config (Bookworm = /boot/firmware/config.txt; older = /boot/config.txt)
BOOT_CFG="/boot/firmware/config.txt"
[ -f "$BOOT_CFG" ] || BOOT_CFG="/boot/config.txt"

# ── 1. Boot config: SPI (display) + I2S (MAX98357A bell) ─────────────────────
# Append each line only if it isn't already present (idempotent).
append_cfg() {  # $1 = exact line, $2 = grep pattern to test presence
  local line="$1" pat="$2"
  if [ -f "$BOOT_CFG" ] && ! grep -qE "$pat" "$BOOT_CFG"; then
    echo "    + $line  (→ $BOOT_CFG)"
    echo "$line" | sudo tee -a "$BOOT_CFG" >/dev/null
    BOOT_CHANGED=1
  fi
}

BOOT_CHANGED=0
if [ -f "$BOOT_CFG" ]; then
  echo "==> Configuring $BOOT_CFG (SPI display + I2S bell)"
  # ILI9341 CS sits on CE0/GPIO8; free it from the kernel SPI driver so the panel driver can own it (Pi 5 white-screen fix).
  append_cfg "dtoverlay=spi0-1cs,cs0_pin=6" '^\s*dtoverlay=spi0-1cs'
  append_cfg "dtparam=spi=on"            '^\s*dtparam=spi=on'
  # MAX98357A is a generic I2S DAC → the hifiberry-dac overlay drives it.
  append_cfg "dtoverlay=hifiberry-dac"   '^\s*dtoverlay=hifiberry-dac'
  # Free the I2S pins (GPIO18/19/21): disable the on-board (PWM) audio that
  # would otherwise claim GPIO18. The bell uses I2S, not the headphone jack.
  if grep -qE '^\s*dtparam=audio=on' "$BOOT_CFG"; then
    echo "    ~ disabling on-board audio (frees GPIO18 for the I2S bell)"
    sudo sed -i 's/^\s*dtparam=audio=on/dtparam=audio=off/' "$BOOT_CFG"; BOOT_CHANGED=1
  else
    append_cfg "dtparam=audio=off"       '^\s*dtparam=audio=off'
  fi
else
  echo "==> WARNING: no $BOOT_CFG found — not a Pi? Skipping SPI/I2S overlay setup."
fi

# ── 2. System packages ───────────────────────────────────────────────────────
echo "==> Installing system packages (audio + Pillow/lgpio build deps)"
sudo apt-get update
sudo apt-get install -y \
  python3-venv python3-full python3-dev python3-pip \
 build-essential swig \
  libjpeg-dev zlib1g-dev libfreetype6-dev libopenjp2-7 \
  liblgpio-dev \
  alsa-utils mpg123 sox || true
# alsa-utils → aplay (WAV bell), mpg123 → MP3 bell, sox → synth fallback tone.

# ── 3. Python virtualenv + dependencies ──────────────────────────────────────
 rm -rf .venv
 python3 -m venv .venv
 # Ensure the venv has its own pip (some Debian/RPi images build venvs without it)
 # and ALWAYS call the venv interpreter explicitly, so the system (PEP 668
 # externally-managed) pip is never used.
 .venv/bin/python -m ensurepip --upgrade 2>/dev/null || true
 .venv/bin/python -m pip install --upgrade pip
 # Backend + edge (router/display/bell) deps, plus the Pi GPIO stack.
 .venv/bin/python -m pip install -r requirements.txt -r requirements-router.txt -r requirements-pi.txt
 [ -f backend/requirements.txt ] && .venv/bin/python -m pip install -r backend/requirements.txt || true
 
# (removed: stray system-pip line — the venv pip above already installs backend deps)

# ── 4. Seed config files (never overwrite existing) ──────────────────────────
echo "==> Seeding .env files (edit the secrets afterwards)"
[ -f .env ]          || { cp .env.example .env;                 echo "    created .env (set SBD_CLASS per screen)"; }
[ -f backend/.env ]  || { cp backend/.env.example backend/.env; echo "    created backend/.env (set SECRET_KEY!)"; }

# Auto-generate a strong SECRET_KEY if the example placeholder is still there,
# so a fresh install is secure with zero manual steps.
if grep -q "change-me-in-production" backend/.env 2>/dev/null; then
 NEWKEY="$(.venv/bin/python -c "import secrets; print(secrets.token_urlsafe(48))")"
 sed -i "s|^SECRET_KEY=.*|SECRET_KEY=${NEWKEY}|" backend/.env
 echo " generated a random SECRET_KEY in backend/.env"
fi

[ -f scripts/router.env ] || {
  cat > scripts/router.env <<'EOF'
# LLM router provider config. Plain KEY=value so BOTH run_router.sh (set -a) and
# systemd EnvironmentFile= can read it. NEVER commit real keys (gitignored).
GROQ_BASE_URL=https://api.freemodel.dev/v1
GROQ_API_KEY=REPLACE_WITH_YOUR_KEY
GROQ_MODEL=gpt-5.5
LOCAL_BASE_URL=http://localhost:8080/v1
LOCAL_MODEL=qwen2.5-3b
ROUTER_PORT=4000
EOF
  echo "    created scripts/router.env (set GROQ_API_KEY!)"
}

# Harden secret file permissions (owner read/write only).
echo "==> Locking down secret file permissions (chmod 600)"
chmod 600 backend/.env scripts/router.env .env 2>/dev/null || true
[ -f src/llm_router/providers.json ] && chmod 600 src/llm_router/providers.json || true

# ── 5. systemd units (auto-substitute this repo path + user) ─────────────────
echo "==> Installing systemd units (paths → $REPO_DIR, user → $RUN_USER)"
install_unit() {  # $1 = unit filename
  local unit="$1"
  sed -e "s#/home/pi/smartbell-pi#$REPO_DIR#g" \
      -e "s#/home/pi/llama.cpp#/home/$RUN_USER/llama.cpp#g" \
      -e "s#^User=pi#User=$RUN_USER#g" \
      "systemd/$unit" | sudo tee "/etc/systemd/system/$unit" >/dev/null
}

CORE_UNITS=(
  smartbell-llm-router.service
  smartbell-backend.service
  smartbell-telegram.service
  smartbell-bell.service
  smartbell-display.service
  smartbell-emergency.service
  smartbell-led.service
)
for u in "${CORE_UNITS[@]}"; do install_unit "$u"; done
# Offline local model unit. Installed here; step 8 builds llama.cpp + downloads
# the GGUF and then enables it (its paths are rewritten to match this install).
install_unit smartbell-llama-local.service

sudo systemctl daemon-reload
echo "==> Enabling services on boot"
sudo systemctl enable "${CORE_UNITS[@]}" || true

# -- 6. Pre-seed the database (idempotent) so the first boot is instant -------
echo "==> Seeding the database (idempotent)"
( cd backend && AUTO_SEED=true ../.venv/bin/python -m app.seed ) || true

# -- 7. Start every service now (they are also enabled on boot above) ---------
echo "==> Starting all SmartBell services"
sudo systemctl restart "${CORE_UNITS[@]}" || true
sleep 2
echo "==> Service status:"
systemctl is-active "${CORE_UNITS[@]}" || true

# -- 8. Offline local model (llama.cpp + Qwen2.5-3B) -------------------------
# Runs AFTER the services are up: the build takes 10-20 min on a Pi 5 and the
# appliance is already usable (cloud-only) while it works. Default-on so an
# internet outage degrades to a local answer instead of a 502. A failure here
# must not fail the install — everything else is already running.
if [ "${SKIP_LOCAL_LLM:-0}" = "1" ]; then
  echo "==> Skipping the offline model (SKIP_LOCAL_LLM=1) — cloud-only."
  echo "    Provision it later: bash scripts/install_offline_model.sh"
else
  echo "==> Provisioning the offline local model (build + ~2 GB download)"
  bash scripts/install_offline_model.sh || {
    echo "WARNING: offline model provisioning failed — the appliance is running"
    echo "         cloud-only. Re-run: bash scripts/install_offline_model.sh"
  }
fi

# -- Done ---------------------------------------------------------------------
echo ""
echo "==> SmartBell is installed and RUNNING."
echo ""
echo "Add your LLM provider + API key IN THE WEB UI (recommended, no SSH):"
echo " open http://<this-pi-ip>:8000/app -> Admin -> LLM -> Add provider."
echo " The router boots keyless and works the moment you add one."
echo ""
echo "Alternatively set it on disk: edit scripts/router.env ->"
echo " GROQ_API_KEY=<key> (optional PROVIDER2_* lines; plain KEY=value, NO export),"
echo " then: sudo systemctl restart smartbell-llm-router"
echo ""
echo "Per-screen display class (only if this screen is not Form 1A):"
echo " edit .env -> set SBD_CLASS"
echo ""
echo "Verify: curl -s localhost:4000/v1/providers ; curl -s localhost:8000/healthz"
echo "Open UI: http://<this-pi-ip>:8000 (seeded accounts password: smartbell123)"
echo ""
echo "Telegram runs as its OWN service (smartbell-telegram.service); watch it with:"
echo "   journalctl -u smartbell-telegram -f    (or run manually: bash scripts/run_telegram_poll.sh)"
echo ""
echo "Optional extras:"
echo " - Telegram: link staff with /link, then chat with the assistant in Telegram."
echo " If the network blocks Telegram, set a proxy in Admin > Messaging > Telegram Proxy."
echo " If the ISP DPI-blocks api.telegram.org (SNI filtering), deploy the Cloudflare Worker at scripts/tg_worker.js and paste its URL into Admin > Messaging > Telegram Proxy > API base override. Full runbook: docs/TELEGRAM.md."
echo " - HDMI kiosk (full-screen class display): bash scripts/install_kiosk.sh \"Form 1A\""
echo ""
if [ "${BOOT_CHANGED:-0}" = "1" ]; then
 echo "NOTE: boot config changed (SPI/I2S). Reboot once so the bell + display HW works: sudo reboot"
fi

