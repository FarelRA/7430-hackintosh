# BIOS settings

The firmware options this EFI assumes. Start at the [README](../README.md);
install steps are in [INSTALL](INSTALL.md).

F2 at the Dell logo for setup, F12 for the one-time boot menu. These are the
settings this EFI assumes; two of them (C-States, Lid Switch) look exactly
like driver bugs when they are wrong. The table was checked on BIOS **1.44.0**
and matches the reference's 1.41.0.

| Menu | Option | Value | Why |
|---|---|---|---|
| Boot Configuration | Secure Boot | **Disabled** | OpenCore is not signed |
| Storage | SATA/NVMe Operation | **AHCI / NVMe** | macOS has no Intel VMD driver |
| Performance | C-States Control | **Enabled** | disabled, MSR 0xE2 caps the CPU at C0/C1, package C-state stays 0 % and S0ix never happens |
| Power | Lid Switch | **Enabled** | disabled, macOS never sees lid open/close events |
| Pre-boot Behavior | Fastboot | **Thorough** | full USB/keyboard init on every boot |
| Virtualization | VT-d | **Enabled** | `DisableIoMapper` handles it; needed by the Wi-Fi/BT stack |
| Virtualization | VT-x | **Enabled** | |
| Power | Wake on AC / Block Sleep | **Disabled** | |
| Connection | UEFI Network Stack | **Disabled** | |

Notes:

- **DVMT Pre-Allocated** is fixed at 60 MB and cannot be changed. That is why
  the config uses `-igfxdvmt` plus `framebuffer-patch-enable` /
  `framebuffer-stolenmem` in `DeviceProperties`.
- **CFG Lock** is not unlocked; `AppleXcpmCfgLock` is set instead.
- After a BIOS update or CMOS reset, re-check this table. C-States and Lid
  Switch have both been found reset to Disabled.
- Fastboot must be **Thorough**; with Minimal the internal keyboard is
  sometimes missing in the picker.
