#!/usr/bin/env bash
#
# Provision the OFFLINE local LLM: build llama.cpp and fetch the Qwen2.5-3B
# GGUF so the agent keeps answering when every cloud provider is unreachable.
#
#     bash scripts/install_offline_model.sh
#
# Called automatically by deploy.sh (dev) and scripts/install.sh (Pi). Run it
# directly to (re)provision on its own. Safe to re-run: an existing llama.cpp
# build and an already-downloaded model are reused.
#
# Platforms:
#   Linux / Raspberry Pi OS — apt build deps, CPU build (-DGGML_NATIVE=ON),
#                             wires + enables the smartbell-llama-local unit.
#   macOS                   — Homebrew build deps; Metal on Apple Silicon, plain
#                             native CPU on Intel. No systemd; deploy.sh starts
#                             llama-server itself.
#
# Environment:
#   SKIP_LOCAL_LLM=1     skip entirely (deploy continues cloud-only)
#   LOCAL_LLM_DRY_RUN=1  print the resolved plan and exit without building
#   LOCAL_LLM_REBUILD=1  force a rebuild even if llama-server already exists
#   LLAMA_DIR=<path>     llama.cpp checkout/build location (default ~/llama.cpp)
#   MODEL_URL=<url>      alternative GGUF to download
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_DIR"

if [ "${SKIP_LOCAL_LLM:-0}" = "1" ]; then
  echo "==> SKIP_LOCAL_LLM=1 — skipping the offline model."
  echo "    The router will have no local fallback; an internet outage returns"
  echo "    a 502 instead of a local answer."
  exit 0
fi

# ── Resolve the platform and every path up front ────────────────
# Running under sudo must still target the invoking user's home, not /root.
RUN_USER="${SUDO_USER:-$(id -un)}"
USER_HOME="$(eval echo "~${RUN_USER}")"

OS="$(uname -s)"
case "$OS" in
  Darwin) PLATFORM="macos" ;;
  Linux)  PLATFORM="linux" ;;
  *)      echo "ERROR: unsupported platform '$OS' (need Linux or macOS)." >&2; exit 1 ;;
esac

ARCH="$(uname -m)"
if [ "$PLATFORM" = "macos" ]; then
  CORES="$(sysctl -n hw.physicalcpu 2>/dev/null || echo 4)"
  # Metal is an Apple-Silicon path. On an Intel Mac it is not a win (and can
  # fail to build), so only enable it on arm64 and build CPU/native otherwise.
  if [ "$ARCH" = "arm64" ]; then
    CMAKE_ACCEL="-DGGML_METAL=ON"
    ACCEL_LABEL="Metal (Apple Silicon GPU)"
  else
    CMAKE_ACCEL="-DGGML_METAL=OFF -DGGML_NATIVE=ON"
    ACCEL_LABEL="CPU (Intel Mac, native)"
  fi
else
  CORES="$(nproc 2>/dev/null || echo 4)"
  CMAKE_ACCEL="-DGGML_NATIVE=ON"
  ACCEL_LABEL="CPU (native/ARM-optimized)"
fi

LLAMA_DIR="${LLAMA_DIR:-$USER_HOME/llama.cpp}"
SERVER_BIN="$LLAMA_DIR/build/bin/llama-server"
MODEL_DIR="$REPO_DIR/models"
MODEL_FILE="$MODEL_DIR/Qwen2.5-3B-Instruct-Q4_K_M.gguf"
MODEL_URL="${MODEL_URL:-https://huggingface.co/bartowski/Qwen2.5-3B-Instruct-GGUF/resolve/main/Qwen2.5-3B-Instruct-Q4_K_M.gguf?download=true}"
# A truncated/failed download leaves a small file; Q4_K_M for 3B is ~1.9 GB.
MIN_MODEL_BYTES=1000000000

echo "==> SmartBell offline model provisioning"
echo "    platform:   $PLATFORM ($ACCEL_LABEL, ${CORES} cores)"
echo "    llama.cpp:  $LLAMA_DIR"
echo "    model:      $MODEL_FILE"
echo "    user:       $RUN_USER"

if [ "${LOCAL_LLM_DRY_RUN:-0}" = "1" ]; then
  echo "==> LOCAL_LLM_DRY_RUN=1 — plan only, nothing built or downloaded."
  exit 0
