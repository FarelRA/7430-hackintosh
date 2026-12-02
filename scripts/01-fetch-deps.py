#!/usr/bin/env python3
"""Fetch every upstream this repo builds from or references.

* git sources are cloned into vendor/ and pinned in deps/sources.lock
* release binaries are downloaded into vendor/releases/

Linux and macOS. Safe to re-run. By default every source moves to the tip
of its default branch; use --pinned for the commits in deps/sources.lock.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib.deps_fetch import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main(__doc__))
