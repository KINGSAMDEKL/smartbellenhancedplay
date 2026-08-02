# SmartBell — Installation & Setup Manual

This is the complete, step-by-step guide to get SmartBell running from a fresh
clone — on a **developer machine** (macOS / Linux / Windows) or on a
**Raspberry Pi 5 appliance** — and to configure everything (LLM, Telegram,
proxy/relay) afterward.

SmartBell is a single application: a FastAPI backend that also serves the React
single-page app at `/app`, plus a small connectivity-aware **LLM router**. On
the Pi it additionally drives the bell, display, panic button and status LED.

> **Design principle:** you never edit secrets in files. After one command, all
> keys (LLM API key, Telegram token, proxy, Cloudflare Worker relay) are entered
> **in the web UI** and stored in the database.

---

## Table of contents

1. [What gets installed](#1-what-gets-installed)
2. [Prerequisites](#2-prerequisites)
3. [Quick start (one command)](#3-quick-start-one-command)
4. [Developer setup (macOS / Linux / Windows)](#4-developer-setup-macos--linux--windows)
5. [Raspberry Pi appliance setup](#5-raspberry-pi-appliance-setup)
6. [First login](#6-first-login)
7. [Configure the LLM (Admin → LLM)](#7-configure-the-llm-admin--llm)
8. [Configure Telegram (Admin → Messaging)](#8-configure-telegram-admin--messaging)
9. [Cloudflare Worker relay (DPI-blocked networks)](#9-cloudflare-worker-relay-dpi-blocked-networks)
10. [Managing the Pi services](#10-managing-the-pi-services)
11. [Configuration reference](#11-configuration-reference)
12. [Verify the install](#12-verify-the-install)
13. [Troubleshooting](#13-troubleshooting)

---

## 1. What gets installed

| Component | Port | Where it runs | Purpose |
|-----------|------|---------------|---------|
| **Backend + SPA** | `8000` | dev + Pi | REST API, WebSockets, serves the web UI at `/app` |
| **LLM router** | `4000` | dev + Pi | Provider-aware, keyless proxy to your LLM provider(s) |
| **Telegram poller** | — | Pi (own service) / in-process (dev) | Staff chat + approvals over Telegram |
| **Bell / Display / Emergency / LED** | — | Pi only | I²S speaker, SPI screen, GPIO panic button, status LED |

The dev scripts start the **router + backend**. The Pi installer starts **all**
of the above as `systemd` services (enabled on boot, auto-restart on crash).

---

## 2. Prerequisites

- **Python 3.10+**
- **Node.js 18+** and npm (to build the SPA)
- **git**

Check:

```bash
python3 --version    # 3.10+
node --version       # v18+
npm --version
```

- On the Raspberry Pi, `deploy-pi.sh` installs Node.js and system packages for
  you; you only need a fresh Raspberry Pi OS (64-bit, Bookworm) and internet.
- On Windows, run the commands in **PowerShell** (not cmd).

---

## 3. Quick start (one command)

```bash
git clone <your-repo-url> smartbell
cd smartbell

# macOS / Linux
./deploy.sh

# Windows (PowerShell)
.\deploy.ps1

# Raspberry Pi
bash deploy-pi.sh
```

Open **http://localhost:8000/app** (or `http://<pi-ip>:8000/app`) and log in
with `admin` / `smartbell123`. Then jump to
[§7 Configure the LLM](#7-configure-the-llm-admin--llm).

All three scripts are **idempotent** — safe to re-run any time.

---

## 4. Developer setup (macOS / Linux / Windows)

Running `./deploy.sh` (or `.\deploy.ps1`) performs these steps for you:

1. Creates a Python virtualenv `.venv` and installs `backend/requirements.txt`.
2. Creates `backend/.env` from `backend/.env.example` and generates a strong
   `SECRET_KEY` (only on first run; an existing `.env` is never overwritten).
3. Tightens file permissions on secret files (`chmod 600`).
4. Builds the React SPA (`frontend/` → `frontend/dist`).
5. Applies DB migrations if a `backend/migrations` directory exists (otherwise
   the schema auto-creates on first boot and the demo school auto-seeds).
6. Starts the **LLM router** on `:4000` (keyless) in the background.
7. Starts the **backend** on `:8000` in the foreground.

Useful overrides:

```bash
PORT=9000 ./deploy.sh              # backend port (default 8000)
ROUTER_PORT=4100 ./deploy.sh       # router port  (default 4000)
```
```powershell
$env:PORT=9000; .\deploy.ps1
```

- The router log is at `/tmp/smartbell-router.log`
  (`%TEMP%\smartbell-router.log` on Windows).
- Press **Ctrl+C** to stop the backend; the router is stopped automatically.

### Iterating on the UI (optional)
For live front-end reloads, run the backend and the Vite dev server separately:

```bash
# terminal 1 — backend (from repo root, venv active)
cd backend && uvicorn app.main:app --reload --port 8000
# terminal 2 — Vite dev server (proxies /api + /ws to :8000)
cd frontend && npm run dev      # http://localhost:5173
```

---

## 5. Raspberry Pi appliance setup

Hardware (single **Raspberry Pi 5**): 2.8" ILI9341 SPI display, MAX98357A I²S
amplifier + speaker, GPIO26 panic button, GPIO27 status LED, RTC. Wiring is in
`docs/ENGINEERING_PLAN.md`.

```bash
git clone <your-repo-url> smartbell
cd smartbell
bash deploy-pi.sh
```

`deploy-pi.sh` builds the SPA, then runs `scripts/install.sh`, which:

- installs system + Python dependencies (incl. `swig`, `build-essential` for the
  `lgpio` wheel, and a `psycopg2-binary` wheel),
- enables the **SPI display** and **I²S bell** device-tree overlays,
- generates a `SECRET_KEY`,
- pre-seeds the database (idempotent),
- installs, **enables**, and **starts** every service:
  - `smartbell-backend` — API + SPA at `/app`
  - `smartbell-llm-router` — keyless LLM router on `:4000`
  - `smartbell-telegram` — Telegram poll loop (owns `getUpdates`)
  - `smartbell-bell` — I²S speaker
  - `smartbell-display` — SPI screen
  - `smartbell-emergency` — GPIO panic button
  - `smartbell-led` — status LED

All units are `Restart=always` and enabled, so they auto-start on boot and
recover from crashes. Reboot once after the first install so the hardware
overlays load.

The offline local LLM (llama.cpp + Qwen2.5-3B) is provisioned automatically by
`deploy-pi.sh`, after the services are running — the build takes 10–20 min on a
Pi 5 and the appliance is already usable (cloud-only) while it works. To skip it
and stay cloud-only:

```bash
SKIP_LOCAL_LLM=1 bash deploy-pi.sh
bash scripts/install_offline_model.sh          # provision it later
```

Optional extras:

```bash
bash scripts/install_kiosk.sh "Form 1A"        # full-screen HDMI class display (disabled by default)
```

> The Pi backend runs with `TELEGRAM_POLL_IN_PROCESS=false`, so the dedicated
> `smartbell-telegram` service is the single Telegram poller.

### Alternative: Docker (any host)

One container runs the LLM router + backend + SPA. State (SQLite DB + router
provider config) persists in a named volume, so it survives restarts:

```bash
git clone <your-repo-url> smartbell
cd smartbell
docker compose up -d --build
# open http://localhost:8000/app   (admin / smartbell123)
```

- Nothing secret is baked into the image — add your LLM key (Admin → LLM) and
  Telegram settings (Admin → Messaging) in the UI; they persist in the
  `smartbell-data` volume.
- For production, put a strong `SECRET_KEY` in `backend/.env` (auto-loaded) and
  set `AUTO_SEED: "false"` in `docker-compose.yml`. For Postgres, set
  `DATABASE_URL` there instead of the SQLite default.
- Needs Docker Compose **v2.24+** (for the optional `env_file`). Plain Docker
  works too:
  ```bash
  docker build -t smartbell .
  docker run -p 8000:8000 -v smartbell-data:/data smartbell
  ```
- Logs: `docker compose logs -f`. Stop: `docker compose down` (add `-v` to also
  delete the data volume).

---

## 6. First login

1. Open `http://localhost:8000/app` (dev) or `http://<pi-ip>:8000/app` (Pi).
2. Sign in with a seeded account (all use password **`smartbell123`**):
   `admin`, `headmaster`, `academic`, `mussa`, …
3. **Change the passwords** for a real deployment (Admin → Users).

> SmartBell enforces a **single active session per account**: logging in again
> (or on another device) rotates the token and signs the older session out.

---

## 7. Configure the LLM (Admin → LLM)

The router starts **keyless**, so the assistant won't answer until you add a
provider. No files to edit:

1. Go to **Admin → LLM**.
2. Click **Add provider** and fill in:
   - **Label** — any name (e.g. `zenmux`).
   - **Base URL** — the provider's OpenAI-compatible endpoint (e.g.
     `https://zenmux.ai/api/v1`).
   - **API key** — your key (validated immediately against `/models`; only saved
     if it authenticates). Stored on the router, masked in the UI (last 4 only).
   - **Model** — leave `auto` or pick one.
3. Select the provider in the dropdown, pick a model (type to search), **Apply**.
4. The status cards show **Mode / Active model / Provider health**. Send a
   message in **Chat** to confirm the assistant replies.

Notes:
- You can add **multiple providers**; the router probes each and **fails over**
  automatically (active → other online provider → local model).
- If a provider is "online" but chat fails, the account is usually out of credits
  or rate-limited — switch providers or top up.
- The offline local model is provisioned automatically (see §4 and §5), so
  failover ends at a local answer rather than an error. It is only missing if
  you passed `SKIP_LOCAL_LLM=1`; add it later with
  `bash scripts/install_offline_model.sh`.

---

## 8. Configure Telegram (Admin → Messaging)

Everything Telegram is under **Admin → Messaging**. The bot wakes up as soon as
you save a token (dev: instantly; Pi: restart `smartbell-telegram`).

1. Create a bot with **@BotFather** on Telegram → copy the token.
2. **Telegram** card:
   - **Enabled** → on.
   - **Bot token** → paste it (stored masked; leave blank later to keep).
   - **Admin chat IDs** → comma-separated chat IDs that approve broadcasts and
     get alerts. (Message the bot `/whoami` to get a chat ID.)
   - **Require approval for broadcasts** → recommended on.
3. Click **Save messaging settings**.
4. In Telegram, send your bot `/link <username> <password>` to bind your staff
   account, then chat with it naturally (same actions and confirmations as the
   web chat). `/start` and `/help` explain the rest.

### Optional: proxy / relay (Telegram connectivity card)
If your network can't reach `api.telegram.org` directly:

- **Active proxy URL** — `socks5://host:1080` or `http://user:pass@host:port`.
- **Test bot connection** — verifies the current path and reports the bot name.
- **Proxy fallback pool** — add proxies (tested first, only added if they reach
  Telegram); the poller auto-rotates through them on repeated failures.
- **Bot API base (Cloudflare Worker relay)** — see §9. When set, proxies are
  bypassed.

All of these persist to the database and apply live.

---

## 9. Cloudflare Worker relay (DPI-blocked networks)

Some ISPs (e.g. in Tanzania) SNI/DPI-block `api.telegram.org`. A proxy often
won't help; a relay does. SmartBell ships the Worker code in
`scripts/tg_worker.js`.

1. Sign up free at <https://dash.cloudflare.com> (no card).
2. **Workers & Pages → Create → Create Worker**, name it (e.g. `tg-relay`),
   **Deploy**.
3. **Edit code** → replace the placeholder with the contents of
   `scripts/tg_worker.js` → **Save and Deploy**.
4. Copy the URL: `https://tg-relay.<subdomain>.workers.dev`.
5. Verify (use your bot token):
   ```bash
   curl -4 -sS "https://<worker>.workers.dev/bot<token>/getMe"
   # expect {"ok":true,"result":{"is_bot":true,...}}
   ```
6. In **Admin → Messaging**, set **Bot API base** to the Worker URL and clear the
   active proxy. Save. (Pi: `sudo systemctl restart smartbell-telegram`.)

**Security (recommended):** the relay is otherwise an open proxy to Telegram. In
the Worker dashboard set an env var `RELAY_SECRET`, then use
`TELEGRAM_API_BASE=https://<worker>.workers.dev/<RELAY_SECRET>` — the Worker
validates and strips the secret before forwarding. No backend change needed.
Full runbook: `docs/TELEGRAM.md`. One-command deploy helper:
`scripts/deploy_tg_worker.sh`.

---

## 10. Managing the Pi services

```bash
# status of everything
systemctl status 'smartbell-*' --no-pager

# follow logs
journalctl -u smartbell-backend -f
journalctl -u smartbell-llm-router -f
journalctl -u smartbell-telegram -f

# restart after a config change
sudo systemctl restart smartbell-backend
sudo systemctl restart smartbell-telegram     # after changing Telegram settings in the UI
sudo systemctl restart smartbell-llm-router    # if you edited scripts/router.env instead of the UI

# update to the latest code
bash scripts/update.sh
```

---

## 11. Configuration reference

Most settings are managed **in the web UI** (stored in the `app_settings` DB
table, secrets masked). Only a few live in files:

| Setting | Where | Notes |
|---------|-------|-------|
| LLM provider + API key | **Admin → LLM** (router `providers.json`) | validated on save; never in git |
| Telegram token / proxy / relay | **Admin → Messaging** (DB) | applies live |
| `SECRET_KEY` | `backend/.env` | auto-generated by the deploy scripts |
| `DATABASE_URL` | `backend/.env` | SQLite default; Postgres for multi-host |
| `AUTO_SEED` | `backend/.env` | seed demo data on first boot (**false in prod**) |
| `OLLAMA_BASE_URL` | `backend/.env` | LLM endpoint = the router (`http://localhost:4000`) |
| MQTT credentials | `backend/.env` | optional |

Files that hold secrets and are **gitignored**: `backend/.env`,
`scripts/router.env`, `src/llm_router/providers.json`. The deploy scripts
`chmod 600` them.

For a hardened production deployment set: `ENV=production`, `DEBUG=false`,
`COOKIE_SECURE=true`, `AUTO_SEED=false`, a strong `SECRET_KEY`, and (optionally)
`DATABASE_URL=postgresql+psycopg2://…`.

---

## 12. Verify the install

```bash
# backend healthy + router reachable
curl -s http://localhost:8000/healthz
curl -s http://localhost:4000/health

# providers the router knows about
curl -s http://localhost:4000/v1/providers
```

In the UI: open **Chat**, send "what is on now?" — a reply means the LLM path
(browser → backend → router → provider) is working end to end.

Run the test suites:

```bash
# backend (from backend/, venv active) — deterministic, no live LLM
DATABASE_URL="sqlite:///./smartbell.db" ../.venv/bin/python -m pytest tests/ -q
# edge modules (from repo root) — simulator, no hardware
.venv/bin/python -m pytest tests/ -q
```

---

## 13. Troubleshooting

**The assistant says "could not reach the language model".**
The router has no working provider. Open **Admin → LLM**, confirm a provider is
active, and that its account has credit / isn't rate-limited. Add a second
provider for automatic failover, or install the offline model on the Pi.

**UI changes / new features don't appear.**
The backend serves the built SPA from `frontend/dist`. Rebuild
(`cd frontend && npm run build`) and hard-refresh the browser
(**Cmd/Ctrl+Shift+R**). The deploy scripts rebuild for you.

**Telegram bot doesn't respond.**
Check the token in Admin → Messaging, that **Enabled** is on, and (Pi)
`journalctl -u smartbell-telegram -f`. If the network blocks Telegram, set a
proxy; if the ISP DPI-blocks `api.telegram.org`, deploy the Cloudflare Worker
(§9). Diagnostics: `.venv/bin/python scripts/tg_diagnose.py`.

**Port already in use.**
Something else is on `:8000`/`:4000`. Use `PORT=…` / `ROUTER_PORT=…`, or stop the
other process. Never run two backends against the same SQLite file.

**Got a 401 / signed out unexpectedly.**
Single active session: logging in elsewhere invalidates the older session. Log in
again on the one device.

**Pi hardware silent (no bell / blank screen).**
Reboot once after the first install so the SPI + I²S overlays load. Check
`journalctl -u smartbell-bell -u smartbell-display -f`.

---

For architecture, hardware BOM, and the model strategy, see
`docs/ENGINEERING_PLAN.md`. For secrets specifics, `docs/SECRETS.md`. For
Telegram deep-dives, `docs/TELEGRAM.md`.
