"""Upstream kext builds driven by Xcode or the vendor build scripts."""
from __future__ import annotations

import plistlib
import shutil

from .build_common import (
    APPLEALC_SERIES,
    DEPS,
    KEXTS_OUT,
    PS2_SERIES,
    apply_series,
    build_xcode,
    die,
    ensure_lilu_dev,
)
from .paths import SRC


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
        die(f"missing {source}; run 00-fetch-deps.py")
    ensure_lilu_dev()
    apply_series(ps2, PS2_SERIES)
    project = ps2 / "VoodooPS2Controller.xcodeproj"
    build_xcode("VoodooPS2", project, "VoodooPS2Controller", jobs)
    # The controller target does not embed its plugins. Build the keyboard
    # plugin explicitly and place it inside the bundle; without it macOS has
    # no internal keyboard (the I2C touchpad is a separate driver).
    build_xcode("VoodooPS2Keyboard", project, "VoodooPS2Keyboard", jobs)
    plugins = KEXTS_OUT / "VoodooPS2Controller.kext" / "Contents" / "PlugIns"
    plugins.mkdir(parents=True, exist_ok=True)
    dest = plugins / "VoodooPS2Keyboard.kext"
    shutil.rmtree(dest, ignore_errors=True)
    shutil.move(str(KEXTS_OUT / "VoodooPS2Keyboard.kext"), str(dest))
    shutil.rmtree(plugins / "VoodooInput.kext", ignore_errors=True)


def seed_voodooinput() -> None:
    vdir = DEPS / "VoodooI2C" / "Dependencies" / "VoodooInput"
    header = vdir / "Debug" / "VoodooInput.kext" / "Contents" / "Resources" / \
        "VoodooInputMultitouch" / "VoodooInputMessages.h"
    if header.is_file():
        return
    built = KEXTS_OUT / "VoodooInput.kext"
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


def build_amfipass() -> None:
    """Stage the pinned AMFIPass release kext.

    AMFIPass is a binary-only Lilu plugin from the OCLP payloads. It patches
    the AMFI library-validation path that WindowServer uses when it maps a
    re-signed GPU driver, while AMFIAnchor keeps handling CoreTrust exec
    policy. The pinned archive is unpacked by 00-fetch-deps.py.
    """
    print("=== AMFIPass ===")
    source = DEPS / "releases" / "amfipass" / "payload" / "AMFIPass.kext"
    info = source / "Contents" / "Info.plist"
    binary = source / "Contents" / "MacOS" / "AMFIPass"
    if not info.is_file() or not binary.is_file():
        die(f"missing {source}; run 00-fetch-deps.py")
    with open(info, "rb") as f:
        data = plistlib.load(f)
    if data.get("CFBundleIdentifier") != "com.dhinakg.AMFIPass":
        die(f"{info} is not AMFIPass")
    dest = KEXTS_OUT / "AMFIPass.kext"
    shutil.rmtree(dest, ignore_errors=True)
    shutil.copytree(source, dest, symlinks=True)


def build_applealc(jobs: int) -> None:
    # AppleALC owns every ALC289 policy hook. The series makes the runtime
    # AppleHDA route installation independent of kext load order and uses
    # long jumps so the hooks remain chainable.
    apply_series(DEPS / "AppleALC", APPLEALC_SERIES)
    build_xcode("AppleALC", DEPS / "AppleALC" / "AppleALC.xcodeproj", "AppleALC", jobs)


def build_voodooi2c(jobs: int) -> None:
    seed_voodooinput()
    # The pinned VoodooGPIO already calls VoodooGPIOIntel::start() from the
    # TigerLake-LP driver, so INTC1055 gets its workloop and MMIO setup.
    gpio = DEPS / "VoodooI2C" / "Dependencies" / "VoodooGPIO" / "VoodooGPIO" / \
        "TigerLake-LP" / "VoodooGPIOTigerLakeLP.cpp"
    if not gpio.is_file():
        die(f"missing {gpio}; run 00-fetch-deps.py")
    if "return VoodooGPIOIntel::start(provider);" not in gpio.read_text():
        die("VoodooGPIO TigerLake-LP does not call VoodooGPIOIntel::start()")
    build_xcode("VoodooI2C", DEPS / "VoodooI2C" / "VoodooI2C" / "VoodooI2C.xcodeproj",
                "VoodooI2C", jobs)
    shutil.rmtree(KEXTS_OUT / "VoodooI2C.kext" / "Contents" / "PlugIns" / "VoodooInput.kext",
                  ignore_errors=True)


def build_voodooi2chid(jobs: int) -> None:
    build_xcode("VoodooI2CHID",
                DEPS / "VoodooI2C" / "VoodooI2C Satellites" / "VoodooI2CHID" /
                "VoodooI2CHID.xcodeproj", "VoodooI2CHID", jobs)


def build_voodooinjector(jobs: int) -> None:
    shutil.copy2(SRC / "kexts" / "voodooinjector" / "Info.plist",
                 DEPS / "VoodooInjector" / "VoodooInjector" / "Info.plist")
    build_xcode("VoodooInjector", DEPS / "VoodooInjector" / "VoodooInjector.xcodeproj",
                "VoodooInjector", jobs)
    info = KEXTS_OUT / "VoodooInjector.kext" / "Contents" / "Info.plist"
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


def build_simplehda(jobs: int) -> None:
    # SimpleHDA restores the AppleHDA binary and resources only. It is not
    # patched and carries no ALC289 policy: no layout seed, no pin verbs, no
    # power hook. AppleALC applies all of that at runtime.
    build_xcode("SimpleHDA", DEPS / "SimpleHDA" / "SimpleHDA.xcodeproj", "SimpleHDA", jobs)
