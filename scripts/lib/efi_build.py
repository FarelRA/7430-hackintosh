"""CLI orchestration for scripts/04-make-efi.py."""
from __future__ import annotations

import argparse
import os
import plistlib
import shutil
import sys
from pathlib import Path

from . import usbmap
from .efi_config import apply_config, read_smbios_file, sha256
from .efi_constants import (
    ACPI_ORDER,
    AUDIO_CHIME,
    DEFAULT_OUT,
    DEFAULT_SMBIOS,
    DRIVERS,
    RELEASES,
    TEMPLATE,
    TOOLS,
)
from .efi_kexts import collect_kexts
from .paths import ROOT


def main(description: str) -> int:
    ap = argparse.ArgumentParser(description=description)
    ap.add_argument("--serial", help="SystemSerialNumber")
    ap.add_argument("--mlb", help="MLB")
    ap.add_argument("--uuid", help="SystemUUID")
    ap.add_argument("--rom", help="ROM as 12 hex digits")
    ap.add_argument("--smbios-file",
                    help="KEY=VALUE file (default: local/smbios.env if present)")
    ap.add_argument("--out", default=str(DEFAULT_OUT), help="EFI output root")
    ap.add_argument("--no-utbmap", action="store_true",
                    help="use the existing UTBMap.kext instead of regenerating it")
    args = ap.parse_args()

    smbios_path: Path | None = None
    if args.smbios_file:
        smbios_path = Path(args.smbios_file)
        if not smbios_path.is_file():
            print(f"error: SMBIOS file not found: {smbios_path}", file=sys.stderr)
            return 1
    elif DEFAULT_SMBIOS.is_file():
        smbios_path = DEFAULT_SMBIOS

    file_values = read_smbios_file(smbios_path) if smbios_path else {}

    def resolve(cli: str | None, key: str, default: str) -> str:
        if cli:
            return cli
        if file_values.get(key):
            return file_values[key]
        return os.environ.get(key, default)

    serial = resolve(args.serial, "SMBIOS_SERIAL", "GENERATE_YOUR_OWN")
    mlb = resolve(args.mlb, "SMBIOS_MLB", "GENERATE_YOUR_OWN")
    uuid = resolve(args.uuid, "SMBIOS_UUID", "00000000-0000-0000-0000-000000000000")
    rom = resolve(args.rom, "SMBIOS_ROM", "001122334455")

    try:
        rom_bytes = bytes.fromhex(rom)
    except ValueError:
        print(f"error: ROM must be hex, got {rom!r}", file=sys.stderr)
        return 1
    if len(rom_bytes) != 6:
        print(f"error: ROM must be 6 bytes (12 hex digits), got {rom!r}", file=sys.stderr)
        return 1

    oc_base = RELEASES / "opencore" / "payload" / "X64" / "EFI"
    if not oc_base.is_dir():
        print("OpenCore release missing; run ./scripts/01-fetch-deps.py", file=sys.stderr)
        return 1

    out_dir = Path(args.out).resolve()
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    build_root = out_dir.parent / f"{out_dir.name}.tmp"
    shutil.rmtree(build_root, ignore_errors=True)
    build_root.mkdir()
    efi = build_root / "EFI"

    try:
        if not args.no_utbmap:
            print("[04] UTBMap")
            try:
                spec = usbmap.load_spec(usbmap.SPEC)
                usbmap.build(spec, ROOT / "out" / "kexts" / "UTBMap.kext" / "Contents")
            except (OSError, ValueError) as exc:
                print(f"error: UTBMap build failed: {exc}", file=sys.stderr)
                return 1

        print("[04] OpenCore base")
        shutil.copytree(oc_base / "BOOT", efi / "BOOT")
        shutil.copytree(oc_base / "OC", efi / "OC")
        for sub in ("ACPI", "Kexts"):
            target = efi / "OC" / sub
            shutil.rmtree(target, ignore_errors=True)
            target.mkdir()
        drivers = efi / "OC" / "Drivers"
        tools = efi / "OC" / "Tools"
        drivers.mkdir(exist_ok=True)
        tools.mkdir(exist_ok=True)
        for path in drivers.iterdir():
            if path.is_file() or path.is_symlink():
                path.unlink()
        for path in tools.iterdir():
            if path.is_file() or path.is_symlink():
                path.unlink()
        for driver in DRIVERS:
            src = oc_base / "OC" / "Drivers" / driver
            if src.is_file():
                shutil.copy2(src, drivers / driver)
        for tool in TOOLS:
            src = oc_base / "OC" / "Tools" / tool
            if src.is_file():
                shutil.copy2(src, tools / tool)

        print("[04] boot chime")
        if not AUDIO_CHIME.is_file():
            print(f"error: boot chime missing: {AUDIO_CHIME}\n"
                  "       run ./scripts/01-fetch-deps.py", file=sys.stderr)
            return 1
        audio_dir = efi / "OC" / "Resources" / "Audio"
        audio_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(AUDIO_CHIME, audio_dir / AUDIO_CHIME.name)

        print("[04] ACPI")
        acpi_out = efi / "OC" / "ACPI"
        missing_acpi = []
        for name in ACPI_ORDER:
            src = ROOT / "out" / "acpi" / name
            if src.is_file():
                shutil.copy2(src, acpi_out / name)
            else:
                missing_acpi.append(name)
        if missing_acpi:
            print(f"warning: missing ACPI files: {', '.join(missing_acpi)}", file=sys.stderr)

        print("[04] Kexts")
        kext_out = efi / "OC" / "Kexts"
        kernel_add = []
        missing_kexts = collect_kexts(kext_out, kernel_add)

        if missing_kexts:
            print(f"error: missing required kexts: {', '.join(missing_kexts)}", file=sys.stderr)
            return 1

        print("[04] config.plist")
        if not TEMPLATE.is_file():
            print(f"error: config template missing: {TEMPLATE}", file=sys.stderr)
            return 1
        with open(TEMPLATE, "rb") as f:
            cfg = plistlib.load(f)

        nvram = apply_config(cfg, acpi_out, kernel_add, serial, mlb, uuid, rom_bytes)

        with open(efi / "OC" / "config.plist", "wb") as f:
            plistlib.dump(cfg, f, sort_keys=False)

        print("[04] manifest")
        lines = []
        for path in sorted(build_root.rglob("*")):
            if path.is_file():
                rel = path.relative_to(build_root)
                lines.append(f"{sha256(path)}  {rel}")
        manifest = out_dir.parent / "EFI.sha256"
        manifest.write_text("\n".join(lines) + "\n")

        shutil.rmtree(out_dir, ignore_errors=True)
        os.replace(build_root, out_dir)
    finally:
        shutil.rmtree(build_root, ignore_errors=True)

    print(f"EFI assembled at {out_dir}")
    print(f"  ACPI: {len(cfg['ACPI']['Add'])}  Kexts: {len(kernel_add)}")
    print("  boot-args:", nvram["boot-args"])
    print("  csr-active-config: 0x803")
    return 0
