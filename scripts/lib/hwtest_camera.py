"""UVC camera enumeration and frame-capture checks."""
from __future__ import annotations

import re

from .hwtest_common import HWTEST_OUT, Context, run, sp_json


def test_camera(ctx: Context, quick: bool = False) -> None:
    ctx.section = "Camera"

    cameras = (sp_json("SPCameraDataType") or {}).get("SPCameraDataType", [])
    ctx.check("Camera enumerated", bool(cameras),
              ", ".join(camera.get("_name", "?") for camera in cameras)
              if cameras else "none")
    if cameras:
        ctx.info("Camera model", cameras[0].get("spcamera_model-id", "?"))

    if quick:
        ctx.add("Camera frame", "SKIP", "--quick")
        return

    # The first capture after boot occasionally returns before the
    # WhateverXe/AppleCamera bridge has produced a frame.  Retry once.
    rc, out, err = 0, "", ""
    match = None
    for _ in range(2):
        rc, out, err = run([str(HWTEST_OUT / "camera_probe"), "6"], timeout=25)
        match = re.search(
            r"camera\s+(\d+)x(\d+)\s+mean=([0-9.]+)\s+variance=([0-9.]+)", out)
        if rc == 0 and match:
            break
    if rc == 0 and match:
        width, height = int(match.group(1)), int(match.group(2))
        mean, variance = float(match.group(3)), float(match.group(4))
        ctx.check("Camera frame", mean > 5 and variance > 1,
                  f"{width}x{height} mean={mean:.1f} variance={variance:.1f}")
    else:
        detail = (err or out).strip().splitlines()
        ctx.add("Camera frame", "WARN" if rc == 2 else "FAIL",
                detail[-1] if detail else "capture failed")
