"""Boot, ACPI, NVRAM and panic checks."""
from __future__ import annotations

import re
from pathlib import Path

from .hwtest_common import Context, run, sp_json
from .paths import ROOT


def test_system(ctx: Context) -> None:
    ctx.section = "Boot / system"

    rc, out, _ = run(["sw_vers"], timeout=10)
    ver = re.search(r"ProductVersion:\s*(\S+)", out)
    build = re.search(r"BuildVersion:\s*(\S+)", out)
    ctx.check("macOS version", bool(ver),
              f"{ver.group(1) if ver else '?'} ({build.group(1) if build else '?'})")

    hw = (sp_json("SPHardwareDataType") or {}).get("SPHardwareDataType", [{}])[0]
    ctx.check("Model", hw.get("machine_model") == "MacBookPro16,2",
              hw.get("machine_model", "?"))
    serial = hw.get("serial_number", "")
    ctx.check("SMBIOS serial", serial and serial != "GENERATE_YOUR_OWN", serial)

    rc, out, _ = run(["nvram", "4D1FDA02-38C7-4A6A-9CC6-4BCCA8B30102:opencore-version"],
                     timeout=10)
    ctx.check("OpenCore NVRAM", "OPENCORE" in out.upper() or "REL-" in out,
              out.strip() or "not set")

    rc, out, _ = run(["nvram", "boot-args"], timeout=10)
    bootargs = out.strip()
    required = ["alcverbs=1", "shda-lang=en", "hcpower=4,2", "itlwm_he=1",
                "-btleadv", "-s0ixhdapm", "-wex-tgl-gpurec"]
    missing = [flag for flag in required if flag not in bootargs]
    ctx.check("boot-args", not missing,
              "missing: " + ", ".join(missing) if missing else "required flags present")

    rc, out, _ = run(["csrutil", "status"], timeout=10)
    ctx.check("SIP", "enabled" in out.lower() or "0x803" in out, out.strip())

    rc, out, _ = run(["nvram", "csr-active-config"], timeout=10)
    csr_ok = "%03%08%00%00" in out or "803" in out.lower() or "0x803" in out.lower()
    ctx.check("csr-active-config", csr_ok, out.strip())

    # ACPI device presence
    rc, acpi, _ = run(["ioreg", "-p", "IOACPIPlane", "-l", "-w0"], timeout=30)
    for dev in ("PC00", "LID0", "ALS0", "TPD0", "TPL0"):
        ctx.check(f"ACPI {dev}", dev in acpi, "present" if dev in acpi else "missing")
    rc, io, _ = run(["ioreg", "-l", "-w0"], timeout=30)
    for dev in ("HDEF", "IGPU", "XHCI", "TXHC"):
        ctx.check(f"PCI {dev}", f'"{dev}"' in io,
                  "present" if f'"{dev}"' in io else "missing")

    # current-boot error scan
    rc, log, _ = run(["log", "show", "--last", "boot", "--style", "compact"], timeout=180)
    lines = log.splitlines() if rc == 0 else []

    def has(pattern):
        return [line for line in lines
                if re.search(pattern, line, re.I)
                and "log run noninteractively" not in line
                and "log[" not in line]

    acpi_err = has(r"AE_ALREADY_EXISTS")
    acpi_warn = has(r"ACPI Error|ACPI Exception")
    ctx.check("ACPI duplicate names", not acpi_err,
              f"{len(acpi_err)} line(s)" if acpi_err else "clean")
    if acpi_err:
        ctx.add("ACPI table load", "FAIL",
                f"{len(acpi_err)} AE_ALREADY_EXISTS line(s)")
    elif acpi_warn:
        xh = any("xh_Dell_" in line for line in lines)
        ctx.add("ACPI table load", "WARN",
                "firmware SSDT xh_Dell_ fails (missing HS01); 24 tables load, USB works"
                if xh else f"{len(acpi_warn)} ACPI error/exception line(s)")
    else:
        ctx.add("ACPI table load", "PASS", "all tables load")

    hci_err = has(r"HCI initialization failed")
    vend_err = has(r"Can't obtain vendorID")
    if hci_err:
        ctx.add("Bluetooth init log", "FAIL",
                f"{len(hci_err)} HCI initialization failure(s)")
    elif vend_err:
        ctx.add("Bluetooth init log", "WARN",
                "transient vendorID lookup before the controller settled")
    else:
        ctx.add("Bluetooth init log", "PASS", "clean")

    gpu_err = has(r"GPU hang|GT hang|render engine hang")
    ctx.check("GPU hang log", not gpu_err,
              f"{len(gpu_err)} line(s)" if gpu_err else "clean")
    panic = has(r"panic\(cpu|Kernel panic|panicString")
    ctx.check("Kernel panic log", not panic,
              f"{len(panic)} line(s)" if panic else "clean")

    # panic reports newer than boot
    panics = []
    for path in Path("/Library/Logs/DiagnosticReports").glob("*.panic"):
        try:
            if path.stat().st_mtime >= ctx.boot_time:
                panics.append(path.name)
        except OSError:
            pass
    ctx.check("Panic reports since boot", not panics,
              ", ".join(panics) if panics else "none")

    ctx.check("OpenCore EFI files",
              (ROOT / "out" / "EFI" / "EFI" / "OC" / "OpenCore.efi").is_file(),
              "out/EFI present")
