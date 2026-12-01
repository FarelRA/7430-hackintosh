# Troubleshooting

Symptoms, likely causes and the smallest fix. Start at the
[README](../README.md); full recovery steps are in [ROLLBACK](ROLLBACK.md).

## Build failures

### `fatal error: 'stdint.h' file not found` (AppleALC)

AppleALC's kernel target uses
`KERNEL_EXTENSION_HEADER_SEARCH_PATHS = $(PROJECT_DIR)/MacKernelSDK/Headers`
and Xcode compiles with `-nostdinc`. `01-fetch-deps.py` links `MacKernelSDK`
into `Lilu`, `VoodooI2C` and `AppleALC`. From a partial tree, create the
missing links:

```sh
for r in Lilu VoodooI2C AppleALC; do
  ln -sfn ../MacKernelSDK "vendor/$r/MacKernelSDK"
done
```

`03-build-kexts.py` fails fast if any of the three links is missing.

### A source patch does not apply

`03-build-kexts.py` applies three patches with `git apply` and aborts if they no
longer match:

| Patch | Target |
|---|---|
| `src/patches/voodoops2-shutfix.patch` | `vendor/VoodooPS2` |
| `src/patches/whateverxe-csb-resync.patch` | `vendor/WhateverXe` |
| VoodooGPIO TigerLake-LP `start()` (inline `python3`) | `vendor/VoodooI2C/Dependencies/VoodooGPIO` |

A fresh `./scripts/01-fetch-deps.py --pinned` resets the trees to the pinned commits. If
the upstream tip moved, re-read the patch against the new source; do not drop
the fix silently. The WhateverXe build also asserts that
`-wex-s0-csb-resync` is present in the built binary.

### `xcodebuild not found` / `xcrun not found`

Install Xcode command-line tools (`xcode-select --install`) or run the build
on the CI runner. Fetching and EFI assembly still work on Linux.

### `iasl not found`

Install acpica (`sudo pacman -S acpica`, `brew install acpica`, or the
distro package). `02-build-acpi.py` needs it; `04-make-efi.py` only needs the
compiled `out/acpi/*.aml`.

### `05-verify.py` exits 2

Exit 2 means only the placeholder SMBIOS serial is outstanding. Run
`./scripts/00-personalize.py ... --apply` or pass `--smbios-file`. CI accepts 2
on purpose.

### `error: missing required kexts: ...`

`04-make-efi.py` did not find a kext in `out/kexts/` or `src/kexts/` and
stops. There are no release fallbacks: fix `03-build-kexts.py` and rebuild. On
Linux this is expected for the kexts that only compile on macOS.

## Boot and ACPI

### OpenCore picker shows only Windows

Recovery entries are auxiliary. If `Misc > Boot > HideAuxiliary` is `true`,
the picker hides them until you press **Space**. This repo now defaults it to
`false`, so `macOS Base System` appears directly. On an older EFI, press Space
in the picker instead of rebuilding.

### `AE_ALREADY_EXISTS` or an ACPI rename stops matching

