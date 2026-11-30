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

Builds every kext from the pinned source commit (the tip of the default
branch, recorded in `deps/sources.lock`):

| Output | Source | Note |
|---|---|---|
| `Lilu.kext` | acidanthera/Lilu | also the SDK headers every other kext compiles against |
| `VirtualSMC.kext` + `SMCBatteryManager` / `SMCProcessor` | acidanthera/VirtualSMC | |
| `NVMeFix`, `RestrictEvents`, `BrightnessKeys`, `CpuTscSync`, `ECEnabler` | acidanthera / averycblack | |
| `BlueToolFixup.kext` | acidanthera/BrcmPatchRAM | |
| `VoodooPS2Controller.kext` | acidanthera/VoodooPS2 + `patches/voodoops2-shutfix.patch` | keyboard survives a warm restart |
| `VoodooInput.kext` | acidanthera/VoodooInput | one standalone copy, loaded before VoodooI2C/VoodooPS2 |
| `AppleALC.kext` | acidanthera/AppleALC + `audio/ALC289/layout143.xml` | our ALC289 layout |
| `VoodooI2C.kext` + `VoodooI2CHID.kext` | VoodooI2C/VoodooI2C | VoodooGPIO TigerLake-LP `start()` fix is applied here |
| `VoodooInjector.kext` | Qonfused/VoodooInjector + `patches/voodooinjector/Info.plist` | ALPS + Wacom personalities |
| `IntelBluetoothFirmware.kext` | OpenIntelWireless | AX211 firmware |
| `ForbiddenItlwm.kext` + `BTLEAdvFixup.kext` | retropineaple/ForbiddenItlwm | Tahoe build |
| `SimpleHDA.kext` | laobamac/SimpleHDA | restores AppleHDA on Tahoe |
| `IntelHybridCores.kext` | rodgod-rr/IntelHybridCores | P/E scheduler |
| `SMCDellDDV.kext` | `kexts/SMCDellDDV-src` | Dell WMI fan/temperature |
| `AMFIAnchor.kext` + injector | b00t0x/AMFIAnchor | injector is codeless |
| `WhateverXe.kext` | b00t0x/WhateverXe + `patches/whateverxe-csb-resync.patch` | makes `-wex-s0-csb-resync` real |
| `S0ixStandby.kext` | labrouss/S0ixStandby | Deep Idle sleep |
| `USBToolBox.kext` | USBToolBox/kext | + generated `UTBMap` |
| `xe-toque.app` | JulioNectar/XPS13Plus | touchscreen gestures (userspace) |

There is **no release fallback**. `make-efi.py` only looks in `out/kexts/`
and `kexts/`; if a kext is missing, the build failed. Only OpenCore and the
WhateverXe-Graphics package are release binaries.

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

If layout 143 produces no sound on first boot, try `alcid=13` then `93`
before changing the kext. **VoodooHDA 3.6.x in `/Library/Extensions` is the
proven fallback** — Reference A runs it on the same ALC289 — but it is a
userspace kext, needs SIP relaxed and does not survive as cleanly as AppleALC.
To use it: disable `AppleALC.kext` and `SimpleHDA.kext`, install
`VoodooHDA.kext` to `/Library/Extensions`, `sudo kmutil install --update-all`,
approve it in Privacy & Security, reboot.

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

## 8. Wi-Fi and AirDrop

`ForbiddenItlwm.kext` (Tahoe build, `MinKernel 25.0.0`) replaces
`AirportItlwm.kext` and adds AWDL, so AirDrop/Handoff work.
`BTLEAdvFixup.kext` supplies Bluetooth LE advertising and **replaces
`IntelBTPatcher.kext`** — both hook the same function and Lilu panics if two
plugins do. Both are built from source by `build-kexts.sh`.

From 0.7.0-alpha.2 the AirDrop flag set is on by default, so the only flags
we add are:

```text
-btleadv                 # BTLEAdvFixup on
-itlawdlnocoexmulti      # keep the radio on the router's channel (~345 Mbps)
itlwm_he=1               # Wi-Fi 6
```

Known upstream issues: Wi-Fi can miss `SSM_EVENT_FW_LOADED` on boot and need
a toggle (issue #20), and reconnecting after sleep takes 40–60 s. `tools/wifi-boot/`
installs a one-shot LaunchDaemon that waits 240 s and then toggles `en0` at
most twice:

```sh
sudo sh tools/wifi-boot/install.sh     # remove: uninstall.sh
```

Before a macOS update, boot once **without** `-btleadv`.

Rollback: put `AirportItlwm.kext` back (drop `-btleadv`) — see
`docs/ROLLBACK.md`.

## 9. Sleep (S0ix / Deep Idle)

Sleep is Deep Idle, not S3. Three things are required and all are in the EFI:

1. `SSDT-DEEPIDLE` + `S0ixStandby.kext`.
2. `-s0ixnogpureset` and `hcpower=4,2` (IntelHybridCores).
3. **Ice Lake CPUID spoof** in `Kernel > Emulate` (`Cpuid1Data`
   `5QYHAAAAgAAAAAAAAAAAAA==`). Without it XCPM parks at core C6, the package
   stays at PC6 and S0ix residency is 0 %.

Lid wake uses `LID0._PRW`, which returns a real GPE on this machine. The
experimental `-s0ixecwake` (EC GPE) is **not** set: it arms battery/AC/thermal
EC events too and is only needed on laptops whose lid has no `_PRW`.

`WhateverXe.kext` is built with brandonedley's csb-resync patch so
`-wex-s0-csb-resync` actually exists; with `-s0ixnogpureset` the GPU keeps
its retained CSB state across wake instead of being reset.

BIOS: **C-States Control = Enabled** and **Lid Switch = Enabled**, or package
C-states stay at 0 % and the lid is invisible to macOS.

The reference machine measures PC10 at 97–99 % and ~0.9 W while asleep. Start
with `sudo pmset -a hibernatemode 0 standby 0 powernap 0 tcpkeepalive 0` and
test one hour before trusting it.

## 10. Use the CI artifact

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
