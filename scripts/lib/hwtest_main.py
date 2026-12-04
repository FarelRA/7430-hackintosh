"""CLI orchestration for scripts/07-test-hardware.py."""
from __future__ import annotations

import argparse
import os
import time

from .hwtest_audio import test_audio
from .hwtest_bluetooth import test_bluetooth
from .hwtest_camera import test_camera
from .hwtest_common import (HWTEST_OUT, Context, boot_seconds, loaded, run)
from .hwtest_cpu import test_cpu_power
from .hwtest_graphics import test_graphics
from .hwtest_helpers import compile_helpers
from .hwtest_input import test_input
from .hwtest_kexts import test_kexts
from .hwtest_network import test_network
from .hwtest_report import write_reports
from .hwtest_sleep import test_sleep_live
from .hwtest_storage import test_storage
from .hwtest_system import test_system
from .hwtest_usb import test_usb
from .paths import ROOT


def main(description: str) -> int:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--quick", action="store_true", help="skip slow probes")
    parser.add_argument("--sleep", action="store_true",
                        help="run a live 20 s sleep/wake test")
    parser.add_argument("--no-build", action="store_true",
                        help="do not compile helpers")
    args = parser.parse_args()

    ctx = Context()
    if os.geteuid() != 0:
        rc, _, _ = run(["true"], sudo=True, timeout=10)
        ctx.have_sudo = rc == 0
    else:
        ctx.have_sudo = True
    ctx.boot_time = boot_seconds()
    HWTEST_OUT.mkdir(parents=True, exist_ok=True)

    print(f"7430 hardware test - {time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"root={ROOT}  sudo={'yes' if ctx.have_sudo else 'no'}  "
          f"quick={args.quick}\n")

    if not args.no_build:
        compile_helpers(ctx)

    loaded_text = loaded()
    test_system(ctx)
    test_cpu_power(ctx, loaded_text)
    test_graphics(ctx, loaded_text)
    test_audio(ctx, loaded_text)
    test_network(ctx, loaded_text)
    test_bluetooth(ctx, loaded_text)
    test_usb(ctx, loaded_text)
    test_storage(ctx, args.quick)
    test_camera(ctx, args.quick)
    test_input(ctx, loaded_text)
    test_kexts(ctx, loaded_text)
    if args.sleep:
        test_sleep_live(ctx)

    counts = write_reports(ctx)
    return 1 if counts.get("FAIL") else 0
