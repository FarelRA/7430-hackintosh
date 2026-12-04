"""Shared build paths, patch-series helpers and Xcode plumbing."""
from __future__ import annotations

import os
import shutil
from pathlib import Path

from .cli import die, run
from .patch_series import PatchConventionError, check_project, read_series
from .paths import ROOT, SRC, VENDOR, OUT

DEPS = VENDOR
KEXTS_OUT = OUT / "kexts"
DD = OUT / "DerivedData"
LILU_DEV = OUT / "lilu-dev" / "Lilu.kext"

# Repos that compile against Lilu/MacKernelSDK.
REPOS = [
    "VoodooI2C", "AppleALC", "VirtualSMC", "NVMeFix", "RestrictEvents",
    "BrcmPatchRAM", "BrightnessKeys", "CpuTscSync", "ECEnabler",
    "VoodooPS2", "VoodooInput", "IntelBluetoothFirmware", "USBToolBox",
    "SimpleHDA", "ForbiddenItlwm",
]

# Feature series. Each project keeps its own ordered `series` file.
WEX_SERIES = SRC / "patches" / "whateverxe" / "series"
PS2_SERIES = SRC / "patches" / "voodoops2" / "series"
APPLEALC_SERIES = SRC / "patches" / "applealc" / "series"
# SimpleHDA is deliberately unpatched: it only restores AppleHDA. All
# ALC289 layout, pin and wake policy belongs to AppleALC. Reset it anyway so
# a tree that still has the retired build-time seed cannot leak into a build.
RESET_REPOS = ["SimpleHDA"]
PATCHED_REPOS = [("WhateverXe", WEX_SERIES), ("VoodooPS2", PS2_SERIES),
                 ("AppleALC", APPLEALC_SERIES)]

# Boot arguments the built WhateverXe image must contain.
WEX_FLAGS = [
    b"wex-s0-csb-resync", b"wex-edp-keep", b"wex-tgl-gpurec",
    b"wex-tgl-gpurec-halt", b"wex-tgl-stampfix", b"wex-va-nullguard",
    b"wex-fence-kick",
]


def reset_source(repo: Path) -> None:
    """Return a generated vendor tree to its pinned commit."""
    run(["git", "-C", str(repo), "checkout", "--", "."])
    run(["git", "-C", str(repo), "clean", "-fdq"])


def apply_series(repo: Path, series: Path) -> None:
    try:
        entries = read_series(series)
    except PatchConventionError as exc:
        die(str(exc))

    errors = check_project(series.parent)
    if errors:
        die("\n".join(errors))

    for entry in entries:
        patch = series.parent / entry
        print(f"  applying {patch.relative_to(ROOT)}")
        run(["git", "-C", str(repo), "apply", "--whitespace=nowarn", str(patch)],
            err=f"{patch.relative_to(ROOT)} does not apply")


def find_kext_dir(base: Path, target: str, maxdepth: int) -> Path | None:
    if not base.is_dir():
        return None
    for root, dirs, _ in os.walk(base):
        rel = Path(root).relative_to(base)
        depth = 0 if str(rel) == "." else len(rel.parts)
        if depth > maxdepth:
            dirs[:] = []
            continue
        if Path(root).name == f"{target}.kext":
            return Path(root)
    return None


def build_xcode(name: str, project: Path, target: str, jobs: int) -> None:
    print(f"=== {name} :: {target} ===")
    if not (project / "project.pbxproj").is_file():
        die(f"missing project {project}")
    run([
        "xcodebuild", "-project", str(project), "-target", target,
        "-configuration", "Release", "-arch", "x86_64", "-jobs", str(jobs),
        f"SYMROOT={DD / name}", f"OBJROOT={DD / name / 'obj'}",
        f"CONFIGURATION_BUILD_DIR={DD / name / 'Release'}",
        "CODE_SIGNING_ALLOWED=NO", "CODE_SIGNING_REQUIRED=NO", "CODE_SIGN_IDENTITY=",
        "build",
    ])
    kext = find_kext_dir(DD / name, target, 5)
    project_dir = project.parent
    if kext is None:
        # Some projects (SimpleHDA) hardcode their own build directory.
        kext = find_kext_dir(project_dir, target, 4)
    if kext is None:
        die(f"no {target}.kext produced under {DD / name} or {project_dir}")
    dest = KEXTS_OUT / f"{target}.kext"
    shutil.rmtree(dest, ignore_errors=True)
    shutil.copytree(kext, dest, symlinks=True)


def link_sdk() -> None:
    for repo in REPOS + ["Lilu"]:
        if not (DEPS / repo).is_dir():
            continue
        target = DEPS / repo / "MacKernelSDK"
        if not os.path.exists(target):
            if os.path.lexists(target):
                os.unlink(target)
            os.symlink("../MacKernelSDK", target)
        if not (target / "Headers" / "stdint.h").is_file():
            die(f"MacKernelSDK is not linked in {repo}")


def ensure_lilu_dev() -> None:
    if LILU_DEV.is_dir():
        return
    built = KEXTS_OUT / "Lilu.kext"
    if not built.is_dir():
        die("Lilu.kext is missing; build Lilu first")
    shutil.rmtree(LILU_DEV.parent, ignore_errors=True)
    (LILU_DEV / "Contents" / "Resources").mkdir(parents=True)
    shutil.copytree(built / "Contents" / "MacOS", LILU_DEV / "Contents" / "MacOS")
    shutil.copy2(built / "Contents" / "Info.plist", LILU_DEV / "Contents" / "Info.plist")
    os.symlink(DEPS / "Lilu" / "Lilu" / "Headers",
               LILU_DEV / "Contents" / "Resources" / "Headers")
    os.symlink(DEPS / "Lilu" / "Lilu" / "Library",
               LILU_DEV / "Contents" / "Resources" / "Library")
    for repo in REPOS:
        if not (DEPS / repo).is_dir():
            continue
        target = DEPS / repo / "Lilu.kext"
        if target.is_symlink() or target.is_file():
            target.unlink()
        elif target.is_dir():
            shutil.rmtree(target)
        os.symlink(LILU_DEV, target)
