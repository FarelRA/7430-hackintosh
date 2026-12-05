"""config.plist checks for scripts/06-verify.py."""
from __future__ import annotations

import plistlib

from .efi_constants import (
    ACPI_ORDER,
    AUDIO_CODEC_ID,
    AUDIO_LAYOUT,
    AUDIO_PATH,
    ICE_LAKE_CPUID,
    ISH_PATH,
    KEXTS,
    PLUGINS,
)
from .paths import OUT
from .verify_usb import check_usb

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

    # AMFIPass 1.4.1 does not clear cs_require_lv on macOS 26.7.3 by itself.
    # Without these two OCLP kernel patches WindowServer rejects the re-signed
    # MTL driver with "mapping process is a platform binary, but mapped file
    # is not" and Metal never loads.
    required_patches = {
        "Disable Library Validation Enforcement": (
            "kernel",
            "_cs_require_lv",
            bytes.fromhex("b800000000c3"),
        ),
        "Disable _csr_check() in _vnode_check_signature": (
            "com.apple.driver.AppleMobileFileIntegrity",
            "__ZL22_vnode_check_signatureP5vnodeP5labeliP7cs_blobPjS5_ijPPcPm",
            bytes.fromhex("01000000b80100000085c075"),
        ),
    }
    patches = {entry.get("Comment"): entry for entry in data["Kernel"].get("Patch", [])}
    bad_patches = []
    for comment, (identifier, base, replace) in required_patches.items():
        entry = patches.get(comment)
        if (entry is None or not entry.get("Enabled")
                or entry.get("Identifier") != identifier
                or entry.get("Base") != base
                or entry.get("Replace") != replace):
            bad_patches.append(comment)
    if bad_patches:
        fail = True
        for comment in bad_patches:
            print("  FAIL missing or stale kernel patch:", comment)
    else:
        print("  ok   AMFI library-validation kernel patches enabled")

    boot_args = nvram.get("boot-args", "")
    required_flags = [
        "-amfipassbeta",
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

    props = data["DeviceProperties"]["Add"]
    if props.get(ISH_PATH, {}).get("compatible") == "pci8086,a182":
        print("  ok   ISH compatible string (pci8086,a182)")
    else:
        fail = True
        print("  FAIL ISH compatible string missing")

    audio = props.get(AUDIO_PATH, {})
    expected = AUDIO_LAYOUT.to_bytes(4, "little")
    if (audio.get("layout-id") == expected
            and audio.get("apple-layout-id") == expected):
        print(f"  ok   HDEF reports ALC289 layout {AUDIO_LAYOUT}")
    else:
        fail = True
        print(f"  FAIL HDEF does not report layout {AUDIO_LAYOUT}")
    if "alcid=" in boot_args:
        fail = True
        print("  FAIL layout is set twice; keep it in DeviceProperties only")
    else:
        print("  ok   layout has one source (DeviceProperties)")

    alc_info = kext_dir / "AppleALC.kext" / "Contents" / "Info.plist"
    if alc_info.is_file():
        with open(alc_info, "rb") as f:
            alc_data = plistlib.load(f)
        entries = [
            entry
            for personality in alc_data.get("IOKitPersonalities", {}).values()
            for entry in personality.get("HDAConfigDefault", [])
        ]
        alc_entry = next(
            (entry for entry in entries
             if entry.get("CodecID") == AUDIO_CODEC_ID
             and entry.get("LayoutID") == AUDIO_LAYOUT),
            None,
        )
        if alc_entry is not None:
            print(f"  ok   AppleALC has ALC289 layout {AUDIO_LAYOUT} pin data")
            # The runtime AppleALC entry must carry the pin-output enables
            # and the wake replay, not only the boot config.
            pin_output = b"\x01G\x07@\x01w\x07@\x02\x17\x07@"
            wake = alc_entry.get("WakeConfigData", b"")
            if pin_output in alc_entry.get("ConfigData", b"") and pin_output in wake:
                print("  ok   AppleALC ALC289 pin data includes output enables and wake replay")
            else:
                fail = True
                print("  FAIL AppleALC ALC289 pin data lacks output enables or wake replay")
        else:
            fail = True
            print(f"  FAIL AppleALC has no ALC289 layout {AUDIO_LAYOUT} pin data")
    else:
        fail = True
        print("  FAIL AppleALC.kext Info.plist is missing")

    # Release builds compile DBGLOG out. The IORegistry property key and the
    # SYSLOG failure string both survive in the shipped binary and prove the
    # runtime AppleHDA route patch was applied.
    alc_bin = kext_dir / "AppleALC.kext" / "Contents" / "MacOS" / "AppleALC"
    alc_image = alc_bin.read_bytes() if alc_bin.is_file() else b""
    if (b"alc-applehda-hooks" in alc_image
            and b"failed to install one or more AppleHDA hooks" in alc_image):
        print("  ok   AppleALC carries the runtime AppleHDA route patch")
    else:
        fail = True
        print("  FAIL AppleALC is missing the runtime AppleHDA route patch")

    shda = kext_dir / "SimpleHDA.kext" / "Contents" / "MacOS" / "SimpleHDA"
    if shda.is_file():
        image = shda.read_bytes()
        seeded = b"ALC289 1028:0B0C layout 93 speaker power"
        if seeded in image:
            fail = True
            print("  FAIL SimpleHDA still carries seeded ALC289 policy")
        else:
            print("  ok   SimpleHDA carries no ALC289 policy (AppleHDA restore only)")
    else:
        fail = True
        print("  FAIL SimpleHDA executable is missing")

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
        print("  ok   XhciPortLimit is off (hardware ports fit the 15-port limit)")
    else:
        fail = True
        print("  FAIL XhciPortLimit must be false for the no-map stack")

    for passed, message in check_usb(kext_dir):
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
