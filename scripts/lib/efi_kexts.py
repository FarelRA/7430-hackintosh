"""Kext discovery, copying and config entries for scripts/04-make-efi.py."""
from __future__ import annotations

import plistlib
import shutil
from pathlib import Path

from .efi_constants import KEXTS, PLUGINS
from .paths import ROOT


def find_kext(bundle: str) -> Path | None:
    # Only source-built kexts and the static codeless ones in src/kexts/.
    # Every kext comes from 03-build-kexts.py.
    for candidate in (ROOT / "out" / "kexts" / bundle, ROOT / "src" / "kexts" / bundle):
        if candidate.is_dir():
            return candidate
    return None


def kext_exec(bundle_path: Path) -> str:
    info = bundle_path / "Contents" / "Info.plist"
    if not info.is_file():
        return ""
    with open(info, "rb") as f:
        data = plistlib.load(f)
    exe = data.get("CFBundleExecutable")
    if not exe:
        return ""
    # Codeless kexts (VoodooInjector, AMFIAnchorInjector) may still carry a
    # generated CFBundleExecutable but no binary. OpenCore needs an empty
    # ExecutablePath for them.
    if not (bundle_path / "Contents" / "MacOS" / exe).is_file():
        return ""
    return f"Contents/MacOS/{exe}"


def copy_kext(src: Path, bundle: str, dest: Path) -> None:
    dst = dest / bundle
    if dst.is_dir():
        shutil.rmtree(dst)
    shutil.copytree(src, dst, symlinks=True)


def collect_kexts(kext_out: Path, kernel_add: list[dict]) -> list[str]:
    """Copy required kexts and fill kernel_add. Returns missing paths."""
    missing_kexts = []

    def add_kext(bundle_path: str, min_k: str, max_k: str) -> None:
        kernel_add.append({
            "Arch": "x86_64",
            "BundlePath": bundle_path,
            "Comment": bundle_path.split("/")[-1],
            "Enabled": True,
            "ExecutablePath": kext_exec(kext_out / bundle_path),
            "MaxKernel": max_k,
            "MinKernel": min_k,
            "PlistPath": "Contents/Info.plist",
        })

    for bundle, min_k, max_k in KEXTS:
        src = find_kext(bundle)
        if not src:
            missing_kexts.append(bundle)
            continue
        copy_kext(src, bundle, kext_out)
        add_kext(bundle, min_k, max_k)
        for parent, plugin in PLUGINS:
            if parent != bundle:
                continue
            plug_src = src / "Contents" / "PlugIns" / plugin
            rel = f"{bundle}/Contents/PlugIns/{plugin}"
            if plug_src.is_dir():
                copy_kext(plug_src, rel, kext_out)
                add_kext(rel, min_k, max_k)
            else:
                missing_kexts.append(rel)

    return missing_kexts
