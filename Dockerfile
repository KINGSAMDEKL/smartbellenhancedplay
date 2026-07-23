# SmartBell — full-stack image: builds the React SPA and serves it from the
# FastAPI backend at /app (API stays at /api, WebSockets at /ws). The keyless
# LLM router runs alongside the backend in the same container; add your provider
# + key in the WebUI (Admin -> LLM) after starting.
#
#   docker build -t smartbell .
#   docker run -p 8000:8000 --env-file backend/.env smartbell
#
# Open http://localhost:8000/app

# ── Stage 1: build the frontend ─────────────────────────────────
FROM node:22-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# ── Stage 2: backend runtime ────────────────────────────────────
FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    SPA_DIST_DIR=/srv/frontend/dist

WORKDIR /srv/backend

RUN apt-get update \
    && apt-get install -y --no-install-recommends libpq5 curl \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt ./
RUN pip install -r requirements.txt

COPY backend/ /srv/backend/
COPY assets/ /srv/assets/
# The LLM router (src/llm_router) runs in-container alongside the backend.
COPY src/ /srv/src/
COPY docker-entrypoint.sh /srv/docker-entrypoint.sh
RUN chmod +x /srv/docker-entrypoint.sh
# The built SPA from stage 1 (served at /app by the backend).
COPY --from=web /web/dist /srv/frontend/dist

# Backend talks to the in-container router; both stay keyless (configure in UI).
ENV OLLAMA_BASE_URL=http://localhost:4000 \
    ROUTER_PORT=4000

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -fsS http://localhost:8000/healthz || exit 1

CMD ["/srv/docker-entrypoint.sh"]
