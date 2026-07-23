#!/usr/bin/env bash
# Optional: build llama.cpp + fetch the Qwen2.5-3B GGUF so the agent has an
# OFFLINE fallback when the cloud providers are unreachable. Safe to re-run.
# Run AFTER scripts/install.sh (which installs the systemd unit this enables).
set -euo pipefail
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LLAMA_DIR="$HOME/llama.cpp"
MODEL_DIR="$REPO_DIR/models"
MODEL_FILE="$MODEL_DIR/Qwen2.5-3B-Instruct-Q4_K_M.gguf"
MODEL_URL="https://huggingface.co/bartowski/Qwen2.5-3B-Instruct-GGUF/resolve/main/Qwen2.5-3B-Instruct-Q4_K_M.gguf?download=true"

echo "==> Installing build deps (cmake, git, libcurl)"
sudo apt-get update
sudo apt-get install -y cmake build-essential git libcurl4-openssl-dev wget

echo "==> Building llama.cpp at $LLAMA_DIR (CPU, ARM-optimized)"
[ -d "$LLAMA_DIR" ] || git clone https://github.com/ggml-org/llama.cpp "$LLAMA_DIR"
cmake -S "$LLAMA_DIR" -B "$LLAMA_DIR/build" -DGGML_NATIVE=ON
cmake --build "$LLAMA_DIR/build" --config Release -j"$(nproc)"

echo "==> Downloading model to $MODEL_FILE (~2 GB; skipped if present)"
mkdir -p "$MODEL_DIR"
[ -f "$MODEL_FILE" ] || wget -O "$MODEL_FILE" "$MODEL_URL"

echo "==> Pointing the systemd unit at this build, then enabling it"
UNIT=/etc/systemd/system/smartbell-llama-local.service
if [ -f "$UNIT" ]; then
 sudo sed -i "s#/home/pi/llama.cpp#$LLAMA_DIR#g" "$UNIT"
 sudo systemctl daemon-reload
 sudo systemctl enable --now smartbell-llama-local
 sleep 3
 systemctl is-active smartbell-llama-local || true
 curl -s localhost:8080/v1/models || true
else
 echo " Unit not found — run scripts/install.sh first, then re-run this."
fi
echo "==> Done. The router fails over to this local model automatically when the cloud is unreachable."

