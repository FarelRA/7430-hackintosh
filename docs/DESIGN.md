# Design

Why this stack is put together the way it is. Start at the [README](../README.md);
day-to-day build and boot steps live in [INSTALL.md](INSTALL.md).

## Target hardware

This is a model-specific build, not a generic preset. The values below come
from the Latitude 7430 2-in-1's DSDT, codec dump and port registers.

| Component | Value |
|---|---|
| Model | Dell Latitude 7430 2-in-1 (chassis type 31) |
| Board / SKU | `0G8YFK` A00 / `0B0C` |
| BIOS | `1.44.0` (2026-09-24); the ACPI renames target this version |
| CPU | Intel Core i7-1265U (2P + 8E, 10 cores / 12 threads) |
| iGPU | Intel Iris Xe `8086:46A8` rev `0x0C`, 96 EU |
| RAM | 2 × 8 GB DDR4-3200, dual channel |
| Panel | 1920×1080 eDP touch |
| Touchscreen | Wacom `056A:498D` (`\_SB.PC00.I2C0.TPL0`) |
| Touchpad | ALPS `0488:101A` (`\_SB.PC00.I2C1.TPD0`) |
| Audio | Realtek ALC289 `10EC:0289`, subsystem `1028:0B0C`, HDA `8086:51C8` |
| Wi-Fi | Intel AX211 `8086:51F0` (soldered, no WLAN slot) |
| Bluetooth | Intel AX211 `8087:0033` |
| Fingerprint | Broadcom BCM58200 `0A5C:5843` (**unsupported on macOS**) |
| Camera | Microdia `0C45:6A18` (UVC) |
| Storage | WD SN530 NVMe |
| Power | PEPD `PNP0D80` (LPS0), AWAC present, `LID0._PRW` present |
| Secure Boot | off |

The soldered AX211 rules out a Broadcom swap, and the fingerprint reader is
Linux-only. Both are accepted limits, not bugs.

## Why a composite stack

Iris Xe acceleration became usable in late 2026, so this build combines
maintained upstream projects instead of forking one:

