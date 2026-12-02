"""USB map checks for scripts/05-verify.py."""
from __future__ import annotations

import plistlib
from pathlib import Path


def check_usb_maps(kext_dir: Path) -> list[tuple[bool, str]]:
    """Return (passed, message) rows in the original check order."""
    results: list[tuple[bool, str]] = []

    xhci = kext_dir / "XHCI-unsupported.kext" / "Contents" / "Info.plist"
    if xhci.is_file():
        with open(xhci, "rb") as f:
            xhci_data = plistlib.load(f)
        match = " ".join(
            personality.get("IOPCIPrimaryMatch", "")
            for personality in xhci_data.get("IOKitPersonalities", {}).values()
        )
        if "0x51ed8086" in match:
            results.append((True, "XHCI-unsupported claims the ADL-P PCH controller (8086:51ed)"))
        else:
            results.append((False, "XHCI-unsupported does not claim 8086:51ed"))
    else:
        results.append((False, "XHCI-unsupported.kext is missing"))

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
            for problem in problems:
                results.append((False, f"USB map: {problem}"))
        else:
            results.append((True,
                            f"UTBMap: {len(personalities)} controller(s), "
                            "ports within the 15-port limit"))
    else:
        results.append((False, "UTBMap.kext is missing"))

    return results
