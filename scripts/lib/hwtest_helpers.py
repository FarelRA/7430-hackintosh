"""Compile the small Objective-C probes used by the hardware test."""
from __future__ import annotations

from .hwtest_common import HWTEST_OUT, HW_SOURCES, Context, run
from .paths import ROOT


def compile_helpers(ctx: Context) -> bool:
    HWTEST_OUT.mkdir(parents=True, exist_ok=True)
    tools = [
        ("audio_rec", "audio_rec.m",
         ["-framework", "Foundation", "-framework", "AVFoundation"]),
        ("camera_probe", "camera_probe.m",
         ["-framework", "Foundation", "-framework", "AVFoundation",
          "-framework", "CoreMedia", "-framework", "CoreVideo"]),
        ("bt_scan", "bt_scan.m",
         ["-framework", "Foundation", "-framework", "IOBluetooth"]),
        ("audio_route", "audio_route.m",
         ["-framework", "Foundation", "-framework", "CoreAudio"]),
    ]
    ok = True
    for name, source_name, flags in tools:
        binary = HWTEST_OUT / name
        source = HW_SOURCES / source_name
        if not source.is_file():
            ctx.add(f"helper {name}", "FAIL", f"missing {source}")
            ok = False
            continue
        if binary.is_file() and binary.stat().st_mtime >= source.stat().st_mtime:
            continue
        rc, out, err = run(["clang", "-fobjc-arc", "-O2", str(source),
                            "-o", str(binary)] + flags, timeout=120)
        if rc != 0:
            detail = (err or out).strip().splitlines()
            ctx.add(f"helper {name}", "FAIL",
                    detail[-1] if detail else "clang failed")
            ok = False

    alc = HWTEST_OUT / "alc-verb"
    alc_src = ROOT / "vendor" / "AppleALC" / "alc-verb" / "main.c"
    alc_inc = ROOT / "vendor" / "AppleALC" / "AppleALC"
    if alc_src.is_file() and (not alc.is_file()
                              or alc.stat().st_mtime < alc_src.stat().st_mtime):
        rc, _, _ = run(["clang", "-O2", "-I", str(alc_inc), str(alc_src),
                        "-o", str(alc), "-framework", "IOKit",
                        "-framework", "CoreFoundation"], timeout=120)
        if rc != 0:
            ctx.add("helper alc-verb", "FAIL", "clang failed")
            ok = False
    return ok
