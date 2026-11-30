#!/usr/bin/env bash
# Build our custom kexts and tools. macOS only (xcrun / xcodebuild).
#
# The pinned upstream *binaries* (OpenCore, Lilu, VirtualSMC, WEX, ...) come
# from scripts/fetch-releases.py.  This script only compiles the pieces we
# patch: AppleALC (layout 143), VoodooI2C + VoodooI2CHID, VoodooInjector,
# S0ixStandby, and xe-toque.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEPS="$ROOT/vendor"
OUT="$ROOT/out/kexts"
DD="$ROOT/out/DerivedData"
mkdir -p "$OUT" "$DD"

command -v xcodebuild >/dev/null || { echo "xcodebuild not found"; exit 1; }
command -v xcrun >/dev/null || { echo "xcrun not found"; exit 1; }

J="$(sysctl -n hw.ncpu 2>/dev/null || echo 4)"

build_xcode() {
  local name="$1" project="$2" target="$3"
  echo "=== $name ==="
  xcodebuild -project "$project" -target "$target" \
    -configuration Release -arch x86_64 \
    SYMROOT="$DD/$name" OBJROOT="$DD/$name/obj" \
    CODE_SIGNING_ALLOWED=NO CODE_SIGNING_REQUIRED=NO CODE_SIGN_IDENTITY="" \
    build
  local kext="$DD/$name/Release/$target.kext"
  [ -d "$kext" ] || { echo "no $target.kext produced at $kext"; exit 1; }
  rm -rf "$OUT/$target.kext"
  cp -R "$kext" "$OUT/"
}

# --- prerequisites ---------------------------------------------------------
# MacKernelSDK must be reachable from every kernel-extension build tree.
# AppleALC's KERNEL_EXTENSION_HEADER_SEARCH_PATHS is
# $(PROJECT_DIR)/MacKernelSDK/Headers; without it the SDK's stdint.h is
# missing and the build fails with "'stdint.h' file not found".
for repo in Lilu VoodooI2C AppleALC; do
  if [ ! -e "$DEPS/$repo/MacKernelSDK" ]; then
    rm -f "$DEPS/$repo/MacKernelSDK"
    ln -s ../MacKernelSDK "$DEPS/$repo/MacKernelSDK"
  fi
  [ -f "$DEPS/$repo/MacKernelSDK/Headers/stdint.h" ] || {
    echo "MacKernelSDK is not linked in $repo"; exit 1;
  }
done

# VoodooI2C needs both a VoodooInput SDK (Debug, with headers) and the
# prebuilt plugin it embeds (Release). Seed them from the pinned release.
seed_voodooinput() {
  local src="$1" cfg="$2"
  local dir="$DEPS/VoodooI2C/Dependencies/VoodooInput/$cfg"
  [ -d "$src" ] || return 0
  mkdir -p "$dir"
  rm -rf "$dir/VoodooInput.kext"
  cp -R "$src" "$dir/"
}
seed_voodooinput "$DEPS/releases/voodooinput-debug/payload/VoodooInput.kext" Debug
seed_voodooinput "$DEPS/releases/voodooinput-release/payload/VoodooInput.kext" Release
[ -f "$DEPS/VoodooI2C/Dependencies/VoodooInput/Debug/VoodooInput.kext/Contents/Resources/VoodooInputMultitouch/VoodooInputMessages.h" ] || {
  echo "VoodooInput debug SDK headers missing; run scripts/fetch-deps.sh"; exit 1;
}

# --- Lilu (release binary + source SDK for AppleALC) ----------------------
# The release kext has no Headers/Library, so seed them from the pinned source
# tree. This is what acidanthera's own build workflow does.
LILU_RELEASE="$DEPS/releases/lilu/payload/Lilu.kext"
[ -d "$LILU_RELEASE" ] || { echo "Lilu release missing; run scripts/fetch-deps.sh"; exit 1; }
rm -rf "$OUT/Lilu.kext"
cp -R "$LILU_RELEASE" "$OUT/"
rm -rf "$DEPS/AppleALC/Lilu.kext"
cp -R "$LILU_RELEASE" "$DEPS/AppleALC/Lilu.kext"
mkdir -p "$DEPS/AppleALC/Lilu.kext/Contents/Resources"
# -L: Lilu's Headers/hde64.h etc. are symlinks into ../../hde; dereference them
# so the copy is self-contained.
cp -R -L "$DEPS/Lilu/Lilu/Headers" "$DEPS/AppleALC/Lilu.kext/Contents/Resources/"
cp -R -L "$DEPS/Lilu/Lilu/Library" "$DEPS/AppleALC/Lilu.kext/Contents/Resources/"

# --- AppleALC with our ALC289 layout --------------------------------------
if [ -x "$ROOT/scripts/apply-audio-layout.sh" ]; then
  "$ROOT/scripts/apply-audio-layout.sh"
fi
build_xcode AppleALC "$DEPS/AppleALC/AppleALC.xcodeproj" AppleALC

# --- VoodooI2C + VoodooI2CHID ---------------------------------------------
build_xcode VoodooI2C "$DEPS/VoodooI2C/VoodooI2C/VoodooI2C.xcodeproj" VoodooI2C
# Build the in-tree satellite: it includes ../../../Dependencies/helpers.hpp.
build_xcode VoodooI2CHID \
  "$DEPS/VoodooI2C/VoodooI2C Satellites/VoodooI2CHID/VoodooI2CHID.xcodeproj" \
  VoodooI2CHID

# --- VoodooInjector (our personalities) -----------------------------------
cp "$ROOT/patches/voodooinjector/Info.plist" "$DEPS/VoodooInjector/VoodooInjector/Info.plist"
build_xcode VoodooInjector "$DEPS/VoodooInjector/VoodooInjector.xcodeproj" VoodooInjector
# Xcode generates CFBundleExecutable even though the kext has no binary.
# Remove it so OpenCore treats VoodooInjector as codeless.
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

# --- VoodooInput (release plugin for the EFI) -----------------------------
# Loaded once, standalone, before VoodooI2C/VoodooPS2. Do not also list the
# copies embedded in those kexts.
rm -rf "$OUT/VoodooInput.kext"
cp -R "$DEPS/releases/voodooinput-release/payload/VoodooInput.kext" "$OUT/"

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