| Layer | Upstream | Role |
|---|---|---|
| Graphics | [WhateverXe](https://github.com/b00t0x/WhateverXe) + [WhateverXe-Graphics](https://github.com/b00t0x/WhateverXe-Graphics) | Iris Xe Metal acceleration, signed payloads |
| EFI scaffold | [Universal-AlderLake-IrisXe](https://github.com/Aniket601/Universal-AlderLake-IrisXe) | OpenCore base, Dell preset, ACPI templates |
| ACPI | **this repo** | 7430 2-in-1 SSDTs from the model's DSDT |
| Input | [VoodooI2C](https://github.com/VoodooI2C/VoodooI2C) + [VoodooI2CHID](https://github.com/VoodooI2C/VoodooI2CHID) + [VoodooInjector](https://github.com/Qonfused/VoodooInjector) | ALPS trackpad + Wacom touchscreen |
| Audio | [AppleALC](https://github.com/acidanthera/AppleALC) + [SimpleHDA](https://github.com/laobamac/SimpleHDA) | ALC289 layout 93 on Tahoe |
| Wi-Fi | [ForbiddenItlwm](https://github.com/retropineaple/ForbiddenItlwm) + BTLEAdvFixup | AX211 Wi-Fi 6 + AirDrop/AWDL |
| Bluetooth | [IntelBluetoothFirmware](https://github.com/OpenIntelWireless/IntelBluetoothFirmware) + BTLEAdvFixup | AX211 Bluetooth + BLE advertising |
| USB | [USBToolBox](https://github.com/USBToolBox/kext) + `UTBDefault` | ADL-P PCH `51ed` binding, no custom map |
| Sleep | [S0ixStandby](https://github.com/labrouss/S0ixStandby) | Deep Idle sleep |
| Scheduling | [IntelHybridCores](https://github.com/rodgod-rr/IntelHybridCores) | P/E core affinity (`hcpower=4,2`) |
| Sensors | **SMCDellDDV** (`src/kexts/`) | Dell WMI fan RPM + temperatures |
| Touch tools | [xe-toque](https://github.com/JulioNectar/Hackintosh-XPS13Plus-IrisXe-Tahoe) | touchscreen gestures |

Every kext is compiled from the tip of its upstream default branch, pinned by
commit in `deps/sources.lock`. No prebuilt kexts: only OpenCore
and the WhateverXe-Graphics package are downloaded binaries. The
[COMPARISON](COMPARISON.md) page records the file-by-file cross-check against
the two published 7430 EFIs.

## ACPI

All SSDTs are authored in this repo from the 7430 DSDT dump. The compiled output is
`out/acpi/*.aml`; the sources are in `src/acpi/`.

| SSDT | Purpose | Rename dependency |
|---|---|---|
| `SSDT-PLUG-ALT` | 64 `Processor` objects with `plugin-type=1` for XCPM (the DSDT declares `PR00..PR3F` as `ACPI0007` devices) | None |
| `SSDT-AWAC` | `STAS=1` under Darwin, disabling AWAC and exposing the legacy RTC | None |
| `SSDT-EC-USBX` | fake `EC` (`ACID0001`) + `USBX` power properties | None |
| `SSDT-GPI0` | force `GPI0._STA = 0x0F` under Darwin | `GPI0 _STA` → `XSTA` |
| `SSDT-PNLF` | backlight device under `\_SB.PC00.GFX0` | None |
| `SSDT-XOSI` | report Windows `_OSI` strings as true so `OSYS >= 0x07DC` | `_OSI` → `XOSI` |
| `SSDT-7430-I2C` | call the original `_INI` and force `_STA` on `TPD0`/`TPL0` under Darwin | `_INI` → `XINI`, `_STA` → `XSTA` on both |
| `SSDT-DEEPIDLE` | Deep Idle (`\_SB.LPS0`, `\_GPE.LXEN`) for S0ix sleep | None |

`SSDT-PLUG-ALT.dsl` is OpenCorePkg's Alder Lake sample. `SSDT-DEEPIDLE.dsl`
comes from S0ixStandby; see [NOTICE](../NOTICE.md).

### OpenCore `ACPI > Patch` entries

`scripts/05-make-efi.py` writes these raw AML byte patches; `scripts/06-verify.py`
checks each `Find` against the local DSDT dump.

| Patch | Find | Count |
|---|---|---|
| `_OSI` → `XOSI` (all tables) | `5F 4F 53 49` | 0 |
| `TPD0._INI` → `XINI` | `5F 49 4E 49 00 A0 08 5B 12 54 50 48 44` | 1 |
| `TPL0._INI` → `XINI` | `5F 49 4E 49 00 A0 12 95 4F 53 59 53` | 1 |
| `TPD0._STA` → `XSTA` | `5F 53 54 41 00 A0 13 90 92 93 54 50 44 54` | 1 |
| `TPL0._STA` → `XSTA` | `5F 53 54 41 00 A0 18 93 47 47 49 56 0C 05 00 02 09 01` | 1 |
| `GPI0._STA` → `XSTA` | `14 5F 53 54 41 00 A0 0A 93 47 50 48 44 01` | 1 |

Every `Replace` is the same bytes with the leading `5F` (`_`) changed to
`58` (`X`).

### Why `_INI` must be kept

`TPD0._INI` and `TPL0._INI` are not status checks: they program `INT1`,
`INT2`, `BADR`, `SPED` and (for `TPL0`) `_HID`. Forcing `_STA` alone gives a
present device with a zero I2C address. The config renames `_INI` to `XINI`
and `SSDT-7430-I2C` calls `XINI()` unconditionally.

### Why `SSDT-XOSI` is required

The DSDT `_CRS` picks a dummy interrupt when `OSYS < 0x07DC`:

```text
If (OSYS < 0x07DC) { Return (SBFI) }        // dummy APIC interrupt
If (TPDM == 0)     { Return (I2CM + SBFG) } // GpioInt, what we want
Return (I2CM + SBFI)
```

`OSYS` is set from `_OSI("Windows 2015")` in the DSDT `_INI`. Without
`XOSI`, macOS leaves it at `0x03E8` and the touch devices get the dummy
interrupt. The original `_CRS` is kept; no `_CRS` rename is needed.

`I2C0`/`I2C1` already expose `_ADR` at runtime (`0x00150000`/`0x00150001`),
so the reference builds' `_ADR`/`_CRS` re-declarations add nothing here. Both
touch devices carry `_CID = PNP0C50`; `TPL0._HID` resolves to `WCOM498D` and
`TPD0._HID` to `VEN_0488`, so VoodooI2CHID matches by `_CID`.

## Audio

macOS 26 removed `AppleHDA.kext`, so the stack is `Lilu -> AppleALC ->
SimpleHDA`. The split is strict:

- **SimpleHDA** restores the AppleHDA binary, its `IOHDAFamily`,
  `AppleHDAController`, `DspFuncLib`, `AppleHDAHardwareConfigDriver`
  plugins, resource redirect, HAL redirect and localization. It carries no
  ALC289 policy and is not patched by this repo.
- **AppleALC** owns every ALC289 policy hook: layout 93, the `PathMapID
  289` platform graph, the `HDAConfigDefault` pin/EAPD data, the
  `ALCUserClientProvider`, and the `performPowerStateChange` wake replay.
- **Lilu** provides the shared patcher; SimpleHDA and AppleALC do not route
  the same AppleHDA functions.

`DisableLinkeditJettison` is true.

The 7430 uses **ALC289 layout 93**. This is the layout verified on the same
model (SimpleHDA issue #6), not a graph inferred from another XPS. SimpleHDA
serves AppleHDA resources from its own embedded payload, so its stock layout
93 (a different codec, `PathMapID 57`) is never used: AppleALC's
`layoutLoadCallback` and `platformLoadCallback` replace the requested
resource with the ALC289 layout and `PathMapID 289` before AppleHDA parses
it.

The runtime-registered AppleHDA is the timing problem. SimpleHDA links the
embedded binary and registers it with `OSKext::withPrelinkedInfoDict`; AppleALC
sees it through `onKextLoad` while the kmod is created, before
`AppleHDA::start`. `src/patches/applealc/runtime/01-runtime-applehda-routes.patch`
makes that deterministic:

- AppleHDA's load callback records the image and installs the power,
  pin-config, layout and platform hooks immediately, so they are in place
  before `AppleHDA::start`, even though SimpleHDA registers the binary
  before the controller publishes its codec nubs.
- Codec discovery is lazy: `layoutLoadCallback`, `platformLoadCallback`
  and `patchPinConfig` call `ensureCodecs()` when the list is still empty.
  Those callbacks only run after AppleHDA has matched a codec, so the nub
  is present and `grabCodecs()` does not spin.
- `performPowerStateChange`, `initializePinConfigDefaultFromOverride`,
  `layoutLoadCallback` and `platformLoadCallback` use `routeMultipleLong`,
  so the AppleHDA route chain stays valid if another plugin ever needs the
  same functions.

The result is published as `alc-applehda-hooks` (`installed` / `failed`) on
the AppleALC service for one-line diagnosis with `ioreg -rc AppleALC`.

`src/patches/applealc/pinconfig/02-alc289-output-enable.patch` adds the three
`0x707` pin-output enables for nodes `0x14`, `0x17` and `0x21` to the
ALC289 layout 93 boot and wake config. That is the policy the retired
SimpleHDA seed used to carry; it now lives in AppleALC's `HDAConfigDefault`.

AppleALC's `patchPinConfig` then publishes the matching ALC289
`HDAConfigDefault` entry (EAPD, pin-output verbs, `AFGLowPowerState` 3 and
`WakeConfigData`) on the codec during `initializePinConfig`, and its
`performPowerChange` hook replays the wake verbs after Deep Idle. No build
step writes into SimpleHDA's payload, layout, manifest or signature.

HDEF carries `layout-id` and `apple-layout-id` 93. AppleALC reads
`layout-id`; Lilu reports `apple-layout-id` to AppleHDA. Both are set in
`DeviceProperties`, and `boot-args` does not repeat `alcid`. Verify after wake
with `alc-verb 0x14 0x0F0C 0` (`0x02`) and `alc-verb 0x14 0x0F07` (`0x40`).

From the local ALC289 codec dump (subsystem `1028:0B0C`):

| Function | Pin | Path |
|---|---|---|
| Internal speaker | `0x14` | -> DAC `0x02` |
| Headphone jack | `0x21` | -> DAC `0x03` (headphone volume control) |
| Internal mic | `0x12` | -> mux `0x24` -> ADC `0x07` |
| Headset mic | `0x19` | -> mixer `0x23` -> ADC `0x08` |
| Headphone mic (alt) | `0x1b` | -> ADC `0x09` path |
| Line out | `0x16` | present but not wired on this chassis |

Layout 93 covers the dump:

```text
input  0: 0x07 -> 0x24 -> 0x12        (internal mic)
input  1: 0x08 -> 0x23 -> 0x13/0x19   (headset mic)
output 0: 0x14 -> 0x02, 0x21 -> 0x03  (speaker + headphone)
```

VoodooHDA in `/Library/Extensions` is the alternate driver, not part of the
EFI. UEFI audio stays off (`UEFI > Audio > AudioSupport = false`); there is
no boot chime.

## USB

The PCH xHCI is `8086:51ed`. macOS matches the class natively, but the
600-series PCH still needs the focused `AppleUSBXHCISPT` personality for
reliable startup; `XHCI-unsupported.kext` provides that one personality.

The working stack is Reference A's: `XHCI-unsupported` (`AppleUSBXHCISPT`),
`USBToolBox`, and `UTBDefault`. `USBToolBox` removes the firmware RHUB
definitions and `UTBDefault` attaches it to every xHCI controller. No custom
port map is injected. macOS enumerates the controller's 16 ports and applies
its 15-port limit; the ports that matter on this chassis are inside it:
USB-A `HS03`/`SS01`, webcam `HS06`, fingerprint `HS08`, Bluetooth `HS10`.

A custom `UTBMap` with `port-count 15` was the failure mode:
`AppleUSBXHCI::createPorts` rejected the controller's speed table and
`start()` powered the controller to D3, so no ports existed. The no-map
stack is the known-good configuration on this model.

Read from `/sys/kernel/debug/usb/xhci/` on the 7430:

| Controller | Ports | Notes |
|---|---|---|
| `00:14.0` PCH, `8086:51ed` | 1-12 USB2, 13-16 USB3 | 16 ports total |
| `00:0d.0` Thunderbolt, `8086:461e` | 1 USB2, 2 USB3 | the two USB-C ports |

The runtime ACPI namespace is `HS01..HS10`, `USR1`, `USR2`, `SS01..SS04`.
`USR1`/`USR2` are redirection ports at hardware indexes 11/12, not physical
connectors.

| Port | Name | Type |
|---|---|---|
| 1, 2, 4, 5, 7, 9 | `HS01`, `HS02`, `HS04`, `HS05`, `HS07`, `HS09` | 0, USB 2 Type-A |
| 3 | `HS03` | 3, USB 3 Type-A, the USB-A port |
| 6, 8, 10 | `HS06`, `HS08`, `HS10` | 255, internal |
| 13 | `SS01` | 3, USB 3 Type-A, USB-A SuperSpeed |
| 14-15 | `SS02` to `SS03` | 3, PCH SuperSpeed lanes, no confirmed connector |
| `TXHC` 1-3 | `HS01`, `SS01`, `SS02` | 9, USB-C |

The USB-A assignment is from Reference A, confirmed there with a `1a40:0101`
USB 2.0 hub on PCH root port **3** (`HS03`); its SuperSpeed lane is `SS01`.
Both USB-C ports are on `TXHC`. Re-check on another unit with Linux; the port
that reports `CCS` is the one in use.

## Graphics (Iris Xe)

`WhateverXe.kext` is built from 0.8.7 plus the feature series under
`src/patches/whateverxe/`. The `power` patches make `-wex-s0-csb-resync` real.
The `display` patches add the internal panel's eDP link handling. The
`graphics` patches add opt-in Tiger Lake GPU-reset recovery (`-wex-tgl-gpurec`,
`-wex-tgl-gpurec-halt`, `-wex-tgl-stampfix`), the submit/IRQ hot-path
(per-submit telemetry off unless `-wex-diag`, cached boot flags, GSYNC steady
state), the bounded context-teardown barrier, and the flush-notify re-check
(`-wex-fence-kick`). The `media` patches add the VA plug-in null-slot guard
(`-wex-va-nullguard`). The signed WhateverXe-Graphics package provides `AppleIntelTGLGraphics.kext`,
`AppleIntelTGLGraphicsFramebuffer.kext` and `AppleIntelTGLCompat.kext`; it is
installed inside macOS, not in the EFI.

`-disablegfxfirmware` is required on this GPU, not optional: with firmware
loading enabled, the driver reports `Failed to load graphics firmware binary,
STATUS = 0x830000EC`, leaves the firmware version at `0.0.0.0`, and
`IntelAccelerator` never probes (the display falls back to
`IONDRVFramebuffer` with 7 MB and swapped colors). This is the same failure
reported upstream for the Latitude 7430's `0x46A8` in WhateverXe #64 and for
TGL in #48; it is still open. The flag makes the driver use its supported
host-side scheduler fallback instead.

The 7430's mobile TGL framebuffer takes WEX's Display13 path
(`processDisplay13Framebuffer`), not `processKextFull`. Because mobile
ADL/RPL sets `adlnNativeRequested`, that path already installs
`xelpInstallHostRPS` and publishes `N97HostRPSReady = Yes`; on this machine
the host RPS answer is RP0, not a missing clock. `TGLHostRPSReady` is only
the name used by the other TGL path, so its absence is not evidence of a
missing hook. The `graphics/12` patch is a fallback for any Display13 path
where `adlnNativeRequested` is false, not the fix for the 7430.

The measured cost on this machine is the signed `impostor.dylib` in the
Graphics package: it runs `dladdr` on every Metal render pass
(`IGRenderPass::initWithDescriptor`), which `sample`s as
`dyld3::MachOLoaded::findClosestSymbol`. Upstream #147 measures it at about
a fifth of WindowServer's active CPU time. `scripts/03-build-graphics.py`
patches `impostor.dylib` in place: it replaces the `dladdr`/`strlen`/`strcmp`
sequence with the bundle's precise `_xe_inSharedCache` predicate. Callers in
the dyld shared cache (Metal.framework, CoreDisplay) get the real descriptor;
only the Tiger Lake driver, which is outside the cache, gets the old-layout
copy and the `0xd0` fixup. The native call, descriptor/TLS copy and `0xd0`
fixup stay intact. The bundle is re-sealed and signed, so it ships through the
separate `build-graphics` workflow rather than the kext series.

The 7430's internal eDP panel (a Sharp `LQ140M1` on this unit) is an eDP 1.4
**optional-link-rate** sink:
`DPCD 0x001` (`MAX_LINK_RATE`) is `0`, and the real rates are the little-endian
entries in `SUPPORTED_LINK_RATES` at `0x010` (1.62, 2.16, 2.43 and 2.70 Gbps).
The source selects one by writing `LINK_RATE_SET` (`0x115`) and keeping
`LINK_BW_SET` (`0x100`) at `0`; the firmware, the GOP and Linux i915 all do
this. Apple's framebuffer only knows the legacy `MAX_LINK_RATE` /
`LINK_BW_SET` codes, reads `0x100 = 0`, computes bit rate 0 and fails phase 1.

`src/patches/whateverxe/display/` restores the missing interpretation at the AUX boundary,
only for the internal panel's DDI:

- reads of `0x001`, the extended `0x2201` and `0x100` return the legacy code of
  the panel's own rate (derived from the `0x010` table, not hard-coded);
- a donor write of `LINK_BW_SET` becomes `LINK_RATE_SET = <index>` followed by
  `LINK_BW_SET = 0`, preserving the lane count written alongside it;
- the Linux/GOP training details are applied as well: the training interval's
  bit 7 is not a delay, ASSR/TPS4 are presented as the firmware presents them,
  the receiver is set to D0 and 8b/10b before the link configuration, and
  `TRAINING_PATTERN_SET` is sent with `TRAINING_LANEx_SET` after the DDI buffer
  leaves idle.

External DP and HDMI keep their native codes; the translation is gated on the
VBT panel DDI.

The firmware-trained path is available as `-wex-edp-keep`. When the firmware's
pipe already runs the requested image over a live eDP SST link, WEX caps the
donor's view of the panel to the firmware's rate and depth (HBR / 8 bpc when
unknown), reports "no register update" from `hwRegsNeedUpdate`, and lets the
donor do only a partial modeset. It requires `UEFI > Output > Resolution = Max`
so the firmware link is the native timing. `-wex-edp-blank` is the matching
display-sleep mode: the panel stays powered and the link keeps running, and
only scanout stops. The default build uses the optional-rate path; the keep
path is the firmware-trained mode for a panel that will not retrain.

## Sleep (S0ix / Deep Idle)

Sleep is Deep Idle, not S3. Three things are required and all are in the EFI:

1. `SSDT-DEEPIDLE` + `S0ixStandby.kext` (v0.6.7, built from the pinned commit).
2. `-s0ixnogpureset` and `hcpower=4,2` (IntelHybridCores).
3. **Ice Lake CPUID spoof** in `Kernel > Emulate` (`Cpuid1Data`
   `5QYHAAAAgAAAAAAAAAAAAA==`). Without it XCPM parks at core C6, the package
   stays at PC6 and S0ix residency is 0 %. With it the reference machine
   reports PC10 at 97 to 99 % and ~0.9 W asleep.

Keyboard and trackpad wake need `DeepIdleInputWake.kext` (v1.0.0, a Lilu
plugin from S0ixStandby): it reopens the 8042 keyboard and the VoodooI2C
trackpad line across the Deep Idle halt and masks the trackpad again on the
way out. It loads after Lilu, VoodooPS2Controller and VoodooI2C and needs no
boot argument.

`WhateverXe.kext` is built from 0.8.7 plus brandonedley's csb-resync patch and
the feature series under `src/patches/whateverxe/`, so `-wex-s0-csb-resync`, the
internal panel's optional-rate handling and the Tiger Lake GPU-reset recovery
exist. Stock 0.8.7 has none of them. With `-s0ixnogpureset` the GPU keeps its
retained CSB state across wake instead of being reset.

Lid wake uses `LID0._PRW`, which returns a real GPE (`PPRW()` →
`EEAC(0x03,0)`, level 3). `-s0ixecwake` is the wake mode for laptops without
`_PRW`; it also arms battery/AC/thermal EC events and can cause dark wakes,
so it is **not** set.

BIOS must have **C-States Control = Enabled** and **Lid Switch = Enabled**,
or package C-states stay at 0 % and the lid is invisible to macOS. See
[BIOS](BIOS.md).

## Wi-Fi and Bluetooth

`ForbiddenItlwm.kext` (0.7.0-beta.1, Tahoe build, `MinKernel 25.0.0`)
replaces `AirportItlwm.kext` and adds AWDL, so AirDrop, Handoff and Universal
Clipboard work. `BTLEAdvFixup.kext` supplies Bluetooth LE advertising and
**replaces `IntelBTPatcher.kext`**: both hook the same function and Lilu
panics if two plugins do. Do not load `AirportItlwm` next to
`ForbiddenItlwm`, and do not load `IntelBTPatcher` next to `BTLEAdvFixup`.

`IntelBluetoothFirmware` is pinned to `lshbluesky/IntelBluetoothFirmware`
(2.5.3) rather than upstream 2.5.0. The code is the same, but upstream still
ships the 2023 AX211 firmware blobs (`ibt-0040-0041.sfi`); the controller
stays in bootloader mode and `bluetoothd` loops on `HCI initialization
failed`. The fork carries the 2026 blobs, where the `0040` and `1040`
variants are the same image.

From 0.7.0-alpha.2 the AirDrop flag set is on by default, so the EFI only
needs:

```text
-btleadv                 # BTLEAdvFixup on
-itlawdlnocoexmulti      # keep the radio on the router's channel (~345 Mbps)
itlwm_he=1               # Wi-Fi 6
```

On top of that this build turns on the non-test experimental AirDrop features:
`-itlawdlamsdurx`, `-itlawdlamsdutx`, `-itlawdlpeerhandoff` and
`-btleadvnodupfilter`. **Throughput is the priority**: AirDrop shares the
router's channel instead of taking a dedicated one, which keeps downloads at
the ~345 Mbps measured with `-itlawdlnocoexmulti`.

Upstream issue #20 (`SSM_EVENT_FW_LOADED` missed at boot) is still open in
beta.1; toggle Wi-Fi off and on once after a boot that misses it. Before a
macOS update, boot once without `-btleadv`.

## Input

The Latitude 7430 2-in-1 has an **ALPS `0488:101A`** touchpad over I2C-HID plus a Wacom
`056A:498D` touchscreen, so `VoodooI2CHID` + `VoodooInjector` is the correct
stack (not VoodooRMI, which is for Synaptics).

Two source fixes are applied at build time:

- **VoodooGPIO TigerLake-LP `start()`.** The driver calls
  `VoodooGPIO::start()` instead of `VoodooGPIOIntel::start()`, so the Intel
  workloop, command gate and MMIO setup never run and `INTC1055` (Alder
  Lake-P) has no GPIO interrupts. The build fails if the one-line fix does not
  apply.
- **VoodooPS2 shutfix.** On Dell's EC-emulated 8042, a warm restart from
  macOS leaves the controller in macOS's state, so the keyboard is dead in the
  BIOS/picker until a cold boot. `src/patches/voodoops2/input/ps2-shutdown-state-fix.patch` hands
  the 8042 back in firmware state.

`VoodooInput` is loaded once as a standalone kext; the copies embedded in
VoodooI2C and VoodooPS2 are removed. No jumpfix patch is applied: the cursor
jump came from SMCDellDDV's shared workloop and is fixed in SMCDellDDV 1.0.5
(this build uses 1.0.8).

## Sensors

`SMCDellDDV` reads Dell's WMI `\_SB.AMWV.WMDV` for fan RPM and temperatures
(`F0Ac`, `TA0P`, `TA1P`, `TMA1`, `TZ0C`, `TZ1C`). It never writes fan control.

- Its own `IOWorkLoop`: a WMDV evaluation takes 85-200 ms, and on the shared
  platform workloop that stalls the I2C trackpad and makes the cursor jump.
- First poll is delayed 60 s after start so it does not race Wi-Fi
  initialisation. `ddvdelay=<seconds>` changes the delay, `ddvms=<ms>` the
  poll interval.
- `-ddvoff` disables the kext, `-ddvdbg` turns on its log. Use `-ddvoff` to
  tell a sensor problem from an ACPI one.

## Configuration

`scripts/05-make-efi.py` generates `out/EFI/EFI/OC/config.plist` from
`config/config.template.plist` and the values below. The template is the Dell
preset from Aniket601/Universal-AlderLake-IrisXe (BSD-3-Clause).

### Boot arguments

```text
npci=0x2000 -amfipassbeta
-allow3d -disablegfxfirmware -igfxdvmt
-wex-s0-csb-resync -s0ixnogpureset
-wex-tgl-gpurec -wex-tgl-gpurec-halt -wex-tgl-stampfix -wex-va-nullguard
-wex-fence-kick
-s0ixhdapm -s0ixishpm -s0ixl12 -s0ixclkpm -s0ixwifipm -s0ixpwrbtnwake -s0ixrefclk -s0ixd3
-itlawdlamsdurx -itlawdlamsdutx -itlawdlpeerhandoff -btleadvnodupfilter
-itlwmwpa3 -btleadv -itlawdlnocoexmulti itlwm_he=1 hcpower=4,2
alcverbs=1 shda-lang=en
```

| Argument | Why |
|---|---|
| `npci=0x2000` | avoids the PCI configuration hang seen on the 7430 |
| `-amfipassbeta` | allows the pinned AMFIPass 1.4.1 on Darwin 24 and later |
| `-allow3d` | WEX 3D acceleration |
| `-disablegfxfirmware` | required on this GPU (GuC load fails otherwise) |
| `-igfxdvmt` | DVMT is fixed at 60 MB on the 7430 |
| `-wex-s0-csb-resync` | keeps GPU CSB state across Deep Idle (patched WEX) |
| `-s0ixnogpureset` | let the retained CSB survive; pair with the WEX patch |
| `-wex-tgl-gpurec` | restore the render-domain registers a GPU reset wipes, so the native reset path completes instead of livelocking (patched WEX) |
| `-wex-tgl-gpurec-halt` | halt the sibling render engine before the shared GDRST, then resume it, matching the hardware reset sequence |
| `-wex-tgl-stampfix` | complete a stamp that never retires on an otherwise idle engine, so a hung client gets an error instead of freezing the system |
| `-wex-va-nullguard` | skip empty renderer slots in the VA plug-in instead of dereferencing them |
| `-wex-fence-kick` | re-check a missed flush-notify after 200 µs, so fence completion does not wait for the 100 ms timer |
| `-s0ixhdapm` | HDA clock gating during Deep Idle (ADL-P tested, audio returns) |
| `-s0ixishpm` | ISH power-gates itself; the 7430's ISH is `51fc`, a known ID |
| `-s0ixl12` | PCI-PM L1.2 on root-port links, so an idle NVMe does not hold PC3 |
| `-s0ixclkpm` | experimental, with `-s0ixl12`: enables CLKREQ# on links whose endpoint advertises it, so they can enter PCI-PM L1.2 |
| `-s0ixwifipm` | puts the CNVi Wi-Fi function in D3 for the halt (drop first if Wi-Fi does not return) |
| `-s0ixpwrbtnwake` | makes sure PWRBTN_EN is armed for Deep Idle |
| `-s0ixrefclk` | PCH display reference-clock workaround at Deep Idle |
| `-s0ixd3` | keeps driverless PCI functions in D3hot (upstream recommends it) |
| `-itlawdlamsdurx` / `-itlawdlamsdutx` | A-MSDU packing for iPhone transfers |
| `-itlawdlpeerhandoff` | hands the AirDrop Block Ack session over from an idle device |
| `-btleadvnodupfilter` | Bluetooth sees the iPhone's link request immediately |
| `-itlwmwpa3` | WPA3-Personal (SAE/H2E, PMF); without it WPA3-only APs are refused |
| `-btleadv` | BTLEAdvFixup: Bluetooth LE advertising for AirDrop |
| `-itlawdlnocoexmulti` | AirDrop shares the radio channel by default; this restores ~345 Mbps down |
| `itlwm_he=1` | Wi-Fi 6 on ForbiddenItlwm |
| `hcpower=4,2` | IntelHybridCores: P/E mode 4 on battery, 2 on charger |
| `alcverbs=1` | AppleALC keeps the codec user client available for `alc-verb` |
| `shda-lang=en` | SimpleHDA serves the English AppleHDA device names |

The ALC289 layout is set in `DeviceProperties`, not in `boot-args`; see
[Audio](#audio).

`-wex-diag` enables the per-submit WEX telemetry; it is off by default and only for one-boot debugging. `-wex-no-teardown-drain` opts out of the bounded context-teardown barrier; both are diagnostic-only.

The eDP optional-rate path is the default and needs no argument. `-wex-edp-keep`
is a one-boot mode for a panel that will not retrain; it needs
`UEFI > Output > Resolution = Max`. `-wex-edp-blank` keeps display sleep from
tearing the link down. Neither is in the shipped string.

Every feature flag that applies to this model and does not remove another
feature is enabled. Test, debug and logging flags are left out, as are options
that only trade one feature away for another; those are listed in
[TROUBLESHOOTING](TROUBLESHOOTING.md#diagnostic-boot-args).

Sleep is **enabled**: the config no longer ships a disabled-sleep default, and
the post-install step sets `disablesleep 0`. All applicable non-test
experimental S0ix features are on.

The verbose debug trio (`-v keepsyms=1 debug=0x100`) is **not** in the shipped
`boot-args`; booting is quiet now. Add it back for one boot when collecting a
panic or a failed-boot log.

Test-only ForbiddenItlwm flags (`-itlawdlstatest`, `itlsim*`) are deliberately
**not** enabled: upstream labels them as diagnostics that can restart the
firmware, and `itlsimslotskip` as "never for daily use". `itlawdlsched=3` is
also omitted because it is a debug logging level, and `itlawdlpooltype=2`
because it replaces Tahoe's working packet-pool default.

Other experimental S0ix flags are excluded for a reason, not by oversight:
`-s0ixacnortc` disables RTC wake while charging, `-s0ixlanpm`/`-s0ixlans0ix`
need a wired Intel NIC (this 2-in-1 has none), and `s0ixltrignore` requires a
per-device mask. `-s0ixecwake` stays off because `LID0._PRW` already arms the
lid.

Lid wake comes from `LID0._PRW`, so `-s0ixecwake` is not set. Add
`-vi2c-force-polling` **only** if the trackpad or touchscreen get no
interrupts on the default GpioInt path.

### DeviceProperties

iGPU at `PciRoot(0x0)/Pci(0x2,0x0)`:

```text
model                     = "Intel Iris Xe Graphics"
built-in                  = 00
AAPL,slot-name            = "built-in"
framebuffer-patch-enable  = 01000000
framebuffer-stolenmem     = 0000C003
hda-gfx                   = "onboard-1"
```

Do **not** set `device-id` or `AAPL,ig-platform-id`; WEX selects `46A8`
natively.

Audio at `PciRoot(0x0)/Pci(0x1F,0x3)`:

```text
layout-id         = 5D000000   # 93 little-endian
apple-layout-id   = 5D000000   # 93 little-endian
hda-gfx           = "onboard-1"
```

Integrated Sensor Hub at `PciRoot(0x0)/Pci(0x12,0x0)`:

```text
compatible = "pci8086,a182"
```

`ISHD._ADR` is `0x00120000` in the 7430 DSDT, matching `00:12.0`
(`8086:51fc`). The reference EFI points at `Pci(0x17,0x0)`, which does not
exist on this model; binding the compatible string there would do nothing.

### SIP

`csr-active-config = 0x803`. This is what AMFIAnchor + WhateverXe-Graphics
require. Keep AMFI enabled. AMFIAnchor and its injector grant CoreTrust exec
trust for the project CA. AMFIPass 1.4.1 is loaded without a kernel range and
needs `-amfipassbeta` on Darwin 24 and later, but on macOS 26.7.3 it does not
clear `cs_require_lv` by itself: WindowServer still logs `mapping process is a
platform binary, but mapped file is not` and refuses to map the re-signed
Metal bundle. The EFI therefore also enables the two OCLP kernel patches
`Disable Library Validation Enforcement` (`_cs_require_lv` -> `return 0`) and
`Disable _csr_check() in _vnode_check_signature`. Do not add `amfi=0x80`.

### SMBIOS

`MacBookPro16,2`. Generate your own serials with GenSMBIOS and never commit
`config.plist`. `scripts/04-personalize.py` stores them in
`local/smbios.env` (0600, gitignored); `scripts/05-make-efi.py` reads that
file automatically and also accepts `--smbios-file`, `--serial/--mlb/--uuid/--rom`
or the `SMBIOS_*` environment variables. `ROM` is the AX211 MAC address,
which `04-personalize.py` reads automatically.

### Kext order

1. `Lilu`: everything else hooks it.
2. `VirtualSMC` + `SMCBatteryManager` + `SMCProcessor` + `SMCLightSensor` +
   `SMCDellDDV`.
3. `WhateverXe`, then `AMFIAnchor`, then `AMFIAnchorInjector` (codeless),
   then `AMFIPass`. AMFIPass must come after the anchor and injector so the
   exec policy is installed first. `IntelHybridCores` comes with the
   CPU/kext block.
4. `AppleALC`, then `SimpleHDA` (Tahoe audio restore).
5. `VoodooInput` (standalone, once), then `VoodooI2C`, `VoodooI2CHID`, then
   `VoodooInjector`.
6. `VoodooPS2Controller` + its `VoodooPS2Keyboard` plugin for the internal
   PS/2 keyboard. Only that plugin is shipped:
   `VoodooPS2Mouse` would only match a PS/2 mouse/trackpoint and
   `VoodooPS2Trackpad` only matches PS/2 ALPS/Elantech/Synaptics touchpads, but
   the 7430's ALPS touchpad is I2C-HID and already handled by VoodooI2C.
   The controller's embedded `VoodooInput` is removed so it cannot duplicate
   the standalone one.
7. `XHCI-unsupported` (claims `8086:51ed`), then `USBToolBox` + `UTBDefault`.
   `UTBDefault` must come after `USBToolBox`; it links against it.
8. `ForbiddenItlwm`, then `IntelBluetoothFirmware`, `BTLEAdvFixup`,
   `BlueToolFixup`, `S0ixStandby`.

`BTLEAdvFixup` replaces `IntelBTPatcher` (same hook; Lilu panics if both
load). Never enable `WhateverGreen` together with `WhateverXe`.

## Build pipeline

| Stage | Where | Why |
|---|---|---|
| DSDT dump, SSDT authoring, `iasl` | Linux or macOS | `iasl` is portable |
| `config.plist` generation, EFI assembly | Linux or macOS | Python `plistlib` |
| VoodooInjector plist | Linux or macOS | text/plist |
| Kext compilation | macOS | needs `xcrun`, MacKernelSDK, Xcode CLT |
| Graphics package install | macOS | signed payloads + AuxKC |
| Hardware testing | the laptop | no substitute |

A QEMU macOS VM can compile kexts but cannot test Iris Xe acceleration (no
iGPU passthrough); use it only as a build box.
