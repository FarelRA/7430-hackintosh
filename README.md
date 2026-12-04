# 7430-hackintosh

A reproducible OpenCore EFI for the **Dell Latitude 7430 2-in-1** (Alder
Lake-U, Iris Xe `46A8`), assembled from maintained upstream projects plus
model-specific ACPI, audio and USB data.

[![build-kexts](https://github.com/FarelRA/7430-hackintosh/actions/workflows/build-kexts.yml/badge.svg)](https://github.com/FarelRA/7430-hackintosh/actions/workflows/build-kexts.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![macOS: Tahoe 26](https://img.shields.io/badge/macOS-Tahoe%2026-blue)](https://www.apple.com/macos/)
[![Status: validated in recovery](https://img.shields.io/badge/status-validated%20in%20recovery-green)](#status)

> **Validated on a Latitude 7430 2-in-1.** The Tahoe 26.7.1 Recovery
> environment boots from USB with the internal display, trackpad, touchscreen,
> USB and Wi-Fi working. Per-subsystem state is in
> [docs/TESTING.md](docs/TESTING.md); the install flow is in
> [docs/INSTALL.md](docs/INSTALL.md).

## Table of contents

- [Status](#status)
- [Features](#features)
- [Requirements](#requirements)
- [Installation](#installation)
- [Usage](#usage)
- [Project layout](#project-layout)
- [Documentation](#documentation)
- [Contributing](#contributing)
- [License](#license)
- [Acknowledgements](#acknowledgements)

## Status

The EFI builds end-to-end in CI on `macos-26-intel`: every SSDT compiles,
every kext builds from its pinned source commit, and `06-verify.py` passes.
The userspace Graphics payload is patched, re-sealed and signed by
`build-graphics.yml`. The same EFI boots the Tahoe 26.7.1 Recovery environment from USB.

The tree currently carries the audio ownership split: AppleALC installs the
runtime AppleHDA layout, pin-config and power hooks, and SimpleHDA only
restores the AppleHDA binary and resources. Patch application and the Python
checks pass locally; the split still needs a macOS/CI rebuild and a hardware
boot before the audio rows below can move off "needs installed macOS".

| Subsystem | Expected | Validation |
|---|---|---|
| Build (ACPI + kexts + EFI) | all SSDTs compile, every kext builds, `06-verify.py` passes | **Last CI build passed**; the audio split needs a rebuild |
| OpenCore boot | picker appears, recovery starts, ACPI loads without `AE_ALREADY_EXISTS` | **Verified in Recovery** |
| Graphics / Metal | Iris Xe accelerated, Metal supported | Patched and signed in CI; needs installed macOS for runtime validation |
| Internal display / brightness | 1920×1080 eDP 1.4 optional-rate panel, PNLF + BrightnessKeys | Panel runs on the firmware framebuffer; the WEX eDP path handles the handover once the framebuffer loads |
| Audio | speakers, headphone jack, internal/headset mic | Needs installed macOS |
| Trackpad | ALPS pointer, tap, gestures | **Verified in Recovery** |
| Touchscreen / pen | Wacom touch point, hover + pressure if pen | **Verified in Recovery** |
| Keyboard | all keys, Fn brightness/volume, warm-restart fix | Needs the shipped `VoodooPS2Keyboard` plugin; verify on your unit |
| Wi-Fi / AirDrop | AX211 Wi-Fi 6, AWDL, AirDrop/Handoff | Wi-Fi verified in Recovery; AWDL/AirDrop need installed macOS |
| Bluetooth | AX211 pairs mouse/keyboard/TWS | Needs installed macOS |
| Sleep / S0ix | PC10 > 90 %, wake by power button/lid | **Enabled**; verify on your unit |
| USB | PCH + TXHC ports, USB-A on `HS03`/`SS01` | `XHCI-unsupported` + `USBToolBox` + `UTBDefault`; verify on your unit |
| Battery / fan / temps | battery %, `SMCDellDDV` fan RPM/temps | Needs installed macOS |
| NVMe / camera | NVMe I/O, UVC camera | Needs installed macOS |
| Fingerprint | BCM58200 | Unsupported (Linux only) |

The detailed checks are in [docs/TESTING.md](docs/TESTING.md).

## Features

- **Graphics:** WhateverXe + WhateverXe-Graphics for Iris Xe `46A8`; the WEX
  eDP patch trains the internal panel at its eDP 1.4 optional rate, with
  `-wex-edp-keep` as the firmware-trained mode. The TGL stability patch adds
  GPU-reset recovery (`-wex-tgl-gpurec`) so a hung render engine does not take
  the whole system down. `AMFIAnchor` + injector cover CoreTrust exec policy
  and `AMFIPass` covers the AMFI library-validation path, so the re-signed
  Metal bundle maps into WindowServer without `amfi=0x80`.
- **ACPI:** SSDT pack from the 7430 DSDT, including `SSDT-7430-I2C`
  for the dual I2C-HID touch devices and `SSDT-DEEPIDLE` for S0ix.
- **Audio:** AppleALC ALC289 layout `93` + SimpleHDA (Tahoe has no
  `AppleHDA.kext`). SimpleHDA only restores the AppleHDA binary and
  resources; AppleALC owns the layout, pin config and wake hooks.
- **Input:** VoodooI2C + VoodooI2CHID + VoodooInjector for ALPS `0488:101A`
  and Wacom `056A:498D`; VoodooPS2 shutfix for warm restarts.
- **Wi-Fi / AirDrop:** ForbiddenItlwm + BTLEAdvFixup (no `IntelBTPatcher`).
- **USB:** `XHCI-unsupported.kext` (`AppleUSBXHCISPT`) plus `USBToolBox` and
  `UTBDefault` for the Alder Lake-P PCH `8086:51ed`; no custom port map.
- **Sleep:** enabled by default; S0ixStandby + Ice Lake CPUID spoof + WEX
  csb-resync patch, experimental S0ix flags on, lid wake from `LID0._PRW`,
  keyboard/trackpad wake via `DeepIdleInputWake`.
- **Sensors / scheduling:** SMCDellDDV fan and temperatures, SMCLightSensor
  over `SSDT-ALS0`, IntelHybridCores `hcpower=4,2`.

Every compiled kext is built from the tip of its upstream default branch,
pinned by commit in [`deps/sources.lock`](deps/sources.lock). The plist-only USB
kexts are built from source. Only OpenCore, WhateverXe-Graphics and AMFIPass
are downloaded binaries; AMFIPass has no public source tree and is pinned to a
commit and path inside the OCLP repository.

## Requirements

| Stage | Needs |
|---|---|
| Fetch and assemble | Linux or macOS, `git`, `python3` (stdlib only), network |
| ACPI | `iasl` from acpica |
| Kext build | macOS with Xcode command-line tools |
| Flashing | a FAT32 USB stick (200 MB+) |

## Installation

```sh
# 1. fetch sources (latest by default) + release binaries
./scripts/00-fetch-deps.py

# 2. compile the SSDTs (needs iasl)
./scripts/01-build-acpi.py

# 3. build the custom kexts and tools (macOS only; CI does this too)
./scripts/02-build-kexts.py

# 4. patch and sign the macOS Graphics payload (macOS only; CI does this too)
./scripts/03-build-graphics.py

# 5. store SMBIOS in local/ (writes local/smbios.env)
./scripts/04-personalize.py \
  --serial C02XXXXXXXXX \
  --mlb C02XXXXXXXXXXXXXXX

# 6. assemble out/EFI, verify
./scripts/05-make-efi.py
./scripts/06-verify.py
```

`06-verify.py` exits 2 when only the placeholder SMBIOS serial is outstanding;
that is expected before you personalize. Then copy `out/EFI/EFI` to a FAT32
stick and boot it. Full steps, the macOS-side Graphics package, SimpleHDA
ordering, flashing and post-install are in
[docs/INSTALL.md](docs/INSTALL.md).

## Usage

By default every source moves to the tip of its default branch and the lock
is rewritten. Use `--pinned` for the commits in `deps/sources.lock`:

```sh
./scripts/00-fetch-deps.py --pinned
```

Rebuild after a source or lock change:

```sh
./scripts/02-build-kexts.py     # macOS
./scripts/05-make-efi.py
./scripts/06-verify.py
```

Download the CI build instead of building locally:

```sh
gh run list --workflow build-kexts --limit 1
gh run download <run-id> -n 7430-EFI -D /tmp/7430-EFI
gh run download <run-id> -n 7430-custom-kexts -D /tmp/7430-kexts
```

The artifact carries placeholder SMBIOS values; personalize it or edit
`PlatformInfo > Generic` before real use.

## Project layout

```text
src/acpi/       SSDT sources, compiled to out/acpi/*.aml
src/patches/    <project>/<category>/ patch series
src/graphics/   userspace impostor.dylib patch spec
src/kexts/      kext source trees
config/         OpenCore config template
scripts/        00-fetch-deps .. 07-test-hardware (03 = Graphics payload)
deps/           pinned commits, release manifest and hashes
docs/           install, testing, troubleshooting, BIOS, design, comparison
local/          your DSDT dump + smbios.env (gitignored; only README is tracked)
```

`vendor/` and `out/` are generated and gitignored. `local/` holds this
machine's own inputs (DSDT dump, SMBIOS values); only its README is tracked.

## Documentation

| Document | What it covers |
|---|---|
| [docs/INSTALL.md](docs/INSTALL.md) | fetch, ACPI, kext build, SMBIOS, flashing, post-install |
| [docs/BIOS.md](docs/BIOS.md) | required firmware settings |
| [docs/TESTING.md](docs/TESTING.md) | status table and per-subsystem checks |
| [docs/GRAPHICS-PATCH.md](docs/GRAPHICS-PATCH.md) | userspace `impostor.dylib` patch and signing |
| [docs/CI.md](docs/CI.md) | CI workflows, artifacts and signing secrets |
| [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) | build and runtime symptoms |
| [docs/DESIGN.md](docs/DESIGN.md) | why this stack, ACPI, audio, USB, sleep, configuration |
| [docs/COMPARISON.md](docs/COMPARISON.md) | cross-check against the two published 7430 EFIs |

## Contributing

This is a model-specific build for the Latitude 7430 2-in-1; fixes that are not
specific to one unit are welcome.

1. Open an issue with the symptom, the command or subsystem, and the relevant
   log (`ioreg`, `dmesg`, OpenCore log, build output).
2. Keep technical decisions and the kext list stable unless the change is the
   point of the PR.
3. Run the local checks before sending a change:

   ```sh
   python3 -m py_compile scripts/*.py scripts/lib/*.py \
     src/kexts/smcdellddv/build.py
   ./scripts/05-make-efi.py
   ./scripts/06-verify.py
   ```

4. Never commit `vendor/`, `out/`, `local/`, or a real serial.

## License

Our original scripts and docs are MIT; see [LICENSE](LICENSE). Borrowed SSDTs,
kexts and tools keep their upstream licenses, listed in [NOTICE.md](NOTICE.md).
WhateverXe/NootedGreen-derived code is **non-commercial** ("Thou Shalt Not
Profit" for NootedGreen).

## Acknowledgements

- [b00t0x/WhateverXe](https://github.com/b00t0x/WhateverXe) and
  [WhateverXe-Graphics](https://github.com/b00t0x/WhateverXe-Graphics) for Iris
  Xe acceleration.
- [iqsanfm/Dell-Latitude-7430-Hackintosh](https://github.com/iqsanfm/Dell-Latitude-7430-Hackintosh)
  is the primary reference: i7-1265U, Iris Xe `46A8`, Tahoe 26.7.1, BIOS
  1.41.0. Same SKU; the target 7430 runs BIOS 1.44.0, and the SSDT renames
  target that DSDT.
- [NebbaGiveUp/Dell-Latitude-7430-Hackintosh-OC-EFI](https://github.com/NebbaGiveUp/Dell-Latitude-7430-Hackintosh-OC-EFI)
  targets i7-1270P, Iris Xe `46A6`, Tahoe 26.7.3; its USB and AppleALC
  paths inform ours.
- [Aniket601/Universal-AlderLake-IrisXe](https://github.com/Aniket601/Universal-AlderLake-IrisXe)
  for the OpenCore base and ACPI templates, and the upstream kext authors
  listed in [NOTICE.md](NOTICE.md).

What was adopted from each reference and what was kept is in
[docs/COMPARISON.md](docs/COMPARISON.md).
