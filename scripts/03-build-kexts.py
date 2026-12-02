#!/usr/bin/env python3
"""Build every EFI kext from the pinned source commits in deps/sources.lock.

macOS only (needs xcodebuild/xcrun); run after ./scripts/01-fetch-deps.py.
Every kext is built here: a failed build leaves out/kexts incomplete on purpose.
"""
from __future__ import annotations

import argparse
import os
import plistlib
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEPS = ROOT / "vendor"
OUT = ROOT / "out" / "kexts"
DD = ROOT / "out" / "DerivedData"
LILU_DEV = ROOT / "out" / "lilu-dev" / "Lilu.kext"

# Repos that compile against Lilu/MacKernelSDK.
REPOS = [
    "VoodooI2C", "AppleALC", "VirtualSMC", "NVMeFix", "RestrictEvents",
    "BrcmPatchRAM", "BrightnessKeys", "CpuTscSync", "ECEnabler",
    "VoodooPS2", "VoodooInput", "IntelBluetoothFirmware", "USBToolBox",
    "SimpleHDA", "ForbiddenItlwm",
]


def die(message: str) -> None:
    print(f"error: {message}", file=sys.stderr)
    raise SystemExit(1)


def run(cmd: list[str], err: str | None = None, **kwargs) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(cmd, check=True, **kwargs)
    except subprocess.CalledProcessError as exc:
        die(err or f"command failed ({exc.returncode}): {' '.join(cmd)}")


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
    dest = OUT / f"{target}.kext"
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
    built = OUT / "Lilu.kext"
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


def build_lilu(jobs: int) -> None:
    build_xcode("Lilu", DEPS / "Lilu" / "Lilu.xcodeproj", "Lilu", jobs)
    ensure_lilu_dev()


def build_virtualsmc(jobs: int) -> None:
    build_xcode("VirtualSMC", DEPS / "VirtualSMC" / "VirtualSMC.xcodeproj", "VirtualSMC", jobs)


def build_smcbattery(jobs: int) -> None:
    build_xcode("VirtualSMC", DEPS / "VirtualSMC" / "VirtualSMC.xcodeproj",
                "SMCBatteryManager", jobs)


def build_smcprocessor(jobs: int) -> None:
    build_xcode("VirtualSMC", DEPS / "VirtualSMC" / "VirtualSMC.xcodeproj",
                "SMCProcessor", jobs)


def build_smclightsensor(jobs: int) -> None:
    build_xcode("VirtualSMC", DEPS / "VirtualSMC" / "VirtualSMC.xcodeproj",
                "SMCLightSensor", jobs)


def build_nvmefix(jobs: int) -> None:
    build_xcode("NVMeFix", DEPS / "NVMeFix" / "NVMeFix.xcodeproj", "NVMeFix", jobs)


def build_restrictevents(jobs: int) -> None:
    build_xcode("RestrictEvents", DEPS / "RestrictEvents" / "RestrictEvents.xcodeproj",
                "RestrictEvents", jobs)


def build_brightnesskeys(jobs: int) -> None:
    build_xcode("BrightnessKeys", DEPS / "BrightnessKeys" / "BrightnessKeys.xcodeproj",
                "BrightnessKeys", jobs)


def build_cputscsync(jobs: int) -> None:
    build_xcode("CpuTscSync", DEPS / "CpuTscSync" / "CpuTscSync.xcodeproj",
                "CpuTscSync", jobs)


def build_ecenabler(jobs: int) -> None:
    build_xcode("ECEnabler", DEPS / "ECEnabler" / "ECEnabler.xcodeproj",
                "ECEnabler", jobs)


def build_bluetoolfixup(jobs: int) -> None:
    build_xcode("BrcmPatchRAM", DEPS / "BrcmPatchRAM" / "BrcmPatchRAM.xcodeproj",
                "BlueToolFixup", jobs)


