#!/usr/bin/env bash
# Build every kext we ship from source at the pinned commit (the tip of each
# upstream default branch). macOS only (xcrun / xcodebuild).
#
# Release binaries (OpenCore, AMFIAnchor, USBToolBox, ...) come from
# scripts/fetch-releases.py. Everything that is patched or where we want the
# latest fixes is compiled here.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEPS="$ROOT/vendor"
OUT="$ROOT/out/kexts"
DD="$ROOT/out/DerivedData"
mkdir -p "$OUT" "$DD"

command -v xcodebuild >/dev/null || { echo "xcodebuild not found"; exit 1; }
command -v xcrun >/dev/null || { echo "xcrun not found"; exit 1; }

J="$(sysctl -n hw.ncpu 2>/dev/null || echo 4)"

die() { echo "error: $*" >&2; exit 1; }

# Build one target and copy the resulting kext to out/kexts.
build_xcode() {
  local name="$1" project="$2" target="$3"
  echo "=== $name :: $target ==="
  [ -f "$project/project.pbxproj" ] || die "missing project $project"
  xcodebuild -project "$project" -target "$target" \
    -configuration Release -arch x86_64 -jobs "$J" \
    SYMROOT="$DD/$name" OBJROOT="$DD/$name/obj" \
    CODE_SIGNING_ALLOWED=NO CODE_SIGNING_REQUIRED=NO CODE_SIGN_IDENTITY="" \
    build
  local kext
  kext="$(find "$DD/$name" -maxdepth 5 -type d -name "$target.kext" | head -n 1)"
  [ -n "$kext" ] || die "no $target.kext produced under $DD/$name"
  rm -rf "$OUT/$target.kext"
  cp -R "$kext" "$OUT/"
}

# --- prerequisites ---------------------------------------------------------
# MacKernelSDK must be reachable from every kernel-extension build tree.
for repo in Lilu VoodooI2C AppleALC VirtualSMC NVMeFix RestrictEvents \
            BrcmPatchRAM VoodooPS2 VoodooInput IntelBluetoothFirmware; do
  if [ ! -e "$DEPS/$repo/MacKernelSDK" ]; then
    rm -f "$DEPS/$repo/MacKernelSDK"
    ln -s ../MacKernelSDK "$DEPS/$repo/MacKernelSDK"
  fi
  [ -f "$DEPS/$repo/MacKernelSDK/Headers/stdint.h" ] || \
    die "MacKernelSDK is not linked in $repo"
done

# --- Lilu (we build it, so AppleALC gets matching headers) -----------------
build_xcode Lilu "$DEPS/Lilu/Lilu.xcodeproj" Lilu
# The built kext has no Headers/Library resources; seed them for AppleALC.
# -L dereferences the relative symlinks (hde64.h, capstone) so the copy is
# self-contained.
rm -rf "$DEPS/AppleALC/Lilu.kext"
cp -R "$OUT/Lilu.kext" "$DEPS/AppleALC/Lilu.kext"
mkdir -p "$DEPS/AppleALC/Lilu.kext/Contents/Resources"
cp -R -L "$DEPS/Lilu/Lilu/Headers" "$DEPS/AppleALC/Lilu.kext/Contents/Resources/"
cp -R -L "$DEPS/Lilu/Lilu/Library" "$DEPS/AppleALC/Lilu.kext/Contents/Resources/"

# --- VirtualSMC and the sensors we use -------------------------------------
build_xcode VirtualSMC "$DEPS/VirtualSMC/VirtualSMC.xcodeproj" VirtualSMC
build_xcode VirtualSMC "$DEPS/VirtualSMC/VirtualSMC.xcodeproj" SMCBatteryManager
build_xcode VirtualSMC "$DEPS/VirtualSMC/VirtualSMC.xcodeproj" SMCProcessor
build_xcode VirtualSMC "$DEPS/VirtualSMC/VirtualSMC.xcodeproj" SMCDellSensors

# --- small acidanthera plugins ---------------------------------------------
build_xcode NVMeFix "$DEPS/NVMeFix/NVMeFix.xcodeproj" NVMeFix
build_xcode RestrictEvents "$DEPS/RestrictEvents/RestrictEvents.xcodeproj" RestrictEvents
build_xcode BrcmPatchRAM "$DEPS/BrcmPatchRAM/BrcmPatchRAM.xcodeproj" BlueToolFixup

