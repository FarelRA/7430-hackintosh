#!/bin/sh
# Install the one-shot Wi-Fi boot watchdog as a LaunchDaemon.
# Run with sudo on macOS after the EFI boots; uninstall.sh removes it.
# Stays POSIX sh: this runs at boot where python3 may not exist.
set -eu

[ "$(id -u)" -eq 0 ] || { echo "run with sudo" >&2; exit 1; }
D=$(cd "$(dirname "$0")" && pwd)
P=/Library/LaunchDaemons/local.wifi-boot.plist
mkdir -p /usr/local/libexec
install -m 755 "$D/wifi-boot.sh" /usr/local/libexec/wifi-boot.sh
install -m 644 "$D/local.wifi-boot.plist" "$P"
launchctl bootout system "$P" 2>/dev/null || true
launchctl bootstrap system "$P"
echo "installed; log: /var/log/wifi-boot.log"
