"""PCH xHCI, USB port and USB device checks."""
from __future__ import annotations

from .hwtest_common import (Context, ioreg_plist, kext_version, run)
from .paths import ROOT


def test_usb(ctx: Context, loaded_text: str) -> None:
    ctx.section = "USB"

    ctx.check("AppleUSBXHCISPT", bool(ioreg_plist("AppleUSBXHCISPT")),
              "bound to the PCH controller")
    ctx.check("USBToolBox", "com.dhinakg.USBToolBox.kext" in loaded_text,
              kext_version("com.dhinakg.USBToolBox.kext", loaded_text)
              or "not loaded")
    kexts = ROOT / "out" / "EFI" / "EFI" / "OC" / "Kexts"
    ctx.check("UTBDefault", (kexts / "UTBDefault.kext").is_dir(),
              "injector present")
    ctx.check("XHCI-unsupported", (kexts / "XHCI-unsupported.kext").is_dir(),
              "injector present")

    ctrl = ioreg_plist("AppleUSBXHCISPT")
    ctx.check("xHCI controller", bool(ctrl), "present" if ctrl else "missing")
    if ctrl:
        ctx.info("xHCI", ctrl[0].get("IOName", "?"))

    ports20 = ioreg_plist("AppleUSB20XHCIPort")
    ports30 = ioreg_plist("AppleUSB30XHCIPort")
    ctx.check("USB 2 ports", len(ports20) > 0, f"{len(ports20)} port(s)")
    ctx.check("USB 3 ports", len(ports30) > 0, f"{len(ports30)} port(s)")

    devices = ioreg_plist("IOUSBHostDevice")
    names = []
    connectors = []
    for device in devices:
        name = device.get("USB Product Name", "?")
        names.append(f"{name} {device.get('idVendor','?')}:{device.get('idProduct','?')} "
                     f"@{device.get('locationID',0):#x}")
        connectors.append(f"{name}@{device.get('locationID',0):#x}"
                          f" type={device.get('USBPortType')}")
    ctx.check("USB devices", len(devices) >= 3,
              "; ".join(names) if names else "none")
    ctx.check("Camera on USB",
              any("Webcam" in (device.get("USB Product Name") or "")
                  for device in devices),
              "Integrated_Webcam_FHD")
    ctx.check("Bluetooth on USB",
              any(int(device.get("idVendor", 0) or 0) == 0x8087 and
                  int(device.get("idProduct", 0) or 0) == 0x0033
                  for device in devices),
              "8087:0033")
    ctx.info("USB connector types", "; ".join(connectors) if connectors else "none")

    ctx.add("USB-A / USB-C data", "SKIP", "no external device attached")
