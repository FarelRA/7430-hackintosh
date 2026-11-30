#!/usr/bin/env python3
"""Compile the SSDT sources in src/acpi into out/acpi/*.aml.

Run after fetching acpica (`iasl`); 04-make-efi.py consumes the output.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src" / "acpi"
OUT = ROOT / "out" / "acpi"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true",
                    help="compile to a temporary directory and report")
    ap.add_argument("--clean", action="store_true", help="remove out/acpi first")
    args = ap.parse_args()

    if not shutil.which("iasl"):
        print("iasl not found (install acpica)")
        return 1

    if args.clean and not args.check:
        shutil.rmtree(OUT, ignore_errors=True)

    with tempfile.TemporaryDirectory(prefix="7430-acpi-") as tmp:
        out = Path(tmp) if args.check else OUT
        out.mkdir(parents=True, exist_ok=True)

        failed = False
        for source in sorted(SRC.glob("*.dsl")):
            base = source.stem
            print(f"· {base}")
            log_path = Path(tmp) / f"iasl-{base}.log"
            with open(log_path, "w") as log:
                result = subprocess.run(
                    ["iasl", "-p", str(out / base), "-tc", str(source)],
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    check=False,
                )
            if result.returncode != 0:
                print("  FAILED")
                sys.stdout.write(log_path.read_text())
                failed = True

        if failed:
            return 1
        print(f"all SSDTs compiled into {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
