#!/usr/bin/env bash
# Build every EFI kext from the pinned source commits in deps/sources.lock.
# macOS only (needs xcodebuild/xcrun); run after ./scripts/fetch-deps.sh.
# No release fallbacks: a failed build leaves out/kexts incomplete on purpose.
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

# Repos that compile against Lilu/MacKernelSDK.
REPOS="VoodooI2C AppleALC VirtualSMC NVMeFix RestrictEvents BrcmPatchRAM \
BrightnessKeys CpuTscSync ECEnabler VoodooPS2 VoodooInput \
IntelBluetoothFirmware USBToolBox SimpleHDA ForbiddenItlwm"

build_xcode() {
  local name="$1" project="$2" target="$3"
  echo "=== $name :: $target ==="
  [ -f "$project/project.pbxproj" ] || die "missing project $project"
  xcodebuild -project "$project" -target "$target" \
    -configuration Release -arch x86_64 -jobs "$J" \
    SYMROOT="$DD/$name" OBJROOT="$DD/$name/obj" \
    CONFIGURATION_BUILD_DIR="$DD/$name/Release" \
    CODE_SIGNING_ALLOWED=NO CODE_SIGNING_REQUIRED=NO CODE_SIGN_IDENTITY="" \
    build
  local kext project_dir
  kext="$(find "$DD/$name" -maxdepth 5 -type d -name "$target.kext" -print -quit)"
  if [ -z "$kext" ]; then
    # Some projects (SimpleHDA) hardcode their own build directory.
    project_dir="$(dirname "$project")"
    kext="$(find "$project_dir" -maxdepth 4 -type d -name "$target.kext" -print -quit)"
  fi
  [ -n "$kext" ] || die "no $target.kext produced under $DD/$name or $project_dir"
  rm -rf "$OUT/$target.kext"
  cp -R "$kext" "$OUT/"
}

# --- MacKernelSDK in every build tree -------------------------------------
for repo in $REPOS Lilu; do
  [ -e "$DEPS/$repo/MacKernelSDK" ] || ln -s ../MacKernelSDK "$DEPS/$repo/MacKernelSDK"
  [ -f "$DEPS/$repo/MacKernelSDK/Headers/stdint.h" ] || \
    die "MacKernelSDK is not linked in $repo"
done

# --- Lilu -----------------------------------------------------------------
build_xcode Lilu "$DEPS/Lilu/Lilu.xcodeproj" Lilu

# One Lilu development tree, shared by every consumer: the binary plus the
# Headers/Library resources (symlinked, Xcode follows them).
LILU_DEV="$ROOT/out/lilu-dev/Lilu.kext"
rm -rf "$ROOT/out/lilu-dev"
mkdir -p "$LILU_DEV/Contents/Resources"
cp -R "$OUT/Lilu.kext/Contents/MacOS" "$LILU_DEV/Contents/"
cp "$OUT/Lilu.kext/Contents/Info.plist" "$LILU_DEV/Contents/"
ln -s "$DEPS/Lilu/Lilu/Headers" "$LILU_DEV/Contents/Resources/Headers"
ln -s "$DEPS/Lilu/Lilu/Library" "$LILU_DEV/Contents/Resources/Library"
for repo in $REPOS; do
  rm -rf "$DEPS/$repo/Lilu.kext"
  ln -s "$LILU_DEV" "$DEPS/$repo/Lilu.kext"
done

# --- VirtualSMC -----------------------------------------------------------
build_xcode VirtualSMC "$DEPS/VirtualSMC/VirtualSMC.xcodeproj" VirtualSMC
build_xcode VirtualSMC "$DEPS/VirtualSMC/VirtualSMC.xcodeproj" SMCBatteryManager
build_xcode VirtualSMC "$DEPS/VirtualSMC/VirtualSMC.xcodeproj" SMCProcessor

# --- acidanthera plugins --------------------------------------------------
build_xcode NVMeFix "$DEPS/NVMeFix/NVMeFix.xcodeproj" NVMeFix
build_xcode RestrictEvents "$DEPS/RestrictEvents/RestrictEvents.xcodeproj" RestrictEvents
build_xcode BrightnessKeys "$DEPS/BrightnessKeys/BrightnessKeys.xcodeproj" BrightnessKeys
build_xcode CpuTscSync "$DEPS/CpuTscSync/CpuTscSync.xcodeproj" CpuTscSync
build_xcode ECEnabler "$DEPS/ECEnabler/ECEnabler.xcodeproj" ECEnabler
build_xcode BrcmPatchRAM "$DEPS/BrcmPatchRAM/BrcmPatchRAM.xcodeproj" BlueToolFixup

# --- USB ------------------------------------------------------------------
build_xcode USBToolBox "$DEPS/USBToolBox/USBToolBox.xcodeproj" USBToolBox