def build_usbtoolbox(jobs: int) -> None:
    build_xcode("USBToolBox", DEPS / "USBToolBox" / "USBToolBox.xcodeproj",
                "USBToolBox", jobs)


def build_voodoops2(jobs: int) -> None:
    ps2 = DEPS / "VoodooPS2"
    source = ps2 / "VoodooPS2Controller" / "VoodooPS2Controller.cpp"
    if not source.is_file():
        die(f"missing {source}; run 01-fetch-deps.py")
    if "shutfixSaveFirmwareState" not in source.read_text():
        print("  applying VoodooPS2 shutfix")
        run(["git", "-C", str(ps2), "apply", "--whitespace=nowarn",
             str(ROOT / "src" / "patches" / "voodoops2-shutfix.patch")],
            err="VoodooPS2 shutfix does not apply")
    project = ps2 / "VoodooPS2Controller.xcodeproj"
    build_xcode("VoodooPS2", project, "VoodooPS2Controller", jobs)
    # The controller target does not embed its plugins. Build the keyboard
    # plugin explicitly and place it inside the bundle; without it macOS has
    # no internal keyboard (the I2C touchpad is a separate driver).
    build_xcode("VoodooPS2Keyboard", project, "VoodooPS2Keyboard", jobs)
    plugins = OUT / "VoodooPS2Controller.kext" / "Contents" / "PlugIns"
    plugins.mkdir(parents=True, exist_ok=True)
    dest = plugins / "VoodooPS2Keyboard.kext"
    shutil.rmtree(dest, ignore_errors=True)
    shutil.move(str(OUT / "VoodooPS2Keyboard.kext"), str(dest))
    shutil.rmtree(plugins / "VoodooInput.kext", ignore_errors=True)


def seed_voodooinput() -> None:
    vdir = DEPS / "VoodooI2C" / "Dependencies" / "VoodooInput"
    header = vdir / "Debug" / "VoodooInput.kext" / "Contents" / "Resources" / \
        "VoodooInputMultitouch" / "VoodooInputMessages.h"
    if header.is_file():
        return
    built = OUT / "VoodooInput.kext"
    if not built.is_dir():
        die("VoodooInput.kext is missing; build VoodooInput first")
    shutil.rmtree(vdir / "Release" / "VoodooInput.kext", ignore_errors=True)
    shutil.rmtree(vdir / "Debug" / "VoodooInput.kext", ignore_errors=True)
    (vdir / "Release").mkdir(parents=True, exist_ok=True)
    (vdir / "Debug" / "VoodooInput.kext" / "Contents" / "Resources").mkdir(parents=True)
    shutil.copytree(built, vdir / "Release" / "VoodooInput.kext", symlinks=True)
    shutil.copytree(DEPS / "VoodooInput" / "VoodooInput" / "VoodooInputMultitouch",
                    vdir / "Debug" / "VoodooInput.kext" / "Contents" / "Resources" / "VoodooInputMultitouch",
                    symlinks=True)
    if not header.is_file():
        die("VoodooInput headers missing")


def build_voodooinput(jobs: int) -> None:
    build_xcode("VoodooInput", DEPS / "VoodooInput" / "VoodooInput.xcodeproj",
                "VoodooInput", jobs)
    seed_voodooinput()


def apply_audio_layout() -> None:
    dest = DEPS / "AppleALC" / "Resources" / "ALC289"
    if not dest.is_dir():
        die("AppleALC not fetched")
    for name in ("layout143.xml", "Platforms143.xml"):
        shutil.copy2(ROOT / "src" / "audio" / name, dest / name)

    info = dest / "Info.plist"
    with open(info, "rb") as f:
        data = plistlib.load(f)
    for key, path in (("Layouts", "layout143.xml.zlib"), ("Platforms", "Platforms143.xml.zlib")):
        entries = data["Files"][key]
        if not any(entry.get("Id") == 143 for entry in entries):
            entries.append({
                "Comment": "Dell Latitude 7430 2-in-1 (ALC289, custom)",
                "Id": 143,
                "Path": path,
            })
    with open(info, "wb") as f:
        plistlib.dump(data, f)

    for pattern in ("layout143.xml.zlib*", "Platforms143.xml.zlib*",
                    "layout143.xml.md5", "Platforms143.xml.md5"):
        for path in dest.glob(pattern):
            path.unlink()
    print("  applied ALC289 layout 143")


