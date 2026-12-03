"""USB stack checks for scripts/06-verify.py."""
from __future__ import annotations

import plistlib
from pathlib import Path


def check_usb(kext_dir: Path) -> list[tuple[bool, str]]:
    """Check the focused SPT personality and the no-map USBToolBox stack."""
    results: list[tuple[bool, str]] = []

    xhci = kext_dir / "XHCI-unsupported.kext" / "Contents" / "Info.plist"
    if not xhci.is_file():
        results.append((False, "XHCI-unsupported.kext is missing"))
    else:
        with open(xhci, "rb") as f:
            data = plistlib.load(f)
        personalities = data.get("IOKitPersonalities", {})
        classes = {body.get("IOClass") for body in personalities.values()}
        match = " ".join(body.get("IOPCIPrimaryMatch", "")
                          for body in personalities.values())
        if "AppleUSBXHCISPT" in classes and "0x51ed8086" in match:
            results.append((True, "XHCI-unsupported uses AppleUSBXHCISPT for 8086:51ed"))
        else:
            results.append((False, "XHCI-unsupported must use AppleUSBXHCISPT for 8086:51ed"))

    utb = kext_dir / "UTBDefault.kext" / "Contents" / "Info.plist"
    if not utb.is_file():
        results.append((False, "UTBDefault.kext is missing"))
    else:
        with open(utb, "rb") as f:
            data = plistlib.load(f)
        body = data.get("IOKitPersonalities", {}).get("XHC1", {})
        if (body.get("IOClass") == "USBToolBox"
                and "0x0c030000" in body.get("IOPCIClassMatch", "")):
            results.append((True, "UTBDefault attaches USBToolBox to the xHCI class"))
        else:
            results.append((False, "UTBDefault does not match the xHCI class"))

    if (kext_dir / "UTBMap.kext").is_dir():
        results.append((False, "UTBMap.kext must not be present in the no-map stack"))
    else:
        results.append((True, "no custom USB map; hardware port descriptors are authoritative"))

    return results
