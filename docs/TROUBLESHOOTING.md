# Troubleshooting

Symptoms, likely causes and the smallest fix. Start at the
[README](../README.md).

## Build failures

### `fatal error: 'stdint.h' file not found` (AppleALC)

AppleALC's kernel target uses
`KERNEL_EXTENSION_HEADER_SEARCH_PATHS = $(PROJECT_DIR)/MacKernelSDK/Headers`
and Xcode compiles with `-nostdinc`. `00-fetch-deps.py` links `MacKernelSDK`
into `Lilu`, `VoodooI2C` and `AppleALC`. From a partial tree, create the
missing links:

```sh
for r in Lilu VoodooI2C AppleALC; do
  ln -sfn ../MacKernelSDK "vendor/$r/MacKernelSDK"
done
```

`02-build-kexts.py` fails fast if any of the three links is missing.

### A source patch does not apply

`02-build-kexts.py` resets each generated vendor tree to its pinned commit and
applies the project's `series` file with `git apply`. It aborts if a patch no
longer matches. The patch tree is grouped by project and feature:

| Directory | Target |
|---|---|
| `src/patches/voodoops2` | `vendor/VoodooPS2` |
| `src/patches/whateverxe/power` | `vendor/WhateverXe` |
| `src/patches/whateverxe/display` | `vendor/WhateverXe` |
| `src/patches/whateverxe/graphics` | `vendor/WhateverXe` |
| `src/patches/whateverxe/media` | `vendor/WhateverXe` |
| `src/patches/whateverxe/runtime` | `vendor/WhateverXe` |

`src/patches/README.md` lists each patch and the series order.
A fresh `./scripts/00-fetch-deps.py --pinned` resets the trees to the pinned
commits. If the upstream tip moved, re-read the patch against the new source;
do not drop the fix silently. The WhateverXe build also asserts that every
entry in `WEX_FLAGS` is present in the built binary.

### `xcodebuild not found` / `xcrun not found`

Install Xcode command-line tools (`xcode-select --install`) or run the build
on the CI runner. Fetching and EFI assembly still work on Linux.

### `iasl not found`

Install acpica: `sudo port install acpica` on macOS (MacPorts, the project
default), or the `acpica` package from your Linux distro (for example
`sudo pacman -S acpica`). `01-build-acpi.py` needs it; `05-make-efi.py` only
needs the compiled `out/acpi/*.aml`.

### `06-verify.py` exits 2

Exit 2 means only the placeholder SMBIOS serial is outstanding. Run
`./scripts/04-personalize.py ...`, then `./scripts/05-make-efi.py`, or pass
`--smbios-file` to `05-make-efi.py`. CI accepts 2 on purpose.

### `error: missing required kexts: ...`

`05-make-efi.py` did not find a kext in `out/kexts/` and stops. Fix
`02-build-kexts.py` and rebuild. On
Linux this is expected for the kexts that only compile on macOS.

## Boot and ACPI

### OpenCore picker shows only Windows

Recovery entries are auxiliary. If `Misc > Boot > HideAuxiliary` is `true`,
the picker hides them until you press **Space**. This repo now defaults it to
`false`, so `macOS Base System` appears directly. On an older EFI, press Space
in the picker instead of rebuilding.

### Shared ESP: kexts become `FSCK0000.000`, kernel panics

If you dual-boot Linux from the same ESP (common with Limine), a repairing
`fsck` on that FAT partition can rewrite directory entries and turn files
inside `EFI/OC/Kexts` into `FSCK0000.000`; macOS then panics and the
keyboard/trackpad are dead. Check read-only before and after every EFI copy:

```sh
sudo fsck_msdos -n /dev/disk0s1        # macOS
sudo fsck.fat -n /dev/nvme0n1p1        # Linux
```

Do not repair the shared partition in place while both systems depend on it;
copy the EFI from the repo and re-check with `fsck -n`.

### `AE_ALREADY_EXISTS` or an ACPI rename stops matching

