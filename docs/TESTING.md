# Testing

What to check on hardware, and the current status. Start at the
[README](../README.md); build and boot steps are in [INSTALL](INSTALL.md).

**No hardware run has been recorded yet.** The EFI build is validated in CI;
every row below marked "Not tested" still needs a boot on the 7430.

| Subsystem | Expected | Status |
|---|---|---|
| Build (ACPI + kexts + EFI) | all SSDTs compile, every kext builds, `05-verify.py` passes except the placeholder serial | **Verified in CI** |
| OpenCore boot | picker appears, ACPI loads without `AE_ALREADY_EXISTS` | Not tested |
| Graphics / Metal | Iris Xe accelerated, Metal supported | Not tested |
| Internal display / brightness | 1920×1080 eDP, PNLF + BrightnessKeys | Not tested |
| Audio | speakers, headphone jack, internal/headset mic | Not tested |
| Trackpad | ALPS pointer, tap, gestures | Not tested |
| Touchscreen / pen | Wacom touch point, hover + pressure if pen | Not tested |
| Keyboard | all keys, Fn brightness/volume, warm-restart fix | Not tested |
| Wi-Fi / AirDrop | AX211 Wi-Fi 6, AWDL, AirDrop/Handoff | Not tested |
| Bluetooth | AX211 pairs mouse/keyboard/TWS | Not tested |
| Sleep / S0ix | PC10 > 90 %, wake by power button/lid | Not tested |
| USB | 13 PCH + 3 TXHC ports, USB-A port 3 confirmed | Not tested |
| Battery / fan / temps | battery %, `SMCDellDDV` fan RPM/temps | Not tested |
| NVMe / camera | NVMe I/O, UVC camera | Not tested |
| Fingerprint | BCM58200 | Unsupported (Linux only) |

Boot the USB installer first, then the installed system. Keep a known-good EFI
on a second USB stick. Record `pass / partial / fail` and attach evidence.

## Boot

```sh
# OpenCore debug log
log show --last boot --predicate 'process == "kernel"' | grep -iE 'ACPI|Voodoo|WhateverXe|AppleALC'
```

| Check | Command / place | Expected |
|---|---|---|
| OpenCore picker | boot | Tahoe installer + installed disk |
| ACPI load | `ioreg -lw0 -p IOACPIPlane` | no `AE_ALREADY_EXISTS`, no `_STA` errors |
| SMBIOS | `system_profiler SPHardwareDataType` | MacBookPro16,2, right serial |

## Graphics

```sh
system_profiler SPDisplaysDataType
ioreg -lw0 | grep -i 'WhateverXe\|IOAccelerator'
```

| Check | Expected |
|---|---|
| iGPU name | Intel Iris Xe Graphics, 1536 MB-ish |
| Metal | `Metal: Supported, feature set macOS GPUFamily2 v1` (or newer) |
| Internal eDP | 1920×1080, no offset/tearing |
| Brightness | slider + F1/F2 (PNLF + BrightnessKeys) |
| Display sleep/wake | `pmset displaysleepnow` then keypress |
| HDMI / USB-C DP | external display, hotplug |
| H.264 / HEVC decode | QuickTime 1080p60 file |

Known WEX limits: FairPlay/Apple Music fail with `-disablegfxfirmware`,
Safari video may drop frames, USB-C DP reconnection can freeze.

## Input

```sh
ioreg -rc VoodooI2CDevice
ioreg -rc VoodooI2CHIDDevice
ioreg -rc VoodooGPIOTigerLakeLP
```

| Check | Expected |
|---|---|
| Touchpad | pointer, tap, two-finger scroll, three-finger gestures |
| Touchscreen | touch point follows finger, no offset |
| Pen (if owned) | hover + pressure |
| Keyboard | all keys, Fn brightness/volume |
| Dual-device race | both work at once; `VoodooInjector` personalities loaded |

If interrupts never fire, add `-vi2c-force-polling` to `boot-args` as a
diagnostic (slower, higher idle power).

## Audio

```sh
system_profiler SPAudioDataType
sudo log show --last boot | grep -iE 'AppleALC|SimpleHDA'
```

| Check | Expected |
|---|---|
| Internal speakers | sound, volume slider |
| Headphone jack | auto-switch, no hiss |
| Internal mic | input level moves in Sound settings |
| Headset mic | combo jack mic works |
| Layout | `alcid=143` (fallback tries `13`, `93`) |

## Wireless

```sh
system_profiler SPAirPortDataType
ioreg -l | grep -i 'IO80211\|AirportItlwm'
system_profiler SPBluetoothDataType
```

| Check | Expected |
|---|---|
| Wi-Fi | AX211 seen, WPA2/WPA3 connect, 5 GHz, `itlwm_he=1` (Wi-Fi 6) |
| Throughput | ~300+ Mbps down on 5 GHz with `-itlawdlnocoexmulti` |
| AirDrop | Mac ↔ iPhone, 1–4 s to connect; Handoff/Universal Clipboard |
| AWDL | `ifconfig awdl0` exists, `ItlwmAWDLBuildCheck` in ioreg |
| BTLEAdvFixup | loaded, `-btleadv` in boot-args, no panic at boot |
| Bluetooth | AX211 appears, mouse/keyboard/TWS pair |
| Boot stall | if Wi-Fi never scans, toggle it once — upstream issue #20 |

If AirDrop fails after a macOS update, boot once without `-btleadv` before
updating, then re-enable it.

## Power / sleep

```sh
pmset -g
pmset sleepnow
./vendor/S0ixStandby/macos/s0ix-status.sh
```

| Check | Expected |
|---|---|
| CPUID spoof | `sysctl -n machdep.cpu.model` reports 126 (Ice Lake), 10 cores / 12 threads |
| Package C-state | PC10 > 90 % at idle (`s0ix-status.sh`) |
| Sleep | enters sleep, fan stops |
| Wake | power button; lid if possible |
| GPU after wake | Metal still works, no panic, no GT reset |
| Battery | percentage + time remaining (ECEnabler + SMCBatteryManager) |
| Fan / temps | `SMCDellDDV` loaded; fan RPM in iStat/Mac Fan (`-ddvoff` to compare) |
| Ambient light | `kextstat | grep SMCLightSensor`; `ioreg -l | grep -i ambient` reports the `ALS0` device |
| Scheduler | `IntelHybridCores` loaded; `hcpower=4,2` in boot-args |
| Idle power | `powermetrics --samplers cpu_power` sane |

If lid wake fails, add `SSDT-LIDWAKE` from S0ixStandby and re-test.

## USB / storage / camera

| Check | Expected |
|---|---|
| PCH controller | `ioreg -rc AppleUSBXHCISPT` shows `8086:51ed` |
| Port map | `ioreg -rc AppleUSBHostPort` → 13 PCH ports + 3 `TXHC` |
| USB-A | USB 2 and USB 3 device both enumerate on port 3 |
| USB-C | data on both ports (`TXHC` personality); unproven on Tahoe |
| Bluetooth | port 10 is `UsbConnector = 255` (internal) |
| Camera | UVC works in Photo Booth (port 6) |
| NVMe | `diskutil list`, TRIM, no I/O errors |
| Fingerprint | **not supported** (BCM58200 is Linux-only), port 8 is internal |

If USB-A dies after a change, the port number is wrong: re-run
`./tools/probe-usb.py` on Linux with a stick plugged in and fix
`src/usb/ports.json`.
