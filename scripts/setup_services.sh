#!/usr/bin/env bash
set -euo pipefail
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUN_USER="${SUDO_USER:-$USER}"
RUN_GROUP="$(id -gn "$RUN_USER")"
DEFAULT_DEVICE="plughw:2,0"

if [[ ! -x "$PROJECT_DIR/.venv/bin/python" ]]; then echo "Run ./install.sh first." >&2; exit 1; fi
if ! command -v arecord >/dev/null 2>&1; then echo "Install alsa-utils first." >&2; exit 1; fi
if [[ "$PROJECT_DIR" =~ [[:space:]] ]]; then echo "Project path must not contain spaces." >&2; exit 1; fi

echo "Available ALSA recording devices:"
arecord -l || true
read -r -p "ALSA device [$DEFAULT_DEVICE]: " AUDIO_DEVICE
AUDIO_DEVICE="${AUDIO_DEVICE:-$DEFAULT_DEVICE}"
if [[ ! "$AUDIO_DEVICE" =~ ^[A-Za-z0-9_.,:=+-]+$ ]]; then echo "Invalid ALSA device string." >&2; exit 1; fi

TEST_WAV="$(mktemp --suffix=.wav)"
trap 'rm -f "$TEST_WAV"' EXIT
echo "Testing microphone for 3 seconds using $AUDIO_DEVICE"
if ! arecord -D "$AUDIO_DEVICE" -t wav -f S16_LE -r 48000 -c 1 -d 3 "$TEST_WAV"; then echo "Mic test failed; no services installed." >&2; exit 1; fi
TEST_BYTES="$(stat -c "%s" "$TEST_WAV")"
if (( TEST_BYTES < 1000 )); then echo "Recording test file is too small." >&2; exit 1; fi
echo "Microphone test passed: $TEST_BYTES bytes"

read -r -p "Dashboard bind [0.0.0.0 for trusted LAN, 127.0.0.1 for Pi only] (default 0.0.0.0): " INPUT_HOST
DASHBOARD_HOST="${INPUT_HOST:-0.0.0.0}"
if [[ "$DASHBOARD_HOST" != "0.0.0.0" && "$DASHBOARD_HOST" != "127.0.0.1" ]]; then echo "Choose 0.0.0.0 or 127.0.0.1." >&2; exit 1; fi

if getent group audio >/dev/null; then
  if ! id -nG "$RUN_USER" | tr " " "\n" | grep -qx audio; then sudo usermod -aG audio "$RUN_USER"; fi
  AUDIO_GROUP_LINE="SupplementaryGroups=audio"
else AUDIO_GROUP_LINE=""; fi

sudo tee /etc/default/listening-box >/dev/null <<EOF
LISTENING_BOX_AUDIO_DEVICE=$AUDIO_DEVICE
LISTENING_BOX_HOST=$DASHBOARD_HOST
LISTENING_BOX_BIRDNET=0
LISTENING_BOX_YAMNET=0
EOF

sudo tee /etc/systemd/system/listening-box.service >/dev/null <<EOF
[Unit]
Description=The Listening Box audio recording scheduler
Wants=network-online.target
After=network-online.target sound.target
[Service]
Type=simple
User=$RUN_USER
Group=$RUN_GROUP
$AUDIO_GROUP_LINE
WorkingDirectory=$PROJECT_DIR
EnvironmentFile=/etc/default/listening-box
Environment=PYTHONUNBUFFERED=1
ExecStart=$PROJECT_DIR/.venv/bin/python $PROJECT_DIR/scheduler.py
Restart=always
RestartSec=10
NoNewPrivileges=true
PrivateTmp=true
[Install]
WantedBy=multi-user.target
EOF

sudo tee /etc/systemd/system/listening-box-dashboard.service >/dev/null <<EOF
[Unit]
Description=The Listening Box local research dashboard
Wants=network-online.target
After=network-online.target
[Service]
Type=simple
User=$RUN_USER
Group=$RUN_GROUP
$AUDIO_GROUP_LINE
WorkingDirectory=$PROJECT_DIR
EnvironmentFile=/etc/default/listening-box
Environment=PYTHONUNBUFFERED=1
ExecStart=$PROJECT_DIR/.venv/bin/python $PROJECT_DIR/dashboard.py
Restart=always
RestartSec=10
NoNewPrivileges=true
PrivateTmp=true
[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now listening-box.service listening-box-dashboard.service
echo "Services installed and enabled."
echo "Check: sudo systemctl status listening-box.service"
echo "Check: sudo systemctl status listening-box-dashboard.service"
echo "Logs: journalctl -u listening-box.service -f"
echo "Dashboard: http://<PI-IP>:5000"
echo "Do not expose port 5000 to the public internet."
