"""Shared command-line helpers for the scripts."""
from __future__ import annotations

import subprocess
import sys


def die(message: str) -> None:
    print(f"error: {message}", file=sys.stderr)
    raise SystemExit(1)


def run(cmd: list[str], err: str | None = None, **kwargs) -> subprocess.CompletedProcess:
    kwargs.setdefault("check", True)
    try:
        return subprocess.run(cmd, **kwargs)
    except subprocess.CalledProcessError as exc:
        die(err or f"command failed ({exc.returncode}): {' '.join(cmd)}")