The DSDT changed (usually after a BIOS update), so a `Find` no longer occurs
exactly once. Re-dump the DSDT to `local/dsdt.dat`, run `./scripts/06-verify.py`,
and update the byte patches in `scripts/05-make-efi.py` plus the table in
[DESIGN](DESIGN.md#opencore-acpi--patch-entries). The `_OSI` patch uses
`Count: 0` (all occurrences); the other five expect exactly one.

### Internal keyboard dead after a warm restart

The Dell EC-emulated 8042 is left in macOS's state. Make sure
`src/patches/voodoops2/input/ps2-shutdown-state-fix.patch` applied during the build; a cold boot is
the temporary workaround. To isolate the patch, boot once with `-ps2noshutfix`
(it logs `ShutFix off`); check `ShutFix FW CommandByte` in ioreg to see whether
the firmware command byte was readable.

### Internal keyboard dead everywhere (even Recovery)

The controller alone is not enough: `VoodooPS2Controller.kext` needs its
`Contents/PlugIns/VoodooPS2Keyboard.kext`. If
`kextstat | grep -i voodoo` shows the controller but no keyboard plugin, the
EFI was assembled from an incomplete bundle. `06-verify.py` now checks all
three required plugins before an EFI is accepted.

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

### Cursor jumps while typing

Before SMCDellDDV 1.0.5 the fan/temperature poll ran on the platform
workloop; a WMDV evaluation takes 85-200 ms and stalls the I2C trackpad, so the
cursor jumps. This build uses 1.0.8 with its own workloop. If it returns, boot
once with `-ddvoff` to confirm the sensor kext is the cause.

## Graphics

### Black screen during boot

This is Alder Lake, so the Tiger Lake-only `-wex-tgl-edp-keep` does not apply. Check
that `-igfxdvmt` and the `framebuffer-stolenmem` property are present. If the
screen is dark only after wake, see the sleep section. Boot verbose (add
`-v keepsyms=1 debug=0x100`) for one cycle to see where it stops.

### Internal panel goes black when macOS takes over

The boot logo is visible, then the panel goes dark as the framebuffer driver
starts. This is the eDP 1.4 optional-link-rate case: the panel reports
`DPCD 0x001 = 0` (`MAX_LINK_RATE` unset) and lists its real rates in the
`SUPPORTED_LINK_RATES` table at `0x010`. The donor reads `LINK_BW_SET = 0`,
computes bit rate 0 and fails phase 1 with `Invalid bit rate 0x0`.

The shipped WEX patch translates the table into the legacy `MAX_LINK_RATE` /
`LINK_BW_SET` codes the donor understands, writes `LINK_RATE_SET` (`0x115`)
before `LINK_BW_SET = 0`, and applies the Linux/GOP training order
(`src/patches/whateverxe/display/`). Check it from macOS:

```sh
ioreg -l | grep -E 'WEXEDPRate|WEXEDPFirmwareLink|WEXEDPLink'
```

`WEXEDPRate` shows the parsed table, the selected index and the translated
codes (`0x0A` is 2.7 Gbps). `WEXEDPFirmwareLink` records what the firmware left
and what the donor is shown.

The firmware-trained mode is `-wex-edp-keep`, with OpenCore
`UEFI > Output > Resolution` set to `Max`: WEX keeps the link the firmware
already trained, caps the donor's view to the firmware's rate and depth, and
lets the donor do only a partial modeset. Check `WEXEDPKeepReady` and
`WEXEDPKeep`; `WEXEDPKeep` records the reason when a link is not kept. For
display sleep, `-wex-edp-blank` keeps the panel powered and stops only
scanout. Do **not** use `-wex-tgl-edp-keep`; it is Tiger Lake only.

### No Metal acceleration

Confirm `WhateverXe.kext`, `AMFIAnchor.kext` + `AMFIAnchorInjector.kext` and
`AMFIPass.kext` are enabled, `-amfipassbeta` is in `boot-args`,
`csr-active-config=0x803`, and the WhateverXe-Graphics package is installed
inside macOS. Do not load `WhateverGreen` at the same time.

### WindowServer crash loop after the Graphics install

The patched bundle is re-signed with the project CA, so the main driver no
longer carries the original OCLP platform-binary signature. WindowServer then
logs `mapping process is a platform binary, but mapped file is not`, fails
`MTLCreateSystemDefaultDevice()` and aborts at `Display.cpp:3228`. Confirm that
`AMFIPass.kext` is enabled after `AMFIAnchorInjector.kext`, that
`-amfipassbeta` is present, and that `-amfipassoff` and `amfi=0x80` are not.
`AMFIAnchor` alone only covers CoreTrust exec policy, and AMFIPass 1.4.1 does
not clear `cs_require_lv` on macOS 26.7.3 by itself. `Kernel > Patch` must also
contain the two OCLP entries `Disable Library Validation Enforcement` and
`Disable _csr_check() in _vnode_check_signature`, both enabled. Without them
WindowServer keeps rejecting the bundle even with AMFIPass loaded.

### WindowServer crash loop in Metal pipeline creation

If the AMFI signature error is gone but WindowServer still crash-loops with
the panel black, read the newest
`/Library/Logs/DiagnosticReports/WindowServer-*.ips`. A crash whose faulting
stack ends in `_MTLCreateRenderPipelineScriptFromDescriptor` →
`createLinkedFunctions` or `createPipelineBufferDescriptorVector` means the
Metal pipeline descriptor was corrupted before serialization. Confirm that
`impostor.dylib` does **not** jump unconditionally into the descriptor fixup:
the wrapper must return the real descriptor to dyld-shared-cache callers
(Metal.framework, CoreDisplay) and only translate for the Tiger Lake driver.
The shipped patch calls `_xe_inSharedCache` on the caller return address and
branches to the real return (`jne 0x1650` / `jne 0x170c`) or the fixup
(`jmp 0x1601` / `jmp 0x16d8`). A binary with `e9 4f 00 00 00` at `0x15ad` and
`0x1684` is the broken unconditional-jump version; rebuild the Graphics
payload.

### FairPlay / Apple Music fails

Known WEX limit with `-disablegfxfirmware`. Safari video may also drop frames,
and USB-C DP reconnection can freeze.

## Audio

### Silent speakers

macOS 26 has no `AppleHDA.kext`; `SimpleHDA.kext` restores it and must load
**after** AppleALC (`Lilu → AppleALC → SimpleHDA`). Check
`Kernel > Quirks > DisableLinkeditJettison = true`.

SimpleHDA only restores the binary. Layout 93, `PathMapID 289` and the
ALC289 pin/EAPD data come from AppleALC at runtime. Confirm HDEF reports 93:

```sh
ioreg -rc AppleHDADriver | grep IOAudioDeviceModelID
system_profiler SPAudioDataType
```

If the model is `AppleHDA:7`, the `apple-layout-id` property is missing.
If it is `AppleHDA:93` but there is no engine, check that AppleALC installed
its hooks before AppleHDA started:

```sh
ioreg -rc AppleALC | grep alc-applehda-hooks
sudo log show --last boot | grep -iE 'AppleALC.*(failed|codec|pinconfig)|SimpleHDAState'
```

`alc-applehda-hooks` should be `installed`. `failed` (or a
`failed to install one or more AppleHDA hooks` log line) means the route
series did not apply; rebuild AppleALC. `SimpleHDAState` should only report
the restored stack. If it reports `link-failed`, the embedded payload is
bad, not the audio policy.

Hooks installed is not enough: the codec list is resolved lazily by the
layout, platform and pin-config callbacks. Confirm the pin config reached
the codec:

```sh
ioreg -rc IOHDACodecDevice -l | grep -E 'alc-pinconfig-status|HDAConfigDefault'
```

Expect `alc-pinconfig-status = Yes` and an `HDAConfigDefault` entry for
`283902601`. If both are missing while `alc-applehda-hooks` is `installed`,
the callbacks ran before a codec nub was visible and the AppleALC build is
stale.

An engine can run while the speakers stay silent. AppleALC's
`patchPinConfig` publishes the `HDAConfigDefault` entry that powers the
output widgets and turns on the speaker amp. Check the registers, with
`alcverbs=1`:

```sh
for n in 0x02 0x14; do alc-verb $n 0xF05 0; done   # want 0x00, not 0x33
alc-verb 0x14 0xF0C 0                              # want 0x02 (EAPD)
alc-verb 0x14 0xF07 0                              # want 0x40 (pin output)
```

`0x33` means D3, `0x00` means D0. If they are still off, AppleALC did not
publish the pin config. As a one-boot check, set them by hand:

```sh
for n in 0x02 0x03 0x14 0x17 0x12; do alc-verb $n 0x705 0; done
alc-verb 0x14 0x70C 0x02
alc-verb 0x14 0x707 0x40
```

If sound returns, fix AppleALC's `HDAConfigDefault` entry (or the
`patchPinConfig` path). Do not seed the values into SimpleHDA; that
reintroduces the cross-build and hides the real failure.

