#!/usr/bin/env python3
"""Build UTBMap.kext from src/usb/ports.json.

USBToolBox's kext removes the firmware's ACPI port definitions and then
injects the map below, so the `port` numbers here are the xHCI hardware port
indexes (1-15 for a controller that fits macOS's 15-port limit).

The output is a codeless kext: out/kexts/UTBMap.kext/Contents/Info.plist.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib.usbmap import main  # noqa: E402


if __name__ == "__main__":
    raise SystemExit(main(__doc__))
