# 7430-hackintosh

A reproducible, machine-specific macOS stack for the **Dell Latitude 7430 2-in-1**
(Alder Lake-U, Iris Xe `46A8`), built by combining the best maintained upstream
projects instead of forking one.

> **Status: work in progress.** This repo is being built from a real DSDT dump and
> codec graph. Nothing here is a finished installer yet. Read `docs/PLAN.md`.

## Target hardware

| Component | Value |
|---|---|
| Model | Dell Latitude 7430 2-in-1 (chassis type 31) |
| CPU | Intel Core i7-1265U (2P + 8E, 12 threads) |
| iGPU | Intel Iris Xe `8086:46A8` rev `0x0C`, 96 EU |
| Panel | 1920×1080 eDP touch |
| Touchscreen | Wacom `056A:498D` (`\_SB.PC00.I2C0.TPL0`) |
| Touchpad | ALPS `0488:101A` (`\_SB.PC00.I2C1.TPD0`) |
| Audio | Realtek ALC289 `10EC:0289`, subsystem `1028:0B0C` |
| Wi-Fi | Intel AX211 `8086:51F0` (soldered) |
| Bluetooth | Intel AX211 `8087:0033` |
| Fingerprint | Broadcom BCM58200 `0A5C:5843` (**unsupported on macOS**) |
| Storage | WD SN530 NVMe |

## Stack

| Layer | Upstream | Role |
|---|---|---|
| Graphics | [WhateverXe](https://github.com/b00t0x/WhateverXe) + [Graphics](https://github.com/b00t0x/WhateverXe-Graphics) | Iris Xe Metal 2 acceleration |
| EFI scaffold | [Universal-AlderLake-IrisXe](https://github.com/Aniket601/Universal-AlderLake-IrisXe) | OpenCore base, Dell preset, ACPI templates |
| ACPI | **this repo** | 7430 2-in-1 SSDTs from our own DSDT |
| Input | [VoodooI2C](https://github.com/VoodooI2C/VoodooI2C) + [VoodooI2CHID](https://github.com/VoodooI2C/VoodooI2CHID) + [VoodooInjector](https://github.com/Qonfused/VoodooInjector) | ALPS trackpad + Wacom touchscreen |
| Audio | [AppleALC](https://github.com/acidanthera/AppleALC) | custom ALC289 layout |
| Audio restore | [SimpleHDA](https://github.com/laobamac/SimpleHDA) | brings AppleHDA back on Tahoe 26 |
| Wi-Fi | [ForbiddenItlwm](https://github.com/retropineaple/ForbiddenItlwm) | AX211 Wi-Fi 6 + AirDrop/AWDL |
| Bluetooth | [IntelBluetoothFirmware](https://github.com/OpenIntelWireless/IntelBluetoothFirmware) + BTLEAdvFixup | AX211 Bluetooth + BLE advertising |
| USB | [USBToolBox](https://github.com/USBToolBox/kext) + **our map** | 15-port map, ADL-P PCH `51ed` binding |
| Sleep | [S0ixStandby](https://github.com/labrouss/S0ixStandby) | Deep Idle sleep |
| Scheduling | [IntelHybridCores](https://github.com/rodgod-rr/IntelHybridCores) | P/E core affinity (`hcpower=4,2`) |
| Sensors | **SMCDellDDV** (`kexts/`) | Dell WMI fan RPM + temperatures |
| Touch tools | [xe-toque](https://github.com/JulioNectar/Hackintosh-XPS13Plus-IrisXe-Tahoe) | touchscreen gestures |

**Every kext is compiled from the tip of its upstream default branch**, pinned
by commit in `deps/sources.lock`. There are no release fallbacks: only
OpenCore and the WhateverXe-Graphics package are binaries.
`./scripts/fetch-deps.sh --latest` moves every pin forward.
[`docs/COMPARISON.md`](docs/COMPARISON.md) records the cross-check against the
two other published 7430 EFIs.

## Quick start

```sh
# 1. fetch pinned sources + release binaries (Linux or macOS)
./scripts/fetch-deps.sh

# 2. compile our SSDTs (needs acpica's iasl)
./scripts/build-acpi.sh

# 3. build the custom kexts + tools (macOS only; CI does this too)
./scripts/build-kexts.sh

# 4. store SMBIOS outside the repo, assemble out/EFI, verify
./scripts/personalize.sh --serial C02XXXXXXXXX --mlb C02XXXXXXXXXXXXXXX --apply
./scripts/verify.sh
```

CI builds the kexts on `macos-26-intel` and uploads `7430-EFI` and
`7430-custom-kexts`. See `.github/workflows/build-kexts.yml`.

Detailed steps, including the post-install WhateverXe Graphics package and the
SimpleHDA ordering, are in [`docs/BUILD.md`](docs/BUILD.md).

## Repo layout

```
acpi/src/        SSDT sources compiled by iasl
audio/           custom ALC289 AppleALC layout
kexts/           static codeless kexts (XHCI-unsupported)
usb/             USB port map, source for UTBMap.kext
patches/         VoodooInjector plist, VoodooPS2 and WhateverXe patches
tools/           wifi-boot watchdog (userspace, macOS)
scripts/         fetch / build / assemble / verify
deps/            pinned source commits + release hashes
config/          config.plist template + boot args
docs/            plan, build, testing, rollback, comparison
```

## Reference builds

This stack was cross-checked file-by-file against the two published Latitude
7430 EFIs. Read them yourself:

- **[iqsanfm/Dell-Latitude-7430-Hackintosh](https://github.com/iqsanfm/Dell-Latitude-7430-Hackintosh)**
  — the primary reference: i7-1265U, Iris Xe `46A8`, macOS Tahoe 26.7.1
  (25G241), BIOS 1.41.0. Same SKU as this machine, with full docs on
  [kexts](https://github.com/iqsanfm/Dell-Latitude-7430-Hackintosh/blob/main/docs/KEXTS.md),
  [ACPI](https://github.com/iqsanfm/Dell-Latitude-7430-Hackintosh/blob/main/docs/ACPI.md),
  [boot-args](https://github.com/iqsanfm/Dell-Latitude-7430-Hackintosh/blob/main/docs/BOOT-ARGS.md)
  and [sleep](https://github.com/iqsanfm/Dell-Latitude-7430-Hackintosh/blob/main/docs/SLEEP.md).
- **[NebbaGiveUp/Dell-Latitude-7430-Hackintosh-OC-EFI](https://github.com/NebbaGiveUp/Dell-Latitude-7430-Hackintosh-OC-EFI)**
  — i7-1270P, Iris Xe `46A6`, Tahoe 26.7.3; its
  [`UTBMap.kext`](https://github.com/NebbaGiveUp/Dell-Latitude-7430-Hackintosh-OC-EFI/blob/main/EFI/OC/Kexts/UTBMap.kext/Contents/Info.plist)
  and AppleALC + SimpleHDA path were checked against ours.

What was adopted and what was kept is in
[`docs/COMPARISON.md`](docs/COMPARISON.md).

## Safety

- Never commit real SMBIOS serials (`SystemSerialNumber`, `MLB`, `SystemUUID`, `ROM`).
- Never commit a dumped DSDT/SSDT set from your own machine; only authored `.dsl` sources.
- Keep a known-good EFI and a USB installer.

## Licenses

Our original scripts/docs are MIT. Borrowed SSDTs, kexts and tools keep their
upstream licenses — see `NOTICE.md`. WhateverXe/NootedGreen-derived code is
**non-commercial** ("Thou Shalt Not Profit" for NootedGreen).