def build_applealc(jobs: int) -> None:
    apply_audio_layout()
    build_xcode("AppleALC", DEPS / "AppleALC" / "AppleALC.xcodeproj", "AppleALC", jobs)


def build_voodooi2c(jobs: int) -> None:
    seed_voodooinput()
    # VoodooGPIO's TigerLake-LP driver calls the base VoodooGPIO::start()
    # instead of VoodooGPIOIntel::start(), so INTC1055 (Alder Lake-P) never
    # gets its workloop/MMIO setup. Fix before building.
    gpio = DEPS / "VoodooI2C" / "Dependencies" / "VoodooGPIO" / "VoodooGPIO" / \
        "TigerLake-LP" / "VoodooGPIOTigerLakeLP.cpp"
    if not gpio.is_file():
        die(f"missing {gpio}; run 01-fetch-deps.py")
    text = gpio.read_text()
    if "return VoodooGPIO::start(provider);" in text:
        print("  applying VoodooGPIO TigerLake-LP start() fix")
        text = text.replace("return VoodooGPIO::start(provider);",
                            "return VoodooGPIOIntel::start(provider);")
        gpio.write_text(text)
    if "return VoodooGPIOIntel::start(provider);" not in text:
        die("VoodooGPIO start() fix did not apply")
    build_xcode("VoodooI2C", DEPS / "VoodooI2C" / "VoodooI2C" / "VoodooI2C.xcodeproj",
                "VoodooI2C", jobs)
    shutil.rmtree(OUT / "VoodooI2C.kext" / "Contents" / "PlugIns" / "VoodooInput.kext",
                  ignore_errors=True)


def build_voodooi2chid(jobs: int) -> None:
    build_xcode("VoodooI2CHID",
                DEPS / "VoodooI2C" / "VoodooI2C Satellites" / "VoodooI2CHID" /
                "VoodooI2CHID.xcodeproj", "VoodooI2CHID", jobs)


def build_voodooinjector(jobs: int) -> None:
    shutil.copy2(ROOT / "src" / "patches" / "voodooinjector" / "Info.plist",
                 DEPS / "VoodooInjector" / "VoodooInjector" / "Info.plist")
    build_xcode("VoodooInjector", DEPS / "VoodooInjector" / "VoodooInjector.xcodeproj",
                "VoodooInjector", jobs)
    info = OUT / "VoodooInjector.kext" / "Contents" / "Info.plist"
    with open(info, "rb") as f:
        data = plistlib.load(f)
    exe = data.get("CFBundleExecutable")
    if exe and not (info.parent / "MacOS" / exe).is_file():
        data.pop("CFBundleExecutable", None)
        with open(info, "wb") as f:
            plistlib.dump(data, f)


def build_intelbluetooth(jobs: int) -> None:
    build_xcode("IntelBluetoothFirmware",
                DEPS / "IntelBluetoothFirmware" / "IntelBluetoothFirmware.xcodeproj",
                "IntelBluetoothFirmware", jobs)


def build_forbiddenitlwm() -> None:
    fi = DEPS / "ForbiddenItlwm"
    print("=== ForbiddenItlwm ===")
    run([sys.executable, str(fi / "tools" / "build.py"), "--out", str(ROOT / "out" / "fi-build")])
    dest = OUT / "ForbiddenItlwm.kext"
    shutil.rmtree(dest, ignore_errors=True)
    shutil.copytree(ROOT / "out" / "fi-build" / "ForbiddenItlwm.kext", dest, symlinks=True)


