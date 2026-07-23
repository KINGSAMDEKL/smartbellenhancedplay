# SmartBell Frontend (React SPA)

An industrial-grade single-page app for SmartBell, built with **React + TypeScript
+ Vite + Tailwind CSS** and a shadcn-style component system. It talks to the
existing FastAPI backend (REST at `/api`, WebSockets at `/ws`) and is served
under `/app`.

## Pages

| Route | Page | Notes |
|-------|------|-------|
| `/app/login` | Login | Cookie-based auth, rate-limit aware |
| `/app/` `/app/chat/:id` | Chat | Live WebSocket streaming, tool-call display, markdown |
| `/app/settings` | Settings | Profile, appearance (light/dark/OLED), chat/voice, notifications, password |
| `/app/admin` | Admin | Overview/health, users CRUD, bell schedule, logs, messaging (admin only) |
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

## Design system

- Theme tokens are CSS variables in `src/index.css`, switched via the
  `data-theme` attribute (`light` / `dark` / `oled`), matching the legacy
  `theme.js` contract (localStorage key `smartbell-theme`).
- UI primitives live in `src/components/ui` (Button, Card, Input, Dialog, Tabs,
  Switch, Dropdown, Avatar, Badge, …), composed with `class-variance-authority`
  and `tailwind-merge`.
- Data fetching uses `@tanstack/react-query`; real-time uses a reconnecting
  `useWebSocket` hook.
