"""Upstream kext builds driven by Xcode or the vendor build scripts."""
from __future__ import annotations

import hashlib
import json
import plistlib
import shutil
import subprocess
import zlib

from .build_common import (
    DEPS,
    KEXTS_OUT,
    PS2_SERIES,
    SIMPLEHDA_SERIES,
    apply_series,
    build_xcode,
    die,
    ensure_lilu_dev,
)
from .efi_constants import AUDIO_LAYOUT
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


def _resource_plist(data: bytes) -> dict:
    """Decode AppleALC's bare XML dict resource."""
    return plistlib.loads(
        b'<?xml version="1.0" encoding="UTF-8"?>\n'
        b'<plist version="1.0">\n'
        + zlib.decompress(data)
        + b'\n</plist>\n'
    )


def _hda_verb(nid: int, verb: int, payload: int) -> bytes:
    """Pack one HDA verb the way AppleHDA's ConfigData expects it."""
    return ((nid << 20) | (verb << 8) | payload).to_bytes(4, "big")


def seed_simplehda_speaker_power() -> None:
    """Give the restored AppleHDA the ALC289 init verbs it never gets.

    AppleALC's pin-config hook does not run against SimpleHDA's embedded
    AppleHDA, so the codec falls back to its BIOS defaults. Those leave the
    speaker amp (EAPD) off and the output widgets in D3, which is silent
    even though the stream runs. Seed the hardware-config table that
    AppleHDA reads at codec init instead of fixing it by hand with alc-verb.
    """
    bundle = (DEPS / "SimpleHDA" / "Resources" / "AppleHDA.kext" /
              "Contents" / "PlugIns" / "AppleHDAHardwareConfigDriver.kext")
    info_path = bundle / "Contents" / "Info.plist"
    if not info_path.is_file():
        die("SimpleHDA AppleHDA hardware config driver is missing")

    verbs = []
    # Speaker/headphone amp enable (EAPD), then the pin output drivers.
    # AppleHDA runs each ConfigData verb with the node temporarily powered
    # and restores the old power state afterwards, so a 0x705 verb cannot
    # keep widgets in D0; AFGLowPowerState does that. The BIOS pin configs
    # are left alone because they already match layout 93's paths.
    for nid in (0x14, 0x17, 0x21):
        verbs.append(_hda_verb(nid, 0x70C, 0x02))
    for nid in (0x14, 0x17, 0x21):
        verbs.append(_hda_verb(nid, 0x707, 0x40))
    config_data = b"".join(verbs)

    with open(info_path, "rb") as f:
        info = plistlib.load(f)
    personality = info["IOKitPersonalities"]["HDA Hardware Config Resource"]
    defaults = personality["HDAConfigDefault"]
    defaults[:] = [
        entry for entry in defaults
        if not (entry.get("CodecID") == 283902601 and
                entry.get("LayoutID") == AUDIO_LAYOUT)
    ]
    defaults.append({
        # 3 is the state AppleHDA needs to power the widgets up on stream
        # start; 0 leaves them in D3 and the speakers silent. Watch the
        # HDEF interrupt rate for the issue #6 storm.
        "AFGLowPowerState": b"\x03\x00\x00\x00",
        "CodecID": 283902601,
        "FuncGroup": 1,
        "LayoutID": AUDIO_LAYOUT,
        "Comment": "FarelRA - ALC289 1028:0B0C layout 93 speaker power",
        "ConfigData": config_data,
        "WakeConfigData": config_data,
        "WakeVerbReinit": True,
    })
    with open(info_path, "wb") as f:
        plistlib.dump(info, f, fmt=plistlib.FMT_XML)

    # The plugin's Info.plist is sealed by its own signature, so re-sign it
    # before the outer AppleHDA bundle is sealed again below.
    subprocess.run(
        ["codesign", "--force", "--sign", "-",
         "--preserve-metadata=entitlements", str(bundle)],
        check=True,
    )


def seed_simplehda_layout() -> None:
    """Teach the restored AppleHDA the verified ALC289 layout.

    SimpleHDA serves AppleHDA resources from its own embedded payload, so
    AppleALC's layout hook never sees them. Copy AppleALC's ALC289 layout
    and merge the matching PathMap into Platforms.xml. The stock payload
    has a layout 93 for a different codec, so replacing it is required.
    """
    alc = DEPS / "AppleALC" / "Resources" / "ALC289"
    resources = (DEPS / "SimpleHDA" / "Resources" / "AppleHDA.kext" /
                 "Contents" / "Resources")
    layout = alc / f"layout{AUDIO_LAYOUT}.xml.zlib"
    platforms_fragment = alc / f"Platforms{AUDIO_LAYOUT}.xml.zlib"
    if not layout.is_file() or not platforms_fragment.is_file():
        die(f"AppleALC did not produce the ALC289 layout {AUDIO_LAYOUT} resources")
    if not (resources / "Platforms.xml.zlib").is_file():
        die("SimpleHDA AppleHDA resources are missing")

    layout_doc = _resource_plist(layout.read_bytes())
    refs = {ref["PathMapID"] for ref in layout_doc.get("PathMapRef", [])}
    if not refs:
        die(f"ALC289 layout {AUDIO_LAYOUT} has no PathMapRef")

    shutil.copy2(layout, resources / layout.name)

    platforms_path = resources / "Platforms.xml.zlib"
    with open(platforms_path, "rb") as f:
        platforms = plistlib.loads(zlib.decompress(f.read()))
    fragment = _resource_plist(platforms_fragment.read_bytes())
    known = {entry.get("PathMapID") for entry in platforms.get("PathMaps", [])}
    for entry in fragment.get("PathMaps", []):
        if entry.get("PathMapID") in refs and entry.get("PathMapID") not in known:
            platforms["PathMaps"].append(entry)
            known.add(entry.get("PathMapID"))
    missing = refs - known
    if missing:
        die(f"Platforms.xml is missing PathMapID(s) {sorted(missing)}")
    with open(platforms_path, "wb") as f:
        f.write(zlib.compress(plistlib.dumps(platforms)))

    seed_simplehda_speaker_power()

    # The payload is Apple-signed, and adding a resource invalidates the
    # bundle seal that SimpleHDA verifies. Re-sign the outer bundle ad hoc;
    # its nested code signatures remain valid.
    bundle = resources.parents[1]
    subprocess.run(
        ["codesign", "--force", "--sign", "-",
         "--preserve-metadata=entitlements", str(bundle)],
        check=True,
    )

    # SimpleHDA verifies the final payload against this manifest before
    # building. Regenerate it after the resource changes and re-sign so the
    # checks cover what is actually embedded.
    manifest_path = DEPS / "SimpleHDA" / "Resources" / "AppleHDA.json"
    with open(manifest_path, "rb") as f:
        manifest = json.load(f)
    manifest["files"] = {
        path.relative_to(bundle).as_posix(): hashlib.sha256(
            path.read_bytes()).hexdigest()
        for path in sorted(bundle.rglob("*")) if path.is_file()
    }
    with open(manifest_path, "w", encoding="utf-8") as f:
        f.write(json.dumps(manifest, indent=2) + "\n")


def build_simplehda(jobs: int) -> None:
    apply_series(DEPS / "SimpleHDA", SIMPLEHDA_SERIES)
    seed_simplehda_layout()
    build_xcode("SimpleHDA", DEPS / "SimpleHDA" / "SimpleHDA.xcodeproj", "SimpleHDA", jobs)