def build_btleadv() -> None:
    ensure_lilu_dev()
    tree = ROOT / "out" / "fi-tree"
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
         "--out", str(ROOT / "out" / "fi-build" / "btleadv"), "--tree", str(tree)])
    dest = OUT / "BTLEAdvFixup.kext"
    shutil.rmtree(dest, ignore_errors=True)
    shutil.copytree(ROOT / "out" / "fi-build" / "btleadv" / "BTLEAdvFixup.kext",
                    dest, symlinks=True)


def build_simplehda(jobs: int) -> None:
    build_xcode("SimpleHDA", DEPS / "SimpleHDA" / "SimpleHDA.xcodeproj", "SimpleHDA", jobs)


def build_intelhybrid(jobs: int) -> None:
    ensure_lilu_dev()
    print("=== IntelHybridCores ===")
    deps = ROOT / "out" / "hybrid-deps"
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
         str(ROOT / "out" / "hybrid-build")], env=env)
    dest = OUT / "IntelHybridCores.kext"
    shutil.rmtree(dest, ignore_errors=True)
    shutil.copytree(ROOT / "out" / "hybrid-build" / "IntelHybridCores.kext",
                    dest, symlinks=True)


def build_smcdellddv() -> None:
    print("=== SMCDellDDV ===")
    deps = ROOT / "out" / "ddv-deps"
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
    run([sys.executable, str(ROOT / "src" / "kexts" / "SMCDellDDV-src" / "build.py")],
        env=env)
    dest = OUT / "SMCDellDDV.kext"
    shutil.rmtree(dest, ignore_errors=True)
    shutil.copytree(ROOT / "out" / "smcdellddv" / "SMCDellDDV.kext", dest, symlinks=True)


def build_amfianchor() -> None:
    print("=== AMFIAnchor ===")
    run([sys.executable, str(DEPS / "AMFIAnchor" / "tools" / "build.py"),
         "--lilu", str(DEPS / "Lilu" / "Lilu"), "--sdk", str(DEPS / "MacKernelSDK")])
    for name in ("AMFIAnchor.kext", "AMFIAnchorInjector.kext"):
        shutil.rmtree(OUT / name, ignore_errors=True)
    shutil.copytree(DEPS / "AMFIAnchor" / "build" / "Release" / "AMFIAnchor.kext",
                    OUT / "AMFIAnchor.kext", symlinks=True)
    shutil.copytree(DEPS / "AMFIAnchor" / "Injectors" / "AMFIAnchorInjector.kext",
                    OUT / "AMFIAnchorInjector.kext", symlinks=True)


def build_whateverxe() -> None:
    ensure_lilu_dev()
    wex = DEPS / "WhateverXe"
    source = wex / "WhateverXe" / "kern_xe.cpp"
    if not source.is_file():
        die(f"missing {source}; run 01-fetch-deps.py")
    if "wex-s0-csb-resync" not in source.read_text():
        print("  applying WhateverXe csb-resync patch")
        run(["git", "-C", str(wex), "apply", "--whitespace=nowarn",
             str(ROOT / "src" / "patches" / "whateverxe-csb-resync.patch")],
            err="WhateverXe csb-resync patch does not apply")
    if "wex-edp-keep" not in source.read_text():
        print("  applying WhateverXe eDP patch")
        run(["git", "-C", str(wex), "apply", "--whitespace=nowarn",
             str(ROOT / "src" / "patches" / "whateverxe-edp.patch")],
            err="WhateverXe eDP patch does not apply")
    if "wex-tgl-gpurec" not in source.read_text():
        print("  applying WhateverXe TGL stability patch")
        run(["git", "-C", str(wex), "apply", "--whitespace=nowarn",
             str(ROOT / "src" / "patches" / "whateverxe-tgl-stability.patch")],
            err="WhateverXe TGL stability patch does not apply")
    print("=== WhateverXe (patched) ===")
    run([sys.executable, str(wex / "tools" / "build.py"), "--release",
         "--sdk", str(DEPS / "MacKernelSDK"), "--lilu", str(LILU_DEV),
         "--output", str(ROOT / "out" / "wex-build")])
    dest = OUT / "WhateverXe.kext"
    shutil.rmtree(dest, ignore_errors=True)
    shutil.copytree(ROOT / "out" / "wex-build" / "WhateverXe.kext", dest, symlinks=True)
    binary = dest / "Contents" / "MacOS" / "WhateverXe"
    image = binary.read_bytes()
    if b"wex-s0-csb-resync" not in image:
        die("built WhateverXe has no -wex-s0-csb-resync")
    if b"wex-edp-keep" not in image:
        die("built WhateverXe has no -wex-edp-keep")
    if b"wex-tgl-gpurec" not in image:
        die("built WhateverXe has no -wex-tgl-gpurec")


