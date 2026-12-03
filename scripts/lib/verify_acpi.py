"""ACPI rename checks for scripts/06-verify.py."""
from __future__ import annotations

from pathlib import Path

from .efi_constants import ACPI_PATCHES


def check_acpi_renames(dsdt: Path) -> int:
    data = dsdt.read_bytes()
    for patch in ACPI_PATCHES:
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
