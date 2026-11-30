# Latitude 7430 2-in-1 — "Best of All Worlds" Hackintosh Plan

Status: **analysis + design** (no build yet)
Author: research session, 2026-11-30
Target: Dell Latitude 7430 2-in-1 (convertible), CachyOS host for prep, macOS Tahoe target

---

## 1. Executive summary

The machine is now viable because the community solved Iris Xe acceleration in Oct–Nov 2026.
Instead of picking one project, we build a **composite stack**:

- **Graphics base:** `b00t0x/WhateverXe` + `WhateverXe-Graphics` (official releases, no fork unless a patch is needed)
- **EFI scaffolding:** `Aniket601/Universal-AlderLake-IrisXe` builder (Dell preset, ACPI, post-install suite)
- **Machine-specific ACPI:** authored here from **our own DSDT dump** (nobody has published a 7430 2-in-1 pack)
- **Input:** VoodooI2C + VoodooI2CHID + a **custom VoodooInjector** for ALPS `0488:101A` + Wacom `056A:498D`
- **Audio:** **custom AppleALC layout** for ALC289 `10EC:0289` / subsystem `1028:0B0C`, derived from the Linux codec graph
- **Wi-Fi:** AirportItlwm-Tahoe (laobamac fork) for AX211
- **Bluetooth:** IntelBluetoothFirmware + IntelBTPatcher + BlueToolFixup
- **Sleep:** S0ixStandby + `SSDT-DEEPIDLE` + WEX `-wex-s0-csb-resync`
- **Tools:** port `xe-toque` (touch gestures) from the JulioNectar stack

The differentiator is that **we can author the three things that are still missing for this exact model**:
ACPI (we have the DSDT), audio pin map (we have the codec dump), and dual-I2C-HID input (we have the ACPI paths).

---

## 2. Verified hardware (from this machine)

| Item | Value | Source |
|---|---|---|
| Model | Latitude 7430, chassis type 31 (**convertible/2-in-1**) | DMI |
| Board / SKU | `0G8YFK` A00 / `0B0C` | DMI |
| CPU | i7-1265U (6P+8E), 12 threads | lscpu |
| iGPU | Iris Xe `8086:46A8` rev `0x0C`, 96 EU | lspci |
| RAM | 2×8 GB DDR4-3200 (dual channel) | dmidecode |
| Panel | 1920×1080 eDP | DRM modes |
| Touchscreen | Wacom `056A:498D`, ACPI `\_SB.PC00.I2C0.TPL0`, `_CID=PNP0C50` | sysfs + DSDT |
| Touchpad | ALPS `0488:101A`, ACPI `\_SB.PC00.I2C1.TPD0`, `_CID=PNP0C50` | sysfs + DSDT |
| Audio | Realtek **ALC289** `10EC:0289`, subsystem `1028:0B0C`, HDA `8086:51C8` | codec dump |
| Wi-Fi | Intel AX211 `8086:51F0` (soldered, no WLAN slot) | lspci + Dell manual |
| Bluetooth | Intel AX211 `8087:0033` | lsusb |
| Fingerprint | Broadcom BCM58200 ControlVault 3 `0A5C:5843` | lsusb |
| Camera | Microdia `0C45:6A18` (UVC) | lsusb |
| Storage | WD SN530 NVMe | lsblk |
| Power | PEPD `PNP0D80` (LPS0) present; AWAC present; LID0 has `_PRW` | DSDT |
| Secure Boot | off | efivars |

**Consequence:** Broadcom Wi-Fi swap is impossible. AX211 + AirportItlwm is the only path.
Fingerprint is permanently unsupported on macOS (Linux only, via a proprietary TOD driver).

---

## 3. What each upstream project gives us (and what it doesn't)

