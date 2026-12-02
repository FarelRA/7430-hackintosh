"""Compile the SSDT sources in src/acpi into out/acpi/*.aml."""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from .cli import run
from .paths import ROOT, OUT

SRC = ROOT / "src" / "acpi"
OUT_ACPI = OUT / "acpi"


def main(description: str) -> int:
    ap = argparse.ArgumentParser(description=description)
    ap.add_argument("--check", action="store_true",
                    help="compile to a temporary directory and report")
    ap.add_argument("--clean", action="store_true", help="remove out/acpi first")
    args = ap.parse_args()

    if not shutil.which("iasl"):
        print("iasl not found (install acpica)")
        return 1

    if args.clean and not args.check:
        shutil.rmtree(OUT_ACPI, ignore_errors=True)

    with tempfile.TemporaryDirectory(prefix="7430-acpi-") as tmp:
        out = Path(tmp) if args.check else OUT_ACPI
        out.mkdir(parents=True, exist_ok=True)

        failed = False
        for source in sorted(SRC.glob("*.dsl")):
            base = source.stem
            print(f"· {base}")
            log_path = Path(tmp) / f"iasl-{base}.log"
            with open(log_path, "w") as log:
                result = run(
                    ["iasl", "-p", str(out / base), "-tc", str(source)],
                    check=False,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                )
            if result.returncode != 0:
                print("  FAILED")
                sys.stdout.write(log_path.read_text())
                failed = True

        if failed:
            return 1
        print(f"all SSDTs compiled into {out}")
    return 0