fi

_filesize() {  # $1 = path → size in bytes (0 when absent)
  [ -f "$1" ] || { echo 0; return; }
  if [ "$PLATFORM" = "macos" ]; then stat -f%z "$1"; else stat -c%s "$1"; fi
}

# ── 1. Build dependencies ───────────────────────────────────────
if [ "$PLATFORM" = "macos" ]; then
  command -v brew >/dev/null 2>&1 || {
    echo "ERROR: Homebrew not found. Install it from https://brew.sh, then re-run." >&2
    exit 1
  }
  echo "==> Installing build deps (brew: cmake, git)"
  brew list cmake >/dev/null 2>&1 || brew install cmake
  brew list git   >/dev/null 2>&1 || brew install git
else
  echo "==> Installing build deps (apt: cmake, build-essential, git, curl)"
  sudo apt-get update
  sudo apt-get install -y cmake build-essential git curl
fi

# ── 2. Build llama.cpp ──────────────────────────────────────────
if [ -x "$SERVER_BIN" ] && [ "${LOCAL_LLM_REBUILD:-0}" != "1" ]; then
  echo "==> llama-server already built — reusing (LOCAL_LLM_REBUILD=1 to force)"
else
  echo "==> Building llama.cpp — $ACCEL_LABEL, -j${CORES} (this takes a while)"
  [ -d "$LLAMA_DIR/.git" ] || git clone --depth 1 https://github.com/ggml-org/llama.cpp "$LLAMA_DIR"
  # LLAMA_CURL=OFF drops the libcurl dependency; the GGUF is fetched below.
  cmake -S "$LLAMA_DIR" -B "$LLAMA_DIR/build" $CMAKE_ACCEL -DLLAMA_CURL=OFF
  cmake --build "$LLAMA_DIR/build" --config Release -j"$CORES" --target llama-server
  [ -x "$SERVER_BIN" ] || { echo "ERROR: build finished but $SERVER_BIN is missing." >&2; exit 1; }
fi

# ── 3. Download the GGUF (~2 GB, resumable) ─────────────────────
mkdir -p "$MODEL_DIR"
if [ "$(_filesize "$MODEL_FILE")" -ge "$MIN_MODEL_BYTES" ]; then
  echo "==> Model already present — skipping download"
else
  echo "==> Downloading Qwen2.5-3B-Instruct Q4_K_M (~2 GB, resumable)"
  curl -fL -C - -o "$MODEL_FILE.part" "$MODEL_URL"
  actual="$(_filesize "$MODEL_FILE.part")"
  if [ "$actual" -lt "$MIN_MODEL_BYTES" ]; then
    rm -f "$MODEL_FILE.part"
    echo "ERROR: download looks truncated (${actual} bytes). Re-run to resume." >&2
    exit 1
  fi
  mv "$MODEL_FILE.part" "$MODEL_FILE"
fi

# ── 4. Serve it ─────────────────────────────────────────────────
if [ "$PLATFORM" = "macos" ]; then
  echo ""
  echo "==> Provisioned. macOS has no systemd, so llama-server is not a service."
  echo "    deploy.sh starts it automatically in the background."
  echo "    Run it manually with:  bash scripts/run_local_llm.sh"
else
  UNIT=/etc/systemd/system/smartbell-llama-local.service
  if [ -f "$UNIT" ]; then
    echo "==> Pointing smartbell-llama-local at this build, then enabling it"
    # Rewrite the binary + model paths to whatever we actually resolved, so the
    # unit works regardless of the repo location or the user's home directory.
    sudo sed -i \
      -e "s#^ExecStart=.*llama-server#ExecStart=$SERVER_BIN#" \
      -e "s#-m .*\.gguf#-m $MODEL_FILE#" \
      -e "s#^User=.*#User=$RUN_USER#" \
      "$UNIT"
    sudo systemctl daemon-reload
    sudo systemctl enable --now smartbell-llama-local
    sleep 3
    systemctl is-active smartbell-llama-local || true
  else
    echo "==> WARNING: $UNIT not found — run scripts/install.sh first, then re-run"
    echo "    this script to enable the service."
  fi
fi

echo "==> Offline model ready. The router fails over to it automatically when"
echo "    every cloud provider is unreachable."