### Alternate audio driver (VoodooHDA)

Disable `AppleALC.kext` and `SimpleHDA.kext`, install VoodooHDA 3.6.x in
`/Library/Extensions`, `sudo kmutil install --update-all`, approve it in
Privacy & Security, reboot. This needs SIP relaxed and does not survive
updates as cleanly as AppleALC.

## Wi-Fi and Bluetooth

### Wi-Fi does not scan after boot

Upstream ForbiddenItlwm issue #20: `SSM_EVENT_FW_LOADED` was missed. Toggle
Wi-Fi off and on once; scanning returns without a reboot.

### AirDrop fails after a macOS update

Boot once without `-btleadv` before updating, then re-enable it. Confirm
`BTLEAdvFixup.kext` is loaded and `IntelBTPatcher.kext` is **not** (both hook
the same function; Lilu panics).

### Bluetooth powers down

The no-map stack uses the hardware port descriptors. Confirm `UTBDefault` is
loaded and the AX211 is present on `HS10`; if the radio still powers down,
check the controller and the port type before adding a custom map.

### Download is much slower than upload

The `-itlawdlcoexmulti` mode puts the AirDrop listener on its own channel and
makes the firmware time-share the radio; downloads can fall to tens of Mbps
while uploads stay normal. This build is tuned for **throughput, not AirDrop**:
it sets `-itlawdlnocoexmulti` and keeps `itlwm_he=1` for Wi-Fi 6. AirDrop still
works on the router's channel; it is just not the tuning target. Only remove
`-itlawdlnocoexmulti` if you deliberately want AirDrop's dedicated channel and
accept the download hit.

