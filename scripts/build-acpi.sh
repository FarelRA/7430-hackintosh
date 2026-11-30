#!/usr/bin/env bash
# Compile the SSDT sources in src/acpi into out/acpi/*.aml.
# Run after fetching acpica (`iasl`); make-efi.py consumes the output.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SRC="$ROOT/src/acpi"
OUT="$ROOT/out/acpi"

command -v iasl >/dev/null || { echo "iasl not found (install acpica)"; exit 1; }
mkdir -p "$OUT"

fail=0
for f in "$SRC"/*.dsl; do
  base="$(basename "${f%.dsl}")"
  echo "· $base"
  if ! iasl -p "$OUT/$base" -tc "$f" >/tmp/iasl-"$base".log 2>&1; then
    echo "  FAILED"; cat /tmp/iasl-"$base".log; fail=1
  fi
done

[ "$fail" -eq 0 ] && echo "all SSDTs compiled into $OUT" || exit 1
