#!/usr/bin/env bash
# Show the live xHCI port state of this Linux host, so usb/ports.json can be
# checked against reality. Plug one device at a time into a physical port and
# the port that flips to CCS/PED is the one that connector uses.
set -euo pipefail

DBG=/sys/kernel/debug/usb/xhci

SUDO=""
if [ "$(id -u)" -ne 0 ] && command -v sudo >/dev/null && sudo -n true 2>/dev/null; then
  SUDO="sudo -n"
fi

run() {
  if [ -n "$SUDO" ]; then
    $SUDO "$@"
  else
    "$@"
  fi
}

if ! run test -d "$DBG" 2>/dev/null; then
  echo "error: $DBG is not available; run 'sudo mount -t debugfs none /sys/kernel/debug'" >&2
  exit 1
fi

echo "== controllers =="
for c in $(run ls "$DBG"); do
  echo "$c  $(lspci -s "$c" 2>/dev/null | cut -d' ' -f2- || true)"
done

echo
echo "== ports (CCS = device connected) =="
for c in $(run ls "$DBG"); do
  echo "-- $c"
  for p in $(run ls "$DBG/$c/ports"); do
    sc="$(run cat "$DBG/$c/ports/$p/portsc" 2>/dev/null || true)"
    flags=""
    case "$sc" in *CCS*) flags="$flags CCS" ;; esac
    case "$sc" in *PED*) flags="$flags PED" ;; esac
    case "$sc" in *U3*)  flags="$flags U3"  ;; esac
    printf '  %-7s %s\n' "${p#port}" "${flags:- idle}"
  done
done

echo
echo "== attached devices =="
lsusb -t

cat <<'EOF'

Expected on this machine (usb/ports.json):
  00:14.0  6 = webcam, 8 = BCM58200, 10 = AX211 Bluetooth
           3 = USB-A 3.2 Gen 1 (verify: plug a stick into the USB-A port)
  00:0d.0  1/2/3 = the two USB-C ports
EOF
