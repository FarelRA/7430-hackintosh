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
3. Check it read-only **before** writing (`sudo fsck_msdos -n /dev/disk0s1`).
   If the ESP is shared with Linux (for example Limine), a repairing fsck can
   rename kexts to `FSCK0000.000`.
4. Replace `EFI/OC/config.plist` with the backup, or restore the whole `EFI`.
5. Reboot.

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

If the internal panel goes dark after the boot logo, that is the eDP 1.4
optional-rate case, not a Graphics-package failure. Check `WEXEDPRate` and
`WEXEDPFirmwareLink`; the shipped WEX patch should train the panel at its own
rate. If it does not, add `-wex-edp-keep` and set
`UEFI > Output > Resolution = Max` to keep the firmware-trained link instead.
Remove the boot-arg to return to the optional-rate path. `-wex-tgl-edp-keep`
is Tiger Lake only and does nothing here.

## Wi-Fi regression

- Restore `AirportItlwm.kext` (keep it on the backup EFI) and drop `-btleadv`
  from `boot-args`. Remove `ForbiddenItlwm.kext` and `BTLEAdvFixup.kext`,
  and put `IntelBTPatcher.kext` back **only** if BTLEAdvFixup is gone.
- `-itlawdloff` disables AirDrop and keeps normal Wi-Fi, without swapping
  kexts.
- Wi-Fi not scanning after boot is upstream issue #20: toggle Wi-Fi once.

## Sleep / CPUID regression

Sleep is enabled in this build, with the experimental S0ix flags on. Roll back
in this order:

1. Drop `-s0ixwifipm` (Wi-Fi D3), then `-s0ixishpm` (ISH), then
   `-s0ixclkpm` (CLKREQ#), then `-s0ixl12` (PCI-PM L1.2). Keep the rest.
2. Disable sleep without touching the EFI:
   `sudo pmset -a disablesleep 1`.
3. Clear `Kernel > Emulate > Cpuid1Data` and `Cpuid1Mask` to go back to the
   native Alder Lake CPUID. S0ix drops to 0 % but the machine boots normally.
4. Remove `SSDT-DEEPIDLE.aml` and `S0ixStandby.kext`; set
   `pmset -a hibernatemode 0 standby 0`.
5. Keep `-wex-s0-csb-resync` out until sleep is stable.
6. If lid wake fails, `-s0ixecwake` (EC GPE) is the last resort before
   touching the SSDT.
7. If the machine hangs on wake, boot with `-s0ixnogpureset` for one cycle and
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
