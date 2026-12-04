"""Iris Xe, eDP and WhateverXe checks."""
from __future__ import annotations

from .hwtest_common import (Context, ioreg_plist, kext_loaded, kext_version,
                            root_props, sp_json)


def test_graphics(ctx: Context, loaded_text: str) -> None:
    ctx.section = "Graphics / display"

    gpu = (sp_json("SPDisplaysDataType") or {}).get("SPDisplaysDataType", [{}])[0]
    name = gpu.get("_name", "")
    ctx.check("GPU", "Iris Xe" in name, name or "not found")
    metal = gpu.get("spdisplays_mtlgpufamilysupport", "")
    ctx.check("Metal", "metal" in metal.lower(), metal or "not reported")
    vram = gpu.get("_spdisplays_vram", "")
    ctx.check("VRAM", vram == "1536 MB", vram or "not reported")

    displays = gpu.get("spdisplays_ndrvs", [])
    internal = next((display for display in displays
                     if display.get("spdisplays_main") == "spdisplays_yes"), None)
    if internal:
        res = internal.get("_spdisplays_resolution", "")
        ctx.check("Internal display", "1920 x 1080" in res and "60" in res, res)
        dp = internal.get("_spdisplays_displayport_device", {})
        if dp:
            ctx.info("eDP link",
                     f"{dp.get('spdisplays_displayport_current_bandwidth','?')} "
                     f"{dp.get('spdisplays_displayport_current_lanes','?')} lanes "
                     f"DPCD {dp.get('spdisplays_displayport_DPCD_version','?')}")
    else:
        ctx.add("Internal display", "FAIL", "no main display")

    ctx.check("WhateverXe", kext_loaded("org.b00t0x.WhateverXe", loaded_text),
              kext_version("org.b00t0x.WhateverXe", loaded_text) or "not loaded")
    root = root_props()
    host_rps = root.get("TGLHostRPSReady") is True or root.get("N97HostRPSReady") is True
    ctx.check("GPU host RPS", host_rps,
              "TGLHostRPSReady=Yes" if root.get("TGLHostRPSReady") is True
              else "N97HostRPSReady=Yes" if root.get("N97HostRPSReady") is True
              else "missing; GPU frequency control is not installed")
    for key in ("WEXEDPRate", "WEXEDPFirmwareLink", "WEXEDPLink",
                "WEXBootLinkHookReady"):
        ctx.check(f"WEX {key}", key in root,
                  "present" if key in root else "missing", warn=True)
    ctx.check("IOAccelerator", bool(ioreg_plist("IOAccelerator")), "present")
    ctx.check("BrightnessKeys",
              kext_loaded("as.acidanthera.BrightnessKeys", loaded_text),
              kext_version("as.acidanthera.BrightnessKeys", loaded_text)
              or "not loaded")

    if "TGLGpuRecReady" in root:
        ctx.check("GPU reset recovery", True,
                  f"TGLGpuRecReady={root.get('TGLGpuRecReady')} "
                  "(capability, no reset yet)")
    else:
        ctx.add("GPU reset recovery", "SKIP", "not reported")
