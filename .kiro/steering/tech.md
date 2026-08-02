# SmartBell — tech stack & conventions

## Stack
- **Backend:** FastAPI + SQLAlchemy 2.0 + APScheduler + PyJWT, SQLite
(dev) / Postgres-ready. WebSocket push via `notifier.py`. Serves the React SPA
at `/app` (no Jinja templates — the legacy server-rendered UI was removed).
- **Frontend:** React 18 + TypeScript + Vite + Tailwind CSS + Radix UI +
TanStack Query, in `frontend/`. Single-page app served by the backend at `/app`;
dev server (`npm run dev`) proxies `/api` + `/ws` to the backend on :8000.
- **Agent:** OpenAI tool-calling. Single `TOOL_DEFS` in
`backend/app/services/agent.py` projects both the model-facing tools and the
executor's validation. Business logic lives in `services/timetable_ops.py`.
- **LLM router** (`src/llm_router`): connectivity-aware proxy. The backend is
keyless and points at the router (`OLLAMA_BASE_URL=http://localhost:4000`,
`LLM_MODEL=auto`). The router is **provider-agnostic** — its `GROQ_*` env vars
(historical names) currently point at **freemodel.dev `gpt-5.5`**; it honors an
explicit model and falls back to a local llama.cpp 3B when offline.
- **Edge (`src/`):** `smartbell_display` (SPI), `bell_player` (I²S audio),
`emergency_override` (GPIO button), `led_indicator` (GPIO LED). All have an
`auto`/`simulate` mode so they run on a laptop and the Pi unchanged.

## Running locally (dev)
- **One command:** `./deploy.sh` (Linux/macOS) or `.\deploy.ps1` (Windows) —
  creates the venv, installs backend deps, builds the SPA, and serves everything
  at `http://localhost:8000/app`.
- **Manual / iterating on UI:** backend `bash scripts/run_backend.sh` (port 8000)
  + frontend `cd frontend && npm run dev` (Vite on :5173, proxies to :8000).
- Optional LLM router: `bash scripts/run_router.sh` (sources `scripts/router.env`).
- Backend runs the **lean base toolset** (`ENABLE_AGENT_UPGRADE=false`), with
  `MODEL_DRIVEN_CONFIRM=true`.
- Open `http://localhost:8000/app`. Seeded accounts password: `smartbell123`
  (`admin`, `headmaster`, `academic`, `mussa`, …).

