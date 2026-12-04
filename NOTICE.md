# Notices and upstream attribution

This project is a composition of upstream work. Each component keeps its own
license and copyright.

## Upstream projects

| Component | Project | License |
|---|---|---|
| Graphics | [b00t0x/WhateverXe](https://github.com/b00t0x/WhateverXe) | BSD-3-Clause |
| Graphics payloads | [b00t0x/WhateverXe-Graphics](https://github.com/b00t0x/WhateverXe-Graphics) | see upstream |
| AMFI anchor | [b00t0x/AMFIAnchor](https://github.com/b00t0x/AMFIAnchor) | see upstream |
| AMFI library validation | [dortania/OpenCore-Legacy-Patcher](https://github.com/dortania/OpenCore-Legacy-Patcher) AMFIPass 1.4.1 | see upstream |
| EFI scaffold / SSDT templates | [Aniket601/Universal-AlderLake-IrisXe](https://github.com/Aniket601/Universal-AlderLake-IrisXe) | BSD-3-Clause |
| Audio | [acidanthera/AppleALC](https://github.com/acidanthera/AppleALC) | BSD-3-Clause |
| Audio restore (Tahoe) | [laobamac/SimpleHDA](https://github.com/laobamac/SimpleHDA) | see upstream |
| I2C core | [VoodooI2C/VoodooI2C](https://github.com/VoodooI2C/VoodooI2C) | GPL-2.0 |
| I2C HID | [VoodooI2C/VoodooI2CHID](https://github.com/VoodooI2C/VoodooI2CHID) | GPL-2.0 |
| Touch input core | [acidanthera/VoodooInput](https://github.com/acidanthera/VoodooInput) | GPL-2.0 |
| Dual I2C-HID injector | [Qonfused/VoodooInjector](https://github.com/Qonfused/VoodooInjector) | BSD-3-Clause |
| Sleep | [labrouss/S0ixStandby](https://github.com/labrouss/S0ixStandby) | BSD-3-Clause |
| Touch gestures | [JulioNectar/Hackintosh-XPS13Plus-IrisXe-Tahoe](https://github.com/JulioNectar/Hackintosh-XPS13Plus-IrisXe-Tahoe) | see upstream (NootedGreen-derived parts are non-commercial) |
| Wi-Fi + AirDrop | [retropineaple/ForbiddenItlwm](https://github.com/retropineaple/ForbiddenItlwm) | see upstream |
| Bluetooth | [OpenIntelWireless/IntelBluetoothFirmware](https://github.com/OpenIntelWireless/IntelBluetoothFirmware) | GPL-2.0 |
| VirtualSMC | [acidanthera/VirtualSMC](https://github.com/acidanthera/VirtualSMC) | BSD-3-Clause |
| P/E scheduler | [rodgod-rr/IntelHybridCores](https://github.com/rodgod-rr/IntelHybridCores) | MIT |
| Battery EC | [averycblack/ECEnabler](https://github.com/averycblack/ECEnabler) | see upstream |
| USB | [USBToolBox](https://github.com/USBToolBox/kext) kext + `UTBDefault` injector | see upstream |
| ACPI samples | [acidanthera/OpenCorePkg](https://github.com/acidanthera/OpenCorePkg) | BSD-3-Clause |

## Notes

- `AMFIPass.kext` is OCLP's signed 1.4.1 binary. It is pinned by commit and
  path in `deps/releases.json`; OCLP publishes no public source tree for it.
- `SSDT-DEEPIDLE.dsl` is from S0ixStandby (BSD-3-Clause).
- `DeepIdleInputWake.kext` is agostino64's Lilu plugin from S0ixStandby
  (BSD-3-Clause), based on rodgod-rr's Dell G15 keyboard-wake work
  (WhateverXe #80).
- `SSDT-PLUG-ALT.dsl` is OpenCorePkg's Alder Lake sample (BSD-3-Clause).
- `SSDT-AWAC.dsl` is derived from OpenCorePkg's `SSDT-AWAC-DISABLE.dsl`.
- `SSDT-PNLF.dsl`, `SSDT-EC-USBX.dsl` are derived from Aniket601's
  BSD-3-Clause templates.
- `SSDT-7430-I2C.dsl`, `SSDT-GPI0.dsl`, `SSDT-XOSI.dsl`, the scripts, and
  the AppleALC runtime route series are original work in this repo (MIT).
  The ALC289 layout 93 and `Platforms93` data come from AppleALC
  (BSD-3-Clause).
- `src/patches/whateverxe/power/01-deep-idle-csb-retention.patch` carries Brandon
  Edley's (brandonedley) `-wex-s0-csb-resync` work (WEX #203, commit a854010),
  applied to WhateverXe 0.8.7 (BSD-3-Clause).
- `src/patches/whateverxe/display/` is built on
  [instinct457/WhateverXe](https://github.com/instinct457/WhateverXe)'s
  `display13-edp-keep-086` branch (BSD-3-Clause): the Display13 AUX and power
  groundwork, the firmware-trained `-wex-edp-keep` / `-wex-edp-blank` paths.
  The eDP 1.4 optional-link-rate translation added to
  `WhateverXe/kern_display13_edp_link.hpp` (`Rate`, `parseTable`, `pick`,
  `rate`, `rateView`, `rateWrite`) is original work in this repo (MIT).
- `src/patches/whateverxe/graphics/07-gpu-reset-recovery.patch` is
  SaqibAlMalik's `tgl-stability` work (WEX #109, BSD-3-Clause): the render
  reset-domain restore, the sibling halt and the orphan stamp completion.
- `src/patches/voodoops2/input/ps2-shutdown-state-fix.patch` comes from
  [iqsanfm/Dell-Latitude-7430-Hackintosh](https://github.com/iqsanfm/Dell-Latitude-7430-Hackintosh)
  (see `docs/COMPARISON.md`). VoodooPS2 is GPL-2.0.
- `src/kexts/smcdellddv` is the read-only VirtualSMC fan/temperature plugin
  from [iqsanfm/Dell-Latitude-7430-Hackintosh](https://github.com/iqsanfm/Dell-Latitude-7430-Hackintosh);
  that repo carries no license file, so treat it as "all rights reserved by
  its author" and keep the attribution.
- `src/kexts/xhci-unsupported/` is our own codeless injector. Its
  `AppleUSBXHCISPT` personality follows the naming and probe settings
  popularised by RehabMan's GPL-2.0 `XHCI-unsupported` kext, but only the
  Alder Lake-P 600-series IDs are included. `src/kexts/utbdefault/` is
  the codeless USBToolBox default injector.
- The NootedGreen-derived parts of the JulioNectar repo are under the
  "Thou Shalt Not Profit License 1.0" (non-commercial). This project only
  borrows the userspace `xe-toque` tool and does not redistribute NootedGreen.
