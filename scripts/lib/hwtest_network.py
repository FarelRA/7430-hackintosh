"""Wi-Fi, AWDL and network reachability checks."""
from __future__ import annotations

import re

from .hwtest_common import (Context, kext_loaded, kext_version, root_props,
                            run, sp_json)


def test_network(ctx: Context, loaded_text: str) -> None:
    ctx.section = "Wi-Fi / network"

    rc, out, _ = run(["ifconfig", "en0"], timeout=15)
    ctx.check("en0 active", "status: active" in out,
              "active" if "status: active" in out else "not active")
    match = re.search(r"inet\s+(\d+\.\d+\.\d+\.\d+)", out)
    ctx.check("IPv4 address", bool(match), match.group(1) if match else "none")

    ap = (sp_json("SPAirPortDataType") or {}).get("SPAirPortDataType", [{}])[0]
    iface = (ap.get("spairport_airport_interfaces") or [{}])[0]
    cur = iface.get("spairport_current_network_information", {})
    status = iface.get("spairport_status_information", "")
    ctx.check("Wi-Fi associated",
              status == "spairport_status_connected" or bool(cur),
              "connected (SSID redacted by itlwm)"
              if (status == "spairport_status_connected" or cur)
              else status or "not connected")

    if cur:
        channel = cur.get("spairport_network_channel", "")
        phy = cur.get("spairport_network_phymode", "")
        security = cur.get("spairport_security_mode", "")
        rate = cur.get("spairport_network_rate", "?")
        ctx.info("Wi-Fi link", f"{channel}, {phy}, {security}, {rate} Mbps")
        ctx.check("Wi-Fi 5 GHz", "5GHz" in channel, channel, warn=True)
        ctx.check("Wi-Fi security", "wpa" in security.lower(), security)
    else:
        ctx.add("Wi-Fi link", "FAIL", "no current network info")

    ctx.check("ForbiddenItlwm",
              kext_loaded("org.forbiddenitlwm.ForbiddenItlwm", loaded_text),
              kext_version("org.forbiddenitlwm.ForbiddenItlwm", loaded_text)
              or "not loaded")
    ctx.check("BTLEAdvFixup",
              kext_loaded("org.forbiddenitlwm.BTLEAdvFixup", loaded_text),
              kext_version("org.forbiddenitlwm.BTLEAdvFixup", loaded_text)
              or "not loaded")

    rc, awdl, _ = run(["ifconfig", "awdl0"], timeout=15)
    ctx.check("awdl0", "status: active" in awdl or "UP" in awdl,
              "up" if awdl else "missing")
    root = root_props()
    for key in ("ITLAWDLCoexBindResult", "ITLAWDLPeerTraffic",
                "ITLAWDLAmsduRx", "ITLAWDLAmsduTx"):
        ctx.check(f"AWDL {key}", key in root,
                  "present" if key in root else "missing", warn=True)

    # gateway + DNS + HTTP
    rc, route, _ = run(["route", "-n", "get", "default"], timeout=15)
    gateway = re.search(r"gateway:\s*(\d+\.\d+\.\d+\.\d+)", route)
    if gateway:
        rc, ping, _ = run(["ping", "-c", "3", "-W", "1000", gateway.group(1)],
                          timeout=20)
        loss = re.search(r"([0-9.]+)% packet loss", ping)
        ctx.check("Ping gateway", rc == 0 and loss and float(loss.group(1)) == 0,
                  f"{loss.group(1)}% loss to {gateway.group(1)}"
                  if loss else "no reply")
    else:
        ctx.add("Ping gateway", "SKIP", "no default gateway")

    rc, ping, _ = run(["ping", "-c", "3", "-W", "1000", "1.1.1.1"], timeout=20)
    loss = re.search(r"([0-9.]+)% packet loss", ping)
    ctx.check("Ping 1.1.1.1", rc == 0 and loss and float(loss.group(1)) == 0,
              f"{loss.group(1)}% loss" if loss else "no reply")

    rc, out, _ = run(["dscacheutil", "-q", "host", "-a", "name", "apple.com"],
                     timeout=15)
    ctx.check("DNS apple.com", "ip_address" in out,
              "resolved" if "ip_address" in out else "no answer")

    rc, out, _ = run(["curl", "-sS", "-m", "10", "-o", "/dev/null",
                      "-w", "%{http_code} %{time_total}",
                      "https://www.apple.com"], timeout=20)
    parts = out.split()
    ctx.check("HTTPS apple.com", rc == 0 and parts and parts[0].startswith("2"),
              f"HTTP {parts[0]} in {parts[1]}s" if len(parts) >= 2 else out.strip())

    rc, out, _ = run(["curl", "-sS", "-m", "20", "-o", "/dev/null",
                      "-w", "%{http_code} %{speed_download} %{time_total}",
                      "https://speed.cloudflare.com/__down?bytes=10000000"],
                     timeout=30)
    parts = out.split()
    if rc == 0 and len(parts) >= 3:
        speed = float(parts[1]) / 1e6
        ctx.check("Wi-Fi throughput", speed >= 5.0,
                  f"{speed:.1f} MB/s ({parts[0]}, {parts[2]}s)", warn=True)
    else:
        ctx.add("Wi-Fi throughput", "SKIP", "curl failed")
