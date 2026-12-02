"""Upstream kexts built through vendor shell/python build scripts."""
from __future__ import annotations

import os
import shutil
import sys

from .build_common import (
    DEPS,
    KEXTS_OUT,
    LILU_DEV,
    ensure_lilu_dev,
    run,
)
from .paths import OUT


def build_forbiddenitlwm() -> None:
    fi = DEPS / "ForbiddenItlwm"
    print("=== ForbiddenItlwm ===")
    run([sys.executable, str(fi / "tools" / "build.py"), "--out", str(OUT / "fi-build")])
    dest = KEXTS_OUT / "ForbiddenItlwm.kext"
    shutil.rmtree(dest, ignore_errors=True)
    shutil.copytree(OUT / "fi-build" / "ForbiddenItlwm.kext", dest, symlinks=True)


def build_btleadv() -> None:
    ensure_lilu_dev()
    tree = OUT / "fi-tree"
    tree.mkdir(parents=True, exist_ok=True)
    for name, target in (("MacKernelSDK", DEPS / "MacKernelSDK"),
                         ("Lilu.kext", LILU_DEV)):
        link = tree / name
        if link.is_symlink() or link.is_file():
            link.unlink()
        elif link.is_dir():
            shutil.rmtree(link)
        os.symlink(target, link)
    print("=== BTLEAdvFixup ===")
    run([sys.executable, str(DEPS / "ForbiddenItlwm" / "tools" / "build_btleadv.py"),
         "--out", str(OUT / "fi-build" / "btleadv"), "--tree", str(tree)])
    dest = KEXTS_OUT / "BTLEAdvFixup.kext"
    shutil.rmtree(dest, ignore_errors=True)
    shutil.copytree(OUT / "fi-build" / "btleadv" / "BTLEAdvFixup.kext",
                    dest, symlinks=True)


def build_intelhybrid(jobs: int) -> None:
    ensure_lilu_dev()
    print("=== IntelHybridCores ===")
    deps = OUT / "hybrid-deps"
    deps.mkdir(parents=True, exist_ok=True)
    for name, target in (("MacKernelSDK", DEPS / "MacKernelSDK"),
                         ("Lilu.kext", LILU_DEV)):
        link = deps / name
        if link.is_symlink() or link.is_file():
            link.unlink()
        elif link.is_dir():
            shutil.rmtree(link)
        os.symlink(target, link)
    env = dict(os.environ, DEPS=str(deps))
    run(["bash", str(DEPS / "IntelHybridCores" / "build.sh"),
         str(OUT / "hybrid-build")], env=env)
    dest = KEXTS_OUT / "IntelHybridCores.kext"
    shutil.rmtree(dest, ignore_errors=True)
    shutil.copytree(OUT / "hybrid-build" / "IntelHybridCores.kext",
                    dest, symlinks=True)
