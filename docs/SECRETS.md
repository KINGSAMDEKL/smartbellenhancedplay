# Secrets & Proxies — setup guide

How to add every secret (LLM API key, `SECRET_KEY`, Telegram bot token, SMS,
MQTT) and configure the Telegram proxy / Cloudflare Worker relay — **after a
Raspberry Pi deployment** or **on a development machine**.

> 🔒 **Golden rules**
> - Secrets are **never** committed to git. They live in `backend/.env`,
>   `scripts/router.env`, `src/llm_router/providers.json`, or the database — all
>   gitignored.
> - Anything that ever landed in git or a chat must be treated as **compromised
>   and rotated**.
> - Lock file permissions: `chmod 600 backend/.env scripts/router.env` (the
>   deploy scripts do this for you).

---

## 1. Where each secret lives

| Secret | Stored in | How to set it |
|--------|-----------|---------------|
| **Online LLM API key** (Groq / OpenAI-compatible) | `scripts/router.env` **or** `src/llm_router/providers.json` | edit `router.env`, **or** Admin → LLM → *Add provider* |
| **`SECRET_KEY`** (signs login cookies) | `backend/.env` | edit `backend/.env` (deploy scripts auto-generate one) |
| **Telegram bot token** | DB (`app_settings`) **or** `backend/.env` | Admin → Messaging, **or** `backend/.env` |
| **Telegram proxy / proxies** | DB **or** `backend/.env` | Admin → Messaging, **or** `backend/.env`, **or** `scripts/tg_*` tools |
| **Telegram API relay** (Cloudflare Worker) | DB **or** `backend/.env` (`TELEGRAM_API_BASE`) | Admin → Messaging, **or** `backend/.env` |
| **SMS gateway key** | DB **or** `backend/.env` | Admin → Messaging, **or** `backend/.env` |
| **MQTT password** | `backend/.env` | edit `backend/.env` |
| **Database URL** (may hold a DB password) | `backend/.env` | edit `backend/.env` |

**Two ways to configure, and when to use which:**

- **Admin UI (recommended for messaging + LLM):** values are saved to the
  **database** (secrets masked as `****`), applied live. Survives redeploys.
- **`.env` files (recommended for `SECRET_KEY`, `DATABASE_URL`, MQTT, and the
  LLM router key):** plain `KEY=value`, read at process start.

---

## 2. Restart matrix — what to restart after a change

| You changed… | Dev machine | Raspberry Pi |
|--------------|-------------|--------------|
| `backend/.env` (SECRET_KEY, MQTT, DB, cookies) | restart the app (re-run `./deploy.sh` or your `uvicorn`) | `sudo systemctl restart smartbell-backend` |
| `scripts/router.env` (LLM key) | restart the router (`bash scripts/run_router.sh`) | `sudo systemctl restart smartbell-llm-router` |
| **Telegram** token / proxy / API base (via Admin UI **or** `.env`) | none — applies live | `sudo systemctl restart smartbell-telegram` |
| LLM provider via Admin → LLM → *Add provider* | none (router persists it live) | none |

> ⚠️ **Telegram note:** where the poller runs depends on `TELEGRAM_POLL_IN_PROCESS`.
> - **Dev** (default `true`): the poller runs inside the backend, and saving the
>   token/proxy in **Admin → Messaging** restarts it automatically — no manual
>   step.
> - **Raspberry Pi** (backend sets `false`): the dedicated
>   `smartbell-telegram.service` owns polling and reads the DB settings at
>   startup, so after a change in the Admin UI run
>   `sudo systemctl restart smartbell-telegram`. (The UI shows this reminder.)

---

## 3. Development machine

After `./deploy.sh` (or `.\deploy.ps1`) has created `backend/.env`:

### 3a. LLM API key (so chat works)
Pick one:

**Env file** — create `scripts/router.env`:
```bash
cat > scripts/router.env <<'EOF'
GROQ_BASE_URL=https://api.freemodel.dev/v1
GROQ_API_KEY=sk-your-key-here
GROQ_MODEL=gpt-5.5
ROUTER_PORT=4000
EOF
chmod 600 scripts/router.env
bash scripts/run_router.sh        # start the router in another terminal
```

**Or the UI** — start the app, sign in, go to **Admin → LLM → Add provider**,
paste the base URL + key (validated before saving to `providers.json`).

### 3b. Telegram (optional)
- **Admin → Messaging** → paste the **Bot token** (from @BotFather), admin chat
  IDs, and (if your network blocks Telegram) a **proxy** or **API base**. Save.
- Then either keep `TELEGRAM_POLL_IN_PROCESS=true` (default — the dev server
  polls in-process) or run the poller separately with
  `bash scripts/run_telegram_poll.sh` and watch its logs.

