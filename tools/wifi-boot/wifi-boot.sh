#!/bin/sh
# One-shot per boot: if ForbiddenItlwm never logs SSM_EVENT_FW_LOADED
# (upstream issue #20), the firmware is not ALIVE and Wi-Fi does not scan
# until it is toggled. Wait up to 240 s, then toggle en0 at most twice.
# Stays POSIX sh: this runs at boot where python3 may not exist.
set -u

IF=${WIFI_IF:-en0}
LOG=${WIFI_LOG:-/var/log/wifi-boot.log}

log() { echo "$(date '+%F %T') $*" >> "$LOG"; }

boot_secs() { sysctl -n kern.boottime | sed -E 's/^\{ sec = ([0-9]+).*/\1/'; }
START=$(date -r "$(boot_secs)" '+%Y-%m-%d %H:%M:%S')

loaded() {
  /usr/bin/log show --start "$START" --style compact \
    --predicate 'process == "kernel" AND eventMessage CONTAINS "SSM_EVENT_FW_LOADED"' \
    2>/dev/null | grep -q SSM_EVENT_FW_LOADED
}

i=0
while [ "$i" -lt 24 ]; do
  sleep 10
  i=$((i + 1))
  if loaded; then
    log "firmware loaded after $((i * 10))s"
    exit 0
  fi
done

log "no SSM_EVENT_FW_LOADED after 240s; toggling $IF"
n=0
while [ "$n" -lt 2 ]; do
  n=$((n + 1))
  networksetup -setairportpower "$IF" off
  sleep 3
  networksetup -setairportpower "$IF" on
  sleep 12
  if loaded; then
    log "firmware loaded after toggle $n"
    exit 0
  fi
done

log "firmware still not loaded after 2 toggles"
