#!/bin/sh
# sudo sh tools/wifi-boot/uninstall.sh
set -eu
[ "$(id -u)" -eq 0 ] || { echo "run with sudo" >&2; exit 1; }
P=/Library/LaunchDaemons/local.wifi-boot.plist
launchctl bootout system "$P" 2>/dev/null || true
rm -f "$P" /usr/local/libexec/wifi-boot.sh
echo "removed"
