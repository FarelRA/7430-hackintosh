# Install

Build the EFI, write it to a USB stick, boot, and finish the macOS-side
installs. Start at the [README](../README.md); the reasoning behind each
choice is in [DESIGN](DESIGN.md).

## Requirements

| Stage | Needs |
|---|---|
| Fetch and assemble | `git`, `python3` (stdlib only), network access |
| ACPI | `iasl` from [acpica](https://www.acpica.org/): `sudo port install acpica` (MacPorts, project default); alternatives: `sudo pacman -S acpica` on Arch, or your distro's package |
| Kext build | macOS with Xcode command-line tools (`xcodebuild`, `xcrun`) |
| Flashing | a 200 MB+ FAT32 USB stick |

The build runs on Linux for fetch, ACPI and assembly; kext compilation is
macOS-only. CI does the same steps on `macos-26-intel`.

## 1. Fetch dependencies

```sh
./scripts/00-fetch-deps.py
```

This clones every source tree into `vendor/`, moves each one to the tip of its
default branch, initializes the VoodooI2C submodules, links `MacKernelSDK`
into each consumer, downloads the pinned release binaries into
`vendor/releases/` (hashes in `deps/releases.lock.json`), and rewrites
`deps/sources.lock`.

Use the locked commits instead (what CI does):

```sh
./scripts/00-fetch-deps.py --pinned
```

`--only NAME` limits source work to one repository, and `--force`
re-downloads the release binaries.

## 2. Compile the ACPI pack

```sh
./scripts/01-build-acpi.py
```

Output: `out/acpi/*.aml`, assembled from `src/acpi/*.dsl`. `--check`
compiles to a temporary directory; `--clean` removes `out/acpi` first.
`scripts/06-verify.py` re-checks that every OpenCore rename still matches
exactly once in your local DSDT dump (`local/dsdt.dat`). After a BIOS update,
re-dump the DSDT and re-run verify.

## 3. Build the kexts (macOS)

```sh
./scripts/02-build-kexts.py
```

Builds every kext from the pinned source commit. `--only NAME` builds one
step, `--clean` removes previous build output, and `--jobs N` sets the
parallel job count (default: CPU count). AppleALC is built with the runtime
hook series from `src/patches/applealc/`; SimpleHDA is left unpatched:

| Output | Source | Note |
|---|---|---|
| `Lilu.kext` | acidanthera/Lilu | also the SDK headers every other kext compiles against |
| `VirtualSMC.kext` + `SMCBatteryManager` / `SMCProcessor` / `SMCLightSensor` | acidanthera/VirtualSMC | light sensor reads `SSDT-ALS0` |
| `NVMeFix`, `RestrictEvents`, `BrightnessKeys`, `CpuTscSync`, `ECEnabler` | acidanthera / averycblack | |
| `BlueToolFixup.kext` | acidanthera/BrcmPatchRAM | |
| `VoodooPS2Controller.kext` | acidanthera/VoodooPS2 + `src/patches/voodoops2/input/ps2-shutdown-state-fix.patch` | keyboard survives a warm restart |
| `VoodooInput.kext` | acidanthera/VoodooInput | one standalone copy, loaded before VoodooI2C/VoodooPS2 |
| `AppleALC.kext` | acidanthera/AppleALC + `src/patches/applealc/` | ALC289 layout, pin data and wake hooks for layout 93 |
| `VoodooI2C.kext` + `VoodooI2CHID.kext` | VoodooI2C/VoodooI2C | VoodooGPIO TigerLake-LP `start()` fix applied here |
| `VoodooInjector.kext` | Qonfused/VoodooInjector + `src/kexts/voodooinjector/Info.plist` | ALPS + Wacom personalities |
| `IntelBluetoothFirmware.kext` | OpenIntelWireless | AX211 firmware |
| `ForbiddenItlwm.kext` + `BTLEAdvFixup.kext` | retropineaple/ForbiddenItlwm | Tahoe build |
| `SimpleHDA.kext` | laobamac/SimpleHDA | restores the AppleHDA binary and resources on Tahoe; no ALC289 policy |
| `IntelHybridCores.kext` | rodgod-rr/IntelHybridCores | P/E scheduler |
| `SMCDellDDV.kext` | `src/kexts/smcdellddv` | Dell WMI fan/temperature |
| `AMFIAnchor.kext` + injector | b00t0x/AMFIAnchor | injector is codeless |
| `AMFIPass.kext` | OCLP 1.4.1 release | binary-only; patches AMFI library validation for the re-signed Metal bundle |
| `WhateverXe.kext` | b00t0x/WhateverXe + the feature series in `src/patches/whateverxe/` | makes `-wex-s0-csb-resync`, the eDP link handling and the Tiger Lake GPU-reset recovery real |
| `S0ixStandby.kext` | labrouss/S0ixStandby | Deep Idle sleep |
| `DeepIdleInputWake.kext` | labrouss/S0ixStandby | keyboard and trackpad wake from Deep Idle |
| `USBToolBox.kext` | USBToolBox/kext | + built `UTBDefault` |
| `xe-toque.app` | JulioNectar/XPS13Plus | touchscreen gestures (userspace) |

`05-make-efi.py` only looks in `out/kexts/`;
if a kext is missing, the build failed. Only OpenCore, the WhateverXe-Graphics
package and AMFIPass are release binaries. AMFIPass is binary-only in OCLP, so
it is staged from the pinned archive instead of compiled.

## 4. Build and sign the Graphics payload (macOS)

```sh
./scripts/03-build-graphics.py
```

This extracts the pinned WhateverXe Graphics package, patches the Tahoe
`impostor.dylib` to replace the per-render-pass `dladdr` caller check with the
bundle's `_xe_inSharedCache` predicate, signs the Metal driver bundle with the
AMFI anchor, and writes `out/graphics/`:

- `AppleIntelTGLGraphicsMTLDriver.bundle`
- `install.py`
- `SHA256SUMS`

The default signer is `/usr/bin/codesign` with a temporary keychain. It needs
`--ca-cert` and `--ca-key` (or `GRAPHICS_CA_CERT` / `GRAPHICS_CA_KEY`).
`--unsigned` produces a PR-validation bundle that AMFI will reject. Install
the signed bundle on the target macOS with:

```sh
sudo out/graphics/install.py
```

A future WhateverXe Graphics update replaces the bundle; rerun the script after
the update.

## 5. Generate SMBIOS and assemble the EFI

Do **not** commit real serials. Generate them once with
[GenSMBIOS](https://github.com/corpnewt/GenSMBIOS) for `MacBookPro16,2`, then
store them in the ignored `local/` directory and build:

```sh
./scripts/04-personalize.py \
  --serial C02XXXXXXXXX \
  --mlb C02XXXXXXXXXXXXXXX

./scripts/05-make-efi.py
```

`04-personalize.py` validates the lengths, generates `SystemUUID` with
`uuid.uuid4()` and derives `ROM` from the AX211 MAC address when they are
omitted, and writes `local/smbios.env` (0600, gitignored). `--show` prints
what is stored, `--file PATH` changes the location, and `--force` overwrites
an existing file. It does not build the EFI; `05-make-efi.py` reads
`local/smbios.env` automatically.

Check the serial at [checkcoverage.apple.com](https://checkcoverage.apple.com).
A generated serial must come back **invalid**; if it belongs to a real Mac,
generate another one. Never commit or upload a `config.plist` containing it.

`05-make-efi.py` also accepts `--smbios-file PATH`, the `SMBIOS_*` environment
variables and `--out DIR`. Output is `out/EFI/` (the ESP root) plus
`out/EFI.sha256`.

```sh
./scripts/06-verify.py
```

`06-verify.py` returns 0 on success, 1 on a real failure, and 2 when only the
placeholder SMBIOS serial is outstanding. `--strict` turns that placeholder
warning into a failure. The CI step accepts 2 explicitly.

## 6. Flash and boot

1. Format the USB stick as **FAT32** with an `EFI` partition.
2. Copy `out/EFI/EFI` to the root of the stick, so the layout is
   `EFI/OC/OpenCore.efi` and the rest of `EFI/OC/...`. There is no
   `EFI/BOOT` fallback; boot OpenCore directly from the firmware boot menu
   (`EFI/OC/OpenCore.efi`).
3. Boot the stick from the Dell F12 menu. Set the BIOS options in
   [BIOS](BIOS.md) first; C-States and Lid Switch matter.
4. Check the picker and the installer. `boot-args` is quiet by default; add
   `-v keepsyms=1 debug=0x100` on that boot if you need the text log. Use
   [TESTING](TESTING.md) to record results.
5. After macOS is installed, mount the internal ESP and copy the same `EFI/`
   there.

   If you dual-boot Linux from the same ESP (for example with Limine), check it
   read-only before and after copying:

   ```sh
   sudo fsck_msdos -n /dev/disk0s1       # macOS; Linux: sudo fsck.fat -n /dev/nvme0n1p1
   ```

   A corrupted shared ESP can rename kext files to `FSCK0000.000` and cause a
   kernel panic with dead keyboard and trackpad. Do not run a repairing
   `fsck` on it while Linux and macOS both depend on it.

## 7. Post-install

### Graphics payloads

The EFI contains `WhateverXe.kext`, AMFIAnchor, its injector and AMFIPass.
The signed graphics payloads are installed **inside macOS**:

1. Boot Tahoe with `csr-active-config=0x803` (already set).
2. Open the pinned package that `00-fetch-deps.py` downloaded:

   ```sh
   open vendor/releases/whateverxe-graphics/payload/WhateverXe-Graphics-0.4.6.pkg
   ```

   `AutoPkg-Assets.pkg` is in the same directory for fresh installs; that path
   also needs `AutoPkgInstaller.kext` 1.0.4 in the EFI,
   `csr-active-config=0xA03` and `-autopkgbeta`.
3. Install the patched, signed Metal bundle built in step 4:

   ```sh
   sudo out/graphics/install.py
   ```

   This replaces `AppleIntelTGLGraphicsMTLDriver.bundle` with the patched
   `impostor.dylib` and re-seals it. The bundle no longer carries the original
   OCLP platform-binary signature, so AMFIPass must be loaded from the EFI for
   WindowServer to map it. Rerun `03-build-graphics.py` after any WhateverXe
   Graphics update.
4. Reboot and confirm the driver loaded:

   ```sh
   kmutil showloaded | grep -i TGL
   ```

   You should see `AppleIntelTGLCompat`, `AppleIntelTGLGraphics` and
   `AppleIntelTGLGraphicsFramebuffer`.

Do not enable `WhateverGreen.kext` together with `WhateverXe.kext`. Keep AMFI
enabled and load the AMFI stack in order: `Lilu`, `AMFIAnchor`,
`AMFIAnchorInjector`, then `AMFIPass`. AMFIAnchor grants CoreTrust exec trust
for the project CA. The pinned AMFIPass 1.4.1 build needs `-amfipassbeta`,
which is already in `boot-args`, but on macOS 26.7.3 it does not clear
`cs_require_lv` by itself. `Kernel > Patch` therefore enables OCLP's
`Disable Library Validation Enforcement` and `Disable _csr_check() in
_vnode_check_signature` patches, which let WindowServer map the re-signed
Metal driver. Do not add `amfi=0x80`, `amfi_get_out_of_my_way=0x1` or
`-amfipassoff`.

### Audio

macOS 26 dropped `AppleHDA.kext`; `SimpleHDA.kext` restores the native stack.
The ownership split is strict: SimpleHDA carries the AppleHDA binary,
resources, HAL and localization, while AppleALC owns layout `93`,
`PathMapID 289`, the ALC289 pin/EAPD data and the wake replay. AppleALC
hooks the runtime-registered AppleHDA before it starts; the build does not
modify SimpleHDA's payload, layout or signature. Load order is
`Lilu → AppleALC → SimpleHDA`, and `Kernel > Quirks >
DisableLinkeditJettison` must be `true` (it already is).

HDEF carries `layout-id` and `apple-layout-id` 93 in `DeviceProperties`.
Do not repeat the layout with `alcid` in `boot-args`.

VoodooHDA 3.6.x in `/Library/Extensions` is the alternate driver: disable
`AppleALC.kext` and `SimpleHDA.kext`, install VoodooHDA, run
`sudo kmutil install --update-all`, approve it in Privacy & Security, reboot.

### USB check

The USB stack is `XHCI-unsupported` (`AppleUSBXHCISPT`) + `USBToolBox` +
`UTBDefault`, with no custom port map. The USB-A connector is PCH root port
**3** (`HS03`, USB 2 lane) with SuperSpeed on `SS01` (port 13). Check the
controller and the ports:

```sh
ioreg -rc AppleUSBXHCISPT
ioreg -rc AppleUSBHostPort
system_profiler SPUSBDataType
```

If a port differs, compare with Linux on the same unit; do not add a map
unless the no-map stack cannot see the device.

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

## 8. Use the CI artifact

`.github/workflows/build-kexts.yml` and `build-graphics.yml` run the same
steps on `macos-26-intel` and upload:

| Artifact | Contents |
|---|---|
| `7430-EFI` | a complete `EFI/` tree, custom kexts already inside |
| `7430-custom-kexts` | the kexts we compile, plus `xe-toque.app` |
| `7430-graphics` | the patched, signed Metal driver bundle and `install.py` |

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
