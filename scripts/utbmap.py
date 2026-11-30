#!/usr/bin/env python3
"""Build UTBMap.kext from src/usb/ports.json.

USBToolBox's kext removes the firmware's ACPI port definitions and then
injects the map below, so the `port` numbers here are the xHCI hardware port
indexes (1-15 for a controller that fits macOS's 15-port limit).

The output is a codeless kext: out/kexts/UTBMap.kext/Contents/Info.plist.
"""
from __future__ import annotations

import argparse
import json
import plistlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPEC = ROOT / "src" / "usb" / "ports.json"
OUT = ROOT / "out" / "kexts" / "UTBMap.kext" / "Contents"

# USBToolBox physical port types (Scripts/shared.py in USBToolBox/tool).
TYPES = {
    0: "USB 2 Type-A",
    1: "USB 2 Mini-AB",
    2: "ExpressCard",
    3: "USB 3 Type-A",
    4: "USB 3 Type-B",
    5: "USB 3 Micro-B",
    6: "USB 3 Micro-AB",
    7: "USB 3 Power-B",
    8: "USB-C USB2 only",
    9: "USB-C with switch",
    10: "USB-C without switch",
    255: "Internal",
}

MAX_PORTS = 15
INTERNAL = 255


def le32(value: int) -> bytes:
    return value.to_bytes(4, "little")


def load_spec(path: str | Path) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def validate(spec: dict) -> list[str]:
    errors: list[str] = []
    seen_names: set[str] = set()
    for ctrl in spec["controllers"]:
        name = ctrl["personality"]
        if name in seen_names:
            errors.append(f"{name}: duplicate controller personality")
        seen_names.add(name)

        if not ctrl.get("match"):
            errors.append(f"{name}: no match dictionary")

        ports = ctrl["ports"]
        if not ports:
            errors.append(f"{name}: no ports")
        if len(ports) > MAX_PORTS:
            errors.append(
                f"{name}: {len(ports)} ports, macOS allows {MAX_PORTS} per controller"
            )

        numbers: set[int] = set()
        names: set[str] = set()
        for p in ports:
            n = p["port"]
            if not 1 <= n <= MAX_PORTS:
                errors.append(f"{name}/{p['name']}: port {n} outside 1..{MAX_PORTS}")
            if n in numbers:
                errors.append(f"{name}: duplicate port number {n}")
            numbers.add(n)
            if p["name"] in names:
                errors.append(f"{name}: duplicate port name {p['name']}")
            names.add(p["name"])
            if p["type"] not in TYPES:
                errors.append(f"{name}/{p['name']}: unknown UsbConnector {p['type']}")

    # The Bluetooth radio has to be internal or macOS treats it as a removable
    # device and powers it down.
    bt = [
        p
        for c in spec["controllers"]
        for p in c["ports"]
        if "bluetooth" in (p.get("comment", "") + p["name"]).lower()
    ]
    if bt and not any(p["type"] == INTERNAL for p in bt):
        errors.append("the Bluetooth port is not marked internal (255)")
    return errors


def build_plist(spec: dict) -> dict:
    personalities: dict[str, dict] = {}
    for ctrl in spec["controllers"]:
        ports: dict[str, dict] = {}
        for p in ctrl["ports"]:
            entry = {"port": le32(p["port"]), "UsbConnector": p["type"]}
            if p.get("comment"):
                entry["#comment"] = p["comment"]
            ports[p["name"]] = entry

        personality = {
            "CFBundleIdentifier": "com.dhinakg.USBToolBox.kext",
            "IOClass": "USBToolBox",
            "IOMatchCategory": "USBToolBox",
            "IOProviderClass": "IOPCIDevice",
            "IOProviderMergeProperties": {
                "port-count": le32(max(p["port"] for p in ctrl["ports"])),
                "ports": ports,
            },
        }
        personality.update(ctrl["match"])
        personalities[ctrl["personality"]] = personality

    return {
        "CFBundleDevelopmentRegion": "English",
        "CFBundleGetInfoString": "v1.1",
        "CFBundleIdentifier": "com.dhinakg.USBToolBox.map",
        "CFBundleInfoDictionaryVersion": "6.0",
        "CFBundleName": "UTBMap",
        "CFBundlePackageType": "KEXT",
        "CFBundleShortVersionString": "1.1",
        "CFBundleSignature": "????",
        "CFBundleVersion": "1.1",
        "IOKitPersonalities": personalities,
        "OSBundleLibraries": {"com.dhinakg.USBToolBox.kext": "1.0.0"},
        "OSBundleRequired": "Root",
    }


def describe(spec: dict) -> str:
    lines = []
    for ctrl in spec["controllers"]:
        lines.append(f"{ctrl['personality']}: {len(ctrl['ports'])} port(s)")
        for p in sorted(ctrl["ports"], key=lambda x: x["port"]):
            kind = TYPES[p["type"]]
            comment = f"  {p['comment']}" if p.get("comment") else ""
            lines.append(f"  {p['port']:>2}  {p['name']:<5} {kind:<20}{comment}")
    return "\n".join(lines)


def build(spec: dict, out: str | Path) -> Path:
    """Write UTBMap.kext and return its bundle path."""
    errors = validate(spec)
    if errors:
        raise ValueError("\n".join(errors))
    dest = Path(out)
    dest.mkdir(parents=True, exist_ok=True)
    with open(dest / "Info.plist", "wb") as f:
        plistlib.dump(build_plist(spec), f, sort_keys=True)
    return dest.parent


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--spec", default=str(SPEC))
    ap.add_argument("--out", default=str(OUT), help="destination Contents directory")
    ap.add_argument("--print", dest="show", action="store_true", help="print the map")
    args = ap.parse_args()

    spec = load_spec(args.spec)
    errors = validate(spec)
    if errors:
        for error in errors:
            print(f"error: {error}", file=sys.stderr)
        return 1

    if args.show:
        print(describe(spec))

    path = build(spec, args.out)
    print(f"UTBMap.kext written to {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