| Project | Gives | Gaps for us | Decision |
|---|---|---|---|
| **WhateverXe 0.8.6** | Xe-LP acceleration, ADL-U `46A8`, eDP, brightness, USB-C DP, sleep resync | Needs `xcrun` to build; eDP on ADL-U "experimental" (but confirmed on 7430 by iqsanfm) | **Use official release**; fork only if we must patch |
| **WEX-Graphics 0.4.4** | Signed Apple driver payloads, AuxKC install | macOS-only pkg; requires AMFIAnchor + SIP `0x803`/`0xA03` | Use release |
| **Aniket Universal** | EFI builder, Dell preset, SSDT templates, post-install suite | ALC256 not ALC289; ALPS not ELAN; no 7430 ACPI | **Scaffold + adapt** |
| **JulioNectar/NootedGreen** | `xe-toque`, `xe-temp`, AudShim, s2idle notes, 7430 issue #40 | Graphics path is version-locked; `xe-temp` needs `debug.xepm.sensors`; AudShim is XPS SoundWire only | **Borrow tools/ACPI only** |
| **VoodooI2C/HID** | I2C-HID core + event drivers | Two I2C-HID devices race | **Add VoodooInjector** |
| **VoodooInjector** | Per-device IOKit personalities | ASUS-focused; needs our IDs | **Customize** |
| **AppleALC** | ALC289 stock layouts 11/12/13/15/23/33/68/69/87/93/99 | None matched to `1028:0B0C` | **Custom layout** |
| **AirportItlwm-Tahoe (laobamac)** | Native Tahoe Wi-Fi for AX211, no root patch | WPA3-only/AWDL limits | **Use** |
| **AirportItlwm-Tahoe (kgp-macPro)** | AWDL beta, AppleVTD | Requires OCLP-CustoMac root patches | Fallback/optional |
| **IntelBluetoothFirmware** | `8087:0033` in compat list | macOS 26 flakiness | **Use** |
| **S0ixStandby** | Real Deep Idle, GPU survives sleep | Lid wake needs `_PRW`; AC dark-wake hangs | **Use + test lid** |

---

## 4. Target architecture

```
OpenCore 1.0.8
├── ACPI (ours)
│   ├── SSDT-PLUG-ALT          CPU P/E topology + plugin-type
│   ├── SSDT-PNLF              backlight
│   ├── SSDT-AWAC              disable AWAC, enable legacy RTC
│   ├── SSDT-EC-USBX           EC + USB power
│   ├── SSDT-SBUS / MCHC       Dell SMBus/MCHC (if needed)
│   ├── SSDT-7430-I2C          force TPD0/TPL0 _STA under Darwin, keep original _CRS
│   ├── SSDT-USBX + UTBMap     USB map
│   ├── SSDT-DEEPIDLE          S0ix deep idle
│   └── SSDT-LIDWAKE           only if lid wake fails
├── Kexts
│   ├── Lilu, VirtualSMC, SMCBatteryManager, SMCProcessor
│   ├── WhateverXe 0.8.6 + AMFIAnchor + AMFIAnchorInjector
│   ├── AppleALC (custom ALC289 layout)
│   ├── VoodooI2C + VoodooI2CHID + VoodooInjector (custom)
│   ├── VoodooPS2Controller (keyboard)
│   ├── USBToolBox + UTBMap
│   ├── AirportItlwm-Tahoe
│   ├── IntelBluetoothFirmware + IntelBTPatcher + BlueToolFixup
│   ├── NVMeFix, CpuTopologyRebuild, BrightnessKeys, RestrictEvents
│   └── S0ixStandby
└── config.plist
    ├── DeviceProperties: iGPU (no device-id spoof), audio layout
    ├── boot-args: -allow3d -disablegfxfirmware -igfxdvmt -wex-s0-csb-resync ...
    └── csr-active-config: 0x803 (or 0xA03 for AutoPkg)
```

Key rule: **do not copy Julio's `device-id`/`AAPL,ig-platform-id` spoof** — WEX selects `46A8` natively and the 7430 report used no spoof.

---

## 5. Work packages

### WP0 — Repo + reproducible build (Linux)
- `scripts/fetch-deps.sh`: clone/pin upstream repos + download release assets (WEX, Graphics, AirportItlwm, IntelBT, AMFIAnchor, kexts).
- `scripts/make-efi.py`: assemble EFI from `efi/base` + `acpi/*.aml` + `kexts/` + generated `config.plist`; generate own SMBIOS via GenSMBIOS.
- `scripts/verify.sh`: `iasl` compile check, plist lint, SHA256 manifest, duplicate-kext check.
- Deliverable: `out/EFI/` reproducible from a clean checkout.

