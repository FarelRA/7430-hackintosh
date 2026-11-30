# Build

Two halves: ACPI + config generation run anywhere (Linux/macOS), kext
compilation needs macOS with Xcode command-line tools.

## 1. Fetch everything

```sh
./scripts/fetch-deps.sh
```

This clones the source trees into `vendor/`, pins them to `deps/sources.lock`,
initializes the VoodooI2C submodules, and downloads the pinned release
binaries into `vendor/releases/` (hashes in `deps/releases.lock.json`).

Requirements: `git`, `python3` (stdlib only), network access.

## 2. Compile the ACPI pack

```sh
sudo pacman -S acpica      # Arch/CachyOS
# or: brew install acpica
./scripts/build-acpi.sh
```

Output: `acpi/aml/*.aml`. `scripts/verify.sh` re-checks that every OpenCore
rename still matches exactly once in your DSDT dump.

## 3. Build the custom kexts (macOS)

```sh
./scripts/build-kexts.sh
```

Builds, in order:

| Output | Source | Why we build it |
|---|---|---|
| `Lilu.kext` | acidanthera/Lilu | headers + `libkmod.a` for AppleALC |
| `AppleALC.kext` | acidanthera/AppleALC + `audio/ALC289/layout143.xml` | our ALC289 layout |
| `VoodooI2C.kext` | VoodooI2C/VoodooI2C | I2C-HID core + VoodooGPIO/VoodooI2CServices plugins |
| `VoodooI2CHID.kext` | in-tree satellite | event drivers |
| `VoodooInjector.kext` | Qonfused/VoodooInjector + `patches/voodooinjector/Info.plist` | per-device personalities for ALPS + Wacom |
| `S0ixStandby.kext` | labrouss/S0ixStandby | Deep Idle sleep |
| `xe-toque.app` | JulioNectar/XPS13Plus | touchscreen gestures (userspace) |

Everything else (OpenCore, VirtualSMC, WEX, AMFIAnchor, AirportItlwm,
IntelBluetooth, SimpleHDA, NVMeFix, …) comes pre-built from the pinned
releases.

## 4. Generate your SMBIOS and assemble the EFI

