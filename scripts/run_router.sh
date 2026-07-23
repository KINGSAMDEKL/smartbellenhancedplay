#!/usr/bin/env bash
# Start the connectivity-aware LLM router (→ configured cloud provider online,
# llama.cpp offline). Provider is set in scripts/router.env (currently freemodel.dev).
# Usage:  ./scripts/run_router.sh
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$HERE"

# Load provider credentials (gitignored). `set -a` exports every assignment, so
# the file can use plain KEY=value lines — the SAME format systemd's
# EnvironmentFile= consumes (see systemd/smartbell-llm-router.service).
set -a
source scripts/router.env
set +a

# Use the project venv.
source .venv/bin/activate

echo "Starting LLM router on :${ROUTER_PORT:-4000} (model: ${GROQ_MODEL:-auto})"
PYTHONPATH=src exec python -m llm_router
