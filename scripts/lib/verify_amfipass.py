"""AMFIPass checks for scripts/06-verify.py."""
from __future__ import annotations

import plistlib
import shutil
import subprocess

from .paths import OUT

PASS_ID = "com.dhinakg.AMFIPass"
PASS_VERSION = "1.4.1"
PASS_BUNDLE = "AMFIPass.kext"
PASS_BOOT_ARG = "-amfipassbeta"


def _read_info(kext_dir) -> dict | None:
    info = kext_dir / "Contents" / "Info.plist"
    if not info.is_file():
        return None
    with open(info, "rb") as f:
        return plistlib.load(f)


def check_amfipass() -> int:
    """Check the staged kext, its EFI copy, the config entry and boot args."""
    fail = False
    built = OUT / "kexts" / PASS_BUNDLE
    installed = OUT / "EFI" / "EFI" / "OC" / "Kexts" / PASS_BUNDLE

    for label, kext in (("built", built), ("EFI", installed)):
        data = _read_info(kext)
        binary = kext / "Contents" / "MacOS" / "AMFIPass"
        if data is None or not binary.is_file():
            print(f"  FAIL {label} {PASS_BUNDLE} is missing")
            fail = True
            continue
        if data.get("CFBundleIdentifier") != PASS_ID:
            print(f"  FAIL {label} {PASS_BUNDLE} is not {PASS_ID}")
            fail = True
        elif data.get("CFBundleShortVersionString") != PASS_VERSION:
            print(f"  FAIL {label} {PASS_BUNDLE} is not version {PASS_VERSION}")
            fail = True
        else:
            print(f"  ok   {label} {PASS_BUNDLE} {PASS_VERSION}")

    cfg = OUT / "EFI" / "EFI" / "OC" / "config.plist"
    if not cfg.is_file():
        print("  FAIL config.plist is missing")
        return 1
    with open(cfg, "rb") as f:
        config = plistlib.load(f)

    entries = [entry for entry in config["Kernel"]["Add"]
               if entry.get("BundlePath") == PASS_BUNDLE]
    if not entries:
        print(f"  FAIL {PASS_BUNDLE} is not in Kernel > Add")
        fail = True
    else:
        entry = entries[0]
        if not entry.get("Enabled"):
            print(f"  FAIL {PASS_BUNDLE} is disabled")
            fail = True
        elif entry.get("MinKernel") or entry.get("MaxKernel"):
            print(f"  FAIL {PASS_BUNDLE} has a kernel range; "
                  "it must load on every supported release")
            fail = True
        else:
            print(f"  ok   {PASS_BUNDLE} is enabled without a kernel range")

    nvram = config["NVRAM"]["Add"]["7C436110-AB2A-4BBB-A880-FE41995C9F82"]
    boot_args = nvram.get("boot-args", "").split()
    disabled = [flag for flag in ("-amfipassoff", "amfi=0x80",
                                  "amfi_get_out_of_my_way=0x1",
                                  "ipc_control_port_options=0")
                if flag in boot_args]
    if PASS_BOOT_ARG not in boot_args:
        print(f"  FAIL boot-args is missing {PASS_BOOT_ARG}")
        fail = True
    elif disabled:
        print("  FAIL boot-args disable AMFI or AMFIPass: " + " ".join(disabled))
        fail = True
    else:
        print(f"  ok   boot-args carry {PASS_BOOT_ARG}")

    codesign = shutil.which("codesign")
    if codesign and built.is_dir():
        proc = subprocess.run(
            [codesign, "--verify", "--strict", str(built)],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False,
        )
        if proc.returncode != 0:
            print(f"  FAIL {PASS_BUNDLE} signature: "
                  f"{proc.stdout.decode('utf-8', 'replace').strip()}")
            fail = True
        else:
            print(f"  ok   {PASS_BUNDLE} signature verifies")

    return 1 if fail else 0
