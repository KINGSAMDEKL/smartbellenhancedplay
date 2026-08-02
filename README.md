<div align="center">

# 🔔 SmartBell

### LLM-Integrated School Bell & Timetable Management System

Manage timetables, schedule changes, and a physical school bell through
**natural-language conversation** with an AI assistant — running fully on a
single **Raspberry Pi 5**, online *or* offline.

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5-3178C6?logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![Tailwind CSS](https://img.shields.io/badge/Tailwind-3-06B6D4?logo=tailwindcss&logoColor=white)](https://tailwindcss.com/)
[![Raspberry Pi](https://img.shields.io/badge/Raspberry%20Pi-5-A22846?logo=raspberrypi&logoColor=white)](https://www.raspberrypi.com/)
[![Tests](https://img.shields.io/badge/backend%20tests-299%20passing-brightgreen)](backend/tests)
[![License](https://img.shields.io/badge/license-MIT-blue.svg)](#-license)

[Quick Start](#-quick-start) · [Features](#-features) · [Architecture](#-architecture) · [Deployment](#-deployment) · [Documentation](#-documentation)

</div>

---

## Overview

**SmartBell** lets teachers and administrators run a school day by simply
talking to an assistant: *"postpone my next class"*, *"who's teaching Form 3
Science now?"*, *"announce assembly to all staff"*. Schedule changes,
class-status displays, and the physical bell update in **real time**, every
action is **audited**, and bell timing **cascades automatically** when a period
moves.

The entire appliance — FastAPI backend, agentic LLM (cloud **and** on-device),
class displays, and the bell — runs on one **Raspberry Pi 5 (8 GB)**, and keeps
working when the internet drops by falling back to a local model.

> 📘 The full engineering plan (hardware BOM, wiring, model strategy, test plan)
> lives in **[docs/ENGINEERING_PLAN.md](docs/ENGINEERING_PLAN.md)**.

## ✨ Features

- 💬 **Conversational control** — an agentic LLM with 40+ tools turns plain
  English into audited timetable actions, with a two-phase confirm for
  destructive changes.
- ✅ **Explicit confirmation in the UI** — a previewed write surfaces a
  **Confirm / Cancel** card in chat showing exactly what is about to happen and
  that nothing has been applied yet. The buttons send ordinary chat messages, so
  typing "yes" (or "ndiyo" / "sawa") does the same thing through the same
  server-side path.
- 🔐 **Role-aware and auditable** — every write passes a centralized RBAC gate
  before it runs, a pending action can only be confirmed by the user who raised
  it, and the admin log records all four outcomes (success, rejected, pending
  approval, error) as distinct, visible states.
- 🌐 **Online + offline** — a connectivity-aware router uses a cloud model when
  available and a local `llama.cpp` model when offline; the school never stops.
- 🔔 **Deterministic bell** — an in-process scheduler rings period, break, lunch,
  assembly, and emergency patterns; timing cascades when a slot changes.
- 🖥️ **Live class displays** — per-class kiosk screens update instantly over
  WebSockets; a bell monitor plays the software bell in the browser.
- 🛎️ **Emergency override** — a hardware panic button triggers a continuous
  alarm and broadcasts an alert to every display and staff channel.
- 📲 **Staff messaging** — Telegram + SMS notifications, admin approval flow, and
  proactive reminders.
- 🎛️ **Full admin panel** — users, timetable editor, teaching assignments, bell
  schedule, overrides, devices, LLM providers, system settings, logs, messaging.
- 🎨 **Modern SPA** — a React + TypeScript interface with light / dark / OLED
  themes, served at `/app`.

## 🏗️ Architecture

```
                         ┌──────────────────────────────────────────┐
                         │            Raspberry Pi 5 (8 GB)          │
   Browser / Kiosk       │                                          │
   ┌───────────────┐     │   ┌────────────────────────────────┐    │
   │  React SPA     │◄────┼──►│  FastAPI backend               │    │
   │  (/app)        │ WS  │   │  • REST API  /api/*            │    │
   └───────────────┘     │   │  • WebSockets /ws/*            │    │
                         │   │  • Agent loop (tool-calling)   │    │
   ┌───────────────┐     │   │  • APScheduler (bell)          │    │
   │ SPI display   │◄────┼───┤  • SQLite / PostgreSQL         │    │
   │ Bell (I2S)    │     │   └───────────────┬────────────────┘    │
   │ LED · Panic   │     │                   │                     │
   └───────────────┘     │        ┌──────────▼───────────┐         │
                         │        │ Connectivity router  │         │
                         │        │  online │ offline     │         │
                         │        └────┬──────────┬───────┘         │
                         └─────────────┼──────────┼─────────────────┘
                                       ▼          ▼
                                  Cloud LLM   llama.cpp (local)
```

**Repositories of components** live in one monorepo — see [Project structure](#-project-structure).

## 🧰 Tech Stack

| Layer | Technology |
|-------|-----------|
| **Backend** | Python 3.10+, FastAPI, SQLAlchemy 2, APScheduler, PyJWT, bcrypt |
| **Database** | SQLite (dev) · PostgreSQL (prod) |
| **AI / Agent** | OpenAI-compatible tool-calling, connectivity-aware router, `llama.cpp` (offline) |
| **Frontend** | React 18, TypeScript, Vite, Tailwind CSS, Radix UI, TanStack Query |
| **Realtime** | WebSockets (chat streaming, displays, bell, notifications) |
| **Messaging** | Telegram Bot API, SMS gateway |
| **Edge (Pi)** | SPI ILI9341 display, I2S MAX98357A bell, GPIO LED + panic button, MQTT |
| **Ops** | Docker, systemd, GitHub Actions-ready |

## 🚀 Quick Start

**Prerequisites:** Python 3.10+ and Node.js 18+.

One command brings up the whole app (backend API + built React SPA) at
**http://localhost:8000/app**:

<table>
<tr><th>Linux / macOS</th><th>Windows (PowerShell)</th></tr>
<tr>
<td>

```bash
./deploy.sh
```

</td>
<td>

```powershell
.\deploy.ps1
```

</td>
</tr>
</table>

Then open **http://localhost:8000/app** and sign in with the demo account:

```
username: admin
password: smartbell123
```

> Each script is idempotent: it creates a virtualenv, installs dependencies,
> generates a secret key, builds the SPA, and starts **both the LLM router and
> the backend**. Override the port with `PORT=9000`.

Everything else is configured **in the web UI** — no files to edit:

- **LLM provider + API key** → Admin → LLM → *Add provider* (the router boots
  keyless and works the moment you add one).
- **Telegram bot token, proxy, and Cloudflare Worker relay** → Admin → Messaging.

> 📖 Step-by-step setup for a laptop or a Raspberry Pi is in
> **[INSTALL.md](INSTALL.md)**.

## 📦 Deployment

| Target | Command | Notes |
|--------|---------|-------|
| **Dev (Linux/macOS)** | `./deploy.sh` | venv + deps + SPA build + LLM router + backend |
| **Dev (Windows)** | `.\deploy.ps1` | same, in PowerShell |
| **Raspberry Pi** | `bash deploy-pi.sh` | full appliance: hardware overlays, all systemd services, seed |
| **Docker** | `docker compose up -d --build` | one container: router + backend + SPA, with a persistent `/data` volume |

The dev scripts start the **LLM router** (`:4000`, keyless) and the **backend**
(`:8000`) together; `deploy-pi.sh` installs and starts **every** appliance
service (backend, router, Telegram poller, bell, display, emergency, LED).

Full step-by-step install is in **[INSTALL.md](INSTALL.md)**; production
hardening in **[DEPLOY.md](DEPLOY.md)**; adding secrets & proxies in
**[docs/SECRETS.md](docs/SECRETS.md)**.

## 📁 Project Structure

```
SMARTBELLENHANCED/
├── deploy.sh  deploy.ps1  deploy-pi.sh   # one-command deploys (Unix / Windows / Pi)
├── INSTALL.md                            # step-by-step install & setup manual
├── DEPLOY.md                             # deployment guide
├── Dockerfile  docker-compose.yml  docker-entrypoint.sh   # container: router + backend + SPA
├── .dockerignore
├── backend/                              # FastAPI backend
│   ├── app/
│   │   ├── api/        # auth, chat, admin, display routers
│   │   ├── core/       # config, security
│   │   ├── db/         # engine + session
│   │   ├── models/     # SQLAlchemy models + enums
│   │   ├── services/   # agent, scheduler, notifier, telegram, timetable…
│   │   ├── seed.py     # demo school seeding
│   │   └── main.py     # app entry (API + WS + serves the SPA at /app)
│   ├── firmware/       # ESP32 bell controller
│   ├── tests/          # 303 backend tests (299 passing)
│   └── requirements.txt
├── frontend/                             # React + TypeScript SPA (served at /app)
│   └── src/  (pages, components/ui, providers, hooks, lib)
├── src/                                  # Raspberry Pi edge clients
│   ├── bell_player/  smartbell_display/  led_indicator/
│   ├── emergency_override/  llm_router/
├── assets/            # fonts + bell sounds
├── scripts/           # Pi install / run / update / diagnostics
├── systemd/           # service units (backend, router, bell, display, …)
├── docs/              # ENGINEERING_PLAN.md, TELEGRAM.md, TESTING.md, reports/
└── tests/             # edge-module tests
```

## ⚙️ Configuration

Configuration is environment-driven. Copy the example and edit as needed
(the deploy scripts do this for you and generate a strong `SECRET_KEY`):

```bash
cp backend/.env.example backend/.env
```

Key settings (see `backend/app/core/config.py` for the full list):

| Variable | Purpose |
|----------|---------|
| `ENV` | `development` or `production` |
| `DATABASE_URL` | SQLite (default) or PostgreSQL |
| `SECRET_KEY` | JWT signing key (**set a strong value in production**) |
| `OLLAMA_BASE_URL` | OpenAI-compatible LLM endpoint (via the router) |
| `AUTO_SEED` | seed the demo school on first boot (**false in production**) |
| `TELEGRAM_BOT_TOKEN` | enable the staff Telegram channel |

> 🔑 Most secrets are set **in the web UI** and stored in the database (masked):
> the **LLM API key** (Admin → LLM) and the **Telegram token / proxy / relay**
> (Admin → Messaging). Only `SECRET_KEY`, `DATABASE_URL`, and MQTT live in
> `backend/.env`. Full guide: **[docs/SECRETS.md](docs/SECRETS.md)**.

## 🧪 Testing

```bash
cd backend
python -m pytest -q          # 303 backend tests (deterministic, no live LLM)
```

Expect **299 passed / 4 failed**. The 4 failures are a known calendar
dependency in the tests, not a defect: they target the *current* week's Monday,
which the production past-date guard correctly refuses once that Monday is in
the past — so they fail whenever the suite runs on a weekend and pass on a
weekday. Don't weaken the guard to make them green.

Coverage of the agent safety layer specifically:

| File | Tests | Covers |
|------|-------|--------|
| `tests/test_rbac_gate.py` | 16 | Role ranking, the per-tool authorization gate, argument-sensitive escalation, denials audited as `REJECTED` |
| `tests/test_pending_action_ownership.py` | 7 | A pending write is bound to its owner — no cross-user confirm, one-shot commit, TTL not bypassable |
| `tests/test_prompt_memory_injection.py` | 7 | Memory/reminder injection and the prompt token budget |

Edge-module (Raspberry Pi) tests live in the top-level `tests/` directory and
run in simulation mode without hardware.

Frontend checks:

```bash
cd frontend
npm run typecheck    # tsc --noEmit
npm run build        # vite production build
```

## 📚 Documentation

| Document | Contents |
|----------|----------|
| [INSTALL.md](INSTALL.md) | **Step-by-step install & setup** for a dev laptop (macOS/Linux/Windows) and a Raspberry Pi appliance, plus WebUI configuration |
| [docs/ENGINEERING_PLAN.md](docs/ENGINEERING_PLAN.md) | Authoritative engineering plan: architecture, hardware BOM & wiring, model strategy, requirements & test plan |
| [DEPLOY.md](DEPLOY.md) | Deployment for dev, Docker, and the Raspberry Pi |
| [docs/SECRETS.md](docs/SECRETS.md) | **How to add secrets & proxies** (LLM key, Telegram token/proxy/Cloudflare Worker, SMS, MQTT) after Pi or dev deployment |
| [docs/TELEGRAM.md](docs/TELEGRAM.md) | Telegram bot setup and troubleshooting |
| [docs/TESTING.md](docs/TESTING.md) | Testing approach and fixtures |
| [docs/reports/](docs/reports) | Final-year project reports |

## 🤝 Contributing

1. Fork and create a feature branch: `git checkout -b feat/my-change`
2. Make your change; keep the backend tests green (`pytest -q`) and the SPA
   building (`cd frontend && npm run build`).
3. Open a pull request describing the change and how it was tested.

## 📄 License

Released under the **MIT License**. See [LICENSE](LICENSE) for details.

## 🙌 Acknowledgments

Built as a final-year engineering project (Group 13) — a Tanzanian O-level
school context (CIVE Secondary School) grounded in real TIE/NECTA/MoEST rules.
