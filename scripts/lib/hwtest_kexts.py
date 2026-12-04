"""Required kext, duplicate-ID and EFI config checks."""
from __future__ import annotations

import plistlib
import re

from .hwtest_common import Context, kext_version
from .paths import ROOT


def test_kexts(ctx: Context, loaded_text: str) -> None:
    ctx.section = "Kexts / config"

    required = [
        ("Lilu", "as.vit9696.Lilu"),
        ("VirtualSMC", "as.vit9696.VirtualSMC"),
        ("WhateverXe", "org.b00t0x.WhateverXe"),
        ("SimpleHDA", "cn.laobamac.SimpleHDA"),
        ("AppleALC", "as.vit9696.AppleALC"),
        ("ForbiddenItlwm", "org.forbiddenitlwm.ForbiddenItlwm"),
        ("BTLEAdvFixup", "org.forbiddenitlwm.BTLEAdvFixup"),
        ("IntelBluetoothFirmware", "com.zxystd.IntelBluetoothFirmware"),
        ("BlueToolFixup", "as.acidanthera.BlueToolFixup"),
        ("SMCBatteryManager", "ru.usrsse2.SMCBatteryManager"),
        ("SMCDellDDV", "local.dell.SMCDellDDV"),
        ("SMCLightSensor", "ru.usrsse2.SMCLightSensor"),
        ("SMCProcessor", "as.vit9696.SMCProcessor"),
        ("ECEnabler", "com.1Revenger1.ECEnabler"),
        ("NVMeFix", "org.acidanthera.NVMeFix"),
        ("IntelHybridCores", "io.github.rodgod-rr.IntelHybridCores"),
        ("CpuTscSync", "org.lvs1974.driver.CpuTscSync"),
        ("BrightnessKeys", "as.acidanthera.BrightnessKeys"),
        ("S0ixStandby", "com.labrouss.S0ixStandby"),
        ("DeepIdleInputWake", "com.agostino64.DeepIdleInputWake"),
        ("VoodooI2C", "com.alexandred.VoodooI2C"),
        ("VoodooI2CHID", "com.alexandred.VoodooI2CHID"),
        ("VoodooInput", "me.kishorprins.VoodooInput"),
        ("VoodooPS2Controller", "as.acidanthera.voodoo.driver.PS2Controller"),
        ("VoodooPS2Keyboard", "as.acidanthera.voodoo.driver.PS2Keyboard"),
        ("USBToolBox", "com.dhinakg.USBToolBox.kext"),
    ]
    missing = [label for label, bundle in required if bundle not in loaded_text]
    ctx.check("Required kexts", not missing,
              "all present" if not missing else "missing: " + ", ".join(missing))

    # duplicate bundle IDs
    bundles = re.findall(r"\s(\S+\.\S+)\s+\([^)]+\)", loaded_text)
    dupes = sorted({bundle for bundle in bundles if bundles.count(bundle) > 1})
    ctx.check("Duplicate kext IDs", not dupes,
              ", ".join(dupes) if dupes else "none")

    # version summary
    versions = {
        "WhateverXe": kext_version("org.b00t0x.WhateverXe", loaded_text),
        "SimpleHDA": kext_version("cn.laobamac.SimpleHDA", loaded_text),
        "ForbiddenItlwm": kext_version("org.forbiddenitlwm.ForbiddenItlwm",
                                       loaded_text),
        "IntelBluetoothFirmware": kext_version(
            "com.zxystd.IntelBluetoothFirmware", loaded_text),
        "S0ixStandby": kext_version("com.labrouss.S0ixStandby", loaded_text),
    }
    ctx.info("Kext versions",
             ", ".join(f"{key} {value}" for key, value in versions.items() if value))

    # EFI consistency
    cfg = ROOT / "out" / "EFI" / "EFI" / "OC" / "config.plist"
    if cfg.is_file():
        try:
            with open(cfg, "rb") as handle:
                config = plistlib.load(handle)
            bootargs = (config.get("NVRAM", {}).get("Add", {})
                        .get("7C436110-AB2A-4BBB-A880-FE41995C9F82", {})
                        .get("boot-args", ""))
            ctx.check("EFI boot-args",
                      "alcverbs=1" in bootargs and "shda-lang=en" in bootargs,
                      "audio flags present" if "alcverbs=1" in bootargs
                      else "audio flags missing")
        except Exception as exc:
            ctx.add("EFI config", "WARN", str(exc))
    else:
        ctx.add("EFI config", "SKIP", "out/EFI/config.plist missing")
