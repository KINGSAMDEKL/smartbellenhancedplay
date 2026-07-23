# SmartBell Telegram — setup, DPI bypass, and troubleshooting

SmartBell can talk to staff over Telegram — the same tools, RBAC, and two-phase
confirm as the web chat, delivered through the bot. This doc covers the three
ways SmartBell reaches the Telegram Bot API and when to use each.

## TL;DR

- **Normal network** → put `TELEGRAM_BOT_TOKEN` in `backend/.env` (or paste it
 in Admin → Messaging → Telegram Bot → Bot Token), restart, done. See
 [Fast path](#fast-path).
- **Proxy-friendly network** → set `TELEGRAM_PROXY` (http/https/socks5) in the
 same admin section; failover across `TELEGRAM_PROXIES` is automatic. See
 [Proxy path](#proxy-path).
- **DPI-blocked network** (some Tanzanian ISPs, Iran, corporate firewalls) →
 deploy the Cloudflare Worker relay at `scripts/tg_worker.js` and paste its
 URL into **API base override**. This is the definitive fix. See
 [Cloudflare Worker relay (DPI bypass)](#cloudflare-worker-relay-dpi-bypass).
- **Not sure what your network does?** Run `scripts/tg_diagnose.py` on the Pi —
 it tests every path and prints a clear diagnosis with the next action.

## How SmartBell talks to Telegram

Every call is a plain HTTPS POST/GET to the Bot API. `_call()` in
`backend/app/services/telegram.py` builds the URL via `_api_url(method)` which
reads `settings.TELEGRAM_API_BASE` at call time:

- **Empty (default)** → the URL is `https://api.telegram.org/bot<token>/<method>`
 and the request goes direct (optionally through `TELEGRAM_PROXY`).
- **Set** → the URL is `<TELEGRAM_API_BASE>/bot<token>/<method>` (the base is a
 relay you own — e.g. a Cloudflare Worker). Proxies are automatically bypassed
 in this mode because the relay itself is the DPI-bypass.

The long-poll loop (`_poll_loop`) and the interactive-chat routing (`_agent_reply`)
go through the same `_call()` helper, so switching the API base or the proxy in
the admin panel takes effect on the next poll cycle — no restart needed unless
you also want to reset the failure counter.

## Fast path

Use this when `curl https://api.telegram.org` works from your Pi.

1. Get a bot from [@BotFather](https://t.me/BotFather); copy the token.
2. On the Pi:

 ```bash
 echo "TELEGRAM_BOT_TOKEN=<paste-your-token>" >> ~/smartbell/backend/.env
 sudo systemctl restart smartbell-backend
 ```

 Or open **Admin → Messaging → Telegram Bot → Bot Token**, paste, click
 **Save & Apply** (the token is stored masked in the `app_settings` DB).
3. On Telegram, message the bot: `/link <username> <password>` to bind it to a
 staff account. From then on you can chat with the assistant right there.
4. Optional: set `TELEGRAM_ADMIN_CHAT_IDS` (comma-separated chat ids) so admins
 get Approve/Reject cards for broadcasts.

## Proxy path

Use this if your ISP allows generic proxies but blocks `api.telegram.org`.
SOCKS5 tends to slip past HTTP-CONNECT DPI; HTTP CONNECT proxies also work
when the DPI does not inspect the CONNECT hostname.

**Admin → Messaging → Telegram Proxy**:

- **Active proxy URL** — one of `socks5://host:port` / `http://[user:pass@]host:port` /
 `https://host:port`. Empty = direct.
- **Saved proxies** — the failover pool. Use **Add (test first)** to only add
 candidates that actually reach Telegram; **Remove non-working** prunes dead
 ones. The poll loop rotates through the pool when the current proxy fails
 twice in a row.
- SOCKS5 proxies need `socksio` (already in `backend/requirements.txt`).
- **MTProto (`tg://…`) proxies do NOT work** — those are for the Telegram MTProto
 client protocol, not the HTTPS Bot API.

### Reset stored proxies to config.py defaults

`scripts/tg_reset_proxies.py` clears any `TELEGRAM_PROXY` / `TELEGRAM_PROXIES`
rows saved in the `app_settings` table, so the pool defaults defined in
`backend/app/core/config.py` take effect on the next restart:

```bash
.venv/bin/python scripts/tg_reset_proxies.py
sudo systemctl restart smartbell-backend
```

## Cloudflare Worker relay (DPI bypass)

Some ISPs do SNI-based DPI: they inspect the TLS ClientHello and kill any
connection where SNI = `api.telegram.org`, regardless of the network path. When
that is happening, both direct HTTPS and every proxy fail at TLS handshake
with `_ssl.c:1012: The handshake operation timed out` after ~10-12 s.

The fix is a **relay in front of the Bot API** on a hostname the DPI cannot
block. Cloudflare Workers is ideal: free tier, deploys in 3 minutes, and
`*.workers.dev` is too widely used to filter without breaking a large fraction
of the internet.

### 1. Deploy the Worker (browser, ~3 minutes)

1. Sign up (free) at <https://dash.cloudflare.com/sign-up> — email + password,
 no card needed.
2. In the dashboard, left sidebar → **Workers & Pages** → **Create** →
 **Create Worker**. Give it a name (e.g. `tg-relay`) and click **Deploy**.
3. On the new Worker page click **Edit code**.
4. Select the whole editor (Cmd/Ctrl+A) and delete the placeholder.
5. Paste the contents of `scripts/tg_worker.js` from this repo (it is small; if
 you cannot copy from GitHub, `cat scripts/tg_worker.js` on the Pi and copy).
6. Click **Save and Deploy** (top-right).
7. Copy the Worker URL shown at the top — looks like
 `https://tg-relay.<subdomain>.workers.dev`.

The Worker forwards any request under `/bot<token>/...` to
`https://api.telegram.org` with the body streamed through and a clean header set
(only `content-type`); anything else returns 404. Deploy it on **your own**
Cloudflare account — your bot token flows through it on every request.

**Optional shared secret (recommended).** By default the relay accepts any
`/bot<token>/...` request, so anyone with the URL could use it as an open proxy
to Telegram. To lock it down, set an environment variable `RELAY_SECRET` in the
Worker dashboard (**Settings → Variables**), then put the secret as the first
path segment of the API base:

```
TELEGRAM_API_BASE=https://<name>.<subdomain>.workers.dev/<RELAY_SECRET>
```

`_api_url()` builds `<base>/bot<token>/<method>`, i.e.
`.../<RELAY_SECRET>/bot<token>/<method>`, which the Worker validates and strips
before forwarding — **no backend code change needed**. Leave `RELAY_SECRET`
unset to run the classic open relay.

### 2. Verify the Worker from the Pi

```bash
TOKEN=$(grep -E "^TELEGRAM_BOT_TOKEN=" ~/smartbell/backend/.env | cut -d= -f2)
# If the token lives in app_settings instead of .env, paste it directly below.
time curl -4 -sS --max-time 15 \
 "https://<your-worker>.workers.dev/bot${TOKEN}/getMe"
echo
```

Expected in <3 seconds:

```json
{"ok":true,"result":{"id":8800450253,"is_bot":true,"username":"<your-bot>",...}}
```

If you see `{"ok":false,"error_code":404,"description":"Not Found"}`, your
`$TOKEN` variable is empty — check with `echo "len=${#TOKEN}"`. Paste the token
value in the URL directly and re-run.

### 3. Wire the relay into SmartBell

In the browser, open **Admin → Messaging → Telegram Proxy**:

1. **Active proxy URL** — **clear it** (empty). The relay is the bypass; adding
 a proxy on top of it just re-introduces failure modes.
2. **API base override** — paste `https://<your-worker>.workers.dev` (no trailing
 slash, no `/bot...`).
3. Click **Save & Apply** in that same card.

Then on the Pi:

```bash
sudo systemctl restart smartbell-backend
sleep 8
journalctl -u smartbell-backend --no-pager --since "1 min ago" | grep -iE "telegram|error"
```

You should see **zero** `getUpdates error` lines and **no** `proxy failing,
rotating` lines. Send `/whoami` to the bot — you should get a reply in 2-3 s.

### Force-save if the browser has a stale admin page

If your browser cached the admin HTML from before `TELEGRAM_API_BASE` was added,
the "API base override" field will not appear and the click will not persist
anything. Force-save from the Pi shell:

```bash
COOKIE=$(mktemp)
curl -sS -X POST http://localhost:8000/api/auth/login \
 -H "Content-Type: application/json" \
 -d {"identifier":"admin","password":"smartbell123"} -c "$COOKIE" >/dev/null
curl -sS -X PUT http://localhost:8000/api/admin/messaging-settings \
 -H "Content-Type: application/json" -b "$COOKIE" \
 -d {"TELEGRAM_API_BASE":"https://<your-worker>.workers.dev","TELEGRAM_PROXY":""}
echo; rm -f "$COOKIE"
sudo systemctl restart smartbell-backend
```

### Free-tier limits (comfortably within)

- Cloudflare Workers free: **100,000 requests/day**, 30 s CPU per request.
- SmartBell long-polls every ~25 s → ~3,500 requests/day worst case, plus a
 handful of `sendMessage` calls. Well under the cap; no card required.

## Diagnosing your network

`scripts/tg_diagnose.py` runs a four-step test and prints a clear DIAGNOSIS
block at the end:

```bash
.venv/bin/python scripts/tg_diagnose.py
```

The four checks are:

1. Direct HTTPS to `api.telegram.org` (no proxy)
2. Raw TCP reach to each configured proxy IP (are the proxies routable at all?)
3. SOCKS5 tunnel through each `socks5://…` in the pool
4. HTTP CONNECT tunnel through each `http(s)://…` in the pool

The DIAGNOSIS section maps observed patterns to the fix you need:

- **All four succeed** → drop the proxy; direct works.
- **SOCKS5 tunnels work, direct fails** → set your active proxy to the fastest
 SOCKS5 shown.
- **TCP reach succeeds but every TLS handshake times out** → classic SNI DPI of
 `api.telegram.org`. Deploy the Worker relay above.
- **TCP reach fails everywhere** → outbound firewall / NAT problem, not DPI.

## Reference: log symptoms → causes

| Log line (or curl error) | What it means | Fix |
| --- | --- | --- |
| `telegram: not configured` (result `None`) | `TELEGRAM_BOT_TOKEN` empty | Put the token in `.env` or Admin → Messaging → Telegram Bot |
| `_ssl.c:1012: The handshake operation timed out` (~10-12 s) | SNI DPI blocking `api.telegram.org` | Deploy the Worker relay |
| `Connection refused` in <1 s to a proxy IP | Proxy is dead | Remove-non-working in admin, or fresh pool |
| `Server disconnected without sending a response` | Proxy is stripping TLS bytes | Same as above |
| `telegram: proxy failing, rotating to <next>` | Poll loop hit failure threshold on the current proxy | Ignore if the next one works; if it never stops rotating, deploy the Worker |
| `{"ok":false,"error_code":401,"description":"Unauthorized: invalid token specified"}` | The relay works but the token is wrong | Fix the token; a 401 means Telegram received the request |
| `{"ok":false,"error_code":404,"description":"Not Found"}` | URL has no token — `$TOKEN` was empty | Check `${#TOKEN}` and paste the token directly |

## Rotating the bot token, proxy, or Worker URL

All three live in the `app_settings` DB table, edited through
`PUT /api/admin/messaging-settings` and masked on read (`has_TELEGRAM_BOT_TOKEN`
is `true` after a save; the raw value never leaves the server again).

- **Bot token** — Admin → Messaging → Telegram Bot → Bot Token (paste new, Save).
 Also revoke the old one with `/revoke` in @BotFather.
- **Active proxy** — Admin → Messaging → Telegram Proxy → Active proxy URL.
- **Worker URL** — same card, API base override.

No restart is needed for any of these — `apply_overrides()` re-syncs the live
`settings` object and the poll loop picks it up on the next iteration.

## Security notes

- The Worker sees your bot token in every URL. Deploy on **your own** Cloudflare
 account. Cloudflare already terminates TLS for the Worker, so this is the
 same trust boundary you already implicitly rely on for any Cloudflare service.
- The Worker URL is not a secret on its own, but anyone with **both** the URL
 **and** the bot token could impersonate the bot. Rotate the token if either
 leaks.
- The relay by design accepts any `Bot<token>/method` request — it does not
 authenticate the caller. If you need extra safety, add a shared-secret header
 check inside the Worker `fetch()` and set the same secret on the SmartBell side
 (adding a request header in `_call` is a small change; ask if you need it).

## Related files

- `backend/app/services/telegram.py` — the whole Telegram integration; `_api_url`,
 `_call`, `_poll_loop`, `_agent_reply`, `_maybe_rotate_proxy`, `request_approval`,
 `handle_callback`.
- `backend/app/core/config.py` — defaults for `TELEGRAM_BOT_TOKEN`,
 `TELEGRAM_PROXY`, `TELEGRAM_PROXIES`, `TELEGRAM_API_BASE`,
 `TELEGRAM_ADMIN_CHAT_IDS`, `TELEGRAM_REQUIRE_APPROVAL`.
- `backend/app/services/app_settings.py` — DB-backed override store with
 `TELEGRAM_BOT_TOKEN` marked `secret` (masked on read).
- `backend/app/api/admin.py` — `GET/PUT /api/admin/messaging-settings` and the
 proxy management endpoints (`/api/admin/telegram-proxy/{test,add,delete,prune}`).
- `backend/app/templates/admin.html` — the Messaging + Telegram Proxy card in the
 admin panel.
- `scripts/tg_worker.js` — the Cloudflare Worker relay source.
- `scripts/tg_diagnose.py` — the four-step network diagnostic.
- `scripts/tg_proxy_check.py` — quick reachability check across the pool.
- `scripts/tg_reset_proxies.py` — clear stored proxy overrides so config.py
 defaults apply again.
