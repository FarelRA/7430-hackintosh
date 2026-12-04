# Comparison with published Latitude 7430 EFIs

The decision log for the two other 7430 EFIs. Start at the
[README](../README.md); the resulting design is in [DESIGN](DESIGN.md).

Two other 7430 EFIs exist. This page records the ruling on each choice that
differs from them.

- **Reference A (primary):** [iqsanfm/Dell-Latitude-7430-Hackintosh](https://github.com/iqsanfm/Dell-Latitude-7430-Hackintosh)
  runs an i7-1265U, `46A8`, Tahoe 26.7.1 (25G241), BIOS 1.41.0. Same SKU; the
  7430 this build targets runs BIOS 1.44.0. Docs:
  [KEXTS](https://github.com/iqsanfm/Dell-Latitude-7430-Hackintosh/blob/main/docs/KEXTS.md),
  [ACPI](https://github.com/iqsanfm/Dell-Latitude-7430-Hackintosh/blob/main/docs/ACPI.md),
  [BOOT-ARGS](https://github.com/iqsanfm/Dell-Latitude-7430-Hackintosh/blob/main/docs/BOOT-ARGS.md),
  [SLEEP](https://github.com/iqsanfm/Dell-Latitude-7430-Hackintosh/blob/main/docs/SLEEP.md),
  [known issues](https://github.com/iqsanfm/Dell-Latitude-7430-Hackintosh/blob/main/docs/MASALAH.md).
- **Reference B:** [NebbaGiveUp/Dell-Latitude-7430-Hackintosh-OC-EFI](https://github.com/NebbaGiveUp/Dell-Latitude-7430-Hackintosh-OC-EFI)
  runs an i7-1270P, `46A6`, Tahoe 26.7.3. Different GPU, audio codec and touchpad;
  used for its USB and AppleALC paths.

## Final rulings

| Area | Ruling | Source |
|---|---|---|
| ACPI | ours | own SSDTs; their `MaLd0n.aml` is a whole-DSDT replacement |
| Audio | ours | AppleALC layout 93 + SimpleHDA (runtime hooks) |
| Wi-Fi driver + flags | ours | ForbiddenItlwm beta.1; throughput first, AirDrop shares the router channel |
| USB | ours | `XHCI-unsupported` (`AppleUSBXHCISPT`) + `USBToolBox` + `UTBDefault`; no custom map |
| xHCI binding | ours | focused `AppleUSBXHCISPT` 600-series personality |
| P/E scheduling | **theirs** | IntelHybridCores + `hcpower=4,2` |
| Fan / temperature | **theirs** | `SMCDellDDV` |
| Touchpad / touchscreen | ours | ALPS + Wacom |
| VoodooInput | ours | no jumpfix (root cause fixed in SMCDellDDV ≥ 1.0.5) |
| SIP | ours | `0x803` |
| Sleep default | **ours** | sleep **enabled**; upstream ships `disablesleep 1` |
| Experimental flags | **ours** | all non-test S0ix/AirDrop experimental flags plus WPA3 on |
| Shared-ESP safety | **theirs** | read-only `fsck_msdos -n`; no backup copies |
| Lid wake | ours | `LID0._PRW`; no `-s0ixecwake` |
| SMBIOS | ours | `04-personalize.py` outside the repo |
| DeviceProperties | merged | ours + their ISH |
| Build | ours | source build in CI, no prebuilt kexts |
| BIOS | copied | `docs/BIOS.md` |

## Adopted from Reference A

### Wi-Fi: ForbiddenItlwm + BTLEAdvFixup
`AirportItlwm` has no AWDL. Reference A uses ForbiddenItlwm and reports
AirDrop, Handoff, Universal Clipboard and push working.

- **0.7.0-beta.1**, Tahoe build, built from source at the pinned commit.
- `BTLEAdvFixup` **replaces `IntelBTPatcher`**, because both hook the same function
  and Lilu panics if two plugins do.
- From 0.7.0-alpha.2 the AirDrop flag set is on by default, so the EFI only
  needs `-btleadv -itlawdlnocoexmulti itlwm_he=1`, plus the non-test
  experimental features this build turns on:
  `-itlawdlamsdurx -itlawdlamsdutx -itlawdlpeerhandoff -btleadvnodupfilter`.
- The `SSM_EVENT_FW_LOADED` race (#20) is not fixed in beta.1; toggle Wi-Fi
  once after a boot that misses it.

### Input: VoodooGPIO TigerLake-LP start() fix
VoodooGPIO's TigerLake-LP driver calls `VoodooGPIO::start()` instead of
`VoodooGPIOIntel::start()`. The Intel workloop, command gate and MMIO setup
never run, so `INTC1055` (Alder Lake-P) has no GPIO interrupts. One-line fix
applied at build time; the build fails if it does not match.

### Input: VoodooPS2 shutfix
On Dell's EC-emulated 8042 a warm restart from macOS leaves the controller in
macOS's state: the keyboard is dead in the BIOS/picker until a cold boot.
`src/patches/voodoops2/input/ps2-shutdown-state-fix.patch` hands the 8042 back in firmware state.

### Sleep: CPUID spoof + WEX csb-resync
Without an Ice Lake CPUID, XCPM stops at core C6, the package stays at PC6 and
S0ix residency is 0 %. With it the same machine reports PC10 97 to 99 % and
~0.9 W asleep.

- `Kernel > Emulate`: Ice Lake-U `0x000706E5` + mask. Leaf `0x1A` is not
  masked, so hybrid topology stays real.
- `-s0ixnogpureset`, `npci=0x2000`.
- **WhateverXe 0.8.7 has no `-wex-s0-csb-resync`.** This build uses 0.8.7 +
  `src/patches/whateverxe/power/01-deep-idle-csb-retention.patch`
  (brandonedley, WEX #203) and asserts that the string is in the binary.
- **WhateverXe 0.8.7 has no eDP 1.4 optional-rate handling.** This build adds
  `src/patches/whateverxe/display/`, built on instinct457's
  `display13-edp-keep-086` branch: it translates the panel's
  `SUPPORTED_LINK_RATES` table into the legacy codes the donor reads, writes
  `LINK_RATE_SET` before `LINK_BW_SET = 0`, and adds the firmware-trained
  `-wex-edp-keep` mode.
- **WhateverXe 0.8.7 has no Tiger Lake GPU-reset recovery.** This build adds
  `src/patches/whateverxe/graphics/07-gpu-reset-recovery.patch`
  (SaqibAlMalik `tgl-stability`, WEX #109): `-wex-tgl-gpurec` restores the
  registers a GDRST wipes, `-wex-tgl-gpurec-halt` halts the sibling engine
  first, `-wex-tgl-stampfix` completes an orphaned stamp on an idle engine, and
  `-wex-va-nullguard` skips empty VA renderer slots. The build asserts
  `-wex-tgl-gpurec` is in the binary.
- **Not copied:** upstream keeps sleep off by default (`pmset disablesleep 1`)
  because it tested only 30 minutes. This build enables it and turns on the
  experimental S0ix flags instead.

### P/E scheduling: IntelHybridCores
Reference A uses IntelHybridCores 0.2.0 with `hcpower=4,2` (mode 4 on
battery, 2 on charger) and confirms it still works with the CPUID spoof.
Adopted; `CpuTopologyRebuild` is gone.

### Fan / temperature: SMCDellDDV
Stock `SMCDellSensors` exposes no fan RPM on this generation. Reference A's
`SMCDellDDV` is a read-only VirtualSMC plugin that reads Dell WMI
`\_SB.AMWV.WMDV` (`F0Ac`, `TA0P`, `TA1P`, `TMA1`, `TZ0C`, `TZ1C`) on its own
workloop. Source vendored in `src/kexts/smcdellddv/` and built in CI.

### DeviceProperties (merged)
Reference A's `compatible = pci8086,a182` (ISH) is adopted. Reference A
targets `Pci(0x17,0x0)`; the 7430's `ISHD._ADR` is `0x00120000`, so the
property is bound at `Pci(0x12,0x0)` instead. The audio layout is set to 93
in `DeviceProperties`; there is no `AFGLowPowerState` override.

## Kept (deliberately different)

### ACPI
Reference A replaces the DSDT with Olarila's `MaLd0n.aml` and adds
`SSDT-XPS-I2C` with `_ADR`/`_CRS` renames plus `SSDT-USB-Reset`.

- `MaLd0n.aml` is valid only for the DSDT of BIOS 1.41.0 and hides the renames
  this build relies on.
- On the 7430, `I2C0`/`I2C1` already expose `_ADR` at runtime
  (`0x00150000`/`0x00150001`), so XADR/XCRS add nothing.
- `OSID` needs no rename: it calls `_OSI`, which this build's `_OSI→XOSI` rename
  already routes to `SSDT-XOSI`, so it returns `0x80`.
- `SSDT-USB-Reset` is redundant: `USBToolBox` removes the ACPI port
  definitions and `UTBDefault` lets macOS enumerate the hardware ports.

### Audio
Reference A runs VoodooHDA in `/Library/Extensions`. We keep AppleALC layout
`93` (the 7430's ALC289 `1028:0B0C` layout, verified on this model in
SimpleHDA issue #6) + SimpleHDA in the EFI: native, survives updates, no SIP
relaxation. SimpleHDA only restores the AppleHDA binary and resources.
AppleALC owns the layout, the `PathMapID 289` platform graph, the
`HDAConfigDefault` pin/EAPD data and the `performPowerStateChange` wake
replay, and hooks the runtime-registered AppleHDA before it starts.
VoodooHDA stays documented as the alternate driver.

### Input
Reference A has a Synaptics touchpad and uses VoodooRMI. The Latitude 7430
2-in-1 is **ALPS `0488:101A`** over I2C-HID, plus a Wacom `056A:498D`
touchscreen, so VoodooI2CHID + VoodooInjector is the correct stack.

### VoodooInput
No jumpfix patch. Reference A's cursor jump came from SMCDellDDV's shared
workloop, fixed in SMCDellDDV 1.0.5; this build uses 1.0.8. The patch stays
unapplied.

### Lid wake
`LID0._PRW` returns a real GPE (`PPRW()` → `EEAC(0x03,0)`, level 3), so
macOS arms it. `-s0ixecwake` is the wake mode for devices **without**
`_PRW`; it also arms battery/AC/thermal EC events and can cause dark wakes.
Dropped.

### SIP
`0x803`, the minimum WEX/AMFIAnchor/AMFIPass need. Reference A uses `0x0FEF`.

## Not used

| Item | Why |
|---|---|
| Olarila `MaLd0n.aml` | full DSDT replacement, tied to one BIOS |
| `SSDT-USB-Reset`, `SSDT-XPS-I2C` | covered by this repo's ACPI + `UTBDefault` |
| VoodooHDA | alternate only; not in the EFI |
| VoodooRMI + dwt patch | Synaptics-only |
| VoodooInput jumpfix | root cause fixed in SMCDellDDV |
| RehabMan's full `XHCI-unsupported` | the focused `51ed` personality is enough |
| `AirportItlwm`, `IntelBTPatcher` | superseded by ForbiddenItlwm/BTLEAdvFixup |
| `AMFIPass` alone | replaced by AMFIAnchor for exec trust plus AMFIPass for library validation |
| NebbaGiveUp's HDMI RGB override | optional; not required to boot |
| `BtIdle` | private and unlicensed; Bluetooth stays powered at idle (~0.75 W) |
| `Kernel > Block` for `IONVMeFamily` | Sequoia 24.x only; documented as a workaround, not shipped |

## Docs review

The rulings cover all seven Reference A docs (`ACPI`, `BIOS`, `BOOT-ARGS`,
`KEXTS`, `MASALAH`, `POST-INSTALL`, `SLEEP`).

### Adopted

| Item | Where it landed |
|---|---|
| Shared ESP corruption (`FSCK0000.000`) and read-only `fsck_msdos -n` | INSTALL, TROUBLESHOOTING |
| Lid event path `EC _Q66 → NEVT → EV3 → BTNV → GFX0.GLID → Notify(LID0)` | TROUBLESHOOTING |
| `-ddvoff`, `-ddvdbg`, `ddvdelay`, `ddvms`; 60 s first poll, own workloop | DESIGN, TROUBLESHOOTING |
| `DeepIdleInputWake` keyboard/trackpad Deep Idle wake | DESIGN, TESTING |
| `-s0ixdbg` / `-s0ixoff` / `-s0ixgpuprobe` diagnostics | TROUBLESHOOTING |
| `-ps2noshutfix` and `ShutFix FW CommandByte` diagnosis | TROUBLESHOOTING |
| `-itllog` warning (SSIDs/MACs in the log) | TROUBLESHOOTING |
| SMBIOS `checkcoverage` must return **invalid** | INSTALL |
| `kmutil showloaded | grep -i TGL` after the Graphics package | INSTALL |

### Kept, with the docs corrected

| Item | Correction |
|---|---|
| Sleep default | Upstream ships `disablesleep 1`; **this build enables sleep** and documents disabling it. |
| Experimental flags | Upstream only documents them; **this build enables the non-test S0ix and AirDrop experimental flags**. Test-only flags stay off. |
| SIP | Upstream `0x0FEF` (very permissive); ours `0x803`, the minimum WEX/AMFIAnchor/AMFIPass need. |
| `-s0ixecwake` | Still absent: `LID0._PRW` is a real GPE. |
| Wi-Fi flag list | Upstream still lists the full 18-flag set; from 0.7.0-alpha.2 it is the default, so only `-itlawdlnocoexmulti`/`itlwm_he=1`/`-btleadv` change anything. Old flags are read but harmless. |
| `-wex-edp-keep` | Upstream's black-screen advice named the Tiger Lake-only `-wex-tgl-edp-keep`, which does not apply here. This build adds a Display13 `-wex-edp-keep` as the firmware-trained mode; the default is the eDP 1.4 optional-rate path. |
| ACPI | `MaLd0n.aml`, `SSDT-XPS-I2C`, `SSDT-USB-Reset` still not used; this repo's renames do the same job without a whole-DSDT replacement. |
| Audio / input / USB | AppleALC layout 93 + SimpleHDA, VoodooI2CHID (ALPS, not Synaptics), and the no-map `USBToolBox` + `UTBDefault` stack stay ours. |
| Verbose | `-v keepsyms=1 debug=0x100` removed from the shipped `boot-args`; documented as a one-boot diagnostic. |