### WP1 — ACPI pack (Linux, iasl)
We already dumped and disassembled the DSDT (`acpi/dsdt.dsl`). Tasks:
1. Confirm AWAC/RTC, EC (`ECDV`), PEPD (`PNP0D80`), LID0 `_PRW`.
2. Author `SSDT-7430-I2C.dsl`:
   - Force `TPD0._STA` and `TPL0._STA` to `0x0F` under `_OSI("Darwin")`, else `XSTA()`.
   - Renames (exact AML bytes already extracted):
     - TPD0 `_STA`: `5f 53 54 41 00 a0 13 90 92 93 54 50 44 54` → `XSTA`
     - TPL0 `_STA`: `5f 53 54 41 00 a0 18 93 47 47 49 56 0c 05 00 02 09 01` → `XSTA`
     - optional `_CRS`/`_INI` renames if tests show the firmware resources are wrong.
   - Keep original `_CRS` (GpioInt) so VoodooI2C uses interrupts, not polling.
3. Adapt `SSDT-PLUG-ALT`, `SSDT-PNLF`, `SSDT-EC-USBX`, `SSDT-AWAC` from Aniket.
4. Build USB map with USBToolBox (needs Windows/Linux probe; can use `lsusb` + ACPI).
5. Compile all with `iasl` and drop into `acpi/`.

Acceptance: `iasl` clean; ACPI loads without `AE_ALREADY_EXISTS`; both HID devices appear in IOReg.

### WP2 — Audio: custom AppleALC layout (Linux XML + macOS build)
Codec graph from `audio/alc289-codec.txt`:

| Function | Node | Path |
|---|---|---|
| Internal speaker | `0x14` | → DAC `0x02` |
| Headphone | `0x21` (HP Out, jack) | → DAC `0x02` (or `0x03`) |
| Internal mic | `0x12` | → ADC `0x07`/mux `0x24` |
| Headset mic | `0x1b` | → ADC `0x08`/`0x09` |
| Line out | `0x16` | → DAC `0x02` |

Tasks:
1. Start from `AppleALC/Resources/ALC289/layout13.xml` + `Platforms13.xml` (closest Dell XPS map).
2. Rewrite node IDs/paths for the table above; keep DSP only if needed.
3. Add layout `143` (unused) as `layout143.xml`/`Platforms143.xml` + entry in `Resources/ALC289/Info.plist`.
4. Build AppleALC on macOS (`xcodebuild -project AppleALC.xcodeproj -scheme AppleALC`).
5. Fallback order for first boot: `alcid=13`, then `93`, then custom `143`.

Acceptance: speakers + internal mic work; headphone jack detectable; no codec init errors in `dmesg`/`log`.

### WP3 — Input: ALPS trackpad + Wacom touchscreen (Linux plist + macOS build)
1. `VoodooInjector/Info.plist`: add personalities for:
   - `0488:101A` → `VoodooI2CPrecisionTouchpadHIDEventDriver` (score high)
   - `056A:498D` → `VoodooI2CTouchscreenHIDEventDriver`
   - keep generic `VoodooI2CMultitouchHIDEventDriver` fallback.
2. Ensure `VoodooI2CHIDDevice` matches `_CID = PNP0C50` (it does).
3. Consider VoodooI2C PR #588 (`-vi2c-force-polling`) if GPIO interrupts don't fire; prefer interrupts first.
4. Port `xe-toque` (from JulioNectar) to recognize the Wacom touchscreen and add gestures; its only dependency is `VoodooI2CTouchscreenHIDEventDriver`.
5. Build VoodooI2C/VoodooI2CHID/VoodooInjector on macOS.

Acceptance: trackpad gestures + tap; touchscreen pointer + touch; pen optional.

### WP4 — Wi-Fi + Bluetooth (no compile)
1. Pin `laobamac/itlwm` `AirportItlwm-Tahoe` release (native, no root patch).
2. `IntelBluetoothFirmware` 2.5.0 + `IntelBTPatcher` + `BlueToolFixup` 2.7.6.
3. NVRAM BT props if needed (`bluetoothExternalDongleFailed`, `bluetoothInternalControllerInfo`).
4. Document fallback: `itlwm` + HeliPort; optional kgp-macPro AWDL build (requires OCLP-CustoMac).

Acceptance: Wi-Fi menu, WPA2/WPA2-WPA3, BT mouse/keyboard.

