#!/usr/bin/env python3
"""Build every EFI kext from the pinned source commits in deps/sources.lock.

macOS only (needs xcodebuild/xcrun); run after ./scripts/01-fetch-deps.py.
Every kext is built here: a failed build leaves out/kexts incomplete on purpose.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib.build_plan import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main(__doc__))
