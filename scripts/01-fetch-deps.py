#!/usr/bin/env python3
"""Fetch every upstream this repo builds from or references.

* git sources are cloned into vendor/ and pinned in deps/sources.lock
* release binaries are downloaded into vendor/releases/

Linux and macOS. Safe to re-run. By default every source moves to the tip
of its default branch; use --pinned for the commits in deps/sources.lock.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEPS = ROOT / "vendor"
LOCK = ROOT / "deps" / "sources.lock"
RELEASES = DEPS / "releases"
RELEASES_JSON = ROOT / "deps" / "releases.json"
RELEASES_LOCK = ROOT / "deps" / "releases.lock.json"

SOURCES = [
    ("AppleALC", "https://github.com/acidanthera/AppleALC"),
    ("Lilu", "https://github.com/acidanthera/Lilu"),
    ("MacKernelSDK", "https://github.com/acidanthera/MacKernelSDK"),
    ("VirtualSMC", "https://github.com/acidanthera/VirtualSMC"),
    ("NVMeFix", "https://github.com/acidanthera/NVMeFix"),
    ("RestrictEvents", "https://github.com/acidanthera/RestrictEvents"),
    ("BrcmPatchRAM", "https://github.com/acidanthera/BrcmPatchRAM"),
    ("BrightnessKeys", "https://github.com/acidanthera/BrightnessKeys"),
    ("CpuTscSync", "https://github.com/acidanthera/CpuTscSync"),
    ("ECEnabler", "https://github.com/averycblack/ECEnabler"),
    ("VoodooPS2", "https://github.com/acidanthera/VoodooPS2"),
    ("VoodooInput", "https://github.com/acidanthera/VoodooInput"),
    ("VoodooI2C", "https://github.com/VoodooI2C/VoodooI2C"),
    ("VoodooInjector", "https://github.com/Qonfused/VoodooInjector"),
    ("S0ixStandby", "https://github.com/labrouss/S0ixStandby"),
    ("IntelBluetoothFirmware", "https://github.com/OpenIntelWireless/IntelBluetoothFirmware"),
    ("USBToolBox", "https://github.com/USBToolBox/kext"),
    ("SimpleHDA", "https://github.com/laobamac/SimpleHDA"),
    ("ForbiddenItlwm", "https://github.com/retropineaple/ForbiddenItlwm"),
    ("IntelHybridCores", "https://github.com/rodgod-rr/IntelHybridCores"),
    ("AMFIAnchor", "https://github.com/b00t0x/AMFIAnchor"),
    ("WhateverXe", "https://github.com/b00t0x/WhateverXe"),
    ("Hackintosh-XPS13Plus-IrisXe-Tahoe", "https://github.com/JulioNectar/Hackintosh-XPS13Plus-IrisXe-Tahoe"),
]

# Pinned single-file assets. OcBinaryData is large, and the EFI only needs
# the OpenCore boot chime, so fetch that one file from an immutable commit
# instead of cloning the whole tree. The SHA-256 is checked on every run.
BLOBS = [
    (
        "OCEFIAudio_VoiceOver_Boot.mp3",
        "https://raw.githubusercontent.com/acidanthera/OcBinaryData/"
        "640e7e9240938f2529e725351e1e1150dc3569db/Resources/Audio/"
        "OCEFIAudio_VoiceOver_Boot.mp3",
        "7914bd202b1f539d1d8aafb7a371ee8008936bc5323094e52ca6439cf411e3ad",
    ),
]

LINK_SDK = [
    "Lilu",
    "VoodooI2C",
    "AppleALC",
    "VirtualSMC",
    "NVMeFix",
    "RestrictEvents",
    "BrcmPatchRAM",
    "BrightnessKeys",
    "CpuTscSync",
    "ECEnabler",
    "VoodooPS2",
    "VoodooInput",
    "IntelBluetoothFirmware",
    "USBToolBox",
    "SimpleHDA",
    "ForbiddenItlwm",
]


def die(message: str) -> None:
    print(f"error: {message}", file=sys.stderr)
    raise SystemExit(1)


def run(cmd: list[str], **kwargs) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(cmd, check=True, **kwargs)
    except subprocess.CalledProcessError as exc:
        die(f"command failed ({exc.returncode}): {' '.join(cmd)}")


def quiet(cmd: list[str]) -> bool:
    return subprocess.run(
        cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False
    ).returncode == 0


def read_lock() -> dict[str, str]:
    pins: dict[str, str] = {}
    if not LOCK.is_file():
        return pins
    for line in LOCK.read_text().splitlines():
        parts = line.split()
        if len(parts) >= 2:
            pins[parts[0]] = parts[1]
    return pins


def head(name: str) -> str:
    return run(
        ["git", "-C", str(DEPS / name), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
    ).stdout.strip()


def clone(name: str, url: str, latest: bool, pins: dict[str, str]) -> str:
    dest = DEPS / name
    if not (dest / ".git").is_dir():
        print(f"+ clone {name}")
        run(["git", "clone", "--depth", "1", url, str(dest)])
    else:
        print(f"· {name} present")

    if latest:
        print(f"  latest {name}")
        if not quiet(["git", "-C", str(dest), "fetch", "--depth", "1", "origin", "HEAD"]):
            quiet(["git", "-C", str(dest), "fetch", "origin"])
        run(["git", "-C", str(dest), "-c", "advice.detachedHead=false",
             "checkout", "-q", "FETCH_HEAD"])
        return head(name)

    want = pins.get(name)
    if not want:
        return head(name)
    have = head(name)
    if have == want:
        return have

    print(f"  pin {name} -> {want[:12]}")
    if not quiet(["git", "-C", str(dest), "cat-file", "-e", f"{want}^{{commit}}"]):
        if not quiet(["git", "-C", str(dest), "fetch", "--depth", "1", "origin", want]):
            quiet(["git", "-C", str(dest), "fetch", "origin"])
    checkout = subprocess.run(
        ["git", "-C", str(dest), "-c", "advice.detachedHead=false", "checkout", "-q", want],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    if checkout.returncode != 0:
        # Shallow clones sometimes cannot fetch an arbitrary commit.
        if not quiet(["git", "-C", str(dest), "fetch", "--unshallow", "origin"]):
            quiet(["git", "-C", str(dest), "fetch", "origin"])
        run(["git", "-C", str(dest), "-c", "advice.detachedHead=false", "checkout", "-q", want])
    return want


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(url: str, out: Path) -> None:
    tmp = out.with_name(out.name + ".part")
    print(f"  ↓ {url}")
    request = urllib.request.Request(url, headers={"User-Agent": "7430-hackintosh-fetch"})
    with urllib.request.urlopen(request, timeout=120) as response, open(tmp, "wb") as f:
        shutil.copyfileobj(response, f)
    os.replace(tmp, out)


def materialize(archive: Path, dest: Path, force: bool) -> None:
    """Extract a zip, or copy a single-file asset (pkg/dmg) into payload/."""
    marker = dest / ".extracted"
    current = archive.name
    if marker.exists() and not force:
        try:
            if marker.read_text().strip() == current:
                return
        except OSError:
            pass
    if dest.is_dir():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    if zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as z:
            z.extractall(dest)
    else:
        shutil.copy2(archive, dest / archive.name)
    marker.write_text(archive.name + "\n")


def fetch_releases(force: bool) -> int:
    entries = json.loads(RELEASES_JSON.read_text())
    RELEASES.mkdir(parents=True, exist_ok=True)
    lock = {}
    failed = 0

    for entry in entries:
        name = entry["name"]
        url = f"https://github.com/{entry['repo']}/releases/download/{entry['tag']}/{entry['asset']}"
        out_dir = RELEASES / name
        out_dir.mkdir(parents=True, exist_ok=True)
        archive = out_dir / entry["asset"]

        print(f"· {name} ({entry['repo']} {entry['tag']})")
        try:
            if force or not archive.is_file():
                download(url, archive)
            digest = file_sha256(archive)
            materialize(archive, out_dir / "payload", force)
            lock[name] = {
                "repo": entry["repo"],
                "tag": entry["tag"],
                "asset": entry["asset"],
                "sha256": digest,
            }
            print(f"  sha256 {digest[:16]}…")
        except Exception as exc:  # noqa: BLE001 - report and keep going
            print(f"  FAILED: {exc}", file=sys.stderr)
            failed += 1

    RELEASES_LOCK.write_text(json.dumps(lock, indent=2, sort_keys=True))
    print(f"\n{len(lock)} release(s) in {RELEASES}")
    return 1 if failed else 0


def fetch_blobs(force: bool) -> int:
    """Download the pinned single-file assets into vendor/ocbinarydata."""
    dest_dir = DEPS / "ocbinarydata"
    dest_dir.mkdir(parents=True, exist_ok=True)
    failed = 0
    for name, url, want in BLOBS:
        dest = dest_dir / name
        print(f"· {name} (acidanthera/OcBinaryData)")
        try:
            if force or not dest.is_file() or file_sha256(dest) != want:
                download(url, dest)
            got = file_sha256(dest)
            if got != want:
                print(f"  FAILED: sha256 {got} != {want}", file=sys.stderr)
                failed += 1
                continue
            print(f"  sha256 {got[:16]}…")
        except Exception as exc:  # noqa: BLE001 - report and keep going
            print(f"  FAILED: {exc}", file=sys.stderr)
            failed += 1
    return 1 if failed else 0


def link_sdk(repo: str) -> None:
    dest = DEPS / repo
    if not dest.is_dir():
        return
    target = dest / "MacKernelSDK"
    if os.path.exists(target):
        return
    if os.path.lexists(target):
        os.unlink(target)
    os.symlink("../MacKernelSDK", target)
    print(f"  linked {repo}/MacKernelSDK")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--latest", action="store_true",
                      help="move every source to the tip of its default branch (default)")
    mode.add_argument("--pinned", action="store_true",
                      help="use the commits in deps/sources.lock")
    ap.add_argument("--only", metavar="NAME",
                    help="limit source work to one repository (release binaries are skipped)")
    ap.add_argument("--force", action="store_true",
                    help="re-download release binaries")
    args = ap.parse_args()

    sources = SOURCES
    if args.only:
        sources = [entry for entry in SOURCES if entry[0] == args.only]
        if not sources:
            die(f"unknown source: {args.only}")
    latest = not args.pinned

    DEPS.mkdir(parents=True, exist_ok=True)
    pins = read_lock()
    for name, url in sources:
        pins[name] = clone(name, url, latest, pins)

    if args.only == "VoodooI2C" or (not args.only and (DEPS / "VoodooI2C" / ".gitmodules").is_file()):
        if (DEPS / "VoodooI2C" / ".gitmodules").is_file():
            run(["git", "-C", str(DEPS / "VoodooI2C"), "submodule", "update",
                 "--init", "--recursive", "--depth", "1"])

    # Build systems expect MacKernelSDK inside the consumer repo.
    for repo in LINK_SDK:
        if not args.only or args.only == repo:
            link_sdk(repo)

    if not args.only:
        if fetch_releases(args.force) != 0:
            return 1
        if fetch_blobs(args.force) != 0:
            return 1

    # Record exactly what was used. build-kexts.py seeds VoodooI2C's
    # Dependencies/VoodooInput from the same pinned source tree.
    lines = ["# generated by scripts/01-fetch-deps.py"]
    for name, _ in SOURCES:
        if name in pins:
            lines.append(f"{name} {pins[name]}")
    LOCK.write_text("\n".join(lines) + "\n")

    print()
    print(f"sources pinned in {LOCK}; release hashes in deps/releases.lock.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
