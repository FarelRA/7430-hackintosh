"""Build order, cleanup and CLI for scripts/02-build-kexts.py."""
from __future__ import annotations

import argparse
import os
import shutil

from .build_common import (
    DD,
    DEPS,
    KEXTS_OUT,
    PATCHED_REPOS,
    RESET_REPOS,
    link_sdk,
    reset_source,
)
from .build_custom import (
    build_amfianchor,
    build_deepidleinputwake,
    build_s0ixstandby,
    build_smcdellddv,
    build_utbdefault,
    build_whateverxe,
    build_xe_toque,
    build_xhci_unsupported,
)
from .build_extra import build_btleadv, build_forbiddenitlwm, build_intelhybrid
from .build_vendor import (
    build_amfipass,
    build_applealc,
    build_bluetoolfixup,
    build_brightnesskeys,
    build_cputscsync,
    build_ecenabler,
    build_intelbluetooth,
    build_lilu,
    build_nvmefix,
    build_restrictevents,
    build_simplehda,
    build_smcbattery,
    build_smclightsensor,
    build_smcprocessor,
    build_usbtoolbox,
    build_virtualsmc,
    build_voodooi2c,
    build_voodooi2chid,
    build_voodooinjector,
    build_voodooinput,
    build_voodoops2,
)
from .cli import die
from .paths import OUT

STEPS = [
    ("Lilu", build_lilu),
    ("VirtualSMC", build_virtualsmc),
    ("SMCBatteryManager", build_smcbattery),
    ("SMCProcessor", build_smcprocessor),
    ("SMCLightSensor", build_smclightsensor),
    ("NVMeFix", build_nvmefix),
    ("RestrictEvents", build_restrictevents),
    ("BrightnessKeys", build_brightnesskeys),
    ("CpuTscSync", build_cputscsync),
    ("ECEnabler", build_ecenabler),
    ("BlueToolFixup", build_bluetoolfixup),
    ("USBToolBox", build_usbtoolbox),
    ("XHCI-unsupported", build_xhci_unsupported),
    ("UTBDefault", build_utbdefault),
    ("VoodooPS2Controller", build_voodoops2),
    ("VoodooInput", build_voodooinput),
    ("AppleALC", build_applealc),
    ("VoodooI2C", build_voodooi2c),
    ("VoodooI2CHID", build_voodooi2chid),
    ("VoodooInjector", build_voodooinjector),
    ("IntelBluetoothFirmware", build_intelbluetooth),
    ("ForbiddenItlwm", build_forbiddenitlwm),
    ("BTLEAdvFixup", build_btleadv),
    ("SimpleHDA", build_simplehda),
    ("IntelHybridCores", build_intelhybrid),
    ("SMCDellDDV", build_smcdellddv),
    ("AMFIAnchor", build_amfianchor),
    ("AMFIPass", build_amfipass),
    ("WhateverXe", build_whateverxe),
    ("S0ixStandby", build_s0ixstandby),
    ("DeepIdleInputWake", build_deepidleinputwake),
    ("xe-toque", build_xe_toque),
]


def clean() -> None:
    for path in (KEXTS_OUT, DD, OUT / "lilu-dev", OUT / "fi-build",
                 OUT / "fi-tree", OUT / "hybrid-deps",
                 OUT / "hybrid-build", OUT / "ddv-deps",
                 OUT / "smcdellddv", OUT / "wex-build",
                 DEPS / "S0ixStandby" / "DeepIdleInputWake" / "build"):
        shutil.rmtree(path, ignore_errors=True)


def main(description: str) -> int:
    ap = argparse.ArgumentParser(description=description)
    ap.add_argument("--only", metavar="NAME", help="build one step (target name)")
    ap.add_argument("--clean", action="store_true", help="remove previous build outputs first")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 4,
                    help="parallel build jobs (default: CPU count)")
    args = ap.parse_args()

    steps = STEPS
    if args.only:
        steps = [entry for entry in STEPS if entry[0] == args.only]
        if not steps:
            names = ", ".join(name for name, _ in STEPS)
            die(f"unknown step: {args.only} (choose from {names})")

    if not shutil.which("xcodebuild"):
        print("xcodebuild not found")
        return 1
    if not shutil.which("xcrun"):
        print("xcrun not found")
        return 1

    if args.clean:
        clean()
    KEXTS_OUT.mkdir(parents=True, exist_ok=True)
    DD.mkdir(parents=True, exist_ok=True)

    for name in RESET_REPOS:
        repo = DEPS / name
        if repo.is_dir():
            print(f"[03] reset {name} to the pinned commit")
            reset_source(repo)

    for name, series in PATCHED_REPOS:
        repo = DEPS / name
        if repo.is_dir() and series.is_file():
            print(f"[03] reset {name} to the pinned commit")
            reset_source(repo)

    link_sdk()

    for name, function in steps:
        print(f"[03] {name}")
        if name in {"Lilu"}:
            function(args.jobs)
        elif name in {"ForbiddenItlwm", "BTLEAdvFixup", "SMCDellDDV", "AMFIAnchor",
                      "AMFIPass", "WhateverXe", "xe-toque", "XHCI-unsupported",
                      "UTBDefault"}:
            function()
        else:
            function(args.jobs)

    print()
    print(f"artifacts in {KEXTS_OUT}:")
    artifacts = sorted([*KEXTS_OUT.glob("*.kext"), *KEXTS_OUT.glob("*.app")],
                       key=lambda p: p.name)
    for path in artifacts:
        if path.exists():
            print(f"  {path.name}")
    return 0
