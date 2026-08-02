#!/usr/bin/env bash
#
# Serve the OFFLINE local model (llama.cpp llama-server) on :8080, the endpoint
# the LLM router falls back to when every cloud provider is unreachable.
#
#     bash scripts/run_local_llm.sh            # run in the foreground
#     bash scripts/run_local_llm.sh --check    # exit 0 if provisioned, 1 if not
#
# On the Pi this normally runs as smartbell-llama-local.service; use this script
# for a foreground/debug run. On macOS (no systemd) deploy.sh starts it in the
# background via this script.
#
# Provision the build + model first:  bash scripts/install_offline_model.sh
#
# Environment:
#   LLAMA_DIR=<path>        llama.cpp location        (default ~/llama.cpp)
#   LOCAL_PORT=<port>       listen port               (default 8080)
#   LOCAL_MODEL=<alias>     served model name         (default qwen2.5-3b)
#   LLAMA_CTX=<n>           context window            (default 8192)
#   LLAMA_THREADS=<n>       threads                   (default: physical cores)
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_DIR"

RUN_USER="${SUDO_USER:-$(id -un)}"
USER_HOME="$(eval echo "~${RUN_USER}")"

LLAMA_DIR="${LLAMA_DIR:-$USER_HOME/llama.cpp}"
SERVER_BIN="$LLAMA_DIR/build/bin/llama-server"
MODEL_FILE="$REPO_DIR/models/Qwen2.5-3B-Instruct-Q4_K_M.gguf"

# LOCAL_MODEL must match the router's LOCAL_MODEL — it is the name the router
# sends as "model", and llama-server only answers to its --alias.
LOCAL_MODEL="${LOCAL_MODEL:-qwen2.5-3b}"
LOCAL_PORT="${LOCAL_PORT:-8080}"
LLAMA_CTX="${LLAMA_CTX:-8192}"
if [ -z "${LLAMA_THREADS:-}" ]; then
  if [ "$(uname -s)" = "Darwin" ]; then
    LLAMA_THREADS="$(sysctl -n hw.physicalcpu 2>/dev/null || echo 4)"
  else
    LLAMA_THREADS="$(nproc 2>/dev/null || echo 4)"
  fi
fi

if [ ! -x "$SERVER_BIN" ] || [ ! -f "$MODEL_FILE" ]; then
  if [ "${1:-}" = "--check" ]; then exit 1; fi
  echo "ERROR: the offline model is not provisioned." >&2
  [ -x "$SERVER_BIN" ] || echo "  missing binary: $SERVER_BIN" >&2
  [ -f "$MODEL_FILE" ] || echo "  missing model:  $MODEL_FILE" >&2
  echo "Run: bash scripts/install_offline_model.sh" >&2
  exit 1
fi

if [ "${1:-}" = "--check" ]; then exit 0; fi

echo "Starting local LLM on :${LOCAL_PORT} (alias: ${LOCAL_MODEL}, ${LLAMA_THREADS} threads)"
# --jinja enables tool-calling (applies the model's chat template); --reasoning
# off, --swa-full and -fa on cut latency on constrained hardware.
exec "$SERVER_BIN" \
  -m "$MODEL_FILE" \
  -c "$LLAMA_CTX" --jinja --reasoning off --swa-full -fa on \
  -t "$LLAMA_THREADS" -tb "$LLAMA_THREADS" \
  --alias "$LOCAL_MODEL" --host 127.0.0.1 --port "$LOCAL_PORT"
