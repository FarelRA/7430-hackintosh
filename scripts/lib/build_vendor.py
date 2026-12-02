"""Upstream kext builds driven by Xcode or the vendor build scripts."""
from __future__ import annotations

import plistlib
import shutil

from .build_common import (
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
        die(f"missing {source}; run 01-fetch-deps.py")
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


def apply_audio_layout() -> None:
    dest = DEPS / "AppleALC" / "Resources" / "ALC289"
    if not dest.is_dir():
        die("AppleALC not fetched")
    for name in ("layout143.xml", "Platforms143.xml"):
        shutil.copy2(SRC / "audio" / name, dest / name)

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

    # AppleALC matches the layout through HDAConfigDefault, which lives in
    # PinConfigs.kext, not in the per-codec Info.plist. Clone the upstream
    # ALC289 layout 13 entry (layout 143 is layout 13 under a new ID) so
    # AppleALC advertises and applies 143.
    pinconfigs = DEPS / "AppleALC" / "Resources" / "PinConfigs.kext" / "Contents" / "Info.plist"
    with open(pinconfigs, "rb") as f:
        pin_data = plistlib.load(f)
    defaults = pin_data["IOKitPersonalities"]["as.vit9696.AppleALC"]["HDAConfigDefault"]
    if not any(entry.get("CodecID") == 283902601 and entry.get("LayoutID") == 143
               for entry in defaults):
        source = next((entry for entry in defaults
                       if entry.get("CodecID") == 283902601 and entry.get("LayoutID") == 13),
                      None)
        if source is None:
            die("AppleALC has no ALC289 layout 13 to clone for layout 143")
        entry = dict(source)
        entry["LayoutID"] = 143
        entry["Comment"] = "Dell Latitude 7430 2-in-1 (ALC289, custom)"
        defaults.append(entry)
    with open(pinconfigs, "wb") as f:
        plistlib.dump(pin_data, f)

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
    # The pinned VoodooGPIO already calls VoodooGPIOIntel::start() from the
    # TigerLake-LP driver, so INTC1055 gets its workloop and MMIO setup.
    gpio = DEPS / "VoodooI2C" / "Dependencies" / "VoodooGPIO" / "VoodooGPIO" / \
        "TigerLake-LP" / "VoodooGPIOTigerLakeLP.cpp"
    if not gpio.is_file():
        die(f"missing {gpio}; run 01-fetch-deps.py")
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
    build_xcode("SimpleHDA", DEPS / "SimpleHDA" / "SimpleHDA.xcodeproj", "SimpleHDA", jobs)
