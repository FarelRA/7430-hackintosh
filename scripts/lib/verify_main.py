"""CLI orchestration for scripts/06-verify.py."""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

from .paths import ROOT
from .verify_acpi import check_acpi_renames
from .verify_amfi import check_amfi_anchor
from .verify_amfipass import check_amfipass
from .verify_config import CFG, check_config
from .verify_conventions import check_conventions
from .verify_layout import check_layout

SCRIPT_DIR = Path(__file__).resolve().parents[1]


def main(description: str) -> int:
    ap = argparse.ArgumentParser(description=description)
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
            [sys.executable, str(SCRIPT_DIR / "01-build-acpi.py")],
            stdout=subprocess.DEVNULL,
            check=False,
        )
        if result.returncode != 0:
            bad("iasl compile")
        ok("all SSDTs compile")
    else:
        note("iasl not installed; skipping compile")

    print("== ACPI renames vs. the local DSDT dump ==")
    dsdt = Path(args.dsdt)
    if dsdt.is_file():
        if check_acpi_renames(dsdt) != 0:
            return 1
    else:
        note(f"no {dsdt} dump; cannot verify rename uniqueness")

    print("== repository conventions ==")
    for passed, message in check_conventions():
        if passed:
            ok(message)
        else:
            bad(message)

    print("== config.plist ==")
    if CFG.is_file():
        rc = check_config()
        if rc == 1:
            fail = True
        elif rc == 2:
            warn = True
            if args.strict:
                fail = True
    else:
        note("config.plist not generated; run scripts/05-make-efi.py")

    print("== AMFI anchor ==")
    if check_amfi_anchor() != 0:
        fail = True

    print("== AMFIPass ==")
    if check_amfipass() != 0:
        fail = True

    print("== EFI layout ==")
    for passed, message in check_layout(ROOT / "out" / "EFI"):
        if passed:
            ok(message)
        else:
            bad(message)

    print()
    if fail:
        print("verify: FAILED")
        return 1
    if warn:
        print("verify: passed with warnings")
        return 2
    print("verify: passed")
    return 0
