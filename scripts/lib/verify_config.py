"""config.plist checks for scripts/05-verify.py."""
from __future__ import annotations

import plistlib

from .efi_constants import ACPI_ORDER, AUDIO_PATH, ICE_LAKE_CPUID, ISH_PATH, KEXTS, PLUGINS
from .paths import OUT
from .verify_usbmap import check_usb_maps

EFI = OUT / "EFI"
CFG = EFI / "EFI" / "OC" / "config.plist"


def check_config() -> int:
    with open(CFG, "rb") as f:
        data = plistlib.load(f)
    acpi_dir = EFI / "EFI" / "OC" / "ACPI"
    kext_dir = EFI / "EFI" / "OC" / "Kexts"

    fail = False
    have_acpi = {entry["Path"] for entry in data["ACPI"]["Add"]}
    missing = [name for name in ACPI_ORDER
               if name not in have_acpi or not (acpi_dir / name).is_file()]
    if missing:
        fail = True
        print(f"  FAIL ACPI files ({len(ACPI_ORDER) - len(missing)}/{len(ACPI_ORDER)})")
        for name in missing:
            print("        missing:", name)
    else:
        print(f"  ok   all {len(ACPI_ORDER)} ACPI files present")

    have_kexts = {entry["BundlePath"] for entry in data["Kernel"]["Add"]}
    missing = [name for name, _, _ in KEXTS if name not in have_kexts]
    if missing:
        fail = True
        print(f"  FAIL kexts ({len(KEXTS) - len(missing)}/{len(KEXTS)})")
        for name in missing:
            print("        missing:", name)
    else:
        print(f"  ok   all {len(KEXTS)} required kexts present")

    missing_plugins = []
    for parent, plugin in PLUGINS:
        rel = f"{parent}/Contents/PlugIns/{plugin}"
        if not (kext_dir / rel).is_dir():
            missing_plugins.append(rel)
    if missing_plugins:
        fail = True
        print(f"  FAIL plugins ({len(missing_plugins)} missing)")
        for rel in missing_plugins:
            print("        missing:", rel)
    else:
        print(f"  ok   all {len(PLUGINS)} required plugins present")

    bad_exec = []
    for entry in data["Kernel"]["Add"]:
        executable = entry.get("ExecutablePath") or ""
        if executable and not (kext_dir / entry["BundlePath"] / executable).is_file():
            bad_exec.append((entry["BundlePath"], executable))
    if bad_exec:
        fail = True
        for bundle, executable in bad_exec:
            print(f"  FAIL missing executable {executable} in {bundle}")
    else:
        print("  ok   all declared kext executables exist")

    ids = {}
    duplicates = []
    for entry in data["Kernel"]["Add"]:
        info = kext_dir / entry["BundlePath"] / "Contents" / "Info.plist"
        if not info.is_file():
            continue
        with open(info, "rb") as f:
            identifier = plistlib.load(f).get("CFBundleIdentifier")
        if identifier in ids:
            duplicates.append((identifier, ids[identifier], entry["BundlePath"]))
        ids[identifier] = entry["BundlePath"]
    if duplicates:
        fail = True
        for identifier, first, second in duplicates:
            print("  FAIL duplicate bundle id", identifier, "in", first, "and", second)
    else:
        print("  ok   no duplicate kext bundle identifiers")

    nvram = data["NVRAM"]["Add"]["7C436110-AB2A-4BBB-A880-FE41995C9F82"]
    if nvram["csr-active-config"].hex() == "03080000":
        print("  ok   csr-active-config 0x803")
    else:
        fail = True
        print("  FAIL csr-active-config is", nvram["csr-active-config"].hex())

    boot_args = nvram.get("boot-args", "")
    required_flags = [
        "-allow3d", "-disablegfxfirmware", "-igfxdvmt", "-wex-s0-csb-resync",
        "-s0ixnogpureset", "-wex-tgl-gpurec", "-wex-tgl-gpurec-halt",
        "-wex-tgl-stampfix", "-wex-va-nullguard",
        "-s0ixclkpm", "-btleadv", "itlwm_he=1", "npci=0x2000",
        "hcpower=4,2",
    ]
    missing_flags = [flag for flag in required_flags if flag not in boot_args]
    if missing_flags:
        fail = True
        print("  FAIL boot-args missing:", " ".join(missing_flags))
    else:
        print("  ok   boot-args carry the WEX / S0ix / Wi-Fi flags")

    if "-s0ixecwake" in boot_args:
        fail = True
        print("  FAIL -s0ixecwake is set; LID0._PRW is the wake source, EC wake is not needed")
    else:
        print("  ok   lid wake from LID0._PRW (no experimental EC wake)")

    drivers = {entry["Path"] for entry in data["UEFI"].get("Drivers", [])
               if entry.get("Enabled")}
    if "AudioDxe.efi" in drivers:
        print("  ok   AudioDxe.efi enabled (boot chime backend)")
    else:
        fail = True
        print("  FAIL AudioDxe.efi is not enabled")

    audio = data["UEFI"].get("Audio", {})
    if audio.get("AudioSupport") is True:
        print("  ok   UEFI audio enabled")
    else:
        fail = True
        print("  FAIL UEFI AudioSupport is false")
    if audio.get("AudioDevice") == AUDIO_PATH:
        print("  ok   UEFI audio device is HDEF")
    else:
        fail = True
        print("  FAIL UEFI audio device is", audio.get("AudioDevice"))

    chime = EFI / "EFI" / "OC" / "Resources" / "Audio" / "OCEFIAudio_VoiceOver_Boot.mp3"
    if chime.is_file() and chime.stat().st_size > 0:
        print("  ok   boot chime asset present")
    else:
        fail = True
        print("  FAIL boot chime asset missing")

    props = data["DeviceProperties"]["Add"]
    if props.get(ISH_PATH, {}).get("compatible") == "pci8086,a182":
        print("  ok   ISH compatible string (pci8086,a182)")
    else:
        fail = True
        print("  FAIL ISH compatible string missing")
    if props.get(AUDIO_PATH, {}).get("AFGLowPowerState") == b"\x00\x00\x00\x00":
        print("  ok   audio AFGLowPowerState")
    else:
        fail = True
        print("  FAIL audio AFGLowPowerState missing")

    if data["Kernel"].get("Emulate", {}).get("Cpuid1Data") == ICE_LAKE_CPUID:
        print("  ok   Ice Lake CPUID spoof for PC10/S0ix")
    else:
        fail = True
        print("  FAIL Ice Lake CPUID spoof is not set (S0ix stays at PC6)")

    if "ForbiddenItlwm.kext" in have_kexts and "BTLEAdvFixup.kext" in have_kexts:
        print("  ok   ForbiddenItlwm + BTLEAdvFixup")
    else:
        fail = True
        print("  FAIL ForbiddenItlwm/BTLEAdvFixup missing")
    if "AirportItlwm.kext" in have_kexts:
        fail = True
        print("  FAIL AirportItlwm and ForbiddenItlwm must not be loaded together")
    if "IntelBTPatcher.kext" in have_kexts:
        fail = True
        print("  FAIL IntelBTPatcher hooks the same function as BTLEAdvFixup")

    if data["Kernel"]["Quirks"].get("XhciPortLimit") is False:
        print("  ok   XhciPortLimit is off (map is under 15 ports)")
    else:
        fail = True
        print("  FAIL XhciPortLimit must be false once a USB map is used")

    for passed, message in check_usb_maps(kext_dir):
        if passed:
            print(f"  ok   {message}")
        else:
            fail = True
            print(f"  FAIL {message}")

    serial = data["PlatformInfo"]["Generic"]["SystemSerialNumber"]
    placeholder = "GENERATE" in serial or len(serial) < 10
    if placeholder:
        print("  warn SMBIOS serial is a placeholder; run GenSMBIOS before real use")
    elif fail:
        print("  SMBIOS serial is set")

    return 1 if fail else (2 if placeholder else 0)