# --- VoodooPS2 + Dell shutfix --------------------------------------------
PS2="$DEPS/VoodooPS2"
if ! grep -q 'shutfixSaveFirmwareState' "$PS2/VoodooPS2Controller/VoodooPS2Controller.cpp"; then
  echo "  applying VoodooPS2 shutfix"
  git -C "$PS2" apply --whitespace=nowarn "$ROOT/src/patches/voodoops2-shutfix.patch" || \
    die "VoodooPS2 shutfix does not apply"
fi
build_xcode VoodooPS2 "$PS2/VoodooPS2Controller.xcodeproj" VoodooPS2Controller

# --- VoodooInput ----------------------------------------------------------
build_xcode VoodooInput "$DEPS/VoodooInput/VoodooInput.xcodeproj" VoodooInput
VDIR="$DEPS/VoodooI2C/Dependencies/VoodooInput"
rm -rf "$VDIR/Release/VoodooInput.kext" "$VDIR/Debug/VoodooInput.kext"
mkdir -p "$VDIR/Release" "$VDIR/Debug/VoodooInput.kext/Contents/Resources"
cp -R "$OUT/VoodooInput.kext" "$VDIR/Release/"
cp -R "$DEPS/VoodooInput/VoodooInput/VoodooInputMultitouch" \
      "$VDIR/Debug/VoodooInput.kext/Contents/Resources/"
[ -f "$VDIR/Debug/VoodooInput.kext/Contents/Resources/VoodooInputMultitouch/VoodooInputMessages.h" ] || \
  die "VoodooInput headers missing"

# --- AppleALC with our ALC289 layout -------------------------------------
"$ROOT/scripts/apply-audio-layout.sh"
build_xcode AppleALC "$DEPS/AppleALC/AppleALC.xcodeproj" AppleALC

# --- VoodooI2C + VoodooI2CHID -------------------------------------------
# VoodooGPIO's TigerLake-LP driver calls the base VoodooGPIO::start()
# instead of VoodooGPIOIntel::start(), so INTC1055 (Alder Lake-P) never
# gets its workloop/MMIO setup. Fix before building.
GPIO_CPP="$DEPS/VoodooI2C/Dependencies/VoodooGPIO/VoodooGPIO/TigerLake-LP/VoodooGPIOTigerLakeLP.cpp"
if grep -q 'return VoodooGPIO::start(provider);' "$GPIO_CPP"; then
  echo "  applying VoodooGPIO TigerLake-LP start() fix"
  python3 - "$GPIO_CPP" <<'PY'