### WP5 — Sleep (Linux ACPI + kext + macOS test)
1. `SSDT-DEEPIDLE` (Darwin-only `LPS0`/`LXEN`).
2. `S0ixStandby.kext` + boot-args `-s0ixdbg` (optional), `-s0ixnogpureset` only if needed.
3. WEX `-wex-s0-csb-resync`.
4. `pmset -a hibernatemode 0 standby 0 powernap 0 tcpkeepalive 0`.
5. Test LID0 `_PRW`; add `SSDT-LIDWAKE` only if lid doesn't wake.
6. Measure with `s0ix-status.sh`.

Acceptance: sleep from Apple menu/power button; wake by power button (lid if possible); no panic; report power.

### WP6 — Tools (macOS build)
1. `xe-toque` port (touch gestures).
2. Temperature: WEX has no `debug.xepm.sensors`; options:
   - small `SMCProcessor`-based reader (may not see ADL),
   - or a tiny kext exposing MSRs (future),
   - or skip; not essential.
3. `xe-brilho` not needed (WEX native brightness via PNLF).
4. Post-install hardening from Aniket's `post-install.sh` (APNS/LinkQuality, LEA protection, pmset).

### WP7 — Validation matrix
For each subsystem: `pass / partial / fail` + evidence (`ioreg`, `system_profiler`, logs).
Include: GPU, internal display, brightness, HDMI/USB-C DP, audio, mic, jack, trackpad, touchscreen, pen, Wi-Fi, BT, camera, battery, sleep, USB, NVMe, iServices.

### WP8 — Docs + rollback
- `docs/BUILD.md`, `docs/TESTING.md`, `docs/ROLLBACK.md`.
- Keep a known-good EFI backup and a USB installer.

---

## 6. Build pipeline reality

| Stage | Where | Why |
|---|---|---|
| DSDT dump, SSDT authoring, `iasl` | **Linux (now)** | done/possible |
| `config.plist` generation, EFI assembly | **Linux (now)** | python plistlib |
| AppleALC layout XML, VoodooInjector plist | **Linux (now)** | text/plist |
| Kext compilation (AppleALC, VoodooI2C, VoodooInjector, S0ixStandby) | **macOS** (hackintosh or VM) | needs `xcrun`, MacKernelSDK, Xcode CLT |
| WEX compilation (only if we fork) | **macOS** | `ld -kext` |
| Graphics pkg install | **macOS** | signed payloads + AuxKC |
| Hardware testing | **the laptop** | no substitute |

**macOS VM option:** the host has KVM. A QEMU macOS VM can compile kexts and run `xcodebuild`, but it cannot test Iris Xe acceleration (no iGPU passthrough). Use it only as a build box. Note the Apple EULA caveat.

---

## 7. Risks and mitigations

| Risk | Likelihood | Mitigation |
|---|---|---|
| WEX eDP on this exact 2-in-1 panel differs from the reported 7430 | Low–Med | Test with `-wex-edp-keep`; fall back to 0.8.3; capture EDID |
| ALPS touchpad not handled by VoodooI2CHID | Med | VoodooInjector + polling; worst case a small ALPS override kext |
| Dual I2C-HID (trackpad + touchscreen) race | High | VoodooInjector personalities; test one device at a time |
| Custom AppleALC layout needs iteration | Med | Start from layout 13; A/B with 93; use `alcverbs=1` |
| Sleep panel relight / lid wake | Med–High | S0ixStandby + `-wex-s0-csb-resync`; accept power-button wake; `SSDT-LIDWAKE` |
| macOS 26 BT flakiness | Med | IntelBluetoothFirmware 2.5.0; BlueToolFixup 2.7.6 |
| Kext build environment | High effort | macOS VM or a borrowed Mac; script it |
| Non-commercial license (NootedGreen) | — | We only borrow userspace tools; check licenses per component |

---

## 8. Decisions needed

1. **macOS target:** Tahoe 26.7.1 (confirmed on 7430) vs Sequoia 15.8.x vs Ventura 13.7.8.
2. **Compile box:** macOS VM on this host vs the hackintosh itself vs another Mac.
3. **Graphics:** official WEX releases vs fork WEX for custom patches.
4. **Scope:** personal EFI for this laptop vs an upstreamable "Dell 7430 2-in-1" preset for the Universal framework.

---

## 9. Immediate next steps (after decisions)

1. `scripts/fetch-deps.sh` + `scripts/make-efi.py` scaffold.
2. Author and compile `SSDT-7430-I2C` + adapt the Aniket ACPI pack.
3. Generate `config.plist` (WEX requirements, no spoof).
4. Draft the custom ALC289 layout (XML) and VoodooInjector personalities.
5. Stand up the compile box and produce the first kext set.