def build_s0ixstandby(jobs: int) -> None:
    print("=== S0ixStandby ===")
    run(["make", "-C", str(DEPS / "S0ixStandby"), f"SDK={DEPS / 'MacKernelSDK'}",
         "-j", str(jobs)])
    dest = OUT / "S0ixStandby.kext"
    shutil.rmtree(dest, ignore_errors=True)
    shutil.copytree(DEPS / "S0ixStandby" / "build" / "Release" / "S0ixStandby.kext",
                    dest, symlinks=True)


def build_deepidleinputwake(jobs: int) -> None:
    print("=== DeepIdleInputWake ===")
    src = DEPS / "S0ixStandby" / "DeepIdleInputWake"
    run(["make", "-C", str(src), f"SDK={DEPS / 'MacKernelSDK'}",
         f"LILU={DEPS / 'Lilu'}", "-j", str(jobs)])
    dest = OUT / "DeepIdleInputWake.kext"
    shutil.rmtree(dest, ignore_errors=True)
    shutil.copytree(src / "build" / "Release" / "DeepIdleInputWake.kext",
                    dest, symlinks=True)


def build_xe_toque() -> None:
    print("=== xe-toque ===")
    tools = DEPS / "Hackintosh-XPS13Plus-IrisXe-Tahoe" / "tools"
    run(["zsh", "build-xe-toque.sh"], cwd=tools)
    dest = OUT / "xe-toque.app"
    shutil.rmtree(dest, ignore_errors=True)
    shutil.copytree(tools / "xe-toque.app", dest, symlinks=True)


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
    ("WhateverXe", build_whateverxe),
    ("S0ixStandby", build_s0ixstandby),
    ("DeepIdleInputWake", build_deepidleinputwake),
    ("xe-toque", build_xe_toque),
]


def clean() -> None:
    for path in (OUT, DD, ROOT / "out" / "lilu-dev", ROOT / "out" / "fi-build",
                 ROOT / "out" / "fi-tree", ROOT / "out" / "hybrid-deps",
                 ROOT / "out" / "hybrid-build", ROOT / "out" / "ddv-deps",
                 ROOT / "out" / "smcdellddv", ROOT / "out" / "wex-build",
                 DEPS / "S0ixStandby" / "DeepIdleInputWake" / "build"):
        shutil.rmtree(path, ignore_errors=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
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
    OUT.mkdir(parents=True, exist_ok=True)
    DD.mkdir(parents=True, exist_ok=True)

    link_sdk()

    for name, function in steps:
        print(f"[03] {name}")
        if name in {"Lilu"}:
            function(args.jobs)
        elif name in {"ForbiddenItlwm", "BTLEAdvFixup", "SMCDellDDV", "AMFIAnchor",
                      "WhateverXe", "xe-toque"}:
            function()
        else:
            function(args.jobs)

    print()
    print(f"artifacts in {OUT}:")
    artifacts = sorted([*OUT.glob("*.kext"), *OUT.glob("*.app")], key=lambda p: p.name)
    for path in artifacts:
        if path.exists():
            print(f"  {path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
