#!/usr/bin/env bash
# Optional: install the HDMI kiosk (cage + chromium) that shows the live class
# display full-screen on the Pi HDMI output. Installed DISABLED by default -
# enable it only when you want the screen to auto-start on boot.
set -e
REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"
RUN_USER="${SUDO_USER:-$(whoami)}"
RUN_UID="$(id -u "$RUN_USER")"
CLASS="${1:-Form 1A}"
URL_CLASS="$(python3 -c "import urllib.parse,sys; print(urllib.parse.quote(sys.argv[1]))" "$CLASS")"
echo "==> Installing kiosk packages (cage + chromium)"
sudo apt-get update
sudo apt-get install -y cage chromium || sudo apt-get install -y cage chromium-browser
CHROMIUM_BIN="$(command -v chromium || command -v chromium-browser)"
echo "==> Installing smartbell-kiosk.service (user=$RUN_USER uid=$RUN_UID class=$CLASS)"
sed -e "s#^User=pi#User=$RUN_USER#" -e "s#/run/user/1000#/run/user/$RUN_UID#" -e "s#/usr/bin/chromium #$CHROMIUM_BIN #" -e "s#display/Form%201A#display/$URL_CLASS#" "$REPO_DIR/systemd/smartbell-kiosk.service" | sudo tee /etc/systemd/system/smartbell-kiosk.service >/dev/null
sudo systemctl daemon-reload
echo ""
echo "Kiosk installed but NOT enabled. Turn it on now + on boot: sudo systemctl enable --now smartbell-kiosk"
echo "Stop it (back to console): sudo systemctl stop smartbell-kiosk"
echo "Stop it starting on boot: sudo systemctl disable smartbell-kiosk"
