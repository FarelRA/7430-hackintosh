"""AMFI anchor checks for scripts/06-verify.py."""
from __future__ import annotations

import plistlib

from .amfi_config import AnchorConfigError, read_anchors
from .paths import AMFI_CONFIG, OUT, ROOT

PERSONALITY = "org.b00t0x.AMFIAnchorInjector"
INJECTOR = OUT / "kexts" / "AMFIAnchorInjector.kext"


def check_amfi_anchor() -> int:
    """Check every enabled anchor was injected into the built injector."""
    config = AMFI_CONFIG.relative_to(ROOT)
    if not AMFI_CONFIG.is_file():
        print(f"  skip no {config}")
        return 0
    if not AMFI_CONFIG.read_text().strip():
        print(f"  skip {config} is empty")
        return 0
    try:
        anchors = read_anchors(AMFI_CONFIG)
    except AnchorConfigError as exc:
        print(f"  FAIL {exc}")
        return 1

    enabled = [anchor for anchor in anchors if anchor.enabled]
    if not enabled:
        print(f"  skip {config} has no enabled anchors")
        return 0

    info = INJECTOR / "Contents" / "Info.plist"
    if not info.is_file():
        print(f"  FAIL {info.relative_to(ROOT)} is missing")
        return 1
    with open(info, "rb") as f:
        data = plistlib.load(f)
    try:
        injected = (data["IOKitPersonalities"][PERSONALITY]
                    ["AMFIAnchorConfig"]["Anchors"])
    except (KeyError, TypeError):
        injected = {}

    fail = False
    for anchor in enabled:
        entry = injected.get(anchor.name)
        if not isinstance(entry, dict):
            print(f"  FAIL anchor {anchor.name!r} is not in {info.relative_to(ROOT)}")
            fail = True
        elif entry.get("SPKI") != anchor.spki or entry.get("SKID") != anchor.skid:
            print(f"  FAIL anchor {anchor.name!r} SPKI/SKID do not match {config}")
            fail = True
        else:
            print(f"  ok   anchor {anchor.name!r} matches {config}")
    return 1 if fail else 0