The DSDT changed (usually after a BIOS update), so a `Find` no longer occurs
exactly once. Re-dump the DSDT to `local/dsdt.dat`, run `./scripts/05-verify.py`,
and update the byte patches in `scripts/04-make-efi.py` plus the table in
[DESIGN](DESIGN.md#opencore-acpi--patch-entries). The `_OSI` patch uses
`Count: 0` (all occurrences); the other five expect exactly one.

### Internal keyboard dead after a warm restart

The Dell EC-emulated 8042 is left in macOS's state. Make sure
`src/patches/voodoops2-shutfix.patch` applied during the build; a cold boot is
the temporary workaround.

### Touchpad or touchscreen has no interrupts

Check the I2C stack first:

```sh
ioreg -rc VoodooI2CDevice
ioreg -rc VoodooI2CHIDDevice
ioreg -rc VoodooGPIOTigerLakeLP
```

If `VoodooGPIOTigerLakeLP` never starts, the build missed the one-line
`start()` fix. If it started but events do not arrive, add
`-vi2c-force-polling` to `boot-args` as a diagnostic (slower, higher idle
power). The original `_CRS` is kept on purpose; do not add `_ADR`/`_CRS`
renames unless the dump shows the firmware resources are wrong.

## Graphics

### Black screen during boot

Try `-wex-edp-keep` (Tiger Lake only), then the previous WEX release
(0.8.5 / 0.8.3). If the screen is dark only after wake, see the sleep section.

### No Metal acceleration

Confirm `WhateverXe.kext` and `AMFIAnchor.kext` + `AMFIAnchorInjector.kext`
are enabled, `csr-active-config=0x803`, and the WhateverXe-Graphics package
is installed inside macOS. Do not load `WhateverGreen` at the same time.

### FairPlay / Apple Music fails

Known WEX limit with `-disablegfxfirmware`. Safari video may also drop frames,
and USB-C DP reconnection can freeze.

## Audio

### Silent speakers

macOS 26 has no `AppleHDA.kext`; `SimpleHDA.kext` must load **after**
AppleALC (`Lilu → AppleALC → SimpleHDA`). Check
`Kernel > Quirks > DisableLinkeditJettison = true`. Then try `alcid=13`, then
`93`, before changing the layout.

### Fall back to VoodooHDA

Disable `AppleALC.kext` and `SimpleHDA.kext`, install VoodooHDA 3.6.x in
`/Library/Extensions`, `sudo kmutil install --update-all`, approve it in
Privacy & Security, reboot. This needs SIP relaxed and does not survive
updates as cleanly as AppleALC.

## Wi-Fi and Bluetooth

### Wi-Fi does not scan after boot

Upstream ForbiddenItlwm issue #20: `SSM_EVENT_FW_LOADED` was missed. Toggle
Wi-Fi once, or install `tools/wifi-boot/`:

```sh
sudo sh tools/wifi-boot/install.sh
```

### AirDrop fails after a macOS update

Boot once without `-btleadv` before updating, then re-enable it. Confirm
`BTLEAdvFixup.kext` is loaded and `IntelBTPatcher.kext` is **not** (both hook
the same function; Lilu panics).

### Bluetooth powers down

Port 10 must be `UsbConnector = 255` in `src/usb/ports.json`; otherwise
macOS treats the AX211 radio as removable. Rebuild `UTBMap.kext` with
`python3 scripts/04-make-efi.py`.

### Wi-Fi reconnect is slow after sleep

40–60 s is a known upstream behaviour. The watchdog only covers the boot
stall, not this.

## Sleep and power

### Package stays at PC6 / S0ix never happens

Check all three: `SSDT-DEEPIDLE` + `S0ixStandby.kext`, `-s0ixnogpureset` +
`hcpower=4,2`, and the Ice Lake CPUID spoof in `Kernel > Emulate`. Also set
**C-States Control = Enabled** in BIOS; MSR `0xE2` otherwise caps the CPU at
C0/C1.

### Lid does not wake

`LID0._PRW` is the wake source, so `-s0ixecwake` is deliberately absent.
Set **Lid Switch = Enabled** in BIOS. If it still fails, add `-s0ixecwake`
only as a test; it arms battery/AC/thermal EC events too and can cause dark
wakes.

### Hang on wake / no fan

Drop `-wex-s0-csb-resync` for one cycle, or add `-s0ixnogpureset` if it is
missing. Collect `sudo dmesg` and `pmset -g log`.

## USB

### A connector is dead

`8086:51ed` needs `XHCI-unsupported.kext`; without it macOS never binds
`AppleUSBXHCI` to the PCH. If only one port is wrong, the port number is
wrong: re-run `./tools/probe-usb.py` with a stick in that port, fix
`src/usb/ports.json`, rebuild and re-verify.

### USB-A is not port 3

The published 7430 EFI had a mouse enumerate on port 3; this unit still needs
confirmation. The port that flips to `CCS` in `tools/probe-usb.py` is the answer.

## Quick rollback

Before changing the EFI:

```sh
cp -R /Volumes/ESP/EFI /Volumes/BACKUP/EFI-$(date +%F)
```

Keep the USB installer. To undo a change, boot the installer, mount the
internal ESP, and restore the backup `EFI/` or `config.plist`. Full per-subsystem
steps (graphics, Wi-Fi, sleep, audio, input, USB, ACPI) are in
[ROLLBACK](ROLLBACK.md).