### Wi-Fi reconnect is slow after sleep

40-60 s is a known upstream behaviour, separate from the boot stall.

## Sleep and power

### Package stays at PC6 / S0ix never happens

Check all three: `SSDT-DEEPIDLE` + `S0ixStandby.kext`, `-s0ixnogpureset` +
`hcpower=4,2`, and the Ice Lake CPUID spoof in `Kernel > Emulate`. Also set
**C-States Control = Enabled** in BIOS; MSR `0xE2` otherwise caps the CPU at
C0/C1.

### Lid does not wake

`LID0._PRW` is the wake source, so `-s0ixecwake` is not needed and is not set.
Set **Lid Switch = Enabled** in BIOS first. The DSDT path is
`EC _Q66 → NEVT → EV3(3) → \_SB.BTNV → GFX0.GLID (OpRegion IGDM) →
Notify(LID0, 0x80)`; no OpenCore patch touches it. If it still fails, add
`-s0ixecwake` only as a test; it arms battery/AC/thermal EC events too and can
cause dark wakes.

### Hang on wake / no fan

Drop `-wex-s0-csb-resync` for one cycle, or add `-s0ixnogpureset` if it is
missing. Collect `sudo dmesg` and `pmset -g log`.

### GPU reset, WindowServer watchdog, whole system freeze

This is the Tiger Lake render-engine stall, not a kernel panic. The crash
reports in `/Library/Logs/DiagnosticReports` show a `gpuRestart` with
`WAIT_ON_SEMAPHORE | WAIT_ON_SCANLINE`, a context-status buffer whose read
pointer has passed its write pointer, and then a `WindowServer` spin/watchdog.
WhateverXe 0.8.7 does not restore the render-domain registers a GDRST wipes,
so its own reset path can livelock.

`src/patches/whateverxe/graphics/07-gpu-reset-recovery.patch` adds the opt-in recovery:

| Flag | Effect |
|---|---|
| `-wex-tgl-gpurec` | restore RCU_MODE, the CCS extras and the RCS whitelist after a reset, and replay the sibling engine, so the native recovery finishes |
| `-wex-tgl-gpurec-halt` | halt the sibling render engine before the shared GDRST and resume it afterwards |
| `-wex-tgl-stampfix` | if a stamp never retires while the engine is idle, complete it so the client gets an error instead of the system hanging |
| `-wex-va-nullguard` | skip empty renderer slots in the VA plug-in instead of crashing |

