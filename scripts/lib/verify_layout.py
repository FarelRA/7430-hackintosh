"""EFI layout checks for scripts/05-verify.py."""
from __future__ import annotations

from pathlib import Path

LAYOUT = (
    "EFI/BOOT/BOOTx64.efi",
    "EFI/OC/OpenCore.efi",
    "EFI/OC/Drivers/OpenRuntime.efi",
    "EFI/OC/Drivers/AudioDxe.efi",
)


def check_layout(efi: Path) -> list[tuple[bool, str]]:
    results: list[tuple[bool, str]] = []
    for name in LAYOUT:
        if (efi / name).is_file():
            results.append((True, name))
        else:
            results.append((False, f"missing {name}"))
    return results
