# Cross-check against the published Latitude 7430 EFIs

Two other 7430 EFIs exist. Both were read file-by-file against this repo on
2026-11-30. This page records what was adopted, what was kept and why, so the
next person does not have to redo the comparison.

- **Reference A (primary):** [iqsanfm/Dell-Latitude-7430-Hackintosh](https://github.com/iqsanfm/Dell-Latitude-7430-Hackintosh)
  — i7-1265U, `46A8`, macOS Tahoe 26.7.1 (25G241), BIOS 1.41.0. Same SKU as
  this machine. Docs: [README](https://github.com/iqsanfm/Dell-Latitude-7430-Hackintosh/blob/main/README.md),
  [KEXTS](https://github.com/iqsanfm/Dell-Latitude-7430-Hackintosh/blob/main/docs/KEXTS.md),
  [ACPI](https://github.com/iqsanfm/Dell-Latitude-7430-Hackintosh/blob/main/docs/ACPI.md),
  [BOOT-ARGS](https://github.com/iqsanfm/Dell-Latitude-7430-Hackintosh/blob/main/docs/BOOT-ARGS.md),
  [SLEEP](https://github.com/iqsanfm/Dell-Latitude-7430-Hackintosh/blob/main/docs/SLEEP.md),
  [known issues](https://github.com/iqsanfm/Dell-Latitude-7430-Hackintosh/blob/main/docs/MASALAH.md),
  [EFI](https://github.com/iqsanfm/Dell-Latitude-7430-Hackintosh/tree/main/EFI).
- **Reference B:** [NebbaGiveUp/Dell-Latitude-7430-Hackintosh-OC-EFI](https://github.com/NebbaGiveUp/Dell-Latitude-7430-Hackintosh-OC-EFI)
  — i7-1270P, `46A6`, macOS Tahoe 26.7.3. Useful for its
  [`UTBMap.kext`](https://github.com/NebbaGiveUp/Dell-Latitude-7430-Hackintosh-OC-EFI/blob/main/EFI/OC/Kexts/UTBMap.kext/Contents/Info.plist)
  and AppleALC/SimpleHDA path.

| | this repo | Reference A (`iqsanfm`) | Reference B (`NebbaGiveUp`) |
|---|---|---|---|
| CPU | i7-1265U (2P+8E) | i7-1265U (2P+8E) | i7-1270P (4P+8E) |
| iGPU | `8086:46A8` | `8086:46A8` | `8086:46A6` |
| macOS | Tahoe 26.7.1 (25G241) | Tahoe 26.7.1 (25G241) | Tahoe 26.7.3 (25G342) |
| Touchpad | **ALPS** `0488:101A` | Synaptics (VoodooRMI) | Synaptics |
| Touchscreen | Wacom `056A:498D` | not tested | not tested |
| Audio | ALC289 `1028:0B0C` | "Realtek HDA" (VoodooHDA) | ALC3281/711, layout 11 |
| Wi-Fi | AX211 `8086:51F0` | AX211 | AX211 |
| USB map | ours (`usb/`) | `UTBDefault` (no map) | `UTBMap` |
| ACPI | ours from this DSDT | Olarila `MaLd0n.aml` + SSDTs | XPS-13-Plus SSDTs |

The iqsanfm machine is the closest match: same CPU, GPU, macOS build and
chassis. Its `docs/` (Indonesian) were read in full.

## Adopted

### Wi-Fi: ForbiddenItlwm + BTLEAdvFixup
`AirportItlwm-Tahoe` has no AWDL. iqsanfm runs **ForbiddenItlwm** and reports
AirDrop, Handoff, Universal Clipboard and push working.

- Pin **0.7.0-beta.1** (2026-11-29) — newer than the alpha.4 they use, and
  tested on exactly 26.7.1 (25G241). Tahoe build only.
- `BTLEAdvFixup.kext` 0.9.9 replaces `IntelBTPatcher.kext`. Both hook the
  same function and **Lilu panics if two plugins do**, so IntelBTPatcher is
  removed from the EFI.
- From 0.7.0-alpha.2 the AirDrop flag set is on by default; only `-btleadv`
  is needed. We add `-itlawdlnocoexmulti` (the default `coexmulti` costs
  345 → 28–80 Mbps download on 5 GHz) and `itlwm_he=1` for Wi-Fi 6.

### Input: VoodooGPIO TigerLake-LP start() fix
VoodooGPIO 1.1 (bundled with VoodooI2C v2.9.1) is the only Intel driver that
calls `VoodooGPIO::start()` instead of `VoodooGPIOIntel::start()`. The Intel
workloop, command gate and MMIO mapping never run, so `INTC1055` (Alder
Lake-P) has no GPIO interrupts. iqsanfm ships exactly this one-line patch.
Without it the touch devices can only poll. `scripts/build-kexts.sh` applies
it to the pinned tree and fails if it does not match.

### Input: VoodooPS2 shutfix
On Dell's EC-emulated 8042 a warm restart from macOS leaves the controller in
macOS's state: the internal keyboard is dead in the BIOS/OpenCore picker until
a cold boot. iqsanfm's 285-line patch hands the 8042 back in firmware state
(`patches/voodoops2-shutfix.patch`, boot-arg `-ps2noshutfix` disables it).
Applied to VoodooPS2 master (`7eab4a3`).

### Sleep: CPUID spoof + S0ix boot-args + WEX csb-resync
Without an Ice Lake CPUID, XCPM stops at core C6, the package never leaves
PC6 and S0ix residency is **0 %**. With it the same machine reports PC10
97–99 % and ~0.9 W asleep.

- `Kernel > Emulate`: `Cpuid1Data` = Ice Lake-U `0x000706E5`, mask from
  iqsanfm's SLEEP.md. Leaf `0x1A` is not masked, so the P/E topology is
  still real.
- `-s0ixnogpureset -s0ixecwake` (S0ixStandby) and `npci=0x2000`.
- **WhateverXe 0.8.6 does not contain `-wex-s0-csb-resync`.** The reference
  carries brandonedley's patch (a854010, WEX #203); without it the flag is a
  no-op and `-s0ixnogpureset` would leave the GPU with no CSB resync. We now
  build WEX 0.8.6 + `patches/whateverxe-csb-resync.patch` in CI and assert
  the string is present in the binary.

### Build policy: latest source, not latest tag
iqsanfm runs Lilu 1.7.3, IntelBluetoothFirmware 2.5.1, BlueToolFixup 2.7.3,
NVMeFix 1.1.4, RestrictEvents 1.1.7, VoodooPS2 2.3.8, VoodooInput 1.1.7 —
none of which are tags. Those are master builds. This repo now compiles
Lilu, VirtualSMC (+Battery/Processor/DellSensors), NVMeFix, RestrictEvents,
BrcmPatchRAM/BlueToolFixup, VoodooPS2, VoodooInput, VoodooI2C/HID,
VoodooInjector, IntelBluetoothFirmware, AppleALC, WhateverXe and S0ixStandby
from the tip of each default branch, pinned by commit in `deps/sources.lock`.
`./scripts/fetch-deps.sh --latest` moves the pins forward.

S0ixStandby is at **v0.6.1**, newer than the 0.5.19 both references use.

## Kept (deliberately different)

### ACPI
iqsanfm replaces the DSDT wholesale with Olarila's `MaLd0n.aml` and adds
`SSDT-XPS-I2C` with `_ADR`/`_CRS` renames. That table is only valid for the
DSDT of BIOS 1.41.0, and it hides our own renames.

On this machine `I2C0`/`I2C1` already expose `_ADR` at runtime
(`0x00150000`/`0x00150001`), so the XADR/XCRS dance is unnecessary. Our
`_INI`→`XINI` + forced `_STA` hotpatch is enough; `_CRS` stays the firmware's
own (GpioInt when `OSYS >= 0x07DC`, which `SSDT-XOSI` guarantees).
`TPD0._HID` resolves to `VEN_0488`, `TPL0._HID` to `WCOM498D`, and both
carry `_CID = PNP0C50`, so VoodooI2CHID matches by `_CID`.

`SSDT-USB-Reset` (RHUB `_STA = 0` under Darwin) is not needed either:
`USBToolBox` already removes the ACPI port definitions, and our `UTBMap`
carries the map.

### Audio: AppleALC 143 + SimpleHDA, not VoodooHDA
iqsanfm runs VoodooHDA 3.6.5 in `/Library/Extensions`; NebbaGiveUp runs
AppleALC layout 11 + SimpleHDA on a different codec. Our codec is ALC289
`1028:0B0C`, whose pin graph we already transcribed into layout `143`, and
macOS 26 needs SimpleHDA either way. AppleALC is native, survives OS updates
and needs no SIP relaxation. **VoodooHDA stays the documented fallback**
(`docs/BUILD.md`).

### Input: VoodooInjector, not VoodooRMI
Both references have Synaptics touchpads and use VoodooRMI. This unit is
**ALPS `0488:101A`** over I2C-HID (verified in sysfs and the live HID
descriptors), so VoodooI2CHID + a per-device VoodooInjector personality is
the right stack. VoodooRMI would not bind.

### Scheduling: CpuTopologyRebuild, not IntelHybridCores
iqsanfm uses IntelHybridCores 0.2.0 (no releases, master-only) with
`hcpower=4,2`. CpuTopologyRebuild 2.0.2 is a maintained release and reads
CPUID leaf `0x1A`, which the Ice Lake spoof does not touch. Kept; revisit if
scheduler behaviour looks wrong.

### SIP: 0x803, not 0x0FEF
0x803 is what WhateverXe/AMFIAnchor require and what NebbaGiveUp uses.
0x0FEF disables far more of SIP for no benefit here.

## Deferred (evaluated, not shipped)

| Item | Why not (yet) |
|---|---|
| `SMCDellDDV` (iqsanfm) | Custom VirtualSMC plugin reading Dell WMI `\_SB.AMWV.WMDV` for fan RPM and temperatures. Stock `SMCDellSensors` is shipped; if it reports no fan, build theirs from `src/SMCDellDDV` (no license file in that repo). |
| `tools/wifi-boot` watchdog | ForbiddenItlwm can miss `SSM_EVENT_FW_LOADED` on boot (upstream #20) and needs a Wi-Fi toggle. 0.7.0-beta.1 may fix it; if not, a one-shot LaunchDaemon is the workaround. |
| Olarila `MaLd0n.aml` | Full DSDT replacement, tied to one BIOS DSDT; conflicts with our rename set. |
| `IntelHybridCores` + `hcpower` | Master-only, replaces a working release. |
| `VoodooInput` jumpfix patch | Targets Synaptics/VoodooRMI cursor jumps caused by SMCDellDDV polling; not applicable to ALPS. |
| Newer `RestrictEvents` "force HT" kernel patches | NebbaGiveUp needs them; our `SSDT-PLUG-ALT` + CpuTopologyRebuild already expose the topology. |
| `AMFIPass` | NebbaGiveUp still uses it; WEX 0.8.6 wants AMFIAnchor with AMFI enabled. |