### 3c. Everything else
Edit `backend/.env` directly (`MQTT_PASSWORD`, `SMS_API_KEY`, `DATABASE_URL`,
`SECRET_KEY`) and restart the app.

---

## 4. Raspberry Pi (after `bash deploy-pi.sh`)

`deploy-pi.sh` installs and starts everything and creates the two `.env` files
with placeholders. Finish the secrets:

### 4a. LLM API key (the one required manual step)
```bash
nano scripts/router.env          # set GROQ_API_KEY=<your key> (+ optional PROVIDER2_* lines)
chmod 600 scripts/router.env
sudo systemctl restart smartbell-llm-router
# verify:
curl -s localhost:4000/v1/providers
```
You can also add providers live in **Admin → LLM → Add provider** (no restart).

### 4b. Telegram bot token
Either:
- **Admin → Messaging** → paste the token + admin chat IDs → Save, **then**
  `sudo systemctl restart smartbell-telegram`, or
- put `TELEGRAM_BOT_TOKEN=...` in `backend/.env` and
  `sudo systemctl restart smartbell-telegram`.

Watch it: `journalctl -u smartbell-telegram -f`

### 4c. Other secrets
Edit `backend/.env` (`MQTT_PASSWORD`, `SMS_API_KEY`, `DATABASE_URL`), then
`sudo systemctl restart smartbell-backend`.

---

## 5. Telegram proxies (blocked networks)

If the network DPI-blocks `api.telegram.org`, use **one** of these.

### Option A — SOCKS5 / HTTP proxy
- **Admin → Messaging → Telegram proxy** — paste `socks5://host:1080` or
  `http://user:pass@host:port`. The UI **tests** it before saving.
- Or in `backend/.env`:
  ```bash
  TELEGRAM_PROXY=socks5://host:1080
  # optional fallback list, comma-separated:
  TELEGRAM_PROXIES=socks5://host:1080,http://user:pass@host:port
  ```
- CLI helpers: `scripts/tg_diagnose.py`, `scripts/tg_proxy_check.py`,
  `scripts/tg_reset_proxies.py`. Full runbook: **[docs/TELEGRAM.md](TELEGRAM.md)**.
- Restart the poller after changes (§2).

> ⚠️ **Never hardcode proxy credentials in source** (`config.py`). Put them in
> `backend/.env` or the Admin UI only. Credentials that reach git are compromised.

### Option B — Cloudflare Worker relay (best for SNI/DPI blocks)
Deploy `scripts/tg_worker.js` on **your own** Cloudflare account (it sees your
bot token in transit):

1. https://dash.cloudflare.com → **Workers & Pages → Create → Worker**.
2. Paste `scripts/tg_worker.js`, **Deploy**. Copy the
   `https://<name>.<subdomain>.workers.dev` URL.
   *(One-command alternative: **`bash scripts/deploy_tg_worker.sh`** — deploys the
   Worker via `wrangler` and prints the URL. Opens a browser to authorize your
   Cloudflare account on first run.)*
3. Set it — **Admin → Messaging → Telegram API base** = that URL, and clear the
   proxy field; or in `backend/.env`:
   ```bash
   TELEGRAM_API_BASE=https://<name>.<subdomain>.workers.dev
   TELEGRAM_PROXY=
   ```
4. Restart the poller (§2). Verify:
   `curl "https://<name>.<subdomain>.workers.dev/bot<TOKEN>/getMe"`

---

## 6. Production checklist

Before a real deployment set these in `backend/.env` (the app **refuses to boot**
in `ENV=production` otherwise):

```bash
ENV=production
DEBUG=false
COOKIE_SECURE=true          # serve over HTTPS
AUTO_SEED=false             # no demo accounts / default password
SECRET_KEY=<python -c "import secrets; print(secrets.token_urlsafe(48))">
DATABASE_URL=postgresql+psycopg2://user:pass@host:5432/smartbell
```

Then lock permissions and restart:
```bash
chmod 600 backend/.env scripts/router.env
[ -f src/llm_router/providers.json ] && chmod 600 src/llm_router/providers.json
sudo systemctl restart smartbell-backend smartbell-telegram smartbell-llm-router
```

## 7. Rotating a leaked secret
1. **Revoke it at the source**: Telegram bot token → @BotFather `/revoke`; LLM
   key → provider dashboard; proxy creds → proxy provider.
2. Set the new value (Admin UI or `.env`).
3. Restart the affected service (§2).
4. If it reached git, rewriting history is **not** enough — rotation in step 1
   is the only guaranteed fix.
