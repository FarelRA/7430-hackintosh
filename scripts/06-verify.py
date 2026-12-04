#!/usr/bin/env python3
"""Sanity checks for repository conventions, ACPI, config and the EFI.

Exit codes: 0 pass, 1 fail, 2 pass with a placeholder SMBIOS serial.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib.verify_main import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main(__doc__))