# --- VoodooPS2 (+ Dell shutfix) --------------------------------------------
# On Dell's EC-emulated 8042 a warm restart from macOS leaves the controller
# in macOS's state, so the internal keyboard is dead in the BIOS/picker until
# a cold boot. Patch from the 1265U 7430 EFI (see patches/README.md).
PS2="$DEPS/VoodooPS2"
if ! grep -q 'shutfixSaveFirmwareState' "$PS2/VoodooPS2Controller/VoodooPS2Controller.cpp"; then
  echo "  applying VoodooPS2 shutfix"
  git -C "$PS2" apply --whitespace=nowarn "$ROOT/patches/voodoops2-shutfix.patch" || \
    die "VoodooPS2 shutfix does not apply; refresh the patch against the pinned commit"
fi
build_xcode VoodooPS2 "$PS2/VoodooPS2Controller.xcodeproj" VoodooPS2Controller

# --- VoodooInput (standalone) ----------------------------------------------
build_xcode VoodooInput "$DEPS/VoodooInput/VoodooInput.xcodeproj" VoodooInput
# VoodooI2C's build phase embeds Dependencies/VoodooInput/Release and needs
# the multitouch headers under Debug/.../Resources.
VDIR="$DEPS/VoodooI2C/Dependencies/VoodooInput"
rm -rf "$VDIR/Release/VoodooInput.kext" "$VDIR/Debug/VoodooInput.kext"
mkdir -p "$VDIR/Release" "$VDIR/Debug/VoodooInput.kext/Contents/Resources"
cp -R "$OUT/VoodooInput.kext" "$VDIR/Release/"
cp -R "$DEPS/VoodooInput/VoodooInput/VoodooInputMultitouch" \
      "$VDIR/Debug/VoodooInput.kext/Contents/Resources/"
[ -f "$VDIR/Debug/VoodooInput.kext/Contents/Resources/VoodooInputMultitouch/VoodooInputMessages.h" ] || \
  die "VoodooInput headers missing"

# --- AppleALC with our ALC289 layout --------------------------------------
if [ -x "$ROOT/scripts/apply-audio-layout.sh" ]; then
  "$ROOT/scripts/apply-audio-layout.sh"
fi
build_xcode AppleALC "$DEPS/AppleALC/AppleALC.xcodeproj" AppleALC

# --- VoodooI2C + VoodooI2CHID ---------------------------------------------
# VoodooGPIO 1.1 has a copy/paste bug: TigerLake-LP calls the base
# VoodooGPIO::start() instead of VoodooGPIOIntel::start(), so the Intel
# workloop/MMIO setup never runs and INTC1055 (Alder Lake-P) has no GPIO
# interrupts. Fixed upstream after v2.9.1; patch the pinned tree until then.
GPIO_CPP="$DEPS/VoodooI2C/Dependencies/VoodooGPIO/VoodooGPIO/TigerLake-LP/VoodooGPIOTigerLakeLP.cpp"
if grep -q 'return VoodooGPIO::start(provider);' "$GPIO_CPP"; then
  echo "  applying VoodooGPIO TigerLake-LP start() fix"
  python3 - "$GPIO_CPP" <<'PY'
import sys
p = sys.argv[1]
s = open(p).read()
s = s.replace("return VoodooGPIO::start(provider);",
              "return VoodooGPIOIntel::start(provider);")
open(p, "w").write(s)
PY
fi
grep -q 'return VoodooGPIOIntel::start(provider);' "$GPIO_CPP" || \
  die "VoodooGPIO start() fix did not apply"

build_xcode VoodooI2C "$DEPS/VoodooI2C/VoodooI2C/VoodooI2C.xcodeproj" VoodooI2C
build_xcode VoodooI2CHID \
  "$DEPS/VoodooI2C/VoodooI2C Satellites/VoodooI2CHID/VoodooI2CHID.xcodeproj" \
  VoodooI2CHID
