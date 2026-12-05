"""config.plist construction and helpers for scripts/05-make-efi.py."""
from __future__ import annotations

import hashlib
from pathlib import Path

from .efi_constants import (
    ACPI_ORDER,
    ACPI_PATCHES,
    AUDIO_LAYOUT,
    AUDIO_PATH,
    CPUID_MASK,
    DRIVERS,
    GPU_PATH,
    ICE_LAKE_CPUID,
    ISH_PATH,
    KERNEL_PATCHES,
    STOLEN_MEM_60MB,
)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_smbios_file(path: Path) -> dict[str, str]:
    """Read KEY=VALUE lines (local/smbios.env)."""
    values: dict[str, str] = {}
    with open(path, "r", encoding="utf-8") as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("export "):
                line = line[len("export "):]
            if "=" not in line:
                continue
            key, val = line.split("=", 1)
            values[key.strip()] = val.strip().strip('"').strip("'")
    return values


def apply_config(
    cfg: dict,
    acpi_out: Path,
    kernel_add: list[dict],
    serial: str,
    mlb: str,
    uuid: str,
    rom_bytes: bytes,
) -> dict:
    """Apply all EFI settings to cfg and return the boot-args NVRAM dict."""
    cfg["ACPI"]["Add"] = [
        {"Comment": name, "Enabled": True, "Path": name}
        for name in ACPI_ORDER
        if (acpi_out / name).is_file()
    ]
    cfg["ACPI"]["Delete"] = []
    base_patch = {
        "Base": "", "BaseSkip": 0, "Count": 0, "Enabled": True, "Find": b"",
        "Limit": 0, "Mask": b"", "OemTableId": b"", "Replace": b"",
        "ReplaceMask": b"", "Skip": 0, "TableLength": 0, "TableSignature": b"",
    }
    patches = []
    for patch in ACPI_PATCHES:
        entry = dict(base_patch)
        entry.update({
            "Comment": patch["Comment"], "Count": patch["Count"],
            "Find": patch["Find"], "Replace": patch["Replace"],
        })
        patches.append(entry)
    cfg["ACPI"]["Patch"] = patches

    cfg["Kernel"]["Add"] = kernel_add
    cfg["Kernel"]["Block"] = []
    cfg["Kernel"]["Patch"] = [dict(entry) for entry in KERNEL_PATCHES]
    cfg["Kernel"]["Quirks"]["DisableLinkeditJettison"] = True
    cfg["Kernel"]["Quirks"]["ProvideCurrentCpuInfo"] = True

    # The built-in text picker needs no theme assets or extra driver.
    cfg["Misc"]["Boot"]["PickerMode"] = "Builtin"
    cfg["Misc"]["Boot"]["PickerVariant"] = "Auto"

    existing_drivers = {entry["Path"]: entry
                        for entry in cfg["UEFI"].get("Drivers", [])}
    driver_entries = []
    for name in DRIVERS:
        entry = existing_drivers.get(name, {})
        entry.setdefault("Arguments", "")
        entry.setdefault("Comment", "")
        entry.setdefault("HideVerbose", False)
        entry.setdefault("LoadEarly", False)
        entry["Path"] = name
        entry["Enabled"] = True
        driver_entries.append(entry)
    cfg["UEFI"]["Drivers"] = driver_entries

    # iGPU + audio. No device-id / ig-platform-id spoof: WEX picks 46A8.
    # AppleALC reads layout-id and Lilu reports apple-layout-id to AppleHDA;
    # both must agree. The layout is set here, not repeated in boot-args.
    cfg["DeviceProperties"]["Add"] = {
        GPU_PATH: {
            "AAPL,slot-name": "built-in",
            "built-in": b"\x00",
            "framebuffer-patch-enable": b"\x01\x00\x00\x00",
            "framebuffer-stolenmem": STOLEN_MEM_60MB,
            "hda-gfx": "onboard-1",
            "model": "Intel Iris Xe Graphics",
        },
        AUDIO_PATH: {
            "apple-layout-id": AUDIO_LAYOUT.to_bytes(4, "little"),
            "hda-gfx": "onboard-1",
            "layout-id": AUDIO_LAYOUT.to_bytes(4, "little"),
        },
        # Integrated Sensor Hub: the reference build binds it with the same
        # compatible string so macOS treats it as a known ISH.
        ISH_PATH: {"compatible": "pci8086,a182"},
    }
    cfg["DeviceProperties"]["Delete"] = {}

    nvram = cfg["NVRAM"]["Add"]["7C436110-AB2A-4BBB-A880-FE41995C9F82"]
    # Quiet boot: add "-v keepsyms=1 debug=0x100" for one cycle when
    # collecting a failed-boot or panic log. Sleep is enabled, and the
    # non-test experimental S0ix/AirDrop flags are deliberate.
    nvram["boot-args"] = (
        "npci=0x2000 -amfipassbeta "
        "-allow3d -disablegfxfirmware -igfxdvmt "
        "-wex-s0-csb-resync -s0ixnogpureset "
        "-wex-tgl-gpurec -wex-tgl-gpurec-halt -wex-tgl-stampfix "
        "-wex-va-nullguard -wex-fence-kick "
        "-s0ixhdapm -s0ixishpm -s0ixl12 -s0ixclkpm -s0ixwifipm "
        "-s0ixpwrbtnwake -s0ixrefclk -s0ixd3 "
        "-itlawdlamsdurx -itlawdlamsdutx -itlawdlpeerhandoff "
        "-btleadvnodupfilter -itlwmwpa3 "
        "-btleadv -itlawdlnocoexmulti itlwm_he=1 hcpower=4,2 "
        # Keep the codec user client and the English device names. The
        # layout itself is not repeated here.
        "alcverbs=1 shda-lang=en"
    )
    nvram["csr-active-config"] = (0x803).to_bytes(4, "little")

    # macOS has no Alder Lake support, so XCPM parks at core C6 and package
    # C-state never leaves PC6 -> S0ix never happens. Report the Ice Lake-U
    # CPUID that MacBookPro16,2 itself uses; the reference 1265U build gets
    # PC10 at 97-99% with this. CPUID leaf 0x1A (hybrid topology) is not
    # masked, so CpuTopologyRebuild still sees the P/E cores.
    emulate = cfg["Kernel"].setdefault("Emulate", {})
    emulate["Cpuid1Data"] = ICE_LAKE_CPUID
    emulate["Cpuid1Mask"] = CPUID_MASK

    generic = cfg["PlatformInfo"]["Generic"]
    generic["SystemProductName"] = "MacBookPro16,2"
    generic["SystemSerialNumber"] = serial
    generic["MLB"] = mlb
    generic["SystemUUID"] = uuid
    generic["ROM"] = rom_bytes

    return nvram