## Tests
- Backend/agent: from `backend/`, `DATABASE_URL="sqlite:///./smartbell.db"
../.venv/bin/python -m pytest tests/ -q`. **303 collected; expect 299 passed /
4 failed.** The 4 are a calendar dependency in the tests, not a defect: they
target the *current* week's Monday, which the production past-date guard
correctly refuses once that Monday has passed — so they fail when the suite runs
on a weekend and pass on a weekday. Don't weaken the guard to make them green.
- The agent safety layer has its own suites: `tests/test_rbac_gate.py` (16 — the
centralized authorization gate, argument-sensitive escalation, denials audited
as `REJECTED`), `tests/test_pending_action_ownership.py` (7 — a pending write is
bound to its owner, one-shot commit, TTL) and
`tests/test_prompt_memory_injection.py` (7 — memory injection + prompt budget).
- Frontend: from `frontend/`, `npm run typecheck` (tsc --noEmit) and
`npm run build` (vite). `npm run lint` does NOT work in this checkout (eslint
isn't installed) — pre-existing, not worth chasing.
- Edge modules: from repo root, `.venv/bin/python -m pytest tests/ -q`
(simulator suite, no hardware).
- `timeout` is NOT on macOS — use pytest-timeout's `--timeout=N`.

## Conventions / gotchas
- Pinned backend deps (`backend/requirements.txt`); frontend deps in `frontend/package.json`.
- The per-test DB seed is sped up by patching `hash_password` in conftest.
- No MQTT/ESP32 — the bell is the Pi's I²S speaker, driven over the WebSocket.
- Chat voice/sound are per-user `UserSettings` toggles (SPA Settings -> Chat &
Voice), consumed by the React app. New settings column? add a startup
column-ensure in `main.py` (create_all does not ALTER existing SQLite DBs).
- Secrets (`scripts/router.env`, `backend/.env`) are gitignored — never commit.
- Pi bring-up: `bash scripts/install.sh` (SPI + I²S overlay + services). The DB
**auto-seeds on first backend boot when empty** (`AUTO_SEED=true`, skipped under
pytest); systemd backend sets `MODEL_DRIVEN_CONFIRM=true`. A fresh clone boots
into a working bell + display after install + secrets + one reboot.

## LLM router — multi-provider (admin selectable)
The router supports multiple providers: provider 1 = GROQ_* env; providers 2..6 = PROVIDERn_ID/LABEL/BASE_URL/API_KEY/MODEL in scripts/router.env (gitignored). Active provider+model switch at runtime via POST /v1/active (persisted to active_provider.json); GET /v1/providers + GET /v1/models?provider=ID list them. Admin Connections has a Provider dropdown (loads that providers models, then a model dropdown). Backend proxies: /api/admin/providers, /api/admin/providers/{id}/models, POST /api/admin/provider. Backend stays keyless.

## Deployment & ops (Pi) — current
- `bash scripts/install.sh` is fully self-contained: installs deps (incl. `swig` + `build-essential` for the lgpio wheel; `psycopg2-binary>=2.9.10` cp313 wheel), builds `.venv`, auto-generates `SECRET_KEY`, pre-seeds the DB, and **enables + starts all 6 services**. Only the LLM key is manual afterwards.
- `scripts/router.env` is a systemd `EnvironmentFile`: plain `KEY=value`, **no `export`** prefix (an `export` line is ignored -> `All LLM backends unreachable` / 401). Multi-provider via `PROVIDERn_*`.
- Offline model is **provisioned by default** by both `deploy.sh` (dev) and `scripts/install.sh` (Pi, after services start) via `scripts/install_offline_model.sh` (builds llama.cpp — Metal on Apple Silicon, native CPU on Intel Mac and Linux/Pi — downloads the Qwen2.5-3B GGUF, points + enables `smartbell-llama-local`). Skip with `SKIP_LOCAL_LLM=1`. The router fails over automatically when the cloud is unreachable; without the local model that failover returns a 502 instead.
- All 6 units are `Restart=always` + enabled -> auto-start on boot and auto-restart on crash.
- **SQLite is the chosen DB** for the single-Pi appliance: WAL + `busy_timeout=5000` set per-connection in `db/session.py`. Never run two backends on one DB file. Postgres only for multi-host (`DATABASE_URL=postgresql+psycopg2://...`; driver already installed).
- **Single active session**: login rotates `User.session_token` and embeds it as the JWT `sid`; `deps.get_current_user_optional` rejects an older token so that device 401s and `session_guard.js` bounces it to /login. Different accounts stay concurrent. The new User column is added via the startup column-ensure in `main.py`.
- Agent loop cap `LLM_MAX_TOOL_ITERATIONS=14` (env-overridable) so complex multi-tool chains finish instead of returning a time-out message.

- **Telegram bot** (services/telegram.py): optional messaging channel + agentic approve/reject loop. Set TELEGRAM_BOT_TOKEN + TELEGRAM_ADMIN_CHAT_IDS in backend/.env (gitignored). Staff link via /link username password (stores User.telegram_chat_id); messaging.send_staff_message prefers Telegram when linked. A broadcast to ALL staff requests admin approval on Telegram (request_approval -> Approve/Reject buttons) then sends anonymously; emergency broadcasts instantly with an All-clear button. Long-poll loop started in main.py lifespan; disabled when the token is empty.

- **Admin config (runtime, DB-backed)**: LLM providers are managed at runtime on the router — POST/PATCH/DELETE /v1/providers validate the API key (a 200 from the provider /models) and persist to src/llm_router/providers.json (gitignored, overrides env by id at boot). GET /v1/providers returns base_url + has_key + key_hint (masked last-4) and NEVER the raw key. Backend proxies these at /api/admin/providers (add/validate/update-key/delete) staying keyless. SMS + Telegram + proactivity config live in the app_settings DB table (services/app_settings.py), edited via GET/PUT /api/admin/messaging-settings; secrets are masked (has_<key> booleans) and a masked re-save never clobbers the stored value. apply_overrides() applies DB settings onto live settings at boot. MQTT_PASSWORD is masked in GET /api/admin/system-settings. Admin panels live in the React SPA (frontend/src/pages/AdminPage.tsx: LLM, Messaging, System, …) against /api/admin/*; the System/health data comes from /api/admin/health (services.database_engine, device.env).


## Telegram — interactive assistant + proxy (current)
- Full chat channel: a linked staff member messages the bot and it routes to the agent (run_agent_simple, conversation_id tg:<chat_id>, short history) in a worker thread; reply is plain text with a live typing indicator; RBAC + two-phase confirm apply as on the web. Commands: /start /whoami /link /help.
- Admins approve/reject a pending Telegram broadcast by REPLYING approve/reject (only when one is pending); the agent then sends anonymously.
- Bot API proxy for blocked networks: TELEGRAM_PROXY (active) + TELEGRAM_PROXIES (saved list); http/https/socks5 (socks5 needs socksio). Forces IPv4 DNS for telegram.org. Poll loop AUTO-ROTATES to the next saved proxy after repeated failures.
- Admin > Messaging > Telegram Proxy: set active, Add (test-first, only adds if it reaches Telegram), per-proxy Delete, Remove-non-working. Endpoints: /api/admin/telegram-proxy/{test,add,delete,prune}. Diagnostic: scripts/tg_proxy_check.py. MTProto (tg://) proxies cannot proxy the HTTPS Bot API.
- CHANNEL AWARENESS: run_agent/run_agent_simple accept a `channel` param ("web" default, "telegram" from the bot). A CHANNEL / MESSAGE ORIGIN system line tells the model where the request came in from so it can adapt (concise plain text on Telegram, no wide tables) and knows admins can approve there.
- Cloudflare Worker relay (DPI-blocked networks): TELEGRAM_API_BASE points at a Worker deployed from scripts/tg_worker.js — all Bot API calls become `<base>/bot<token>/method`. Proxies are auto-bypassed when the base is set (see _call + _maybe_rotate_proxy). This is the definitive fix for ISPs that SNI-DPI api.telegram.org (Tanzania, Iran, some corporate). Full deploy runbook: docs/TELEGRAM.md.
- AUTO CHANGE-NOTICE: important committed changes (school_event, assign_teacher, manage_request, report_absence, request_slot) fire _notify_leaders_of_change in agent.py — anonymous (created_by=None) staff message to Academic Master + Head Master in-app + Telegram, fire-and-forget. Routine per-period edits, bell rings and reverts stay quiet. Approval requests (request_approval) also push in-app to every Academic/Head/Admin so the Approve/Reject shows in the web app too.
- PURE-AGENTIC CONFIRM (MODEL_DRIVEN_CONFIRM=true, default in run_backend.sh + systemd): no deterministic auto-commit. When a preview is pending, run_agent injects a PENDING CONFIRMATION note listing the waiting change(s) and pre-loads the confirm_action schema, so the frontier model itself calls confirm_action when the user agrees. The deterministic yes-shortcut only runs when MODEL_DRIVEN_CONFIRM=false.
- Diagnostic scripts (Pi-side): scripts/tg_diagnose.py runs a four-step test (direct HTTPS + TCP reach + SOCKS5 tunnel + HTTP CONNECT tunnel) and prints a DIAGNOSIS with the next action. scripts/tg_reset_proxies.py clears stored TELEGRAM_PROXY/TELEGRAM_PROXIES rows so config.py defaults apply again. scripts/tg_proxy_check.py is the quick pool reachability check.
## Edge/display & hardware (current)
- Emergency bell ring + stop are IMMEDIATE (execute_tool auto-commits, no confirm); ring CONTINUOUS also raises the display alarm. Every class-affecting change announces on that class display (school-wide to all).
- SPI display: live clock + live countdown, long idle text word-wraps, pushed notices banner, and a persistent status-coloured strip for the active change (e.g. Assembly CANCELLED - reason). Pi 5 white-screen fix: install.sh adds dtoverlay=spi0-1cs,cs0_pin=6 so the ILI9341 can own CE0.
- RGB LED: common-anode, ACTIVE-LOW by default (LED_ACTIVE_HIGH=false); diagnostics --test / --color / --active-low; idle heartbeat floors at 20 percent.
- Optional HDMI kiosk: bash scripts/install_kiosk.sh "Form 1A" installs cage + chromium and a DISABLED-by-default smartbell-kiosk.service showing /app/display/<class> (the SPA) full-screen; stop/disable via systemctl; SSH always available.

## Timetable domain rules (baked into tools + prompt)
- Religion has TWO teachers per class: Islamic Knowledge (IRK) + Christian Religious Education (CRE), the two main faiths in Tanzania. Stored as normal TeachingAssignment rows so every religion assignment is queryable/editable like any other subject. `ensure_religion_teachers(db)` runs at startup (main.py after ensure_weeks_exist) and idempotently backfills any missing pair. `get_religion_teachers(db, class_id)` returns {"islamic": User, "christian": User}. The class + weekly timetable render the Religion row as `Islamic: <name> | Christian: <name>` via `_activity_teacher_label`.
- Teacher on duty (Cleaning + Sports): `get_teacher_on_duty(db, week_start)` in timetable_ops picks a regular Teacher/Class Teacher (never a leader/admin) that rotates deterministically by week. `DUTY_SUBJECT_CODES={CLEAN, SPORT}`; the timetable shows those periods as `<Name> (on duty)`.
- Non-teaching subject set: `NON_TEACHING_SUBJECT_CODES={REL, SELF, CLEAN, SPORT}`. find_conflicts SKIPS these entirely (they were never conflicts to begin with); its `scope` field says "this week" / "next week" / "Monday (next week)" so the assistant reports the right week back to the user.
- request_slot (relocate/claim): teachers auto-apply when the target is FREE or self-study (no approval); do_slot_request returns `needs_academic_master=True` when the target is occupied so the assistant escalates to `manage_request` (cover) instead of retrying against another occupied slot.
- Cover requests carry a date: manage_request has `day` + `week` params; request_substitute persists `target_date` so "cover next Monday" resolves to Monday, not today (which broke on weekends). Preview and commit resolve the date through the same `_cover_target_date` helper so they can never disagree.
