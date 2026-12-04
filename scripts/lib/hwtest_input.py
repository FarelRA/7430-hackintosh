"""Keyboard, touchpad, touchscreen and lid checks."""
from __future__ import annotations

from .hwtest_common import (Context, ioreg_plist, ioreg_text, kext_loaded,
                            kext_version, run)


def test_input(ctx: Context, loaded_text: str) -> None:
    ctx.section = "Input"

    ctx.check("VoodooPS2Controller",
              kext_loaded("as.acidanthera.voodoo.driver.PS2Controller",
                          loaded_text),
              kext_version("as.acidanthera.voodoo.driver.PS2Controller",
                           loaded_text) or "not loaded")
    ctx.check("VoodooPS2Keyboard",
              kext_loaded("as.acidanthera.voodoo.driver.PS2Keyboard",
                          loaded_text),
              kext_version("as.acidanthera.voodoo.driver.PS2Keyboard",
                           loaded_text) or "not loaded")
    ctx.check("VoodooI2C", kext_loaded("com.alexandred.VoodooI2C", loaded_text),
              kext_version("com.alexandred.VoodooI2C", loaded_text)
              or "not loaded")
    ctx.check("VoodooI2CHID",
              kext_loaded("com.alexandred.VoodooI2CHID", loaded_text),
              kext_version("com.alexandred.VoodooI2CHID", loaded_text)
              or "not loaded")
    ctx.check("VoodooInput", kext_loaded("me.kishorprins.VoodooInput", loaded_text),
              kext_version("me.kishorprins.VoodooInput", loaded_text)
              or "not loaded")
    ctx.check("VoodooGPIO", kext_loaded("org.coolstar.VoodooGPIO", loaded_text),
              kext_version("org.coolstar.VoodooGPIO", loaded_text)
              or "not loaded")

    rc, hid, _ = run(["hidutil", "list"], timeout=20)
    ctx.check("PS/2 keyboard", "PS2" in hid and "Keyboard" in hid,
              "PS2 keyboard present")
    ctx.check("I2C touchpad", "0x488" in hid and "0x101a" in hid,
              "ALPS 0488:101a present")
    ctx.check("I2C touchscreen", "0x56a" in hid and "0x498d" in hid,
              "Wacom 056a:498d present")

    hid_devs = ioreg_plist("VoodooI2CHIDDevice")
    ids = [(device.get("VendorID"), device.get("ProductID"))
           for device in hid_devs]
    ctx.check("VoodooI2CHID devices", (1160, 4122) in ids and (1386, 18829) in ids,
              str(ids))

    ctx.check("Keyboard driver",
              "ApplePS2Keyboard" in ioreg_text("ApplePS2Keyboard"), "bound")
    ctx.check("Lid", "AppleACPILid" in ioreg_text("AppleACPILid"), "bound")
    ctx.add("Keyboard / trackpad / touch gestures", "SKIP",
            "needs a human keypress/touch")
