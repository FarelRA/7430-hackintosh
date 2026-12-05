#!/usr/bin/env python3
"""Build SMCDellDDV.kext without Xcode.

Read-only VirtualSMC plugin for Dell WMI fan RPM and temperatures.
Set DEPS to a directory containing MacKernelSDK/, Lilu/ and VirtualSMC/,
or pass --deps. Output: out/smcdellddv/SMCDellDDV.kext.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
ROOT = Path(__file__).resolve().parent
NAME = "SMCDellDDV"
BID = "local.dell.SMCDellDDV"
VER = "1.0.8"
OUT = REPO / "out" / "smcdellddv" / "SMCDellDDV.kext"


def die(message: str) -> None:
    print(f"error: {message}", file=sys.stderr)
    raise SystemExit(1)


def run(cmd: list[str], **kwargs) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(cmd, check=True, **kwargs)
    except subprocess.CalledProcessError as exc:
        die(f"command failed ({exc.returncode}): {' '.join(cmd)}")
    except FileNotFoundError:
        die(f"command not found: {cmd[0]}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--deps", default=os.environ.get("DEPS"),
                    help="directory containing MacKernelSDK, Lilu and VirtualSMC")
    args = ap.parse_args()

    if not args.deps:
        die("set DEPS=/folder/berisi/MacKernelSDK+Lilu+VirtualSMC")
    deps = Path(args.deps)
    sdk = deps / "MacKernelSDK"

    tmp = Path(tempfile.mkdtemp(prefix="smcdellddv-"))
    try:
        (tmp / "lilu").mkdir()
        os.symlink(deps / "Lilu" / "Lilu" / "Headers", tmp / "lilu" / "Headers")
        os.symlink(deps / "Lilu" / "Lilu" / "Library", tmp / "lilu" / "Library")

        shutil.rmtree(OUT, ignore_errors=True)
        (OUT / "Contents" / "MacOS").mkdir(parents=True)

        replacements = {
            "$(PRODUCT_BUNDLE_IDENTIFIER)": BID,
            "$(PRODUCT_NAME:rfc1034identifier)": NAME,
            "$(PRODUCT_NAME)": NAME,
            "$(EXECUTABLE_NAME)": NAME,
            "$(DEVELOPMENT_LANGUAGE)": "en",
            "$(MODULE_VERSION)": VER,
            "$(CURRENT_PROJECT_VERSION)": VER,
            "$(MARKETING_VERSION)": VER,
        }
        text = (ROOT / "Info.plist").read_text()
        for old, new in replacements.items():
            text = text.replace(old, new)
        if "$(" in text:
            print("unresolved variable in Info.plist")
            for line in text.splitlines():
                if "$(" in line:
                    print(line)
            return 1
        (OUT / "Contents" / "Info.plist").write_text(text)

        flags = [
            "-arch", "x86_64", "-mkernel", "-nostdinc", "-fno-builtin",
            "-fno-common", "-fno-stack-protector", "-mmacosx-version-min=10.7",
            "-mmmx", "-msse", "-msse2", "-msse3", "-mssse3", "-mfpmath=sse",
            "-fno-asynchronous-unwind-tables",
            "-DKERNEL", "-DKERNEL_PRIVATE", "-DDRIVER_PRIVATE", "-DAPPLE", "-DNeXT",
            f"-DMODULE_VERSION={VER}", f"-DPRODUCT_NAME={NAME}",
            "-DLILU_CUSTOM_IOKIT_INIT=1",
            "-isystem", str(sdk / "Headers"),
            f"-I{tmp / 'lilu'}", f"-I{deps / 'VirtualSMC'}", "-O3",
        ]

        info_c = f"""#include <mach/mach_types.h>
extern kern_return_t _start(kmod_info_t *ki, void *data);
extern kern_return_t _stop(kmod_info_t *ki, void *data);
extern kern_return_t {NAME}_kern_start(kmod_info_t *ki, void *data);
extern kern_return_t {NAME}_kern_stop(kmod_info_t *ki, void *data);
__attribute__((visibility("default"))) KMOD_EXPLICIT_DECL({BID}, "{VER}", _start, _stop)
__private_extern__ kmod_start_func_t *_realmain = {NAME}_kern_start;
__private_extern__ kmod_stop_func_t *_antimain = {NAME}_kern_stop;
__private_extern__ int _kext_apple_cc = __APPLE_CC__;
"""
        info_c_path = tmp / "info.c"
        info_c_path.write_text(info_c)
        run(["clang", *flags, "-c", str(info_c_path), "-o", str(tmp / "info.o")])

        for source in sorted(ROOT.glob("*.cpp")):
            run([
                "clang++", *flags, "-std=gnu++17", "-nostdinc++", "-fno-exceptions",
                "-fno-rtti", "-fapple-kext", f"-I{ROOT}",
                "-Wno-deprecated-declarations", "-Wno-inconsistent-missing-override",
                "-Wno-ossharedptr-misuse", "-Wno-vla", "-Wno-unknown-warning-option",
                "-Wno-stdlibcxx-not-found",
                "-c", str(source), "-o", str(tmp / f"{source.stem}.o"),
            ])

        objects = sorted(str(path) for path in tmp.glob("*.o"))
        run([
            "clang++", "-arch", "x86_64", "-mkernel", "-nostdlib", "-static",
            "-Xlinker", "-kext", "-Xlinker", "-export_dynamic",
            "-mmacosx-version-min=10.7", *objects,
            str(sdk / "Library" / "x86_64" / "libkmod.a"), "-lcc_kext",
            "-o", str(OUT / "Contents" / "MacOS" / NAME),
        ])

        subprocess.run(
            ["codesign", "-f", "-s", "-", str(OUT)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        print(f"built {OUT}")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
