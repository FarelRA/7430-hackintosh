#!/usr/bin/env python3
"""Compile the SSDT sources in src/acpi into out/acpi/*.aml.

Run after fetching acpica (`iasl`); 05-make-efi.py consumes the output.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib.acpi_build import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main(__doc__))
