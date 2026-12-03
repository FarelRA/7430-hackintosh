#!/usr/bin/env python3
"""Store this machine's SMBIOS values outside the repo.

Writes local/smbios.env; run ./scripts/05-make-efi.py to assemble the EFI.
The file is gitignored and 0600, so a serial can never be committed or
uploaded by accident.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib.personalize import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main(__doc__))
