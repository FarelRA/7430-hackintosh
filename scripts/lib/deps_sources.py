"""Git source fetching and pinning for scripts/01-fetch-deps.py."""
from __future__ import annotations

import os
import subprocess

from .cli import run
from .paths import ROOT, VENDOR

DEPS = VENDOR
LOCK = ROOT / "deps" / "sources.lock"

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
    # lshbluesky's fork carries the Tahoe support plus the updated AX211
    # firmware blobs; upstream 2.5.0 still ships the 2023 blobs that leave
    # the AX211 in bootloader mode (bluetoothd loops on HCI init).
    ("IntelBluetoothFirmware", "https://github.com/lshbluesky/IntelBluetoothFirmware"),
    ("USBToolBox", "https://github.com/USBToolBox/kext"),
    ("SimpleHDA", "https://github.com/laobamac/SimpleHDA"),
    ("ForbiddenItlwm", "https://github.com/retropineaple/ForbiddenItlwm"),
    ("IntelHybridCores", "https://github.com/rodgod-rr/IntelHybridCores"),
    ("AMFIAnchor", "https://github.com/b00t0x/AMFIAnchor"),
    ("WhateverXe", "https://github.com/b00t0x/WhateverXe"),
    ("Hackintosh-XPS13Plus-IrisXe-Tahoe", "https://github.com/JulioNectar/Hackintosh-XPS13Plus-IrisXe-Tahoe"),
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


def write_lock(pins: dict[str, str]) -> None:
    # Record exactly what was used. build-kexts.py seeds VoodooI2C's
    # Dependencies/VoodooInput from the same pinned source tree.
    lines = ["# generated by scripts/01-fetch-deps.py"]
    for name, _ in SOURCES:
        if name in pins:
            lines.append(f"{name} {pins[name]}")
    LOCK.write_text("\n".join(lines) + "\n")