Do **not** commit real serials. Generate them once with
[GenSMBIOS](https://github.com/corpnewt/GenSMBIOS) for `MacBookPro16,2`, then
store them outside the repo and build:

```sh
./scripts/personalize.sh \
  --serial C02XXXXXXXXX \
  --mlb C02XXXXXXXXXXXXXXX \
  --apply
```

`personalize.sh` validates the lengths, takes `SystemUUID` from `uuidgen` and
`ROM` from the AX211 MAC address when they are omitted, and writes
`config/private/smbios.env` (0600, gitignored). `--show` prints what is
stored; `--rom`/`--uuid` override the defaults.

`make-efi.py` also accepts `--smbios-file PATH` or the `SMBIOS_*` environment
variables. Output is `out/EFI/` (the ESP root) plus `out/EFI.sha256`.

```sh
./scripts/verify.sh
```

## 5. Graphics install (after first boot)

The EFI only contains `WhateverXe.kext` + AMFIAnchor. The signed graphics
payloads are installed **inside macOS**:

1. Boot Tahoe with `csr-active-config=0x803` (already set).
2. Open the pinned package that `fetch-deps.sh` downloaded:

   ```sh
   open vendor/releases/whateverxe-graphics/payload/WhateverXe-Graphics-0.4.5.pkg
   ```

   (`AutoPkg-Assets.pkg` is in the same directory for fresh installs; that path
   also needs `AutoPkgInstaller.kext` 1.0.4 in the EFI and
   `csr-active-config=0xA03` plus `-autopkgbeta`.)
3. Reboot.

Do not enable `WhateverGreen.kext` together with `WhateverXe.kext`. Do not use
`AMFIPass`: WEX wants `AMFIAnchor.kext` + `AMFIAnchorInjector.kext` with AMFI
left enabled.

## 6. Audio on Tahoe

macOS 26 dropped `AppleHDA.kext`; `SimpleHDA.kext` (laobamac) restores the
native audio stack so AppleALC can drive layout `143`. Load order is
`Lilu → AppleALC → SimpleHDA`. `Kernel > Quirks > DisableLinkeditJettison`
must be `true` (it already is).

## 7. USB

Two kexts, both already in the EFI:

- `XHCI-unsupported.kext` (ours, `kexts/`) injects `AppleUSBXHCISPT` for
  `8086:51ed`. The Alder Lake-P PCH xHCI is not in Apple's own list, so
  without it macOS never binds `AppleUSBXHCI` to the PCH controller.
- `UTBMap.kext` is generated from `usb/ports.json` by
  `scripts/make-utbmap.py` (called by `make-efi.py`). It keeps the map at 13
  PCH ports, marks webcam/fingerprint/Bluetooth internal, and drops `SS04` so
  the controller stays under macOS's 15-port limit. `XhciPortLimit` stays off.

`usb/README.md` has the port table and how it was derived. To confirm the
USB-A connector:

```sh
./scripts/probe-usb.sh
# plug a USB stick into USB-A, then
./scripts/probe-usb.sh
```

The port that turns `CCS` is the one in `usb/ports.json` (currently 3).

## Troubleshooting

### `fatal error: 'stdint.h' file not found` (AppleALC)

AppleALC's kernel target uses `KERNEL_EXTENSION_HEADER_SEARCH_PATHS =
$(PROJECT_DIR)/MacKernelSDK/Headers` and Xcode compiles with `-nostdinc`.
`fetch-deps.sh` links `MacKernelSDK` into `Lilu`, `VoodooI2C` **and**
`AppleALC`; if you build from a partial tree, create the missing links:

```sh
for r in Lilu VoodooI2C AppleALC; do
  ln -sfn ../MacKernelSDK "vendor/$r/MacKernelSDK"
done
```

`build-kexts.sh` now fails fast if any of the three links is missing.

## 8. Wi-Fi alternative (A/B, not enabled)

We ship `AirportItlwm-Tahoe` 2.4.0-alpha: native Wi-Fi, no root patch, but no
AWDL. The published 1265U 7430 EFI instead runs **ForbiddenItlwm**
(`retropineaple`, 0.7.0-alpha.4) with HE enabled and reports AirDrop working.
To try it, replace `AirportItlwm.kext` with `ForbiddenItlwm.kext`
(`MinKernel 25.0.0`) and use:

```text
itlwm_he=1
-itlawdlcoexprobe -itlawdliface -itlawdlnativeup -itlawdlcoexrx
-itlawdlcoextx -itlawdlcoexdata -itlawdlmitx -itlawdlelicit
-itlawdlcaps -itlawdlsvcmerge -itlawdlawsync itlawdlintcoal=4
-itlawdlcoexbatx -itlawdlcoexpeerpause -itlawdlcoexbatrace
itlawdltxqueue=4096 -itlawdlnocoexmulti
```

One flag set at a time; keep the AirportItlwm EFI as the rollback.

## 9. Use the CI artifact

`.github/workflows/build-kexts.yml` runs the same steps on `macos-26-intel` and
uploads two artifacts:

| Artifact | Contents |
|---|---|
| `7430-EFI` | a complete `EFI/` tree, custom kexts already inside |
| `7430-custom-kexts` | the kexts we compile, plus `xe-toque.app` |

```sh
gh run list --workflow build-kexts --limit 1
gh run download <run-id> -n 7430-EFI -D /tmp/7430-EFI
```

The artifact has **placeholder SMBIOS values**. Either personalize before
uploading (run `personalize.sh` locally, then copy its values in), or edit
`EFI/OC/config.plist` → `PlatformInfo > Generic` after downloading. Copy
`EFI/` to the root of a FAT32 USB stick, boot it once with `-v`, then move it
to the internal ESP.
