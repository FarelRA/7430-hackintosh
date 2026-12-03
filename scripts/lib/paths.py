"""Repository paths shared by the scripts."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"
SRC = ROOT / "src"
VENDOR = ROOT / "vendor"
OUT = ROOT / "out"
CONFIG = ROOT / "config"
LOCAL = ROOT / "local"
AMFI_CONFIG = CONFIG / "amfi-anchor.json"