# We load one standalone VoodooInput; drop the embedded copies so there is
# exactly one instance of me.kishorprins.VoodooInput in the EFI.
rm -rf "$OUT/VoodooI2C.kext/Contents/PlugIns/VoodooInput.kext"
rm -rf "$OUT/VoodooPS2Controller.kext/Contents/PlugIns/VoodooInput.kext"

# --- VoodooInjector (our personalities) -----------------------------------
cp "$ROOT/patches/voodooinjector/Info.plist" "$DEPS/VoodooInjector/VoodooInjector/Info.plist"
build_xcode VoodooInjector "$DEPS/VoodooInjector/VoodooInjector.xcodeproj" VoodooInjector
# Xcode generates CFBundleExecutable even though the kext has no binary.
python3 - "$OUT/VoodooInjector.kext/Contents/Info.plist" <<'PY'
import os, plistlib, sys
p = sys.argv[1]
d = plistlib.load(open(p, "rb"))
exe = d.get("CFBundleExecutable")
if exe and not os.path.isfile(os.path.join(os.path.dirname(p), "MacOS", exe)):
    d.pop("CFBundleExecutable", None)
    plistlib.dump(d, open(p, "wb"))
    print("  removed generated CFBundleExecutable from VoodooInjector")
PY

# --- IntelBluetoothFirmware (AX211 firmware, no IntelBTPatcher) ------------
build_xcode IntelBluetoothFirmware \
  "$DEPS/IntelBluetoothFirmware/IntelBluetoothFirmware.xcodeproj" \
  IntelBluetoothFirmware

# --- WhateverXe 0.8.6 + csb-resync ----------------------------------------
# The release binary has no -wex-s0-csb-resync (WEX #203, brandonedley
# a854010). Build it in so Deep Idle keeps the GPU's CSB state across wake.
WEX="$DEPS/WhateverXe"
if ! grep -q 'wex-s0-csb-resync' "$WEX/WhateverXe/kern_xe.cpp"; then
  echo "  applying WhateverXe csb-resync patch"
  git -C "$WEX" apply --whitespace=nowarn "$ROOT/patches/whateverxe-csb-resync.patch" || \
    die "WhateverXe csb-resync patch does not apply; refresh it against 0.8.6"
fi
LILU_DEV="$ROOT/out/wex-lilu/Lilu.kext/Contents/Resources"
mkdir -p "$LILU_DEV"
ln -sfn "$DEPS/Lilu/Lilu/Headers" "$LILU_DEV/Headers"
ln -sfn "$DEPS/Lilu/Lilu/Library" "$LILU_DEV/Library"
echo "=== WhateverXe (patched) ==="
python3 "$WEX/tools/build.py" --release \
  --sdk "$DEPS/MacKernelSDK" \
  --lilu "$ROOT/out/wex-lilu/Lilu.kext" \
  --output "$ROOT/out/wex-build"
rm -rf "$OUT/WhateverXe.kext"
cp -R "$ROOT/out/wex-build/WhateverXe.kext" "$OUT/"
grep -q 'wex-s0-csb-resync' "$OUT/WhateverXe.kext/Contents/MacOS/WhateverXe" || \
  die "built WhateverXe has no -wex-s0-csb-resync string"

# --- S0ixStandby (plain make + MacKernelSDK) ------------------------------
echo "=== S0ixStandby ==="
make -C "$DEPS/S0ixStandby" SDK="$DEPS/MacKernelSDK" -j"$J"
rm -rf "$OUT/S0ixStandby.kext"
cp -R "$DEPS/S0ixStandby/build/Release/S0ixStandby.kext" "$OUT/"

# --- xe-toque (userspace touchscreen gestures) ----------------------------
echo "=== xe-toque ==="
( cd "$DEPS/Hackintosh-XPS13Plus-IrisXe-Tahoe/tools" && zsh build-xe-toque.sh )
rm -rf "$OUT/xe-toque.app"
cp -R "$DEPS/Hackintosh-XPS13Plus-IrisXe-Tahoe/tools/xe-toque.app" "$OUT/"

echo
echo "artifacts in $OUT:"
for p in "$OUT"/*.kext "$OUT"/*.app; do
  [ -e "$p" ] && echo "  $(basename "$p")"
done | sort
