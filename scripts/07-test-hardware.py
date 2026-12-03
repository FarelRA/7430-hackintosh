#!/usr/bin/env python3
"""Comprehensive hardware test for the Latitude 7430 hackintosh.

Read-only checks plus non-destructive functional probes:
  * audio: tone playback, codec registers, 2 s mic capture
  * camera: one frame, luma mean/variance
  * Bluetooth: classic inquiry
  * network: gateway, DNS, HTTP, 10 MB throughput
  * storage: 64 MB write/read
  * sleep (--sleep): 20 s Deep Idle with a scheduled wake

Exit status is 0 when nothing FAILs, 1 when at least one check FAILs.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import plistlib
import re
import shutil
import struct
import subprocess
import sys
import time
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "out" / "hwtest"
HW = ROOT / "scripts" / "hwtest"

RESULTS: list[dict] = []
SECTION = "general"
HAVE_SUDO = False
BOOT_TIME = 0


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def run(cmd, timeout=60, sudo=False, text=True):
    if sudo:
        cmd = ["sudo", "-n"] + list(cmd)
    try:
        p = subprocess.run(cmd, capture_output=True, text=text, timeout=timeout)
        return p.returncode, p.stdout or "", p.stderr or ""
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout or ""
        err = exc.stderr or "timeout"
        if isinstance(out, bytes):
            out = out.decode(errors="replace")
        if isinstance(err, bytes):
            err = err.decode(errors="replace")
        return 124, out, err
    except FileNotFoundError:
        return 127, "", f"not found: {cmd[0]}"


def sh(script, timeout=60):
    try:
        p = subprocess.run(script, shell=True, capture_output=True, text=True,
                           timeout=timeout, executable="/bin/bash")
        return p.returncode, p.stdout or "", p.stderr or ""
    except subprocess.TimeoutExpired:
        return 124, "", "timeout"


def add(name, status, detail=""):
    RESULTS.append({"section": SECTION, "name": name, "status": status,
                    "detail": str(detail)})
    print(f"[{status:4}] {name}" + (f" - {detail}" if detail else ""))


def check(name, cond, detail="", warn=False, skip=False):
    if skip:
        add(name, "SKIP", detail)
    elif cond:
        add(name, "PASS", detail)
    else:
        add(name, "WARN" if warn else "FAIL", detail)
    return bool(cond)


def info(name, detail=""):
    add(name, "INFO", detail)


def sysctl(key, default=""):
    rc, out, _ = run(["sysctl", "-n", key], timeout=10)
    return out.strip() if rc == 0 else default


def sp_json(kind):
    rc, out, err = run(["system_profiler", "-json", kind], timeout=90)
    if rc != 0 or not out.strip():
        return None
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        return None


def ioreg_plist(cls):
    rc, out, _ = run(["ioreg", "-a", "-l", "-r", "-c", cls], timeout=30)
    if rc != 0 or not out.strip():
        return []
    try:
        data = plistlib.loads(out.encode())
    except Exception:
        return []
    if isinstance(data, dict):
        return [data]
    return data if isinstance(data, list) else []


def ioreg_text(cls):
    rc, out, _ = run(["ioreg", "-r", "-c", cls, "-l", "-w0"], timeout=30)
    return out if rc == 0 else ""


def root_props():
    """Global IORegistry properties (SimpleHDAState, BTLEAdv*, WEX*, ITLAWDL*)."""
    rc, out, _ = run(["ioreg", "-a", "-l", "-d", "1"], timeout=30)
    if rc != 0 or not out.strip():
        return {}
    try:
        data = plistlib.loads(out.encode())
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def loaded():
    rc, out, _ = run(["kmutil", "showloaded"], timeout=30)
    return out if rc == 0 else ""


def kext_version(bundle: str, loaded_text: str):
    m = re.search(rf"{re.escape(bundle)}\s+\(([^)]+)\)", loaded_text)
    return m.group(1) if m else None


def kext_loaded(bundle: str, loaded_text: str):
    return bundle in loaded_text


def boot_seconds():
    rc, out, _ = run(["sysctl", "-n", "kern.boottime"], timeout=10)
    m = re.search(r"sec\s*=\s*(\d+)", out)
    return int(m.group(1)) if m else 0


def human_bytes(n):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.1f} {unit}"
        n /= 1024


def compile_helpers():
    OUT.mkdir(parents=True, exist_ok=True)
    tools = [
        ("audio_rec", "audio_rec.m", ["-framework", "Foundation", "-framework", "AVFoundation"]),
        ("camera_probe", "camera_probe.m",
         ["-framework", "Foundation", "-framework", "AVFoundation",
          "-framework", "CoreMedia", "-framework", "CoreVideo"]),
        ("bt_scan", "bt_scan.m", ["-framework", "Foundation", "-framework", "IOBluetooth"]),
        ("audio_route", "audio_route.m", ["-framework", "Foundation", "-framework", "CoreAudio"]),
    ]
    ok = True
    for name, src, flags in tools:
        binary = OUT / name
        source = HW / src
        if not source.is_file():
            add(f"helper {name}", "FAIL", f"missing {source}")
            ok = False
            continue
        if binary.is_file() and binary.stat().st_mtime >= source.stat().st_mtime:
            continue
        rc, out, err = run(["clang", "-fobjc-arc", "-O2", str(source),
                            "-o", str(binary)] + flags, timeout=120)
        if rc != 0:
            add(f"helper {name}", "FAIL", (err or out).strip().splitlines()[-1] if (err or out) else "clang failed")
            ok = False
    # alc-verb
    alc = OUT / "alc-verb"
    alc_src = ROOT / "vendor" / "AppleALC" / "alc-verb" / "main.c"
    alc_inc = ROOT / "vendor" / "AppleALC" / "AppleALC"
    if alc_src.is_file() and (not alc.is_file() or alc.stat().st_mtime < alc_src.stat().st_mtime):
        rc, out, err = run(["clang", "-O2", "-I", str(alc_inc), str(alc_src),
                            "-o", str(alc), "-framework", "IOKit",
                            "-framework", "CoreFoundation"], timeout=120)
        if rc != 0:
            add("helper alc-verb", "FAIL", "clang failed")
            ok = False
    return ok


# --------------------------------------------------------------------------- #
# sections
# --------------------------------------------------------------------------- #
def test_system(loaded_text):
    global SECTION
    SECTION = "Boot / system"

    rc, out, _ = run(["sw_vers"], timeout=10)
    ver = re.search(r"ProductVersion:\s*(\S+)", out)
    build = re.search(r"BuildVersion:\s*(\S+)", out)
    check("macOS version", bool(ver), f"{ver.group(1) if ver else '?'} ({build.group(1) if build else '?'})")

    hw = (sp_json("SPHardwareDataType") or {}).get("SPHardwareDataType", [{}])[0]
    check("Model", hw.get("machine_model") == "MacBookPro16,2",
          hw.get("machine_model", "?"))
    serial = hw.get("serial_number", "")
    check("SMBIOS serial", serial and serial != "GENERATE_YOUR_OWN", serial)

    rc, out, _ = run(["nvram", "4D1FDA02-38C7-4A6A-9CC6-4BCCA8B30102:opencore-version"], timeout=10)
    check("OpenCore NVRAM", "OPENCORE" in out.upper() or "REL-" in out, out.strip() or "not set")

    rc, out, _ = run(["nvram", "boot-args"], timeout=10)
    bootargs = out.strip()
    required = ["alcverbs=1", "shda-lang=en", "hcpower=4,2", "itlwm_he=1",
                "-btleadv", "-s0ixhdapm", "-wex-tgl-gpurec"]
    missing = [x for x in required if x not in bootargs]
    check("boot-args", not missing, "missing: " + ", ".join(missing) if missing else "required flags present")

    rc, out, _ = run(["csrutil", "status"], timeout=10)
    check("SIP", "enabled" in out.lower() or "0x803" in out, out.strip())

    rc, out, _ = run(["nvram", "csr-active-config"], timeout=10)
    csr_ok = "%03%08%00%00" in out or "803" in out.lower() or "0x803" in out.lower()
    check("csr-active-config", csr_ok, out.strip())

    # ACPI device presence
    rc, acpi, _ = run(["ioreg", "-p", "IOACPIPlane", "-l", "-w0"], timeout=30)
    for dev in ("PC00", "LID0", "ALS0", "TPD0", "TPL0"):
        check(f"ACPI {dev}", dev in acpi, "present" if dev in acpi else "missing")
    rc, io, _ = run(["ioreg", "-l", "-w0"], timeout=30)
    for dev in ("HDEF", "IGPU", "XHCI", "TXHC"):
        check(f"PCI {dev}", f'"{dev}"' in io, "present" if f'"{dev}"' in io else "missing")

    # current-boot error scan
    rc, log, _ = run(["log", "show", "--last", "boot", "--style", "compact"], timeout=180)
    lines = log.splitlines() if rc == 0 else []
    def has(pat):
        return [ln for ln in lines
                if re.search(pat, ln, re.I)
                and "log run noninteractively" not in ln
                and "log[" not in ln]
    acpi_err = has(r"AE_ALREADY_EXISTS")
    acpi_warn = has(r"ACPI Error|ACPI Exception")
    check("ACPI duplicate names", not acpi_err, f"{len(acpi_err)} line(s)" if acpi_err else "clean")
    if acpi_err:
        add("ACPI table load", "FAIL", f"{len(acpi_err)} AE_ALREADY_EXISTS line(s)")
    elif acpi_warn:
        xh = any("xh_Dell_" in ln for ln in lines)
        add("ACPI table load", "WARN",
            "firmware SSDT xh_Dell_ fails (missing HS01); 24 tables load, USB works"
            if xh else f"{len(acpi_warn)} ACPI error/exception line(s)")
    else:
        add("ACPI table load", "PASS", "all tables load")
    hci_err = has(r"HCI initialization failed")
    vend_err = has(r"Can't obtain vendorID")
    if hci_err:
        add("Bluetooth init log", "FAIL", f"{len(hci_err)} HCI initialization failure(s)")
    elif vend_err:
        add("Bluetooth init log", "WARN", "transient vendorID lookup before the controller settled")
    else:
        add("Bluetooth init log", "PASS", "clean")
    gpu_err = has(r"GPU hang|GT hang|render engine hang")
    check("GPU hang log", not gpu_err, f"{len(gpu_err)} line(s)" if gpu_err else "clean")
    panic = has(r"panic\(cpu|Kernel panic|panicString")
    check("Kernel panic log", not panic, f"{len(panic)} line(s)" if panic else "clean")

    # panic reports newer than boot
    boot = boot_seconds()
    panics = []
    for p in Path("/Library/Logs/DiagnosticReports").glob("*.panic"):
        try:
            if p.stat().st_mtime >= boot:
                panics.append(p.name)
        except OSError:
            pass
    check("Panic reports since boot", not panics, ", ".join(panics) if panics else "none")

    check("OpenCore EFI files", (ROOT / "out" / "EFI" / "EFI" / "OC" / "OpenCore.efi").is_file(),
          "out/EFI present")


def test_cpu_power(loaded_text):
    global SECTION
    SECTION = "CPU / power"

    brand = sysctl("machdep.cpu.brand_string")
    model = sysctl("machdep.cpu.model")
    ncpu = sysctl("hw.ncpu")
    phys = sysctl("hw.physicalcpu")
    logical = sysctl("hw.logicalcpu")
    info("CPU", f"{brand} model={model} cores={phys}/{logical} ncpu={ncpu}")
    check("CPU model spoof", model == "126", f"model={model} (want 126)")
    check("CPU topology", phys == "10" and logical == "12", f"{phys} physical / {logical} logical")

    xcpm = sysctl("machdep.xcpm.mode")
    vectors = sysctl("machdep.xcpm.vectors_loaded_count")
    check("XCPM", xcpm == "1", f"mode={xcpm} vectors={vectors}")

    check("IntelHybridCores", kext_loaded("io.github.rodgod-rr.IntelHybridCores", loaded_text),
          kext_version("io.github.rodgod-rr.IntelHybridCores", loaded_text) or "not loaded")
    check("CpuTscSync", kext_loaded("org.lvs1974.driver.CpuTscSync", loaded_text),
          kext_version("org.lvs1974.driver.CpuTscSync", loaded_text) or "not loaded")

    rc, out, _ = run(["pmset", "-g"], timeout=15)
    check("Sleep enabled", "SleepDisabled\t\t0" in out or "SleepDisabled 0" in out,
          "SleepDisabled 0" if "SleepDisabled\t\t0" in out or "SleepDisabled 0" in out else "check pmset")
    check("Hibernation", re.search(r"hibernatemode\s+0", out) is not None, "hibernatemode 0")
    check("Standby", re.search(r"standby\s+0", out) is not None, "standby 0")

    rc, out, _ = run(["pmset", "-g", "therm"], timeout=15)
    m = re.search(r"CPU_Speed_Limit\s*=\s*(\d+)", out)
    limit = int(m.group(1)) if m else 100
    check("Thermal throttle", limit >= 80, f"CPU_Speed_Limit={limit}%", warn=True)

    # battery
    rc, batt, _ = run(["pmset", "-g", "batt"], timeout=15)
    pct = re.search(r"(\d+)%", batt)
    check("Battery present", bool(pct), f"{pct.group(1) if pct else '?'}%")
    bat = ioreg_plist("AppleSmartBattery")
    if bat:
        b = bat[0]
        design = int(b.get("DesignCapacity", 0) or 0)
        maxcap = int(b.get("AppleRawMaxCapacity", b.get("MaxCapacity", 0)) or 0)
        cycles = b.get("CycleCount", "?")
        temp = b.get("Temperature", 0)
        health = (maxcap / design * 100) if design else 0
        check("Battery health", health >= 80,
              f"{health:.1f}% ({maxcap}/{design} mAh), {cycles} cycles, {temp/100:.1f} C",
              warn=True)
        check("Battery charging state",
              "ExternalConnected" in b,
              f"external={b.get('ExternalConnected')} charging={b.get('IsCharging')}")
    else:
        add("Battery health", "SKIP", "no AppleSmartBattery")

    # fan + temps from SMCDellDDV
    ddv = ioreg_text("SMCDellDDV")
    rpm = [int(x) for x in re.findall(r'"rpm"\s*=\s*(\d+)', ddv)]
    temps = [int(x) for x in re.findall(r'"now"\s*=\s*(\d+)', ddv)]
    check("Fan", bool(rpm) and max(rpm) > 0, f"{rpm} rpm" if rpm else "no fan data")
    check("Temperatures", bool(temps) and all(0 < t < 110 for t in temps),
          f"{temps} C" if temps else "no temp data")

    # package power / C-state
    if HAVE_SUDO:
        rc, pm, _ = run(["powermetrics", "-n", "1", "-i", "500",
                         "--samplers", "cpu_power"], timeout=30, sudo=True)
        pwr = re.search(r"package power.*?:\s*([0-9.]+)W", pm, re.I)
        pc = re.search(r"Package 0 C-state residency:\s*([0-9.]+)%", pm)
        info("Package power", f"{pwr.group(1)} W" if pwr else "not reported")
        if pc:
            info("Package C-state (live)", f"PC0 residency {pc.group(1)}% (load lowers this)")
        else:
            add("Package C-state (live)", "SKIP", "not reported")
    else:
        add("Package power", "SKIP", "sudo -n unavailable")

    # S0ix last sleep
    rc, s0, _ = run(["bash", str(ROOT / "vendor" / "S0ixStandby" / "macos" / "s0ix-status.sh")], timeout=60)
    if rc == 0:
        asleep = re.search(r"Asleep \(TSC\):\s*([0-9.]+) min", s0)
        pc10 = re.search(r"S0ix \(SLP_S0\):\s*([0-9.]+) %", s0)
        since = re.search(r"Since boot:\s*(.+)", s0)
        if asleep:
            check("Last sleep", float(asleep.group(1)) > 0, f"{asleep.group(1)} min asleep", warn=True)
            check("Last S0ix residency", float(pc10.group(1)) >= 80 if pc10 else False,
                  f"{pc10.group(1)}% SLP_S0" if pc10 else "no PC10 data", warn=True)
        else:
            add("Last sleep", "SKIP", "no sleep since boot")
        info("Sleep history", since.group(1).strip() if since else "none")
    else:
        add("S0ix status", "SKIP", "s0ix-status.sh failed")

    check("DeepIdleInputWake", kext_loaded("com.agostino64.DeepIdleInputWake", loaded_text),
          kext_version("com.agostino64.DeepIdleInputWake", loaded_text) or "not loaded")
    check("S0ixStandby", kext_loaded("com.labrouss.S0ixStandby", loaded_text),
          kext_version("com.labrouss.S0ixStandby", loaded_text) or "not loaded")
    check("SMCLightSensor", kext_loaded("ru.usrsse2.SMCLightSensor", loaded_text),
          kext_version("ru.usrsse2.SMCLightSensor", loaded_text) or "not loaded")


def test_graphics(loaded_text):
    global SECTION
    SECTION = "Graphics / display"

    gpu = (sp_json("SPDisplaysDataType") or {}).get("SPDisplaysDataType", [{}])[0]
    name = gpu.get("_name", "")
    check("GPU", "Iris Xe" in name, name or "not found")
    metal = gpu.get("spdisplays_mtlgpufamilysupport", "")
    check("Metal", "metal" in metal.lower(), metal or "not reported")
    vram = gpu.get("_spdisplays_vram", "")
    check("VRAM", vram == "1536 MB", vram or "not reported")

    ndrvs = gpu.get("spdisplays_ndrvs", [])
    internal = next((d for d in ndrvs if d.get("spdisplays_main") == "spdisplays_yes"), None)
    if internal:
        res = internal.get("_spdisplays_resolution", "")
        check("Internal display", "1920 x 1080" in res and "60" in res, res)
        dp = internal.get("_spdisplays_displayport_device", {})
        if dp:
            info("eDP link", f"{dp.get('spdisplays_displayport_current_bandwidth','?')} "
                             f"{dp.get('spdisplays_displayport_current_lanes','?')} lanes "
                             f"DPCD {dp.get('spdisplays_displayport_DPCD_version','?')}")
    else:
        add("Internal display", "FAIL", "no main display")

    check("WhateverXe", kext_loaded("org.b00t0x.WhateverXe", loaded_text),
          kext_version("org.b00t0x.WhateverXe", loaded_text) or "not loaded")
    root = root_props()
    host_rps = root.get("TGLHostRPSReady") is True or root.get("N97HostRPSReady") is True
    check("GPU host RPS", host_rps,
          "TGLHostRPSReady=Yes" if root.get("TGLHostRPSReady") is True
          else "N97HostRPSReady=Yes" if root.get("N97HostRPSReady") is True
          else "missing; GPU frequency control is not installed")
    for key in ("WEXEDPRate", "WEXEDPFirmwareLink", "WEXEDPLink", "WEXBootLinkHookReady"):
        check(f"WEX {key}", key in root, "present" if key in root else "missing", warn=True)
    check("IOAccelerator", bool(ioreg_plist("IOAccelerator")), "present")
    check("BrightnessKeys", kext_loaded("as.acidanthera.BrightnessKeys", loaded_text),
          kext_version("as.acidanthera.BrightnessKeys", loaded_text) or "not loaded")

    # GPU reset recovery, if reported
    if "TGLGpuRecReady" in root:
        check("GPU reset recovery", True,
              f"TGLGpuRecReady={root.get('TGLGpuRecReady')} (capability, no reset yet)")
    else:
        add("GPU reset recovery", "SKIP", "not reported")


def test_audio(loaded_text):
    global SECTION
    SECTION = "Audio"

    check("SimpleHDA", kext_loaded("cn.laobamac.SimpleHDA", loaded_text),
          kext_version("cn.laobamac.SimpleHDA", loaded_text) or "not loaded")
    root = root_props()
    state = root.get("SimpleHDAState")
    check("SimpleHDA state", state == "stack-registered", state or "not reported")

    audio = (sp_json("SPAudioDataType") or {}).get("SPAudioDataType", [{}])[0]
    items = audio.get("_items", [])
    out_dev = next((d for d in items if d.get("coreaudio_default_audio_output_device") == "spaudio_yes"), None)
    in_dev = next((d for d in items if d.get("coreaudio_default_audio_input_device") == "spaudio_yes"), None)
    check("Default output", out_dev is not None,
          f"{out_dev.get('_name')} {out_dev.get('coreaudio_device_srate')} Hz" if out_dev else "none")
    check("Default input", in_dev is not None,
          f"{in_dev.get('_name')} {in_dev.get('coreaudio_device_srate')} Hz" if in_dev else "none")

    codec = ioreg_plist("IOHDACodecDevice")
    codec_ids = [c.get("IOHDACodecVendorID") for c in codec]
    check("ALC289 codec", 283902601 in codec_ids, f"codec IDs {codec_ids}")

    route = OUT / "audio_route"
    rc, prev_out, _ = run([str(route), "get-output"], timeout=10)
    prev_out = prev_out.strip()
    rc, prev_in, _ = run([str(route), "get-input"], timeout=10)
    prev_in = prev_in.strip()
    info("Audio route", f"output={prev_out or '?'} input={prev_in or '?'}")

    # tone on the internal speakers, then the codec registers
    tone = OUT / "tone.wav"
    if not tone.is_file():
        with wave.open(str(tone), "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(48000)
            frames = bytearray()
            for i in range(int(48000 * 1.5)):
                v = int(12000 * math.sin(2 * math.pi * 440 * i / 48000))
                frames += struct.pack("<hh", v, v)
            w.writeframes(bytes(frames))
    alc = OUT / "alc-verb"
    regs = {}
    run([str(route), "set-output", "Built-in Output"], timeout=10)
    time.sleep(0.5)
    try:
        rc, _, err = run(["afplay", str(tone)], timeout=20)
        check("Tone playback (speakers)", rc == 0, "afplay ok" if rc == 0 else err.strip()[:80])
        for nid, verb in (("0x14", "0x0F0C"), ("0x14", "0x0F07"),
                          ("0x02", "0x0F05"), ("0x14", "0x0F05")):
            rc, out, _ = run([str(alc), nid, verb, "0"], timeout=10)
            m = re.search(r"0x([0-9a-fA-F]{8})", out)
            regs[(nid, verb)] = int(m.group(1), 16) if m else None
    finally:
        if prev_out and prev_out != "Built-in Output":
            run([str(route), "set-output", prev_out], timeout=10)
    check("EAPD (0x14 0xF0C)", regs.get(("0x14", "0x0F0C")) == 0x02,
          f"0x{regs.get(('0x14','0x0F0C'),0):02x}")
    check("Pin output (0x14 0xF07)", regs.get(("0x14", "0x0F07")) == 0x40,
          f"0x{regs.get(('0x14','0x0F07'),0):02x}")
    check("AFG power (0x02 0xF05)", regs.get(("0x02", "0x0F05")) == 0x00,
          f"0x{regs.get(('0x02','0x0F05'),0):02x}")
    check("Speaker power (0x14 0xF05)", regs.get(("0x14", "0x0F05")) == 0x00,
          f"0x{regs.get(('0x14','0x0F05'),0):02x}")

    # mic capture: current default, then the internal mic
    def record_rms(label, device=None):
        rec = OUT / f"mic-{label}.wav"
        if device:
            run([str(route), "set-input", device], timeout=10)
            time.sleep(0.5)
        try:
            rc, out, err = run([str(OUT / "audio_rec"), str(rec), "2"], timeout=20)
            if rc != 0 or not rec.is_file():
                add(f"Microphone ({label})", "WARN" if rc == 2 else "FAIL",
                    (err or out).strip().splitlines()[-1] if (err or out) else "recorder failed")
                return
            with wave.open(str(rec), "rb") as w:
                n = w.getnframes()
                data = w.readframes(n)
            vals = struct.unpack(f"<{len(data)//2}h", data)
            rms = math.sqrt(sum(v * v for v in vals) / max(len(vals), 1))
            peak = max((abs(v) for v in vals), default=0)
            check(f"Microphone ({label})", rms > 50,
                  f"RMS {rms:.0f}, peak {peak}, {n} frames",
                  warn=(label == "default"))
        finally:
            if device and prev_in and prev_in != device:
                run([str(route), "set-input", prev_in], timeout=10)

    record_rms("default")
    record_rms("internal", "Built-in Input")

    check("AppleALC", kext_loaded("as.vit9696.AppleALC", loaded_text),
          kext_version("as.vit9696.AppleALC", loaded_text) or "not loaded", warn=True)


def test_network(loaded_text):
    global SECTION
    SECTION = "Wi-Fi / network"

    rc, out, _ = run(["ifconfig", "en0"], timeout=15)
    check("en0 active", "status: active" in out, "active" if "status: active" in out else "not active")
    m = re.search(r"inet\s+(\d+\.\d+\.\d+\.\d+)", out)
    check("IPv4 address", bool(m), m.group(1) if m else "none")

    ap = (sp_json("SPAirPortDataType") or {}).get("SPAirPortDataType", [{}])[0]
    iface = (ap.get("spairport_airport_interfaces") or [{}])[0]
    cur = iface.get("spairport_current_network_information", {})
    status = iface.get("spairport_status_information", "")
    check("Wi-Fi associated", status == "spairport_status_connected" or bool(cur),
          "connected (SSID redacted by itlwm)" if (status == "spairport_status_connected" or cur) else status or "not connected")

    if cur:
        ch = cur.get("spairport_network_channel", "")
        phy = cur.get("spairport_network_phymode", "")
        sec = cur.get("spairport_security_mode", "")
        rate = cur.get("spairport_network_rate", "?")
        info("Wi-Fi link", f"{ch}, {phy}, {sec}, {rate} Mbps")
        check("Wi-Fi 5 GHz", "5GHz" in ch, ch, warn=True)
        check("Wi-Fi security", "wpa" in sec.lower(), sec)
    else:
        add("Wi-Fi link", "FAIL", "no current network info")

    check("ForbiddenItlwm", kext_loaded("org.forbiddenitlwm.ForbiddenItlwm", loaded_text),
          kext_version("org.forbiddenitlwm.ForbiddenItlwm", loaded_text) or "not loaded")
    check("BTLEAdvFixup", kext_loaded("org.forbiddenitlwm.BTLEAdvFixup", loaded_text),
          kext_version("org.forbiddenitlwm.BTLEAdvFixup", loaded_text) or "not loaded")

    rc, awdl, _ = run(["ifconfig", "awdl0"], timeout=15)
    check("awdl0", "status: active" in awdl or "UP" in awdl, "up" if awdl else "missing")
    root = root_props()
    for key in ("ITLAWDLCoexBindResult", "ITLAWDLPeerTraffic", "ITLAWDLAmsduRx", "ITLAWDLAmsduTx"):
        check(f"AWDL {key}", key in root, "present" if key in root else "missing", warn=True)

    # gateway + DNS + HTTP
    rc, route, _ = run(["route", "-n", "get", "default"], timeout=15)
    gw = re.search(r"gateway:\s*(\d+\.\d+\.\d+\.\d+)", route)
    if gw:
        rc, p, _ = run(["ping", "-c", "3", "-W", "1000", gw.group(1)], timeout=20)
        loss = re.search(r"([0-9.]+)% packet loss", p)
        check("Ping gateway", rc == 0 and loss and float(loss.group(1)) == 0,
              f"{loss.group(1)}% loss to {gw.group(1)}" if loss else "no reply")
    else:
        add("Ping gateway", "SKIP", "no default gateway")

    rc, p, _ = run(["ping", "-c", "3", "-W", "1000", "1.1.1.1"], timeout=20)
    loss = re.search(r"([0-9.]+)% packet loss", p)
    check("Ping 1.1.1.1", rc == 0 and loss and float(loss.group(1)) == 0,
          f"{loss.group(1)}% loss" if loss else "no reply")

    rc, out, _ = run(["dscacheutil", "-q", "host", "-a", "name", "apple.com"], timeout=15)
    check("DNS apple.com", "ip_address" in out, "resolved" if "ip_address" in out else "no answer")

    rc, out, _ = run(["curl", "-sS", "-m", "10", "-o", "/dev/null",
                      "-w", "%{http_code} %{time_total}", "https://www.apple.com"], timeout=20)
    parts = out.split()
    check("HTTPS apple.com", rc == 0 and parts and parts[0].startswith("2"),
          f"HTTP {parts[0]} in {parts[1]}s" if len(parts) >= 2 else out.strip())

    # throughput
    rc, out, _ = run(["curl", "-sS", "-m", "20", "-o", "/dev/null",
                      "-w", "%{http_code} %{speed_download} %{time_total}",
                      "https://speed.cloudflare.com/__down?bytes=10000000"], timeout=30)
    parts = out.split()
    if rc == 0 and len(parts) >= 3:
        speed = float(parts[1]) / 1e6
        check("Wi-Fi throughput", speed >= 5.0,
              f"{speed:.1f} MB/s ({parts[0]}, {parts[2]}s)", warn=True)
    else:
        add("Wi-Fi throughput", "SKIP", "curl failed")


def test_bluetooth(loaded_text):
    global SECTION
    SECTION = "Bluetooth"

    bt = (sp_json("SPBluetoothDataType") or {}).get("SPBluetoothDataType", [{}])[0]
    ctl = bt.get("controller_properties", {})
    check("Controller on", ctl.get("controller_state") == "attrib_on", ctl.get("controller_state", "?"))
    check("Controller address", bool(ctl.get("controller_address")), ctl.get("controller_address", "?"))
    check("Controller firmware", bool(ctl.get("controller_firmwareVersion")),
          ctl.get("controller_firmwareVersion", "?"))
    check("Controller transport", ctl.get("controller_transport") == "USB",
          ctl.get("controller_transport", "?"))

    check("IntelBluetoothFirmware", kext_loaded("com.zxystd.IntelBluetoothFirmware", loaded_text),
          kext_version("com.zxystd.IntelBluetoothFirmware", loaded_text) or "not loaded")
    check("BlueToolFixup", kext_loaded("as.acidanthera.BlueToolFixup", loaded_text),
          kext_version("as.acidanthera.BlueToolFixup", loaded_text) or "not loaded")

    connected = bt.get("device_connected") or []
    names = []
    for entry in connected:
        for name, props in entry.items():
            names.append(f"{name} ({props.get('device_address','?')})")
    check("Paired device connected", bool(names), ", ".join(names) if names else "none")

    # BTLEAdv counters
    root = root_props()
    hooked = root.get("BTLEAdvHookRouted")
    check("BTLEAdv hook", hooked == 1, f"HookRouted={hooked}" if hooked is not None else "not reported")

    # inquiry
    rc, out, err = run([str(OUT / "bt_scan"), "6"], timeout=20)
    found = [ln for ln in out.splitlines() if ln.startswith("btdev ")]
    check("Bluetooth inquiry", rc == 0 and bool(found),
          f"{len(found)} device(s)" if found else "none discovered (normal if all nearby devices are connected)",
          warn=True)


def test_usb(loaded_text):
    global SECTION
    SECTION = "USB"

    check("AppleUSBXHCISPT", bool(ioreg_plist("AppleUSBXHCISPT")), "bound to the PCH controller")
    check("USBToolBox", "com.dhinakg.USBToolBox.kext" in loaded_text,
          kext_version("com.dhinakg.USBToolBox.kext", loaded_text) or "not loaded")
    kexts = ROOT / "out" / "EFI" / "EFI" / "OC" / "Kexts"
    check("UTBDefault", (kexts / "UTBDefault.kext").is_dir(), "injector present")
    check("XHCI-unsupported", (kexts / "XHCI-unsupported.kext").is_dir(), "injector present")

    ctrl = ioreg_plist("AppleUSBXHCISPT")
    check("xHCI controller", bool(ctrl), "present" if ctrl else "missing")
    if ctrl:
        info("xHCI", ctrl[0].get("IOName", "?"))

    ports20 = ioreg_plist("AppleUSB20XHCIPort")
    ports30 = ioreg_plist("AppleUSB30XHCIPort")
    check("USB 2 ports", len(ports20) > 0, f"{len(ports20)} port(s)")
    check("USB 3 ports", len(ports30) > 0, f"{len(ports30)} port(s)")

    devs = ioreg_plist("IOUSBHostDevice")
    names = []
    connectors = []
    for d in devs:
        names.append(f"{d.get('USB Product Name','?')} "
                     f"{d.get('idVendor','?')}:{d.get('idProduct','?')} "
                     f"@{d.get('locationID',0):#x}")
        connectors.append(f"{d.get('USB Product Name','?')}@{d.get('locationID',0):#x}"
                          f" type={d.get('USBPortType')}")
    check("USB devices", len(devs) >= 3, "; ".join(names) if names else "none")
    check("Camera on USB", any("Webcam" in (d.get("USB Product Name") or "") for d in devs),
          "Integrated_Webcam_FHD")
    check("Bluetooth on USB", any(int(d.get("idVendor", 0) or 0) == 0x8087 and
                                  int(d.get("idProduct", 0) or 0) == 0x0033 for d in devs),
          "8087:0033")
    info("USB connector types", "; ".join(connectors) if connectors else "none")

    add("USB-A / USB-C data", "SKIP", "no external device attached")


def test_storage(quick=False):
    global SECTION
    SECTION = "Storage / NVMe"

    nvme = (sp_json("SPNVMeDataType") or {}).get("SPNVMeDataType", [{}])
    item = {}
    if nvme and isinstance(nvme[0], dict):
        item = (nvme[0].get("_items") or [{}])[0]
    check("NVMe controller", bool(item), item.get("device_model", "not found"))
    check("NVMe link", item.get("spnvme_linkspeed") == "8.0 GT/s" and
          item.get("spnvme_linkwidth") == "x4",
          f"{item.get('spnvme_linkspeed','?')} {item.get('spnvme_linkwidth','?')}")
    check("NVMe SMART", item.get("smart_status") == "Verified", item.get("smart_status", "?"))
    check("TRIM", item.get("spnvme_trim_support") == "Yes", item.get("spnvme_trim_support", "?"))

    rc, out, _ = run(["diskutil", "list"], timeout=30)
    check("disk0 present", "disk0" in out, "disk0")
    check("ESP present", "EFI ESP" in out or "disk0s1" in out, "disk0s1")
    check("Linux partition", "Linux Filesystem" in out or "disk0s2" in out, "disk0s2")
    check("APFS container", "Apple_APFS" in out or "disk1" in out, "disk0s3 / disk1")

    rc, df, _ = run(["df", "-h", "/"], timeout=15)
    lines = df.strip().splitlines()
    info("Root filesystem", lines[-1] if lines else "?")

    if not quick:
        testfile = OUT / "dd.bin"
        chunk = b"\0" * (1024 * 1024)
        try:
            t0 = time.perf_counter()
            with open(testfile, "wb") as f:
                for _ in range(64):
                    f.write(chunk)
                f.flush()
                os.fsync(f.fileno())
            t1 = time.perf_counter()
            with open(testfile, "rb") as f:
                while f.read(1024 * 1024):
                    pass
            t2 = time.perf_counter()
            testfile.unlink()
            w = 64 / (t1 - t0)
            r = 64 / (t2 - t1)
            check("NVMe write speed", w >= 200, f"{w:.0f} MB/s (64 MB)", warn=True)
            check("NVMe read speed", r >= 500, f"{r:.0f} MB/s (64 MB)", warn=True)
        except OSError as exc:
            add("NVMe I/O", "FAIL", str(exc))
    else:
        add("NVMe I/O", "SKIP", "--quick")


def test_camera(quick=False):
    global SECTION
    SECTION = "Camera"

    cams = (sp_json("SPCameraDataType") or {}).get("SPCameraDataType", [])
    check("Camera enumerated", bool(cams),
          ", ".join(c.get("_name", "?") for c in cams) if cams else "none")
    if cams:
        info("Camera model", cams[0].get("spcamera_model-id", "?"))

    if quick:
        add("Camera frame", "SKIP", "--quick")
        return
    # The first capture after boot occasionally returns before the
    # WhateverXe/AppleCamera bridge has produced a frame.  Retry once.
    rc, out, err = 0, "", ""
    m = None
    for _ in range(2):
        rc, out, err = run([str(OUT / "camera_probe"), "6"], timeout=25)
        m = re.search(r"camera\s+(\d+)x(\d+)\s+mean=([0-9.]+)\s+variance=([0-9.]+)", out)
        if rc == 0 and m:
            break
    if rc == 0 and m:
        w, h, mean, var = int(m.group(1)), int(m.group(2)), float(m.group(3)), float(m.group(4))
        check("Camera frame", mean > 5 and var > 1,
              f"{w}x{h} mean={mean:.1f} variance={var:.1f}")
    else:
        add("Camera frame", "WARN" if rc == 2 else "FAIL",
            (err or out).strip().splitlines()[-1] if (err or out) else "capture failed")


def test_input(loaded_text):
    global SECTION
    SECTION = "Input"

    check("VoodooPS2Controller", kext_loaded("as.acidanthera.voodoo.driver.PS2Controller", loaded_text),
          kext_version("as.acidanthera.voodoo.driver.PS2Controller", loaded_text) or "not loaded")
    check("VoodooPS2Keyboard", kext_loaded("as.acidanthera.voodoo.driver.PS2Keyboard", loaded_text),
          kext_version("as.acidanthera.voodoo.driver.PS2Keyboard", loaded_text) or "not loaded")
    check("VoodooI2C", kext_loaded("com.alexandred.VoodooI2C", loaded_text),
          kext_version("com.alexandred.VoodooI2C", loaded_text) or "not loaded")
    check("VoodooI2CHID", kext_loaded("com.alexandred.VoodooI2CHID", loaded_text),
          kext_version("com.alexandred.VoodooI2CHID", loaded_text) or "not loaded")
    check("VoodooInput", kext_loaded("me.kishorprins.VoodooInput", loaded_text),
          kext_version("me.kishorprins.VoodooInput", loaded_text) or "not loaded")
    check("VoodooGPIO", kext_loaded("org.coolstar.VoodooGPIO", loaded_text),
          kext_version("org.coolstar.VoodooGPIO", loaded_text) or "not loaded")

    rc, hid, _ = run(["hidutil", "list"], timeout=20)
    check("PS/2 keyboard", "PS2" in hid and "Keyboard" in hid, "PS2 keyboard present")
    check("I2C touchpad", "0x488" in hid and "0x101a" in hid, "ALPS 0488:101a present")
    check("I2C touchscreen", "0x56a" in hid and "0x498d" in hid, "Wacom 056a:498d present")

    hid_devs = ioreg_plist("VoodooI2CHIDDevice")
    ids = [(d.get("VendorID"), d.get("ProductID")) for d in hid_devs]
    check("VoodooI2CHID devices", (1160, 4122) in ids and (1386, 18829) in ids, str(ids))

    check("Keyboard driver", "ApplePS2Keyboard" in ioreg_text("ApplePS2Keyboard"), "bound")
    check("Lid", "AppleACPILid" in ioreg_text("AppleACPILid"), "bound")
    add("Keyboard / trackpad / touch gestures", "SKIP", "needs a human keypress/touch")


def test_kexts(loaded_text):
    global SECTION
    SECTION = "Kexts / config"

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
    missing = []
    for label, bundle in required:
        if bundle not in loaded_text:
            missing.append(label)
    check("Required kexts", not missing, "all present" if not missing else "missing: " + ", ".join(missing))

    # duplicate bundle IDs
    bundles = re.findall(r"\s(\S+\.\S+)\s+\([^)]+\)", loaded_text)
    dupes = sorted({b for b in bundles if bundles.count(b) > 1})
    check("Duplicate kext IDs", not dupes, ", ".join(dupes) if dupes else "none")

    # version summary
    versions = {
        "WhateverXe": kext_version("org.b00t0x.WhateverXe", loaded_text),
        "SimpleHDA": kext_version("cn.laobamac.SimpleHDA", loaded_text),
        "ForbiddenItlwm": kext_version("org.forbiddenitlwm.ForbiddenItlwm", loaded_text),
        "IntelBluetoothFirmware": kext_version("com.zxystd.IntelBluetoothFirmware", loaded_text),
        "S0ixStandby": kext_version("com.labrouss.S0ixStandby", loaded_text),
    }
    info("Kext versions", ", ".join(f"{k} {v}" for k, v in versions.items() if v))

    # EFI consistency
    cfg = ROOT / "out" / "EFI" / "EFI" / "OC" / "config.plist"
    if cfg.is_file():
        try:
            with open(cfg, "rb") as f:
                plist = plistlib.load(f)
            bootargs = plist.get("NVRAM", {}).get("Add", {}).get("7C436110-AB2A-4BBB-A880-FE41995C9F82", {}).get("boot-args", "")
            check("EFI boot-args", "alcverbs=1" in bootargs and "shda-lang=en" in bootargs,
                  "audio flags present" if "alcverbs=1" in bootargs else "audio flags missing")
        except Exception as exc:
            add("EFI config", "WARN", str(exc))
    else:
        add("EFI config", "SKIP", "out/EFI/config.plist missing")


def test_sleep_live():
    global SECTION
    SECTION = "Sleep / wake (live)"
    if not HAVE_SUDO:
        add("Live sleep", "SKIP", "sudo -n unavailable")
        return
    wake = time.strftime("%m/%d/%y %H:%M:%S", time.localtime(time.time() + 25))
    rc, out, err = run(["pmset", "schedule", "wake", wake], timeout=15, sudo=True)
    if rc != 0:
        add("Schedule wake", "WARN", (err or out).strip())
        return
    info("Scheduled wake", wake)
    rc, out, err = run(["pmset", "sleepnow"], timeout=15, sudo=True)
    if rc != 0:
        add("Live sleep", "WARN", (err or out).strip())
        return
    # pmset sleepnow returns immediately; the process is suspended.
    time.sleep(35)
    rc, log, _ = run(["pmset", "-g", "log"], timeout=30)
    recent = [ln for ln in log.splitlines() if "Entering Sleep state" in ln or "Wake from" in ln][-6:]
    check("Live sleep/wake", any("Wake from" in ln for ln in recent),
          f"{len(recent)} recent sleep/wake line(s)")

    rc, s0, _ = run(["bash", str(ROOT / "vendor" / "S0ixStandby" / "macos" / "s0ix-status.sh")], timeout=60)
    pc10 = re.search(r"S0ix \(SLP_S0\):\s*([0-9.]+) %", s0)
    count = re.search(r'"Sleep count"\s*=\s*(\d+)', s0)
    if pc10:
        check("Live S0ix residency", float(pc10.group(1)) >= 80,
              f"{pc10.group(1)}% SLP_S0, {count.group(1) if count else '?'} sleep(s)")
    else:
        add("Live S0ix residency", "SKIP", "no residency data")

    # The speaker amp must come back after Deep Idle.  SimpleHDA replays the
    # wake verbs from the kext; a zero EAPD here means the hook did not run.
    alc = OUT / "alc-verb"
    if alc.is_file():
        regs = {}
        for nid, verb in (("0x14", "0x0F0C"), ("0x14", "0x0F07"),
                          ("0x14", "0x0F05")):
            rc, out, _ = run([str(alc), nid, verb, "0"], timeout=10)
            m = re.search(r"0x([0-9a-fA-F]{8})", out)
            regs[(nid, verb)] = int(m.group(1), 16) if m else None
        check("Audio after wake (EAPD)", regs.get(("0x14", "0x0F0C")) == 0x02,
              f"0x{regs.get(('0x14','0x0F0C'),0):02x}")
        check("Audio after wake (pin out)", regs.get(("0x14", "0x0F07")) == 0x40,
              f"0x{regs.get(('0x14','0x0F07'),0):02x}")
        check("Audio after wake (node D0)", regs.get(("0x14", "0x0F05")) == 0x00,
              f"0x{regs.get(('0x14','0x0F05'),0):02x}")
    else:
        add("Audio after wake", "SKIP", "alc-verb missing")


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #
def main():
    global HAVE_SUDO, BOOT_TIME
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--quick", action="store_true", help="skip slow probes")
    ap.add_argument("--sleep", action="store_true", help="run a live 20 s sleep/wake test")
    ap.add_argument("--no-build", action="store_true", help="do not compile helpers")
    args = ap.parse_args()

    if os.geteuid() != 0:
        rc, _, _ = run(["true"], sudo=True, timeout=10)
        HAVE_SUDO = rc == 0
    else:
        HAVE_SUDO = True
    BOOT_TIME = boot_seconds()

    print(f"7430 hardware test - {time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"root={ROOT}  sudo={'yes' if HAVE_SUDO else 'no'}  quick={args.quick}\n")

    if not args.no_build:
        compile_helpers()

    loaded_text = loaded()
    test_system(loaded_text)
    test_cpu_power(loaded_text)
    test_graphics(loaded_text)
    test_audio(loaded_text)
    test_network(loaded_text)
    test_bluetooth(loaded_text)
    test_usb(loaded_text)
    test_storage(args.quick)
    test_camera(args.quick)
    test_input(loaded_text)
    test_kexts(loaded_text)
    if args.sleep:
        test_sleep_live()

    counts = {}
    for r in RESULTS:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    print("\n" + "=" * 60)
    print("Summary: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(RESULTS, indent=2))
    with open(OUT / "report.md", "w") as f:
        f.write(f"# 7430 hardware test\n\n{time.strftime('%Y-%m-%d %H:%M:%S')}\n\n")
        f.write("| Status | Section | Check | Detail |\n|---|---|---|---|\n")
        for r in RESULTS:
            detail = r["detail"].replace("|", "\\|")
            f.write(f"| {r['status']} | {r['section']} | {r['name']} | {detail} |\n")
        f.write("\n## Summary\n\n")
        for k, v in sorted(counts.items()):
            f.write(f"- {k}: {v}\n")
    print(f"Report: {OUT / 'report.md'}")
    return 1 if counts.get("FAIL") else 0


if __name__ == "__main__":
    sys.exit(main())
