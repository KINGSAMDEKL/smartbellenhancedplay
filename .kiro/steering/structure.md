# SmartBell — repository structure

```
deploy.sh  deploy.ps1  deploy-pi.sh   # one-command deploys (Unix / Windows / Pi)
DEPLOY.md                             # deployment guide
Dockerfile  .dockerignore             # full-stack image (builds SPA + backend)
README.md                             # industrial GitHub README (overview + quickstart)
LICENSE                               # MIT

backend/                              # FastAPI backend + agent
  app/
    api/        auth, chat, admin, display, deps endpoints
    core/       config.py (settings), security.py (bcrypt + JWT)
    services/   agent.py (TOOL_DEFS + executor), timetable_ops.py (DB logic),
                bell_scheduler.py, notifier.py (WS push), validation_service.py,
                context.py, formatting.py, week_generator.py, telegram.py,
                smartbell_agent_upgrade/  (OPTIONAL granular tools, OFF by default)
    models/     db_models.py (schema), enums.py
    seed.py     demo school data
    main.py     app entry: REST /api/*, WS /ws/*, serves the React SPA at /app,
                /sounds + /api/bell-sounds; legacy URLs (/,/login,/admin,/settings,
                /bell-monitor,/display/<c>) 307-redirect to their /app equivalents
  firmware/     ESP32 bell controller (bell_controller.ino) + tools
  tests/        pytest + Hypothesis (agent, RBAC, two-phase, push wiring) — 303 tests
                (299 pass; the 4 failures are a weekend calendar dependency in the
                tests, not a defect — see docs/TESTING.md)

frontend/                             # React + TypeScript SPA (THE user interface, served at /app)
  src/
    pages/      LoginPage, ChatPage, SettingsPage, AdminPage, DisplayPage,
                BellMonitorPage, NotFoundPage
    components/ ui/ (shadcn-style: button, card, dialog, tabs, switch, …),
                layout/ (AppShell, Page), NotificationsListener
    providers/  auth.tsx, theme.tsx (light/dark/oled), toast.tsx
    hooks/      useWebSocket.ts (reconnecting)
    lib/        api.ts (typed client), types.ts, bellAudio.ts, utils.ts
    App.tsx (routes, lazy-loaded), main.tsx, index.css (theme tokens)
  vite.config.ts (base '/app/', dev-proxies /api + /ws to :8000), tailwind.config.js
  # build output frontend/dist is gitignored; the backend serves it at /app

src/                                  # Raspberry Pi edge modules (auto/simulate modes)
  smartbell_display/  llm_router/  bell_player/  emergency_override/  led_indicator/
tests/                                # simulator pytest suite for the src/ edge modules
assets/  fonts/  sounds/<event>/  (period|break|lunch|assembly|emergency) + sounds.json
scripts/ install.sh run_backend.sh run_router.sh router.env(gitignored)
         install_offline_model.sh install_kiosk.sh update.sh
         tg_worker.js tg_diagnose.py tg_reset_proxies.py tg_proxy_check.py
systemd/ one unit per component (backend, router, llama, bell, display, emergency, led, kiosk)
docs/    ENGINEERING_PLAN.md (the full implementation contract, formerly README.md)
         TESTING.md  TELEGRAM.md  reports/ (final-year .pdf/.docx)
```

## UI: React SPA only (legacy Jinja UI removed)
- The **React SPA in `frontend/`** is the entire user interface, served by the
  backend at **`/app`**. There are **no Jinja templates or `backend/app/static`**
  any more — old page URLs redirect to `/app`.
- Build it with any deploy script (`./deploy.sh`, `.\deploy.ps1`, `deploy-pi.sh`)
  or `cd frontend && npm run build`. The backend serves `frontend/dist` at `/app`
  when present (override with `SPA_DIST_DIR`); it still boots without a build.
- **Edit UI** → `frontend/src`. Add a page under `pages/`, wire it in `App.tsx`,
  reuse primitives in `components/ui`. Data via the typed client in `lib/api.ts`
  + TanStack Query; realtime via `hooks/useWebSocket.ts`.

## Where things live (when editing)
- **Add/modify an agent tool** → `backend/app/services/agent.py` (`TOOL_DEFS` +
  a handler, `register_handler(...)`) and the logic in `timetable_ops.py`.
- **Timetable data** → `ActiveWeekTimetable` / `NextWeekTimetable` are the LIVE
  source (status/reason/original+actual times); `TimetableEntry` is the base
  template; `ScheduleOverride` is the audit record; `ActiveBellQueue` is the
  live bell timing the scheduler reads.
- **Class teacher** → `SchoolClass.class_teacher_id` (the homeroom teacher) is the
  AUTHORITATIVE class→teacher link, distinct from the `CLASS_TEACHER` RBAC role.
- **Bell audio** → `assets/sounds/<event>/`; served at `/sounds`, manifest at
  `/api/bell-sounds`.
- **Admin panels** → `frontend/src/pages/AdminPage.tsx` (Overview, Users,
  Timetable, Assignments, Bells, Overrides, Devices, LLM, System, Logs, Messaging)
  against the `/api/admin/*` endpoints. The Logs panel renders all four
  `CommandResult` states (`SUCCESS` / `REJECTED` / `PENDING_APPROVAL` / `ERROR`)
  distinctly via the `LOG_RESULTS` map — add a state there if the enum grows.
- **Confirm/Cancel in chat** → `frontend/src/pages/ChatPage.tsx`. The
  `tool_result` WS event carries the raw `needs_confirmation` envelope;
  `asPendingConfirm` narrows it and `ConfirmBar` renders it. The buttons send
  plain `"yes"` / `"no"` chat messages so the backend keeps sole ownership of
  confirmation logic — never send `"cancel"` (it parses as a new command).
- **Docs** → `docs/ENGINEERING_PLAN.md` (esp. §8 tool catalogue + §8a reference).
- **Steering** (this folder) → keep product/tech/structure/agent-tools current
  when behaviour, the toolset, or the layout changes.

## Deployment (single command)
- **Dev:** `./deploy.sh` (Linux/macOS) or `.\deploy.ps1` (Windows) — venv +
  backend deps + build SPA + run at http://localhost:8000/app.
- **Raspberry Pi:** `bash deploy-pi.sh` — installs Node, builds the SPA, then
  runs `scripts/install.sh` (hardware overlays, deps, seed, all systemd services).
- **Docker:** `docker build -t smartbell . && docker run -p 8000:8000 --env-file backend/.env smartbell`.

## Telegram, proxy & kiosk (where things live)
- `services/telegram.py` — bot poll loop, interactive agent chat, `/start /whoami
  /link /help`, admin approve-by-reply, proxy handling + Cloudflare Worker relay
  (`TELEGRAM_API_BASE`). Admin proxy mgmt: `api/admin.py /telegram-proxy/*` +
  `PUT /messaging-settings`; UI in `frontend/src/pages/AdminPage.tsx` (Messaging
  tab). Diagnostics: `scripts/tg_diagnose.py`, `tg_proxy_check.py`,
  `tg_reset_proxies.py`, `tg_worker.js`. Runbook: `docs/TELEGRAM.md`.
- HDMI kiosk: `scripts/install_kiosk.sh` + `systemd/smartbell-kiosk.service`
  (cage + chromium, disabled by default) — points at **`/app/display/<class>`**.
