# Install

Build the EFI, write it to a USB stick, boot, and finish the macOS-side
installs. Start at the [README](../README.md); the reasoning behind each
choice is in [DESIGN](DESIGN.md).

## Requirements

| Stage | Needs |
|---|---|
| Fetch and assemble | `git`, `python3` (stdlib only), network access |
| ACPI | `iasl` from [acpica](https://www.acpica.org/): `sudo pacman -S acpica`, `brew install acpica`, or your distro's package |
| Kext build | macOS with Xcode command-line tools (`xcodebuild`, `xcrun`) |
| Flashing | a 200 MB+ FAT32 USB stick |

The build runs on Linux for fetch, ACPI and assembly; kext compilation is
macOS-only. CI does the same steps on `macos-26-intel`.

## 1. Fetch dependencies

```sh
./scripts/01-fetch-deps.py
```

This clones every source tree into `vendor/`, moves each one to the tip of its
default branch, initializes the VoodooI2C submodules, links `MacKernelSDK`
into each consumer, downloads the pinned release binaries into
`vendor/releases/` (hashes in `deps/releases.lock.json`), fetches the pinned
boot-chime asset into `vendor/ocbinarydata/`, and rewrites
`deps/sources.lock`.

Use the locked commits instead (what CI does):

```sh
./scripts/01-fetch-deps.py --pinned
```

`--only NAME` limits source work to one repository, and `--force`
re-downloads the release binaries and the boot-chime asset.

## 2. Compile the ACPI pack

```sh
./scripts/02-build-acpi.py
```

Output: `out/acpi/*.aml`, assembled from `src/acpi/*.dsl`. `--check`
compiles to a temporary directory; `--clean` removes `out/acpi` first.
`scripts/05-verify.py` re-checks that every OpenCore rename still matches
exactly once in your local DSDT dump (`local/dsdt.dat`). After a BIOS update,
re-dump the DSDT and re-run verify.

## 3. Build the kexts (macOS)

```sh
./scripts/03-build-kexts.py
```

Builds every kext from the pinned source commit. `--only NAME` builds one
step, `--clean` removes previous build output, and `--jobs N` sets the
parallel job count (default: CPU count). The AppleALC layout step is included:

| Output | Source | Note |
|---|---|---|
| `Lilu.kext` | acidanthera/Lilu | also the SDK headers every other kext compiles against |
| `VirtualSMC.kext` + `SMCBatteryManager` / `SMCProcessor` / `SMCLightSensor` | acidanthera/VirtualSMC | light sensor reads `SSDT-ALS0` |
| `NVMeFix`, `RestrictEvents`, `BrightnessKeys`, `CpuTscSync`, `ECEnabler` | acidanthera / averycblack | |
| `BlueToolFixup.kext` | acidanthera/BrcmPatchRAM | |
| `VoodooPS2Controller.kext` | acidanthera/VoodooPS2 + `src/patches/voodoops2-shutfix.patch` | keyboard survives a warm restart |
| `VoodooInput.kext` | acidanthera/VoodooInput | one standalone copy, loaded before VoodooI2C/VoodooPS2 |
| `AppleALC.kext` | acidanthera/AppleALC + `src/audio/layout143.xml` | the ALC289 layout |
| `VoodooI2C.kext` + `VoodooI2CHID.kext` | VoodooI2C/VoodooI2C | VoodooGPIO TigerLake-LP `start()` fix applied here |
| `VoodooInjector.kext` | Qonfused/VoodooInjector + `src/patches/voodooinjector/Info.plist` | ALPS + Wacom personalities |
| `IntelBluetoothFirmware.kext` | OpenIntelWireless | AX211 firmware |
| `ForbiddenItlwm.kext` + `BTLEAdvFixup.kext` | retropineaple/ForbiddenItlwm | Tahoe build |
| `SimpleHDA.kext` | laobamac/SimpleHDA | restores AppleHDA on Tahoe |
| `IntelHybridCores.kext` | rodgod-rr/IntelHybridCores | P/E scheduler |
| `SMCDellDDV.kext` | `src/kexts/SMCDellDDV-src` | Dell WMI fan/temperature |
| `AMFIAnchor.kext` + injector | b00t0x/AMFIAnchor | injector is codeless |
| `WhateverXe.kext` | b00t0x/WhateverXe + `src/patches/whateverxe-csb-resync.patch` + `src/patches/whateverxe-edp.patch` + `src/patches/whateverxe-tgl-stability.patch` | makes `-wex-s0-csb-resync`, the eDP link handling and the Tiger Lake GPU-reset recovery real |
| `S0ixStandby.kext` | labrouss/S0ixStandby | Deep Idle sleep |
| `DeepIdleInputWake.kext` | labrouss/S0ixStandby | keyboard and trackpad wake from Deep Idle |
| `USBToolBox.kext` | USBToolBox/kext | + generated `UTBMap` |
| `xe-toque.app` | JulioNectar/XPS13Plus | touchscreen gestures (userspace) |

`04-make-efi.py` only looks in `out/kexts/`
and `src/kexts/`; if a kext is missing, the build failed. Only OpenCore and
the WhateverXe-Graphics package are release binaries.

## 4. Generate SMBIOS and assemble the EFI

Do **not** commit real serials. Generate them once with
[GenSMBIOS](https://github.com/corpnewt/GenSMBIOS) for `MacBookPro16,2`, then
store them in the ignored `local/` directory and build:

```sh
./scripts/00-personalize.py \
  --serial C02XXXXXXXXX \
  --mlb C02XXXXXXXXXXXXXXX \
  --apply
```

`00-personalize.py` validates the lengths, generates `SystemUUID` with
`uuid.uuid4()` and derives `ROM` from the AX211 MAC address when they are
omitted, and writes `local/smbios.env` (0600, gitignored). It builds
the EFI by default; `--no-apply` skips that, `--show` prints what is stored,
`--file PATH` changes the location, and `--force` overwrites an existing file.

Check the serial at [checkcoverage.apple.com](https://checkcoverage.apple.com).
A generated serial must come back **invalid**; if it belongs to a real Mac,
generate another one. Never commit or upload a `config.plist` containing it.

`04-make-efi.py` also accepts `--smbios-file PATH` or the `SMBIOS_*` environment
variables, `--out DIR` and `--no-utbmap` (debugging only; reuse the existing
map). Output is `out/EFI/` (the ESP root) plus `out/EFI.sha256`.

```sh
./scripts/05-verify.py
```

`05-verify.py` returns 0 on success, 1 on a real failure, and 2 when only the
placeholder SMBIOS serial is outstanding. `--strict` turns that placeholder
warning into a failure. The CI step accepts 2 explicitly.

## 5. Flash and boot

1. Format the USB stick as **FAT32** with an `EFI` partition.
2. Copy `out/EFI/EFI` to the root of the stick, so the layout is
   `EFI/BOOT/BOOTx64.efi` and `EFI/OC/...`.
3. Boot the stick from the Dell F12 menu. Set the BIOS options in
   [BIOS](BIOS.md) first; C-States and Lid Switch matter.
4. Check the picker and the installer. `boot-args` is quiet by default; add
   `-v keepsyms=1 debug=0x100` on that boot if you need the text log. Use
   [TESTING](TESTING.md) to record results.
5. After macOS is installed, mount the internal ESP and copy the same `EFI/`
   there.

   If you dual-boot Linux from the same ESP (for example with Limine), check it
   read-only before and after copying and keep a backup:

   ```sh
   sudo fsck_msdos -n /dev/disk0s1       # macOS; Linux: sudo fsck.fat -n /dev/nvme0n1p1
   sudo cp -R /Volumes/ESP/EFI /Volumes/BACKUP/EFI-$(date +%F)
   ```

   A corrupted shared ESP can rename kext files to `FSCK0000.000` and cause a
   kernel panic with dead keyboard and trackpad. Do not run a repairing
   `fsck` on it while Linux and macOS both depend on it.

## 6. Post-install

### Graphics payloads

The EFI only contains `WhateverXe.kext` + AMFIAnchor. The signed graphics
payloads are installed **inside macOS**:

1. Boot Tahoe with `csr-active-config=0x803` (already set).
2. Open the pinned package that `01-fetch-deps.py` downloaded:

   ```sh
   open vendor/releases/whateverxe-graphics/payload/WhateverXe-Graphics-0.4.6.pkg
   ```

   `AutoPkg-Assets.pkg` is in the same directory for fresh installs; that path
   also needs `AutoPkgInstaller.kext` 1.0.4 in the EFI,
   `csr-active-config=0xA03` and `-autopkgbeta`.
3. Reboot and confirm the driver loaded:

   ```sh
   kmutil showloaded | grep -i TGL
   ```

   You should see `AppleIntelTGLCompat`, `AppleIntelTGLGraphics` and
   `AppleIntelTGLGraphicsFramebuffer`.

Do not enable `WhateverGreen.kext` together with `WhateverXe.kext`. Do not use
`AMFIPass`: WEX wants `AMFIAnchor.kext` + `AMFIAnchorInjector.kext` with AMFI
left enabled.

### Audio

macOS 26 dropped `AppleHDA.kext`; `SimpleHDA.kext` restores the native stack
so AppleALC can drive layout `143`. Load order is `Lilu → AppleALC →
SimpleHDA`, and `Kernel > Quirks > DisableLinkeditJettison` must be `true`
(it already is).

VoodooHDA 3.6.x in `/Library/Extensions` is the alternate driver: disable
`AppleALC.kext` and `SimpleHDA.kext`, install VoodooHDA, run
`sudo kmutil install --update-all`, approve it in Privacy & Security, reboot.

### Boot chime

The chime is UEFI, not macOS: it plays before the kernel starts and does not
involve AppleALC. `04-make-efi.py` copies `AudioDxe.efi` into
`EFI/OC/Drivers`, sets `UEFI > Audio > AudioSupport = true`, and installs
`EFI/OC/Resources/Audio/OCEFIAudio_VoiceOver_Boot.mp3`. The chime is
downloaded by `01-fetch-deps.py` from a pinned OcBinaryData commit; it is not
stored in this repo.

`AudioDevice` is `PciRoot(0x0)/Pci(0x1F,0x3)` (HDEF) and `PlayChime = Auto`
follows `SystemAudioVolume` / `StartupMute` in NVRAM. If the chime is silent,
raise `SetupDelay` (200–500 ms) or try `AudioOutMask` 2, 4 or 8 for the other
codec outputs. `05-verify.py` checks the driver, the switch and the asset.

### Wi-Fi watchdog

`ForbiddenItlwm` can miss `SSM_EVENT_FW_LOADED` at boot (upstream #20). Install
the one-shot watchdog that waits 240 s and toggles `en0` at most twice:

```sh
sudo sh tools/wifi-boot/install.sh     # remove: sudo sh tools/wifi-boot/uninstall.sh
```

### USB check

`UTBMap.kext` is generated from `src/usb/ports.json`. The USB-A connector is
confirmed as PCH root port **3** (`HS03`, USB 2 lane) with SuperSpeed on
`SS01` (port 13). Re-check on your unit:

```sh
./tools/probe-usb.py
# plug a USB device into USB-A, then
./tools/probe-usb.py
```

The port that turns `CCS` is the one to use. If it differs, edit
`src/usb/ports.json`, run `python3 scripts/04-make-efi.py`, and re-run verify.

### Sleep

Sleep (Deep Idle) is **enabled** in this build. Apply:

```sh
sudo pmset -a disablesleep 0
sudo pmset -a hibernatemode 0 standby 0 powernap 0 tcpkeepalive 0
```

The experimental S0ix flags (`-s0ixhdapm -s0ixishpm -s0ixl12 -s0ixclkpm -s0ixwifipm
-s0ixpwrbtnwake -s0ixrefclk`) are already in `boot-args`. Test one hour, then
overnight, before trusting it. To turn sleep off temporarily:

```sh
sudo pmset -a disablesleep 1
```

Details and the required BIOS settings are in
[DESIGN](DESIGN.md#sleep-s0ix--deep-idle) and [BIOS](BIOS.md).

## 7. Use the CI artifact

`.github/workflows/build-kexts.yml` runs the same steps on `macos-26-intel`
and uploads two artifacts:

| Artifact | Contents |
|---|---|
| `7430-EFI` | a complete `EFI/` tree, custom kexts already inside |
| `7430-custom-kexts` | the kexts we compile, plus `xe-toque.app` |

```sh
gh run list --workflow build-kexts --limit 1
gh run download <run-id> -n 7430-EFI -D /tmp/7430-EFI
```

The artifact has **placeholder SMBIOS values**. Either personalize before
uploading, or edit `EFI/OC/config.plist` → `PlatformInfo > Generic` after
downloading. Copy `EFI/` to the root of a FAT32 stick, boot once (add
`-v keepsyms=1 debug=0x100` only if you need the log), then move it to the
internal ESP.

Build errors are collected in [TROUBLESHOOTING](TROUBLESHOOTING.md).
