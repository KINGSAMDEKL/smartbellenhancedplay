#!/usr/bin/env bash
# Start the SmartBell FastAPI backend (talks to the router on :4000).
# Usage:  ./scripts/run_backend.sh
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$HERE"

source .venv/bin/activate
cd backend
# backend/.env supplies DATABASE_URL, SECRET_KEY, OLLAMA_BASE_URL, LLM_MODEL, etc.
#
# ── Tool / request strategy ─────────────────────────────────────────────
# AGENT_LAZY_TOOLS=false  → send tools in one call (no extra load_tools request).
# ENABLE_MODEL_FORMATTING=true → the model (Qwen 2.5 72B) formats/explains tables
#                                itself as stylish markdown (no in-code tables).
#                                Costs one extra model request per tabular turn.
# ENABLE_AGENT_UPGRADE=false → lean base tool set (smaller single request).
export AGENT_LAZY_TOOLS="${AGENT_LAZY_TOOLS:-false}"
export ENABLE_MODEL_FORMATTING="${ENABLE_MODEL_FORMATTING:-true}"
export ENABLE_AGENT_UPGRADE="${ENABLE_AGENT_UPGRADE:-false}"
# MODEL_DRIVEN_CONFIRM=true → the model itself calls confirm_action on "yes"
# (pure agent). false → deterministic yes-shortcut (robust for the offline 3B).
export MODEL_DRIVEN_CONFIRM="${MODEL_DRIVEN_CONFIRM:-true}"
exec uvicorn app.main:app --host 127.0.0.1 --port 8000
