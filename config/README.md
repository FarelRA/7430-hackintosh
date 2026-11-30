# config.plist

The final `config.plist` is **generated** by `scripts/make-efi.py` into
`out/EFI/EFI/OC/config.plist`, because it contains SMBIOS serials. The
checked-in template is `config/config.template.plist` (Dell preset from
Aniket601/Universal-AlderLake-IrisXe, BSD-3-Clause).

## What the generator changes

- `ACPI > Add`: our eight SSDTs from `acpi/aml/`.
- `ACPI > Patch`: the six renames in `acpi/README.md`.
- `Kernel > Add`: the ordered kext list (`Lilu → VirtualSMC → WEX →
  AMFIAnchor → …`), including VoodooI2C plugins when present.
- `Kernel > Patch`: removed (the Mojave–Sonoma HT patch is not wanted on Tahoe).
- `DeviceProperties`: iGPU + audio only.
- `NVRAM`: `boot-args` and `csr-active-config=0x803`.
- `PlatformInfo`: `MacBookPro16,2` + your serials.

## Boot arguments

```text
-v keepsyms=1 debug=0x100 npci=0x2000
-allow3d -disablegfxfirmware -igfxdvmt
-wex-s0-csb-resync -s0ixnogpureset
-btleadv -itlawdlnocoexmulti itlwm_he=1 hcpower=4,2
alcid=143
```

| Argument | Why |
|---|---|
| `npci=0x2000` | avoids the PCI configuration hang seen on this board |
| `-allow3d` | WEX 3D acceleration |
| `-disablegfxfirmware` | required on this GPU (GuC load fails otherwise) |
| `-igfxdvmt` | DVMT is fixed at 60 MB on this Dell |
| `-wex-s0-csb-resync` | keeps GPU CSB state across Deep Idle (patched WEX build) |
| `-s0ixnogpureset` | let the retained CSB survive; pair with the WEX patch |
| `-btleadv` | BTLEAdvFixup: Bluetooth LE advertising for AirDrop |
| `-itlawdlnocoexmulti` | AirDrop shares the radio channel by default; this restores ~345 Mbps download |
| `itlwm_he=1` | Wi-Fi 6 on ForbiddenItlwm |
| `hcpower=4,2` | IntelHybridCores: P/E mode 4 on battery, 2 on charger |
| `alcid=143` | our custom ALC289 layout (fallback 13, then 93) |

Lid wake comes from `LID0._PRW`, so `-s0ixecwake` is not set.

Add `-vi2c-force-polling` **only** if the trackpad/touchscreen do not get
interrupts with the default GpioInt path.

## DeviceProperties

### iGPU — `PciRoot(0x0)/Pci(0x2,0x0)`

Do **not** set `device-id` or `AAPL,ig-platform-id`; WEX selects `46A8`
natively. Set:

```text
model                     = "Intel Iris Xe Graphics"
built-in                  = 00
AAPL,slot-name            = "built-in"
framebuffer-patch-enable  = 01000000
framebuffer-stolenmem     = 0000C003
hda-gfx                   = "onboard-1"
```

### Audio — `PciRoot(0x0)/Pci(0x1F,0x3)`

```text
layout-id         = 8F000000   # 143 little-endian
hda-gfx           = "onboard-1"
AFGLowPowerState = 00000000
```

### Integrated Sensor Hub — `PciRoot(0x0)/Pci(0x17,0x0)`

```text
compatible = "pci8086,a182"
```

## SIP

`csr-active-config = 0x803`. This is what AMFIAnchor + WhateverXe-Graphics
require. Do **not** use AMFIPass; keep AMFI enabled.

## SMBIOS

Use `MacBookPro16,2`. Generate your own serials with GenSMBIOS and never commit
`config.plist`. `scripts/personalize.sh` stores them in
`config/private/smbios.env` (0600, gitignored) and can build the EFI in one
step; `make-efi.py` also accepts `--smbios-file`, `--serial/--mlb/--uuid/--rom`
or the `SMBIOS_*` environment variables. The `ROM` value is the AX211 MAC
address, which `personalize.sh` reads automatically.

## Kext order (why it matters)

1. `Lilu` — everything else hooks it.
2. `VirtualSMC` + `SMCBatteryManager` + `SMCProcessor` + `SMCDellDDV`.
3. `WhateverXe`, then `AMFIAnchor`, then `AMFIAnchorInjector` (codeless).
   `IntelHybridCores` comes with the CPU/kext block.
4. `AppleALC`, then `SimpleHDA` (Tahoe audio restore).
5. `VoodooInput` (standalone, once), then `VoodooI2C`, `VoodooI2CHID`, then `VoodooInjector`.
6. `VoodooPS2Controller` (+ `VoodooPS2Keyboard` only; do not load its embedded VoodooInput).
7. `XHCI-unsupported` (claims `8086:51ed`), then `USBToolBox` + `UTBMap`.
   `UTBMap` must come after `USBToolBox`; it links against it.
8. `ForbiddenItlwm`, then `IntelBluetoothFirmware`, `BTLEAdvFixup`,
   `BlueToolFixup`, `S0ixStandby`.

`BTLEAdvFixup` replaces `IntelBTPatcher` (same hook; Lilu panics if both
load). Do not load `AirportItlwm` next to `ForbiddenItlwm`.

Never enable `WhateverGreen` together with `WhateverXe`.
