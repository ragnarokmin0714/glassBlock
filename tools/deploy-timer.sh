#!/usr/bin/env bash
#
# Refreshes the filter lists every Monday at 09:00 with a systemd user timer.
#
#   tools/deploy-timer.sh            install or update (safe to run again)
#   tools/deploy-timer.sh --status   next run, and the log of the last one
#   tools/deploy-timer.sh --remove   stop the timer and delete the units
#
# It runs tools/update-lists.sh in this folder, on whatever branch is checked
# out, and leaves the refreshed files uncommitted. Chrome still needs a click on
# reload. The timer only runs while you are logged in, unless lingering is on:
# sudo loginctl enable-linger "$USER"
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
dest="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
units=(glassblock-update.service glassblock-update.timer)

case "${1:-}" in
  "")
    mkdir -p "$dest"
    for unit in "${units[@]}"; do
      sed "s|@ROOT@|$root|g" "$root/tools/systemd/$unit" > "$dest/$unit"
    done
    systemctl --user daemon-reload
    systemctl --user enable --now glassblock-update.timer
    systemctl --user list-timers --no-pager glassblock-update.timer
    ;;
  --status)
    systemctl --user list-timers --all --no-pager glassblock-update.timer
    journalctl --user --no-pager -n 25 -u glassblock-update.service
    ;;
  --remove)
    systemctl --user disable --now glassblock-update.timer
    for unit in "${units[@]}"; do rm -f "$dest/$unit"; done
    systemctl --user daemon-reload
    ;;
  *)
    sed -n '3,14p' "$0" | sed 's/^# \{0,1\}//'
    exit 2
    ;;
esac
