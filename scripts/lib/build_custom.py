"""Locally patched and in-repo kext builds."""
from __future__ import annotations

import os
import shutil
import sys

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
from .paths import OUT, SRC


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


def build_amfianchor() -> None:
    print("=== AMFIAnchor ===")
    run([sys.executable, str(DEPS / "AMFIAnchor" / "tools" / "build.py"),
         "--lilu", str(DEPS / "Lilu" / "Lilu"), "--sdk", str(DEPS / "MacKernelSDK")])
    for name in ("AMFIAnchor.kext", "AMFIAnchorInjector.kext"):
        shutil.rmtree(KEXTS_OUT / name, ignore_errors=True)
    shutil.copytree(DEPS / "AMFIAnchor" / "build" / "Release" / "AMFIAnchor.kext",
                    KEXTS_OUT / "AMFIAnchor.kext", symlinks=True)
    shutil.copytree(DEPS / "AMFIAnchor" / "Injectors" / "AMFIAnchorInjector.kext",
                    KEXTS_OUT / "AMFIAnchorInjector.kext", symlinks=True)


def build_whateverxe() -> None:
    ensure_lilu_dev()
    wex = DEPS / "WhateverXe"
    source = wex / "WhateverXe" / "kern_xe.cpp"
    if not source.is_file():
        die(f"missing {source}; run 01-fetch-deps.py")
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
