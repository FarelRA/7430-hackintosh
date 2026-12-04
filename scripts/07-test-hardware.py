#!/usr/bin/env python3
"""Comprehensive hardware test for the Latitude 7430 hackintosh.

Read-only checks plus non-destructive functional probes:
  * audio: tone playback, codec registers, 2 s mic capture
  * camera: one frame, luma mean/variance
  * Bluetooth: classic inquiry
  * network: gateway, DNS, HTTP, 10 MB throughput
  * storage: 64 MB write/read
  * sleep (--sleep): 20 s Deep Idle with a scheduled wake

Exit status is 0 when nothing FAILs, 1 when at least one check FAILs.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib.hwtest_main import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main(__doc__))
