#!/usr/bin/env bash
# Fetch every upstream this repo builds from or references.
#
#   * git sources are cloned into vendor/ and pinned to deps/sources.lock
#   * release binaries are downloaded by scripts/fetch-releases.py
#
# Linux and macOS. Safe to re-run.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEPS="$ROOT/vendor"
LOCK="$ROOT/deps/sources.lock"
mkdir -p "$DEPS"

# --latest ignores the lock and moves every source tree to the tip of its
# default branch, then rewrites the lock with the new commits.
LATEST=0
[ "${1:-}" = "--latest" ] && LATEST=1

# macOS ships bash 3.2, so avoid associative arrays.
pin_for() {
  [ -f "$LOCK" ] || return 0
  awk -v n="$1" '$1 == n { print $2; exit }' "$LOCK"
}

clone() {
  local name="$1" url="$2" dir="$DEPS/$1"
  if [ ! -d "$dir/.git" ]; then
    echo "+ clone $name"
    git clone --depth 1 "$url" "$dir"
  else
    echo "· $name present"
  fi

  if [ "$LATEST" -eq 1 ]; then
    echo "  latest $name"
    if ! git -C "$dir" fetch --depth 1 origin HEAD >/dev/null 2>&1; then
      git -C "$dir" fetch origin >/dev/null 2>&1 || true
    fi
    git -C "$dir" -c advice.detachedHead=false checkout -q FETCH_HEAD
    return
  fi

  local want
  want="$(pin_for "$name")"
  if [ -n "$want" ]; then
    local have
    have="$(git -C "$dir" rev-parse HEAD)"
    if [ "$have" != "$want" ]; then
      echo "  pin $name -> ${want:0:12}"
      if ! git -C "$dir" cat-file -e "$want^{commit}" 2>/dev/null; then
        git -C "$dir" fetch --depth 1 origin "$want" >/dev/null 2>&1 || \
          git -C "$dir" fetch origin >/dev/null 2>&1 || true
      fi
      if ! git -C "$dir" -c advice.detachedHead=false checkout -q "$want" 2>/dev/null; then
        # Shallow clones sometimes cannot fetch an arbitrary commit.
        git -C "$dir" fetch --unshallow origin >/dev/null 2>&1 || \
          git -C "$dir" fetch origin >/dev/null 2>&1 || true
        git -C "$dir" -c advice.detachedHead=false checkout -q "$want"
      fi
    fi
  fi
}

# Everything is compiled from the tip of its default branch ("absolute
# latest"), pinned in deps/sources.lock. Run
# `./scripts/fetch-deps.sh --latest` to move the pins forward.
clone AppleALC                   https://github.com/acidanthera/AppleALC
clone Lilu                       https://github.com/acidanthera/Lilu
clone MacKernelSDK               https://github.com/acidanthera/MacKernelSDK
clone VirtualSMC                 https://github.com/acidanthera/VirtualSMC
clone NVMeFix                    https://github.com/acidanthera/NVMeFix
clone RestrictEvents             https://github.com/acidanthera/RestrictEvents
clone BrcmPatchRAM               https://github.com/acidanthera/BrcmPatchRAM
clone BrightnessKeys             https://github.com/acidanthera/BrightnessKeys
clone CpuTscSync                 https://github.com/acidanthera/CpuTscSync
clone ECEnabler                  https://github.com/averycblack/ECEnabler
clone VoodooPS2                  https://github.com/acidanthera/VoodooPS2
clone VoodooInput                https://github.com/acidanthera/VoodooInput
clone VoodooI2C                  https://github.com/VoodooI2C/VoodooI2C
clone VoodooInjector             https://github.com/Qonfused/VoodooInjector
clone S0ixStandby                https://github.com/labrouss/S0ixStandby
clone IntelBluetoothFirmware     https://github.com/OpenIntelWireless/IntelBluetoothFirmware
clone USBToolBox                 https://github.com/USBToolBox/kext
clone SimpleHDA                  https://github.com/laobamac/SimpleHDA
clone ForbiddenItlwm             https://github.com/retropineaple/ForbiddenItlwm
clone IntelHybridCores           https://github.com/rodgod-rr/IntelHybridCores
clone AMFIAnchor                 https://github.com/b00t0x/AMFIAnchor
clone WhateverXe                 https://github.com/b00t0x/WhateverXe
clone Hackintosh-XPS13Plus-IrisXe-Tahoe https://github.com/JulioNectar/Hackintosh-XPS13Plus-IrisXe-Tahoe

# VoodooI2C vendors VoodooGPIO plus all satellites as submodules.
if [ -f "$DEPS/VoodooI2C/.gitmodules" ]; then
  git -C "$DEPS/VoodooI2C" submodule update --init --recursive --depth 1
fi

# Build systems expect MacKernelSDK inside the consumer repo.
link_sdk() {
  local repo="$1"
  [ -d "$DEPS/$repo" ] || return 0
  if [ ! -e "$DEPS/$repo/MacKernelSDK" ]; then
    rm -f "$DEPS/$repo/MacKernelSDK"
    ln -s ../MacKernelSDK "$DEPS/$repo/MacKernelSDK"
    echo "  linked $repo/MacKernelSDK"
  fi
}
link_sdk Lilu
link_sdk VoodooI2C
link_sdk AppleALC
link_sdk VirtualSMC
link_sdk NVMeFix
link_sdk RestrictEvents
link_sdk BrcmPatchRAM
link_sdk BrightnessKeys
link_sdk CpuTscSync
link_sdk ECEnabler
link_sdk VoodooPS2
link_sdk VoodooInput
link_sdk IntelBluetoothFirmware
link_sdk USBToolBox
link_sdk SimpleHDA
link_sdk ForbiddenItlwm

# Release binaries (OpenCore, kexts, Wi-Fi, Bluetooth, audio).
python3 "$ROOT/scripts/fetch-releases.py"

# VoodooI2C expects a VoodooInput SDK at Dependencies/VoodooInput. The
# build script seeds it from the pinned VoodooInput source tree, because we
# compile VoodooInput ourselves.

# Record exactly what was used.
{
  echo "# generated by scripts/fetch-deps.sh"
  for name in AppleALC Lilu MacKernelSDK VirtualSMC NVMeFix RestrictEvents \
              BrcmPatchRAM BrightnessKeys CpuTscSync ECEnabler VoodooPS2 \
              VoodooInput VoodooI2C VoodooInjector S0ixStandby \
              IntelBluetoothFirmware USBToolBox SimpleHDA ForbiddenItlwm \
              IntelHybridCores AMFIAnchor WhateverXe \
              Hackintosh-XPS13Plus-IrisXe-Tahoe; do
    [ -d "$DEPS/$name/.git" ] && printf '%s %s\n' "$name" "$(git -C "$DEPS/$name" rev-parse HEAD)"
  done
} > "$LOCK"

echo
echo "sources pinned in $LOCK; release hashes in deps/releases.lock.json"
