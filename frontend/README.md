# SmartBell Frontend (React SPA)

An industrial-grade single-page app for SmartBell, built with **React + TypeScript
+ Vite + Tailwind CSS** and a shadcn-style component system. It talks to the
existing FastAPI backend (REST at `/api`, WebSockets at `/ws`) and is served
under `/app`.

## Pages

| Route | Page | Notes |
|-------|------|-------|
| `/app/login` | Login | Cookie-based auth, rate-limit aware |
| `/app/` `/app/chat/:id` | Chat | Live WebSocket streaming, tool-call display, markdown, Confirm/Cancel card for previewed writes |
| `/app/settings` | Settings | Profile, appearance (light/dark/OLED), chat/voice, notifications, password |
| `/app/admin` | Admin | Overview/health, users CRUD, bell schedule, four-state audit log, messaging (admin only) |
| `/app/bell-monitor` | Bell Monitor | Live bell queue + software bell audio (admin only) |
| `/app/display/:className` | Kiosk Display | Public per-class live timetable |

## Development

The backend must be running on `http://localhost:8000` (Vite proxies `/api`,
`/ws`, and `/sounds` to it).

```bash
cd frontend
npm install
npm run dev          # http://localhost:5173/app/
```

## Production build

```bash
npm run build        # outputs to frontend/dist
npm run typecheck    # optional: strict TS check
```

The FastAPI backend automatically serves `frontend/dist` at `/app` when it
exists (override the location with the `SPA_DIST_DIR` env var). With the
provided root `Dockerfile`, the SPA is built and bundled into the backend image:

```bash
docker build -t smartbell .
docker run -p 8000:8000 --env-file backend/.env smartbell
# open http://localhost:8000/app
```

## Confirming a write (two-phase)

Write tools don't commit on the first call. They return a `needs_confirmation`
envelope (`status`, `action_summary`, `pending_id`, `tool`) which the backend
broadcasts to the browser as a `tool_result` WebSocket event. `ChatPage` narrows
that payload and renders a `ConfirmBar` with the summary and a **Confirm** /
**Cancel** pair.

Two things about this are deliberate and easy to break:

- **The buttons send ordinary chat messages**, not a bespoke protocol frame —
  Confirm sends `"yes"`, Cancel sends `"no"`, both through the same
  `handleSend` → `send({type:"message"})` path a typed reply uses. The server's
  existing affirmative detection and pending-action store stay the single source
  of confirmation logic, so there is no second code path that could drift or be
  bypassed by a crafted client message.
- **Cancel must never send the literal word `"cancel"`.** `"cancel"` appears in
  the backend's fresh-command vocabulary, so it would be read as a new
  *cancel-a-period* command rather than a decline. `"no"` is a recognised
  negation and correctly declines.

The bar is cleared whenever the pending state could be stale: on any new
outbound message, when `confirm_action` returns, on a stream `error`, and on
conversation switch (keyed on the conversation id alone, so a background history
refetch cannot clear a live prompt). It also renders only once the turn settles,
so it appears beneath the assistant's own "shall I go ahead?" text.

## Admin audit log

`CommandLog` records four outcomes and the logs panel renders each one
distinctly: `SUCCESS`, `REJECTED` (a policy denial), `PENDING_APPROVAL` (an
action item awaiting an approver) and `ERROR` (a failure) each get their own
icon, colour and visible badge. Keeping `PENDING_APPROVAL` and `REJECTED`
visually separate from `ERROR` matters — they previously all rendered as the
same grey ✗, which hid the approval queue.

## Design system

- Theme tokens are CSS variables in `src/index.css`, switched via the
  `data-theme` attribute (`light` / `dark` / `oled`), matching the legacy
  `theme.js` contract (localStorage key `smartbell-theme`).
- UI primitives live in `src/components/ui` (Button, Card, Input, Dialog, Tabs,
  Switch, Dropdown, Avatar, Badge, …), composed with `class-variance-authority`
  and `tailwind-merge`.
- Data fetching uses `@tanstack/react-query`; real-time uses a reconnecting
  `useWebSocket` hook.