All four are in the shipped string. If a boot still hangs, the first A/B is to
drop `-wex-tgl-gpurec-halt` (the most invasive switch); the second is to drop
`-wex-tgl-stampfix`. Never use `-x` to work around this: Safe Mode prevents the
ESP mount and the accelerator kexts from loading.

## USB

### A connector is dead

`8086:51ed` needs `XHCI-unsupported.kext` with `AppleUSBXHCISPT`; without it
macOS may not start the PCH controller. Confirm the stack is
`XHCI-unsupported` + `USBToolBox` + `UTBDefault`, with no custom map.

### USB-A is not port 3

The published 7430 EFI had a mouse enumerate on `HS03`. Confirm it on your
unit with `ioreg -rc AppleUSBHostPort` and `system_profiler SPUSBDataType`;
compare with Linux on the same machine. There is no map to edit.

### A USB mass-storage device is not detected

1. Boot macOS normally, not with `-x`: Safe Mode skips `USBToolBox` and
   `UTBDefault`, so the external ports never appear.
2. Plug the device in and check `ioreg -p IOUSB -l -w 0` and
   `system_profiler SPUSBDataType`. If the device is listed there but Finder
   shows nothing, the file system is the problem: macOS mounts APFS, HFS+,
   exFAT and FAT, reads NTFS, and does not mount ext4 or btrfs.
3. If it is not listed, check that the controller bound:
   `ioreg -rc AppleUSBXHCISPT` must show `8086:51ed`.
4. Compare with Linux on the same unit. If Linux sees it and macOS does not,
   capture `log stream --predicate 'subsystem == "com.apple.iokit.IOUSBHostFamily"'`
   while plugging it.
5. `AE_NOT_FOUND` for `\_SB.PC00.XHCI.RHUB.HS01` is expected: `USBToolBox`
   removes the firmware RHUB on purpose and `UTBDefault` lets macOS enumerate
   the hardware ports. It is not a port failure.

## Storage

### Booting Sequoia from an external SSD panics with `nvme Command timeout Identify`

Sequoia 15 booted from an external disk while the internal SN530 is present can
panic this way. Block Apple's NVMe driver for the 24.x kernel only:

```text
Kernel > Block
  Identifier     com.apple.iokit.IONVMeFamily
  Strategy       Disable
  MinKernel      24.0.0
  MaxKernel      24.99.99
```

This build targets Tahoe, so the entry is not shipped. Do not leave it enabled
on 25.x or the internal NVMe will not attach.

## Diagnostic boot-args

The shipped `boot-args` is quiet. Add these for one boot only, then remove them.

| Flag | What it does |
|---|---|
| `-v keepsyms=1 debug=0x100` | verbose text boot, kernel symbols in a panic, no instant reboot |
| `-s0ixdbg` | detailed S0ixStandby log |
| `-s0ixoff` | load S0ixStandby but do nothing (A/B test) |
| `-s0ixgpuprobe` | store the idle-iGPU probe in NVRAM |
| `-ddvoff` / `-ddvdbg` | disable SMCDellDDV / enable its log |
| `ddvdelay=<s>` / `ddvms=<ms>` | change its startup delay (0-600 s) or poll interval |
| `-ps2noshutfix` | disable the VoodooPS2 restart fix |
| `-wex-diag` | per-submit WEX telemetry (history/RPS/MMIO sampling); heavy, off by default |
| `-wex-no-teardown-drain` | opt out of the bounded context-teardown barrier |
| `-wex-edp-keep` | keep the firmware-trained panel link instead of retraining (needs `Resolution = Max`) |
| `-wex-edp-blank` | display sleep without a link teardown |
| `-itlawdloff` | turn AirDrop off, keep normal Wi-Fi |
| `-itlawdlnodefaults` | drop the tested AirDrop defaults (old behaviour) |
| `-itllog` | publish the Wi-Fi log in ioreg; it can hold SSIDs/MACs, so check before sharing |

The AirDrop test-only flags (`-itlawdlstatest`, `itlsim*`) are not enabled in
this build: upstream warns they can restart the firmware and `itlsimslotskip`
is "never for daily use".