---

## 10. Amendments after the DSDT and codec review (2026-11-30)

These supersede parts of the sections above; the work-package intent is
unchanged.

1. **Tahoe audio needs `SimpleHDA`.** macOS 26 removed `AppleHDA.kext`, so
   AppleALC alone is silent. Stack is now `Lilu → AppleALC → SimpleHDA`
   (laobamac, official release). The custom layout `143` still applies.
2. **AMFIPass is out.** WEX 0.8.6 wants `AMFIAnchor.kext` +
   `AMFIAnchorInjector.kext`, AMFI left enabled, `csr-active-config=0x803`
   (`03080000`). Do not add `amfi=0x80` or `ipc_control_port_options=0`.
3. **Graphics versions:** WEX 0.8.6 + WhateverXe-Graphics **0.4.5** (WEX docs
   say to use the latest of both).
4. **`SSDT-PLUG-ALT` is correct, not overkill.** The DSDT declares
   `PR00..PR3F` (64 `ACPI0007` devices), matching OpenCorePkg's 64-processor
   sample. The earlier "12 processors" note was the thread count, not the
   namespace.
5. **The I2C `_INI` methods must run.** They set `BADR`, `SPED`, `INT1/INT2`
   and `TPL0._HID`. The config renames `_INI`→`XINI` and the SSDT calls
   `XINI()`; forcing `_STA` alone is not enough.
6. **`GPI0._STA` is forced** to `0x0F` under Darwin (`SSDT-GPI0`), because the
   DSDT returns `0x08` when `GPHD == 1`.
7. **Audio map:** layout 13's `PathMaps` already match our dump
   (`0x07→0x24→0x12` mic, `0x08→0x23→0x19` headset, `0x14→0x02` speaker,
   `0x21→0x03` headphones). We keep it as `143` and only tune pin verbs later.
8. **USB map remains manual.** `USBToolBox.kext` is in the EFI; generate
   `UTBMap.kext` on Windows/Linux and add it after `USBToolBox`.
9. **EFI assembly is real:** `scripts/fetch-deps.sh` (pinned),
   `scripts/fetch-releases.py` (hashes), `scripts/make-efi.py`,
   `scripts/verify.sh`; CI produces `out/EFI` on `macos-26-intel`.

## 11. Amendments after the USB / cross-EFI review (2026-11-30, later)

Two published 7430 EFIs were read against this machine: `iqsanfm/…` (i7-1265U,
`46A8`, Tahoe 26.7.1 — the same SKU) and `NebbaGiveUp/…` (i7-1270P, `46A6`).
The following supersede the USB parts of §5/WP1 and WP4.

1. **`XHCI-unsupported.kext` is mandatory.** `8086:51ed` (ADL-P PCH xHCI) is
   not in Apple's `AppleUSBXHCIPCI` list; the working 7430 EFIs ship the
   RehabMan injector, and its 600-series personality covers `0x51ed8086`.
   Without it macOS never attaches `AppleUSBXHCI` to the PCH controller. We
   ship a focused, self-authored codeless kext in `kexts/`.
2. **The ACPI declares 24 ports, the controller has 16.** Runtime namespace:
   `HS01..HS10`, `USR1`, `USR2`, `SS01..SS04` (12 USB2 + 4 USB3). `USR1/2`
   are redirection ports at hardware indexes 11/12, not connectors. macOS's
   15-port limit would otherwise drop the SuperSpeed ports, so a map is
   required; `SS04` (index 16) is the one port left out.
3. **The USB map is generated, not manual.** `usb/ports.json` →
   `scripts/make-utbmap.py` → `UTBMap.kext`, rebuilt by `make-efi.py`.
   Internal ports 6 (webcam), 8 (BCM58200) and 10 (AX211 Bluetooth) are
   `255`; the USB-A connector is port 3, matching the published 7430 map and
   to be confirmed with `scripts/probe-usb.sh` on this unit.
4. **Our I2C hotpatch stands.** The reference EFIs rename `_ADR`/`_CRS` and
   re-declare them; on this machine `I2C0/I2C1` already expose `_ADR` at
   runtime, so the simpler `_INI`→`XINI` + forced `_STA` approach in
   `SSDT-7430-I2C` is sufficient. Both touch devices also carry
   `_CID = PNP0C50`, and `TPL0._HID` resolves to `WCOM498D`, `TPD0._HID` to
   `VEN_0488` — so VoodooI2CHID matches by `_CID`, as expected.
