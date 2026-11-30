#!/usr/bin/env python3
"""Show live xHCI port state on Linux, to check src/usb/ports.json.

Plug one device into a physical port at a time; the port that flips to
CCS/PED is the one that connector uses.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys

DBG = "/sys/kernel/debug/usb/xhci"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--json", action="store_true", help="emit JSON instead of a table")
    args = ap.parse_args()

    sudo: list[str] = []
    if os.geteuid() != 0 and shutil.which("sudo"):
        probe = subprocess.run(
            ["sudo", "-n", "true"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if probe.returncode == 0:
            sudo = ["sudo", "-n"]

    def run(cmd: list[str], **kwargs):
        return subprocess.run(sudo + cmd, **kwargs)

    if run(["test", "-d", DBG], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode != 0:
        print(f"error: {DBG} is not available; run 'sudo mount -t debugfs none /sys/kernel/debug'",
              file=sys.stderr)
        return 1

    def listing(path: str) -> list[str]:
        result = run(["ls", path], capture_output=True, text=True, check=True)
        return result.stdout.split()

    controllers = []
    for controller in listing(DBG):
        pci = run(["lspci", "-s", controller], capture_output=True, text=True)
        detail = ""
        if pci.returncode == 0 and " " in pci.stdout.strip():
            detail = pci.stdout.strip().split(" ", 1)[1]
        ports = []
        for port in listing(f"{DBG}/{controller}/ports"):
            state = run(["cat", f"{DBG}/{controller}/ports/{port}/portsc"],
                        capture_output=True, text=True)
            text = state.stdout if state.returncode == 0 else ""
            ports.append({
                "port": port[4:] if port.startswith("port") else port,
                "ccs": "CCS" in text,
                "ped": "PED" in text,
                "u3": "U3" in text,
            })
        controllers.append({"name": controller, "pci": detail, "ports": ports})

    devices = subprocess.run(["lsusb", "-t"], capture_output=True, text=True,
                             check=True).stdout

    if args.json:
        print(json.dumps({"controllers": controllers, "devices": devices}, indent=2))
        return 0

    print("== controllers ==")
    for controller in controllers:
        print(f"{controller['name']}  {controller['pci']}")

    print()
    print("== ports (CCS = device connected) ==")
    for controller in controllers:
        print(f"-- {controller['name']}")
        for port in controller["ports"]:
            flags = ""
            if port["ccs"]:
                flags += " CCS"
            if port["ped"]:
                flags += " PED"
            if port["u3"]:
                flags += " U3"
            print(f"  {port['port']:<7} {flags or ' idle'}")

    print()
    print("== attached devices ==")
    sys.stdout.write(devices)

    print()
    print("Expected on this machine (src/usb/ports.json):")
    print("  00:14.0  6 = webcam, 8 = BCM58200, 10 = AX211 Bluetooth")
    print("           3 = USB-A 3.2 Gen 1 (verify: plug a stick into the USB-A port)")
    print("  00:0d.0  1/2/3 = the two USB-C ports")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
