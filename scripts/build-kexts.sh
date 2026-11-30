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

# VoodooI2C embeds a prebuilt VoodooInput.kext during its build phase.
VOODOO_INPUT_SRC="$DEPS/releases/voodoops2/payload/VoodooPS2Controller.kext/Contents/PlugIns/VoodooInput.kext"
VOODOO_INPUT_DIR="$DEPS/VoodooI2C/Dependencies/VoodooInput/Release"
if [ -d "$VOODOO_INPUT_SRC" ] && [ ! -d "$VOODOO_INPUT_DIR/VoodooInput.kext" ]; then
  mkdir -p "$VOODOO_INPUT_DIR"
  cp -R "$VOODOO_INPUT_SRC" "$VOODOO_INPUT_DIR/"
fi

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
