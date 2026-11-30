# Rollback

How to recover when a change breaks boot, graphics, sleep or a device. Start at
the [README](../README.md); quick symptom-based fixes are in
[TROUBLESHOOTING](TROUBLESHOOTING.md).

The risky pieces are graphics, sleep and ACPI. Keep a recovery path for each.

## Golden rules

- Keep the last known-good EFI on a second USB stick (or a folder on the
  installer USB). Never overwrite the only copy.
- Keep the Tahoe USB installer: it boots even when the internal EFI is broken.
- Before any EFI change: `cp -R /Volumes/ESP/EFI /Volumes/BACKUP/EFI-$(date +%F)`.

## EFI does not boot

1. Boot from the USB installer.
2. Mount the internal ESP (`diskutil list`, `diskutil mount disk0s1`).
3. Replace `EFI/OC/config.plist` with the backup, or restore the whole `EFI`.
4. Reboot.

Emergency NVRAM reset: `ResetNvramEntry.efi` is included in
`EFI/OC/Drivers` and the picker entry is enabled.

## Graphics regression

Remove the signed payloads and rebuild the kernel collection:

```sh
sudo bash uninstall.sh      # from WhateverXe-Graphics (download latest)
sudo reboot
```

Then boot with the fallback: disable `WhateverXe.kext` and
`AMFIAnchor*.kext` in `Kernel > Add` (`Enabled = false`). macOS falls back to
the basic framebuffer; you can still install a different WEX/Graphics pair.

If the screen goes dark during boot, try `-wex-edp-keep` (Tiger Lake only) or
the previous WEX release (0.8.5 / 0.8.3).

## Wi-Fi regression

- Restore `AirportItlwm.kext` (keep it on the backup EFI) and drop `-btleadv`
  from `boot-args`. Remove `ForbiddenItlwm.kext` and `BTLEAdvFixup.kext`,
  and put `IntelBTPatcher.kext` back **only** if BTLEAdvFixup is gone.
- `-itlawdloff` disables AirDrop and keeps normal Wi-Fi, without swapping
  kexts.
- Wi-Fi not scanning after boot is upstream issue #20: toggle Wi-Fi once.

## Sleep / CPUID regression

- Clear `Kernel > Emulate > Cpuid1Data` and `Cpuid1Mask` to go back to the
  native Alder Lake CPUID. S0ix drops to 0 % but the machine boots normally.
- Remove `SSDT-DEEPIDLE.aml` and `S0ixStandby.kext`; set
  `pmset -a hibernatemode 0 standby 0`.
- Keep `-wex-s0-csb-resync` out until sleep is stable.
- If lid wake fails, add `-s0ixecwake` (EC GPE) before touching the SSDT.
- If the machine hangs on wake, boot with `-s0ixnogpureset` for one cycle and
  collect `sudo dmesg` / `pmset -g log`.

## Audio regression

Set `alcid=13` (or `93`) instead of `143`. If `SimpleHDA` is the problem, add
`-shdaoff` to `boot-args` or disable `SimpleHDA.kext`; stock AppleHDA is gone
on Tahoe, so audio will be silent without it.

## Input regression

- Disable `VoodooInjector.kext` first; generic VoodooI2CHID drivers will take
  over (both devices may fight — acceptable for diagnosis).
- If the trackpad works but the touchscreen doesn't (or vice versa), disable
  one personality in `VoodooInjector` rather than the whole kext.
- `-vi2c-force-polling` isolates GPIO interrupt problems from the event stack.

## USB regression

- Disable `UTBMap.kext` (keep `USBToolBox.kext`) to fall back to the firmware's
  port list; SuperSpeed ports may disappear, but USB 2 stays alive.
- If USB is gone entirely, check `XHCI-unsupported.kext` is enabled: the PCH
  controller `8086:51ed` needs it or macOS never binds `AppleUSBXHCI`.
- A single dead connector means a wrong port number: revert
  `src/usb/ports.json`, rebuild, and re-check with `tools/probe-usb.py`.

## ACPI regression

OpenCore exits with an ACPI error if a rename no longer matches after a BIOS
update. Re-run:

```sh
./scripts/05-verify.py
```

and re-dump the DSDT if the byte patterns changed (`local/dsdt.dat` is local and
gitignored). The patch table is in [DESIGN](DESIGN.md#opencore-acpi--patch-entries).

## Full reset

- NVRAM: picker → `Reset NVRAM`.
- SMC: shut down, unplug, hold power 15 s.
- Rebuild caches: boot installer, `kmutil clear-staging` is not needed for
  OpenCore-injected kexts, but an AuxKC rebuild happens automatically when
  the Graphics pkg is reinstalled.
