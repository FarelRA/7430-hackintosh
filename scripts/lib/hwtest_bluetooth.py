"""AX211 Bluetooth and BTLEAdvFixup checks."""
from __future__ import annotations

from .hwtest_common import (HWTEST_OUT, Context, kext_loaded, kext_version,
                            root_props, run, sp_json)


def test_bluetooth(ctx: Context, loaded_text: str) -> None:
    ctx.section = "Bluetooth"

    bt = (sp_json("SPBluetoothDataType") or {}).get("SPBluetoothDataType", [{}])[0]
    ctl = bt.get("controller_properties", {})
    ctx.check("Controller on", ctl.get("controller_state") == "attrib_on",
              ctl.get("controller_state", "?"))
    ctx.check("Controller address", bool(ctl.get("controller_address")),
              ctl.get("controller_address", "?"))
    ctx.check("Controller firmware", bool(ctl.get("controller_firmwareVersion")),
              ctl.get("controller_firmwareVersion", "?"))
    ctx.check("Controller transport", ctl.get("controller_transport") == "USB",
              ctl.get("controller_transport", "?"))

    ctx.check("IntelBluetoothFirmware",
              kext_loaded("com.zxystd.IntelBluetoothFirmware", loaded_text),
              kext_version("com.zxystd.IntelBluetoothFirmware", loaded_text)
              or "not loaded")
    ctx.check("BlueToolFixup",
              kext_loaded("as.acidanthera.BlueToolFixup", loaded_text),
              kext_version("as.acidanthera.BlueToolFixup", loaded_text)
              or "not loaded")

    connected = bt.get("device_connected") or []
    names = []
    for entry in connected:
        for name, props in entry.items():
            names.append(f"{name} ({props.get('device_address','?')})")
    ctx.check("Paired device connected", bool(names),
              ", ".join(names) if names else "none")

    # BTLEAdv counters
    root = root_props()
    hooked = root.get("BTLEAdvHookRouted")
    ctx.check("BTLEAdv hook", hooked == 1,
              f"HookRouted={hooked}" if hooked is not None else "not reported")

    # inquiry
    rc, out, err = run([str(HWTEST_OUT / "bt_scan"), "6"], timeout=20)
    found = [line for line in out.splitlines() if line.startswith("btdev ")]
    ctx.check("Bluetooth inquiry", rc == 0 and bool(found),
              f"{len(found)} device(s)" if found
              else "none discovered (normal if all nearby devices are connected)",
              warn=True)
