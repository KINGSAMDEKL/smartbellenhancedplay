# Deploying SmartBell

Three single commands cover every environment. Each is **idempotent** (safe to
re-run) and brings the whole app up — the **LLM router**, the backend API, and
the React SPA at `/app` (and, on the Pi, all hardware services).

> For a detailed, first-time walkthrough (prerequisites, WebUI configuration,
> Telegram, hardware, troubleshooting) see **[INSTALL.md](INSTALL.md)**.

| Environment | Command |
|-------------|---------|
| **Linux / macOS (development)** | `./deploy.sh` |
| **Windows (development)** | `.\deploy.ps1` |
| **Raspberry Pi (production appliance)** | `bash deploy-pi.sh` |

Open the app at **http://localhost:8000/app** (or `http://<pi-ip>:8000/app` on the Pi).
Demo login: `admin` / `smartbell123`.

## Prerequisites

- **Python 3.10+**
- **Node.js 18+** (for building the React SPA)

The dev scripts check for both and stop with a clear message if either is missing.
On the Pi, `deploy-pi.sh` installs Node.js automatically.

## What each command does

### `./deploy.sh` / `.\deploy.ps1` (development)
1. Creates a Python virtualenv (`.venv`) and installs `backend/requirements.txt`.
2. Creates `backend/.env` from the example and generates a strong `SECRET_KEY`.
3. Builds the React SPA (`frontend/` → `frontend/dist`).
4. Applies DB migrations if present (otherwise the schema is auto-created).
5. Starts the **LLM router** on `:4000` (keyless — add a provider in the WebUI)
   in the background, then the **backend** on `http://localhost:8000/app`.
   The router is stopped automatically when you Ctrl+C the backend; its log is
   at `/tmp/smartbell-router.log` (`%TEMP%\smartbell-router.log` on Windows).

Override the port: `PORT=9000 ./deploy.sh` (Linux/macOS) or
`$env:PORT=9000; .\deploy.ps1` (Windows). Override the router port with
`ROUTER_PORT`.

Then configure the rest **in the web UI** (no files to edit): the LLM provider
key under **Admin → LLM**, and the Telegram token / proxy / relay under
**Admin → Messaging**.

### `bash deploy-pi.sh` (Raspberry Pi 5)
1. Installs Node.js (if missing) and builds the React SPA.
2. Runs `scripts/install.sh`, which configures the Pi hardware (SPI display +
   I2S bell overlays), installs system + Python dependencies, generates a
   `SECRET_KEY`, seeds the database, and installs + **enables + starts every**
   `systemd` service so they auto-start on boot and restart on crash:
   - `smartbell-backend` (API + SPA at `/app`)
   - `smartbell-llm-router` (keyless LLM router on `:4000`)
   - `smartbell-telegram` (Telegram poll loop — owns `getUpdates`)
   - `smartbell-bell` (I²S speaker), `smartbell-display` (SPI screen),
     `smartbell-emergency` (GPIO panic button), `smartbell-led` (status LED)

After it finishes, configure the rest **in the web UI** at
`http://<pi-ip>:8000/app`: the LLM provider key (Admin → LLM) and the Telegram
token / proxy / relay (Admin → Messaging). No SSH editing required.

> The Pi backend runs with `TELEGRAM_POLL_IN_PROCESS=false`, so the dedicated
> `smartbell-telegram` service owns Telegram polling. After changing the
> Telegram token/proxy in the UI, run `sudo systemctl restart smartbell-telegram`
> (the UI reminds you). The offline local model is provisioned automatically;
> skip it with `SKIP_LOCAL_LLM=1`, or add it later with
> `bash scripts/install_offline_model.sh`.

## Adding secrets & proxies afterward

Once deployed, add your LLM API key, Telegram bot token, proxy / Cloudflare
Worker relay, SMS, and MQTT credentials by following
**[docs/SECRETS.md](docs/SECRETS.md)** — it covers both the dev machine and the
Raspberry Pi (with the exact `systemctl restart` commands for each change).

## Notes

- **Frontend build required for `/app`.** The backend serves the SPA from
  `frontend/dist` when present; all three commands build it for you. Override the
  location with the `SPA_DIST_DIR` environment variable if needed.
- **Docker (recommended for a server):** `docker compose up -d --build` — one
  container running the LLM router + backend + SPA, with a named `smartbell-data`
  volume that persists the SQLite DB and the router's provider state across
  restarts. Configure keys in the WebUI afterward. (Needs Docker Compose v2.24+
  for the optional `env_file`; a plain `docker build`/`docker run` also works.)
  Single-shot alternative: `docker build -t smartbell . && docker run -p 8000:8000 -v smartbell-data:/data smartbell`
- **Production hardening** (PostgreSQL, HTTPS, gunicorn, CI) is covered by the
  security-hardening changes; for a real deployment set `ENV=production`,
  `COOKIE_SECURE=true`, `DEBUG=false`, `AUTO_SEED=false`, and a strong `SECRET_KEY`.
