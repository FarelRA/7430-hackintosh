"""Locally patched and in-repo kext builds."""
from __future__ import annotations

import os
import plistlib
import shutil
import sys
from pathlib import Path

from .amfi_config import AnchorConfigError, read_anchors
from .build_common import (
    DEPS,
    KEXTS_OUT,
    LILU_DEV,
    WEX_FLAGS,
    WEX_SERIES,
    apply_series,
    die,
    ensure_lilu_dev,
    run,
)
from .paths import AMFI_CONFIG, OUT, ROOT, SRC

INJECTOR_PERSONALITY = "org.b00t0x.AMFIAnchorInjector"


def build_codeless(source: str, bundle: str) -> None:
    """Build a plist-only kext from its source tree."""
    print(f"=== {bundle} ===")
    info = SRC / "kexts" / source / "Info.plist"
    if not info.is_file():
        die(f"missing {info}")
    dest = KEXTS_OUT / f"{bundle}.kext"
    shutil.rmtree(dest, ignore_errors=True)
    (dest / "Contents").mkdir(parents=True)
    shutil.copy2(info, dest / "Contents" / "Info.plist")


def build_xhci_unsupported() -> None:
    build_codeless("xhci-unsupported", "XHCI-unsupported")


def build_utbdefault() -> None:
    build_codeless("utbdefault", "UTBDefault")


def build_smcdellddv() -> None:
    print("=== SMCDellDDV ===")
    deps = OUT / "ddv-deps"
    deps.mkdir(parents=True, exist_ok=True)
    for name, target in (("MacKernelSDK", DEPS / "MacKernelSDK"),
                         ("Lilu", DEPS / "Lilu"),
                         ("VirtualSMC", DEPS / "VirtualSMC")):
        link = deps / name
        if link.is_symlink() or link.is_file():
            link.unlink()
        elif link.is_dir():
            shutil.rmtree(link)
        os.symlink(target, link)
    env = dict(os.environ, DEPS=str(deps))
    run([sys.executable, str(SRC / "kexts" / "smcdellddv" / "build.py")],
        env=env)
    dest = KEXTS_OUT / "SMCDellDDV.kext"
    shutil.rmtree(dest, ignore_errors=True)
    shutil.copytree(OUT / "smcdellddv" / "SMCDellDDV.kext", dest, symlinks=True)


def inject_amfi_anchor(injector: Path) -> None:
    """Add the enabled anchors from config/amfi-anchor.json, if present."""
    config = AMFI_CONFIG.relative_to(ROOT)
    if not AMFI_CONFIG.is_file():
        print(f"  warn: {config} not found; using the stock injector")
        return
    if not AMFI_CONFIG.read_text().strip():
        print(f"  warn: {config} is empty; using the stock injector")
        return
    try:
        anchors = read_anchors(AMFI_CONFIG)
    except AnchorConfigError as exc:
        die(str(exc))

    enabled = [anchor for anchor in anchors if anchor.enabled]
    if not enabled:
        print(f"  {config}: no enabled anchors; using the stock injector")
        return

    info = injector / "Contents" / "Info.plist"
    if not info.is_file():
        die(f"missing {info}")
    with open(info, "rb") as f:
        data = plistlib.load(f)
    try:
        injected = (data["IOKitPersonalities"][INJECTOR_PERSONALITY]
                    ["AMFIAnchorConfig"]["Anchors"])
    except (KeyError, TypeError):
        die(f"{info} has no {INJECTOR_PERSONALITY} AMFIAnchorConfig/Anchors")

    # The stock b00t0x anchor stays; add each enabled anchor as a new entry.
    for anchor in enabled:
        injected[anchor.name] = {
            "Enabled": True,
            "SKID": anchor.skid,
            "SPKI": anchor.spki,
        }
        print(f"  added AMFI anchor {anchor.name!r}")

    with open(info, "wb") as f:
        plistlib.dump(data, f, sort_keys=False)


def build_amfianchor() -> None:
    print("=== AMFIAnchor ===")
    run([sys.executable, str(DEPS / "AMFIAnchor" / "tools" / "build.py"),
         "--lilu", str(DEPS / "Lilu" / "Lilu"), "--sdk", str(DEPS / "MacKernelSDK")])
    for name in ("AMFIAnchor.kext", "AMFIAnchorInjector.kext"):
        shutil.rmtree(KEXTS_OUT / name, ignore_errors=True)
    shutil.copytree(DEPS / "AMFIAnchor" / "build" / "Release" / "AMFIAnchor.kext",
                    KEXTS_OUT / "AMFIAnchor.kext", symlinks=True)
    injector = KEXTS_OUT / "AMFIAnchorInjector.kext"
    shutil.copytree(DEPS / "AMFIAnchor" / "Injectors" / "AMFIAnchorInjector.kext",
                    injector, symlinks=True)
    inject_amfi_anchor(injector)


def build_whateverxe() -> None:
    ensure_lilu_dev()
    wex = DEPS / "WhateverXe"
    source = wex / "WhateverXe" / "kern_xe.cpp"
    if not source.is_file():
        die(f"missing {source}; run 00-fetch-deps.py")
    apply_series(wex, WEX_SERIES)
    print("=== WhateverXe (patched) ===")
    run([sys.executable, str(wex / "tools" / "build.py"), "--release",
         "--sdk", str(DEPS / "MacKernelSDK"), "--lilu", str(LILU_DEV),
         "--output", str(OUT / "wex-build")])
    dest = KEXTS_OUT / "WhateverXe.kext"
    shutil.rmtree(dest, ignore_errors=True)
    shutil.copytree(OUT / "wex-build" / "WhateverXe.kext", dest, symlinks=True)
    binary = dest / "Contents" / "MacOS" / "WhateverXe"
    image = binary.read_bytes()
    missing = [flag.decode() for flag in WEX_FLAGS if flag not in image]
    if missing:
        die("built WhateverXe is missing: " + ", ".join(missing))


def build_s0ixstandby(jobs: int) -> None:
    print("=== S0ixStandby ===")
    run(["make", "-C", str(DEPS / "S0ixStandby"), f"SDK={DEPS / 'MacKernelSDK'}",
         "-j", str(jobs)])
    dest = KEXTS_OUT / "S0ixStandby.kext"
    shutil.rmtree(dest, ignore_errors=True)
    shutil.copytree(DEPS / "S0ixStandby" / "build" / "Release" / "S0ixStandby.kext",
                    dest, symlinks=True)


def build_deepidleinputwake(jobs: int) -> None:
    print("=== DeepIdleInputWake ===")
    src = DEPS / "S0ixStandby" / "DeepIdleInputWake"
    run(["make", "-C", str(src), f"SDK={DEPS / 'MacKernelSDK'}",
         f"LILU={DEPS / 'Lilu'}", "-j", str(jobs)])
    dest = KEXTS_OUT / "DeepIdleInputWake.kext"
    shutil.rmtree(dest, ignore_errors=True)
    shutil.copytree(src / "build" / "Release" / "DeepIdleInputWake.kext",
                    dest, symlinks=True)


def build_xe_toque() -> None:
    print("=== xe-toque ===")
    tools = DEPS / "Hackintosh-XPS13Plus-IrisXe-Tahoe" / "tools"
    run(["zsh", "build-xe-toque.sh"], cwd=tools)
    dest = KEXTS_OUT / "xe-toque.app"
    shutil.rmtree(dest, ignore_errors=True)
    shutil.copytree(tools / "xe-toque.app", dest, symlinks=True)