import sys
p = sys.argv[1]
s = open(p).read().replace("return VoodooGPIO::start(provider);",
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
# One standalone VoodooInput; drop the copies embedded in these two.
rm -rf "$OUT/VoodooI2C.kext/Contents/PlugIns/VoodooInput.kext"
rm -rf "$OUT/VoodooPS2Controller.kext/Contents/PlugIns/VoodooInput.kext"

# --- VoodooInjector (ALPS + Wacom personalities) -------------------------
cp "$ROOT/src/patches/voodooinjector/Info.plist" "$DEPS/VoodooInjector/VoodooInjector/Info.plist"
build_xcode VoodooInjector "$DEPS/VoodooInjector/VoodooInjector.xcodeproj" VoodooInjector
python3 - "$OUT/VoodooInjector.kext/Contents/Info.plist" <<'PY'
import os, plistlib, sys
p = sys.argv[1]
d = plistlib.load(open(p, "rb"))
exe = d.get("CFBundleExecutable")
if exe and not os.path.isfile(os.path.join(os.path.dirname(p), "MacOS", exe)):
    d.pop("CFBundleExecutable", None)
    plistlib.dump(d, open(p, "wb"))
PY

# --- Bluetooth ------------------------------------------------------------
build_xcode IntelBluetoothFirmware \
  "$DEPS/IntelBluetoothFirmware/IntelBluetoothFirmware.xcodeproj" \
  IntelBluetoothFirmware

# --- ForbiddenItlwm + BTLEAdvFixup --------------------------------------
FI="$DEPS/ForbiddenItlwm"
echo "=== ForbiddenItlwm ==="
python3 "$FI/tools/build.py" --out "$ROOT/out/fi-build"
rm -rf "$OUT/ForbiddenItlwm.kext"
cp -R "$ROOT/out/fi-build/ForbiddenItlwm.kext" "$OUT/"

FI_TREE="$ROOT/out/fi-tree"
mkdir -p "$FI_TREE"
ln -sfn "$DEPS/MacKernelSDK" "$FI_TREE/MacKernelSDK"
ln -sfn "$LILU_DEV" "$FI_TREE/Lilu.kext"
echo "=== BTLEAdvFixup ==="
python3 "$FI/tools/build_btleadv.py" --out "$ROOT/out/fi-build/btleadv" --tree "$FI_TREE"
rm -rf "$OUT/BTLEAdvFixup.kext"
cp -R "$ROOT/out/fi-build/btleadv/BTLEAdvFixup.kext" "$OUT/"

# --- SimpleHDA ------------------------------------------------------------
build_xcode SimpleHDA "$DEPS/SimpleHDA/SimpleHDA.xcodeproj" SimpleHDA

# --- IntelHybridCores -----------------------------------------------------
echo "=== IntelHybridCores ==="
HYBRID_DEPS="$ROOT/out/hybrid-deps"
mkdir -p "$HYBRID_DEPS"
ln -sfn "$DEPS/MacKernelSDK" "$HYBRID_DEPS/MacKernelSDK"
ln -sfn "$LILU_DEV" "$HYBRID_DEPS/Lilu.kext"
DEPS="$HYBRID_DEPS" bash "$DEPS/IntelHybridCores/build.sh" "$ROOT/out/hybrid-build"
rm -rf "$OUT/IntelHybridCores.kext"
cp -R "$ROOT/out/hybrid-build/IntelHybridCores.kext" "$OUT/"

# --- SMCDellDDV (Dell WMI fan/temperature) -------------------------------
echo "=== SMCDellDDV ==="
DDV_DEPS="$ROOT/out/ddv-deps"
mkdir -p "$DDV_DEPS"
ln -sfn "$DEPS/MacKernelSDK" "$DDV_DEPS/MacKernelSDK"
ln -sfn "$DEPS/Lilu" "$DDV_DEPS/Lilu"
ln -sfn "$DEPS/VirtualSMC" "$DDV_DEPS/VirtualSMC"
DEPS="$DDV_DEPS" zsh "$ROOT/src/kexts/SMCDellDDV-src/build.sh"
rm -rf "$OUT/SMCDellDDV.kext"
cp -R "$ROOT/src/kexts/SMCDellDDV-src/build/SMCDellDDV.kext" "$OUT/"

# --- AMFIAnchor + codeless injector --------------------------------------
echo "=== AMFIAnchor ==="
python3 "$DEPS/AMFIAnchor/tools/build.py" \
  --lilu "$DEPS/Lilu/Lilu" --sdk "$DEPS/MacKernelSDK"
rm -rf "$OUT/AMFIAnchor.kext" "$OUT/AMFIAnchorInjector.kext"
cp -R "$DEPS/AMFIAnchor/build/Release/AMFIAnchor.kext" "$OUT/"
cp -R "$DEPS/AMFIAnchor/Injectors/AMFIAnchorInjector.kext" "$OUT/"

# --- WhateverXe 0.8.6 + csb-resync ---------------------------------------
WEX="$DEPS/WhateverXe"
if ! grep -q 'wex-s0-csb-resync' "$WEX/WhateverXe/kern_xe.cpp"; then
  echo "  applying WhateverXe csb-resync patch"
  git -C "$WEX" apply --whitespace=nowarn "$ROOT/src/patches/whateverxe-csb-resync.patch" || \
    die "WhateverXe csb-resync patch does not apply"
fi
echo "=== WhateverXe (patched) ==="
python3 "$WEX/tools/build.py" --release \
  --sdk "$DEPS/MacKernelSDK" --lilu "$LILU_DEV" --output "$ROOT/out/wex-build"
rm -rf "$OUT/WhateverXe.kext"
cp -R "$ROOT/out/wex-build/WhateverXe.kext" "$OUT/"
grep -q 'wex-s0-csb-resync' "$OUT/WhateverXe.kext/Contents/MacOS/WhateverXe" || \
  die "built WhateverXe has no -wex-s0-csb-resync"

# --- S0ixStandby ----------------------------------------------------------
echo "=== S0ixStandby ==="
make -C "$DEPS/S0ixStandby" SDK="$DEPS/MacKernelSDK" -j"$J"
rm -rf "$OUT/S0ixStandby.kext"
cp -R "$DEPS/S0ixStandby/build/Release/S0ixStandby.kext" "$OUT/"

# --- xe-toque -------------------------------------------------------------
echo "=== xe-toque ==="
( cd "$DEPS/Hackintosh-XPS13Plus-IrisXe-Tahoe/tools" && zsh build-xe-toque.sh )
rm -rf "$OUT/xe-toque.app"
cp -R "$DEPS/Hackintosh-XPS13Plus-IrisXe-Tahoe/tools/xe-toque.app" "$OUT/"

echo
echo "artifacts in $OUT:"
for p in "$OUT"/*.kext "$OUT"/*.app; do
  [ -e "$p" ] && echo "  $(basename "$p")"
done | sort
