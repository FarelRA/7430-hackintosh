#!/usr/bin/env python3
"""Patch, sign and package the WhateverXe Graphics Metal bundle.

The patched guest-side driver keeps the native render calls but removes the
per-render-pass caller check in `_render` and `_renderPass`.  The output is a
re-sealed AppleIntelTGLGraphicsMTLDriver.bundle plus install.py and
SHA256SUMS.  Use --unsigned for PR validation.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib.graphics_build import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main(__doc__))
