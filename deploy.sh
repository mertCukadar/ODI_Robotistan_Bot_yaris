#!/usr/bin/env bash
# Copies the apocal/ app to the UNO Q over SSH, then builds, uploads and starts it.
# Usage: ODI_SSH=user@<odi-ip> [ODI_KEY=~/.ssh/id_ed25519] ./deploy.sh
# The SSH user needs sudo rights on the board.
set -euo pipefail
HOST=${ODI_SSH:?Set ODI_SSH, for example ODI_SSH=user@192.168.1.50}
OPTS=(-o BatchMode=yes)
[ -n "${ODI_KEY:-}" ] && OPTS+=(-i "$ODI_KEY")
cd "$(dirname "$0")"
scp -q "${OPTS[@]}" -r apocal "$HOST":
ssh "${OPTS[@]}" "$HOST" 'SRC="$HOME/apocal"; cd /tmp &&
  sudo mkdir -p /home/arduino/ArduinoApps/apocal &&
  sudo find /home/arduino/ArduinoApps/apocal -mindepth 1 -maxdepth 1 ! -name .cache ! -name data -exec rm -rf {} + && sudo cp -r "$SRC"/. /home/arduino/ArduinoApps/apocal/ &&
  sudo chown -R arduino:arduino /home/arduino/ArduinoApps/apocal &&
  sudo -u arduino -H bash -c "cd ~ && arduino-app-cli app stop ~/ArduinoApps/apocal >/dev/null 2>&1; arduino-app-cli app start ~/ArduinoApps/apocal 2>&1 | grep -E \"ERROR|error:|started\" | tail -20"'
