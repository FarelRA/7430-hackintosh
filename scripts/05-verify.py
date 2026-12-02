#!/usr/bin/env python3
"""Sanity checks for the ACPI pack, the config and the assembled EFI.

Exit codes: 0 pass, 1 fail, 2 pass with a placeholder SMBIOS serial.
"""
from __future__ import annotations

import argparse
import importlib.util
import plistlib
import shutil
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parent
EFI = ROOT / "out" / "EFI"
CFG = EFI / "EFI" / "OC" / "config.plist"


def load_makeefi():
    spec = importlib.util.spec_from_file_location(
        "makeefi", SCRIPT_DIR / "04-make-efi.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check_acpi_renames(makeefi, dsdt: Path) -> int:
    data = dsdt.read_bytes()
    for patch in makeefi.ACPI_PATCHES:
        if len(patch["Find"]) != len(patch["Replace"]):
            print(f"  FAIL {patch['Comment']}: Find/Replace length differ")
            return 1
        count = data.count(patch["Find"])
        if patch["Count"] == 0:
            print(f"  ok   {patch['Comment']}: {count} occurrence(s), count=0")
        elif count != patch["Count"]:
            print(f"  FAIL {patch['Comment']}: expected {patch['Count']}, found {count}")
            return 1
        else:
            print(f"  ok   {patch['Comment']}: {count} occurrence(s)")
    return 0


def check_config(makeefi) -> int:
    with open(CFG, "rb") as f:
        data = plistlib.load(f)
    acpi_dir = EFI / "EFI" / "OC" / "ACPI"
    kext_dir = EFI / "EFI" / "OC" / "Kexts"

    fail = False
    have_acpi = {entry["Path"] for entry in data["ACPI"]["Add"]}
    missing = [name for name in makeefi.ACPI_ORDER
               if name not in have_acpi or not (acpi_dir / name).is_file()]
    if missing:
        fail = True
        print(f"  FAIL ACPI files ({len(makeefi.ACPI_ORDER) - len(missing)}/{len(makeefi.ACPI_ORDER)})")
        for name in missing:
            print("        missing:", name)
    else:
        print(f"  ok   all {len(makeefi.ACPI_ORDER)} ACPI files present")

    have_kexts = {entry["BundlePath"] for entry in data["Kernel"]["Add"]}
    missing = [name for name, _, _ in makeefi.KEXTS if name not in have_kexts]
    if missing:
        fail = True
        print(f"  FAIL kexts ({len(makeefi.KEXTS) - len(missing)}/{len(makeefi.KEXTS)})")
        for name in missing:
            print("        missing:", name)
    else:
        print(f"  ok   all {len(makeefi.KEXTS)} required kexts present")

    missing_plugins = []
    for parent, plugin in makeefi.PLUGINS:
        rel = f"{parent}/Contents/PlugIns/{plugin}"
        if not (kext_dir / rel).is_dir():
            missing_plugins.append(rel)
    if missing_plugins:
        fail = True
        print(f"  FAIL plugins ({len(missing_plugins)} missing)")
        for rel in missing_plugins:
            print("        missing:", rel)
    else:
        print(f"  ok   all {len(makeefi.PLUGINS)} required plugins present")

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
    if audio.get("AudioDevice") == makeefi.AUDIO_PATH:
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
    if props.get(makeefi.ISH_PATH, {}).get("compatible") == "pci8086,a182":
        print("  ok   ISH compatible string (pci8086,a182)")
    else:
        fail = True
        print("  FAIL ISH compatible string missing")
    if props.get(makeefi.AUDIO_PATH, {}).get("AFGLowPowerState") == b"\x00\x00\x00\x00":
        print("  ok   audio AFGLowPowerState")
    else:
        fail = True
        print("  FAIL audio AFGLowPowerState missing")

    if data["Kernel"].get("Emulate", {}).get("Cpuid1Data") == makeefi.ICE_LAKE_CPUID:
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

    xhci = kext_dir / "XHCI-unsupported.kext" / "Contents" / "Info.plist"
    if xhci.is_file():
        with open(xhci, "rb") as f:
            xhci_data = plistlib.load(f)
        match = " ".join(
            personality.get("IOPCIPrimaryMatch", "")
            for personality in xhci_data.get("IOKitPersonalities", {}).values()
        )
        if "0x51ed8086" in match:
            print("  ok   XHCI-unsupported claims the ADL-P PCH controller (8086:51ed)")
        else:
            fail = True
            print("  FAIL XHCI-unsupported does not claim 8086:51ed")
    else:
        fail = True
        print("  FAIL XHCI-unsupported.kext is missing")

    utb = kext_dir / "UTBMap.kext" / "Contents" / "Info.plist"
    if utb.is_file():
        with open(utb, "rb") as f:
            utb_data = plistlib.load(f)
        problems = []
        personalities = utb_data.get("IOKitPersonalities", {})
        if "XHCI" not in personalities:
            problems.append("no XHCI personality")
        for name, body in personalities.items():
            props = body.get("IOProviderMergeProperties", {})
            ports = props.get("ports", {})
            numbers = [int.from_bytes(value["port"], "little") for value in ports.values()]
            if not numbers:
                problems.append(f"{name}: no ports")
                continue
            if len(numbers) > 15:
                problems.append(f"{name}: {len(numbers)} ports (>15)")
            if len(set(numbers)) != len(numbers):
                problems.append(f"{name}: duplicate port numbers")
            if int.from_bytes(props.get("port-count", b"\0\0\0\0"), "little") != max(numbers):
                problems.append(f"{name}: port-count mismatch")
        if "XHCI" in personalities:
            ports = personalities["XHCI"]["IOProviderMergeProperties"]["ports"]
            internal = {
                int.from_bytes(value["port"], "little")
                for value in ports.values()
                if value.get("UsbConnector") == 255
            }
            if not {6, 8, 10}.issubset(internal):
                problems.append("webcam/fingerprint/Bluetooth (6,8,10) are not all internal")
        if problems:
            fail = True
            for problem in problems:
                print("  FAIL USB map:", problem)
        else:
            print(f"  ok   UTBMap: {len(personalities)} controller(s), ports within the 15-port limit")
    else:
        fail = True
        print("  FAIL UTBMap.kext is missing")

    serial = data["PlatformInfo"]["Generic"]["SystemSerialNumber"]
    placeholder = "GENERATE" in serial or len(serial) < 10
    if placeholder:
        print("  warn SMBIOS serial is a placeholder; run GenSMBIOS before real use")
    elif fail:
        print("  SMBIOS serial is set")

    return 1 if fail else (2 if placeholder else 0)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--strict", action="store_true",
                    help="treat the placeholder SMBIOS serial as a failure")
    ap.add_argument("--dsdt", default=str(ROOT / "local" / "dsdt.dat"),
                    help="local DSDT dump for the rename check (default: local/dsdt.dat)")
    args = ap.parse_args()

    fail = False
    warn = False

    def ok(message: str) -> None:
        print(f"  ok   {message}")

    def bad(message: str) -> None:
        nonlocal fail
        print(f"  FAIL {message}")
        fail = True

    def note(message: str) -> None:
        nonlocal warn
        print(f"  warn {message}")
        warn = True

    print("== ACPI sources ==")
    if shutil.which("iasl"):
        result = subprocess.run(
            [sys.executable, str(SCRIPT_DIR / "02-build-acpi.py")],
            stdout=subprocess.DEVNULL,
            check=False,
        )
        if result.returncode != 0:
            bad("iasl compile")
        ok("all SSDTs compile")
    else:
        note("iasl not installed; skipping compile")

    print("== ACPI renames vs. the local DSDT dump ==")
    makeefi = load_makeefi()
    dsdt = Path(args.dsdt)
    if dsdt.is_file():
        if check_acpi_renames(makeefi, dsdt) != 0:
            return 1
    else:
        note(f"no {dsdt} dump; cannot verify rename uniqueness")

    print("== config.plist ==")
    if CFG.is_file():
        rc = check_config(makeefi)
        if rc == 1:
            fail = True
        elif rc == 2:
            warn = True
            if args.strict:
                fail = True
    else:
        note("config.plist not generated; run scripts/04-make-efi.py")

    print("== EFI layout ==")
    for name in ("EFI/BOOT/BOOTx64.efi", "EFI/OC/OpenCore.efi",
                 "EFI/OC/Drivers/OpenRuntime.efi", "EFI/OC/Drivers/AudioDxe.efi"):
        if (EFI / name).is_file():
            ok(name)
        else:
            bad(f"missing {name}")

    print()
    if fail:
        print("verify: FAILED")
        return 1
    if warn:
        print("verify: passed with warnings")
        return 2
    print("verify: passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