5. **`-s0ixnogpureset` is not added by default.** S0ixStandby 0.5.19 skips
   the GPU reset when WhateverXe reports `TGLS0SleepHookRouted`, and
   `-s0ixecwake` is experimental (no lid wake on the reference laptop). `LID0`
   has `_PRW`, so the default path should wake on lid.
6. **Wi-Fi alternative documented.** The 1265U reference uses
   ForbiddenItlwm 0.7.0-alpha.4 (`itlwm_he=1` + `-itlawdl*`) and reports
   AirDrop working; we stay on AirportItlwm-Tahoe 2.4.0-alpha (no AWDL) for
   now. `docs/BUILD.md` records the flag set for an A/B test.
7. **SMBIOS is stored outside the repo.** `scripts/personalize.sh` writes
   `config/private/smbios.env` (0600, gitignored), validates the lengths and
   derives `ROM` from the AX211 MAC; `make-efi.py --smbios-file` consumes it.
   `MacBookPro16,2` is confirmed by both reference EFIs.

## 12. Amendments after the full cross-check (2026-11-30, final)

Reference A is [iqsanfm/Dell-Latitude-7430-Hackintosh](https://github.com/iqsanfm/Dell-Latitude-7430-Hackintosh)
(i7-1265U, `46A8`, 26.7.1). `docs/COMPARISON.md` has the full table.

1. **Wi-Fi is ForbiddenItlwm 0.7.0-beta.1 + BTLEAdvFixup 0.9.9**, not
   AirportItlwm. AirDrop/AWDL work; `-btleadv` plus the new defaults are
   enough. `IntelBTPatcher` is removed because it hooks the same function as
   BTLEAdvFixup.
2. **Everything is compiled from the tip of its default branch**, not the last
   tag. That is what Reference A runs (Lilu 1.7.3, VoodooPS2 2.3.8,
   IntelBluetoothFirmware 2.5.1, …). `deps/sources.lock` pins the commits;
   `fetch-deps.sh --latest` moves them.
3. **VoodooGPIO TigerLake-LP `start()` bug** (`VoodooGPIO::start` instead of
   `VoodooGPIOIntel::start`) leaves `INTC1055` without interrupts. Patched at
   build time; without it the touch stack can only poll.
4. **VoodooPS2 shutfix** is applied so the internal keyboard survives a warm
   restart from macOS on Dell's EC-emulated 8042.
5. **WhateverXe is built from 0.8.6 + brandonedley's csb-resync patch**, so
   `-wex-s0-csb-resync` exists. Stock 0.8.6 has no such boot-arg.
6. **Sleep needs the Ice Lake CPUID spoof.** Without it XCPM stops at C6,
   the package stays at PC6 and S0ix is 0 %. With it: PC10 97–99 %.
7. **S0ixStandby is v0.6.1**, newer than either reference (0.5.19).
8. **Kept deliberately:** our own ACPI (no Olarila DSDT replacement), AppleALC
   layout 143 + SimpleHDA (VoodooHDA is the fallback), VoodooInjector (ALPS,
   not Synaptics/VoodooRMI), SIP `0x803`.

## 13. Final rulings (2026-11-30, last)

`docs/COMPARISON.md` has the full decision log. Summary:

1. **Every kext is built from the tip of its default branch.** No release
   fallbacks; only OpenCore and WhateverXe-Graphics are binaries.
2. **IntelHybridCores** (`hcpower=4,2`) replaces CpuTopologyRebuild.
3. **SMCDellDDV** replaces SMCDellSensors for fan RPM and temperatures.
4. **DeviceProperties merged:** ISH `compatible = pci8086,a182` and audio
   `AFGLowPowerState` added.
5. **Lid wake is `LID0._PRW`** (real GPE `EEAC(0x03,0)`, level 3);
   `-s0ixecwake` removed.
6. **Wi-Fi boot stall** handled by `tools/wifi-boot` (upstream #20 is still
   open in 0.7.0-beta.1).
7. **VoodooInput jumpfix not applied:** its cause was SMCDellDDV's shared
   workloop, fixed in 1.0.5; we build 1.0.8.
8. **BIOS settings documented** in `docs/BIOS.md`.

