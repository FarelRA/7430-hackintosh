#!/bin/sh
# Remove the Wi-Fi boot watchdog installed by install.sh.
# Run with sudo on macOS; the EFI itself is untouched.
# Stays POSIX sh: this runs at boot where python3 may not exist.
set -eu

[ "$(id -u)" -eq 0 ] || { echo "run with sudo" >&2; exit 1; }
P=/Library/LaunchDaemons/local.wifi-boot.plist
launchctl bootout system "$P" 2>/dev/null || true
rm -f "$P" /usr/local/libexec/wifi-boot.sh
echo "removed"
