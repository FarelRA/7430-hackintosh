"""CPU, power, battery, fan and S0ix checks."""
from __future__ import annotations

import re

from .hwtest_common import (Context, ioreg_plist, ioreg_text, kext_loaded,
                            kext_version, run, sysctl)
from .paths import ROOT


def test_cpu_power(ctx: Context, loaded_text: str) -> None:
    ctx.section = "CPU / power"

    brand = sysctl("machdep.cpu.brand_string")
    model = sysctl("machdep.cpu.model")
    ncpu = sysctl("hw.ncpu")
    phys = sysctl("hw.physicalcpu")
    logical = sysctl("hw.logicalcpu")
    ctx.info("CPU", f"{brand} model={model} cores={phys}/{logical} ncpu={ncpu}")
    ctx.check("CPU model spoof", model == "126", f"model={model} (want 126)")
    ctx.check("CPU topology", phys == "10" and logical == "12",
              f"{phys} physical / {logical} logical")

    xcpm = sysctl("machdep.xcpm.mode")
    vectors = sysctl("machdep.xcpm.vectors_loaded_count")
    ctx.check("XCPM", xcpm == "1", f"mode={xcpm} vectors={vectors}")

    ctx.check("IntelHybridCores",
              kext_loaded("io.github.rodgod-rr.IntelHybridCores", loaded_text),
              kext_version("io.github.rodgod-rr.IntelHybridCores", loaded_text)
              or "not loaded")
    ctx.check("CpuTscSync", kext_loaded("org.lvs1974.driver.CpuTscSync", loaded_text),
              kext_version("org.lvs1974.driver.CpuTscSync", loaded_text)
              or "not loaded")

    rc, out, _ = run(["pmset", "-g"], timeout=15)
    sleep_off = "SleepDisabled\t\t0" in out or "SleepDisabled 0" in out
    ctx.check("Sleep enabled", sleep_off,
              "SleepDisabled 0" if sleep_off else "check pmset")
    ctx.check("Hibernation", re.search(r"hibernatemode\s+0", out) is not None,
              "hibernatemode 0")
    ctx.check("Standby", re.search(r"standby\s+0", out) is not None, "standby 0")

    rc, out, _ = run(["pmset", "-g", "therm"], timeout=15)
    match = re.search(r"CPU_Speed_Limit\s*=\s*(\d+)", out)
    limit = int(match.group(1)) if match else 100
    ctx.check("Thermal throttle", limit >= 80, f"CPU_Speed_Limit={limit}%", warn=True)

    # battery
    rc, batt, _ = run(["pmset", "-g", "batt"], timeout=15)
    pct = re.search(r"(\d+)%", batt)
    ctx.check("Battery present", bool(pct), f"{pct.group(1) if pct else '?'}%")
    bat = ioreg_plist("AppleSmartBattery")
    if bat:
        info = bat[0]
        design = int(info.get("DesignCapacity", 0) or 0)
        maxcap = int(info.get("AppleRawMaxCapacity", info.get("MaxCapacity", 0)) or 0)
        cycles = info.get("CycleCount", "?")
        temp = info.get("Temperature", 0)
        health = (maxcap / design * 100) if design else 0
        ctx.check("Battery health", health >= 80,
                  f"{health:.1f}% ({maxcap}/{design} mAh), {cycles} cycles, "
                  f"{temp/100:.1f} C", warn=True)
        ctx.check("Battery charging state", "ExternalConnected" in info,
                  f"external={info.get('ExternalConnected')} "
                  f"charging={info.get('IsCharging')}")
    else:
        ctx.add("Battery health", "SKIP", "no AppleSmartBattery")

    # fan + temps from SMCDellDDV
    ddv = ioreg_text("SMCDellDDV")
    rpm = [int(value) for value in re.findall(r'"rpm"\s*=\s*(\d+)', ddv)]
    temps = [int(value) for value in re.findall(r'"now"\s*=\s*(\d+)', ddv)]
    ctx.check("Fan", bool(rpm) and max(rpm) > 0,
              f"{rpm} rpm" if rpm else "no fan data")
    ctx.check("Temperatures", bool(temps) and all(0 < value < 110 for value in temps),
              f"{temps} C" if temps else "no temp data")

    # package power / C-state
    if ctx.have_sudo:
        rc, pm, _ = run(["powermetrics", "-n", "1", "-i", "500",
                         "--samplers", "cpu_power"], timeout=30, sudo=True)
        pwr = re.search(r"package power.*?:\s*([0-9.]+)W", pm, re.I)
        pc = re.search(r"Package 0 C-state residency:\s*([0-9.]+)%", pm)
        ctx.info("Package power", f"{pwr.group(1)} W" if pwr else "not reported")
        if pc:
            ctx.info("Package C-state (live)",
                     f"PC0 residency {pc.group(1)}% (load lowers this)")
        else:
            ctx.add("Package C-state (live)", "SKIP", "not reported")
    else:
        ctx.add("Package power", "SKIP", "sudo -n unavailable")

    # S0ix last sleep
    rc, s0, _ = run(["bash", str(ROOT / "vendor" / "S0ixStandby" / "macos"
                                 / "s0ix-status.sh")], timeout=60)
    if rc == 0:
        asleep = re.search(r"Asleep \(TSC\):\s*([0-9.]+) min", s0)
        pc10 = re.search(r"S0ix \(SLP_S0\):\s*([0-9.]+) %", s0)
        since = re.search(r"Since boot:\s*(.+)", s0)
        if asleep:
            ctx.check("Last sleep", float(asleep.group(1)) > 0,
                      f"{asleep.group(1)} min asleep", warn=True)
            ctx.check("Last S0ix residency",
                      float(pc10.group(1)) >= 80 if pc10 else False,
                      f"{pc10.group(1)}% SLP_S0" if pc10 else "no PC10 data",
                      warn=True)
        else:
            ctx.add("Last sleep", "SKIP", "no sleep since boot")
        ctx.info("Sleep history", since.group(1).strip() if since else "none")
    else:
        ctx.add("S0ix status", "SKIP", "s0ix-status.sh failed")

    ctx.check("DeepIdleInputWake",
              kext_loaded("com.agostino64.DeepIdleInputWake", loaded_text),
              kext_version("com.agostino64.DeepIdleInputWake", loaded_text)
              or "not loaded")
    ctx.check("S0ixStandby", kext_loaded("com.labrouss.S0ixStandby", loaded_text),
              kext_version("com.labrouss.S0ixStandby", loaded_text)
              or "not loaded")
    ctx.check("SMCLightSensor", kext_loaded("ru.usrsse2.SMCLightSensor", loaded_text),
              kext_version("ru.usrsse2.SMCLightSensor", loaded_text)
              or "not loaded")
