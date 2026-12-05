# Testing

What to check on hardware, and the current status. Start at the
[README](../README.md); build and boot steps are in [INSTALL](INSTALL.md).

**Validated in Recovery on the Latitude 7430 2-in-1.** Rows marked "Recovery"
were confirmed there; rows that need installed macOS are the checklist for your
unit.

| Subsystem | Expected | Status |
|---|---|---|
| Build (ACPI + kexts + EFI) | all SSDTs compile, every kext builds, `06-verify.py` passes | **Last CI build passed**; the audio ownership split needs a rebuild |
| OpenCore boot | picker appears, recovery starts, ACPI loads without `AE_ALREADY_EXISTS` | **Pass** with `macOS Base System` |
| Graphics / Metal | Iris Xe accelerated, Metal supported | **Recovery only**. The display works, but acceleration is absent |
| Internal display / brightness | 1920×1080 eDP, PNLF + BrightnessKeys | **Display pass**; brightness not tested |
| Audio | speakers, headphone jack, internal/headset mic | Not tested |
| Trackpad | ALPS pointer, tap, gestures | **Pass** in Recovery |
| Touchscreen / pen | Wacom touch point, hover + pressure if pen | **Pass** in Recovery |
| Keyboard | all keys, Fn brightness/volume, warm-restart fix | Needs the shipped `VoodooPS2Keyboard` plugin; verify on your unit |
| Wi-Fi / AirDrop | AX211 Wi-Fi 6, AWDL, AirDrop/Handoff | **Wi-Fi pass in Recovery**; AWDL not tested |
| Bluetooth | AX211 pairs mouse/keyboard/TWS | Not tested |
| Sleep / S0ix | PC10 > 90 %, wake by power button/lid | **Enabled**; stress-test on your unit |
| USB | PCH + TXHC ports, USB-A on `HS03`/`SS01` | `USBToolBox` + `UTBDefault`; verify on your unit |
| Battery / fan / temps | battery %, `SMCDellDDV` fan RPM/temps | Not tested |
| NVMe / camera | NVMe I/O, UVC camera | Not tested |
| Fingerprint | BCM58200 | Unsupported (Linux only) |

Boot the USB installer first, then the installed system. Record
`pass / partial / fail` and attach evidence.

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
ioreg -l | grep -E 'WEXEDPRate|WEXEDPFirmwareLink|WEXEDPLink|WEXEDPKeep'
ioreg -l | grep -E 'TGLHostRPSReady|N97HostRPSReady|TGLPowerSample|N97GTPowerSample'
sudo powermetrics --samplers gpu_power -n 2 -i 1000 | grep 'GPU Busy'
```

| Check | Expected |
|---|---|
| iGPU name | Intel Iris Xe Graphics, 1536 MB-ish |
| GPU host RPS | `TGLHostRPSReady` or `N97HostRPSReady = Yes`; matching power sample present |
| GPU busy | non-zero `GPU Busy` while dragging a window, not a flat `0.00%` |
| Metal | `Metal: Supported, feature set macOS GPUFamily2 v1` (or newer) |
| Internal eDP | 1920×1080, no offset/tearing |
| eDP optional rate | `WEXEDPRate` lists the `0x010` table, selects the panel's rate and shows `0x0A` (2.7 Gbps); `LINK_BW_SET` stays 0 |
| Firmware link record | `WEXEDPFirmwareLink` shows the firmware's rate/depth and what the donor is shown |
| Training corrections | `WEXEDPLink` records the interval/ASSR/TPS4 reads, the D0 + 8b/10b writes and the joined pattern writes |
| Firmware-trained mode | with `-wex-edp-keep`, `WEXEDPKeepReady = Yes` and `WEXEDPKeep` reports the link kept (reasons 0) |
| Brightness | slider + F1/F2 (PNLF + BrightnessKeys) |
| Display sleep/wake | `pmset displaysleepnow` then keypress; with `-wex-edp-blank` the panel stays powered and only scanout stops |
| GPU reset recovery | after a reset, `TGLGpuRecReady = Yes`, `TGLGpuRecLive` counters advance, and the session survives instead of freezing |
| HDMI / USB-C DP | external display, hotplug |
| H.264 / HEVC decode | QuickTime 1080p60 file |
| Userspace `impostor` patch | `out/graphics/install.py` installed; `shasum -a 256 /Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle/Contents/MacOS/impostor.dylib` matches the built hash; `sample WindowServer` no longer shows `findClosestSymbol` on every pass |
| AMFI library validation | `AMFIPass.kext` loaded after `AMFIAnchorInjector.kext`, `-amfipassbeta` in boot-args, `Kernel > Patch` has both `Disable Library Validation Enforcement` and `Disable _csr_check() in _vnode_check_signature` enabled, and no `mapping process is a platform binary` error in the WindowServer log |

Install the patched bundle inside macOS:

```sh
sudo out/graphics/install.py
```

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
| Layout | `layout-id` and `apple-layout-id` 93 in `DeviceProperties` |
| Audio after wake | speakers still work; EAPD `0x02` and pin output `0x40` |
| SimpleHDA | version 1.0.3, `SimpleHDAState` reports the stack registered |

Wake regression:

```sh
pmset sleepnow   # wake with the power button
alc-verb 0x14 0x0F0C 0   # expect 0x02 (EAPD on)
alc-verb 0x14 0x0F07 0   # expect 0x40 (speaker pin out)
```

AppleALC owns the wake path: its `performPowerStateChange` hook records
sleep and replays `initializePinConfigDefaultFromOverride` on the first
idle/active transition. If EAPD is `0x00` after wake, check the AppleALC
route installation before touching SimpleHDA:

```sh
ioreg -rc AppleALC | grep alc-applehda-hooks    # want "installed"
sudo log show --last boot | grep -iE 'AppleALC.*(failed|power change)|SimpleHDAState'
```

`alc-applehda-hooks = installed` means all four AppleHDA hooks were routed.
`failed` or absent means the route patch did not apply; check the
`failed to install one or more AppleHDA hooks` log line. SimpleHDA should
only report `SimpleHDAState = stack-registered` with version 1.0.3; it has
no wake hook.

## Wireless

```sh
system_profiler SPAirPortDataType
ioreg -l | grep -i 'IO80211\|AirportItlwm'
system_profiler SPBluetoothDataType
```

| Check | Expected |
|---|---|
| Wi-Fi | AX211 seen, WPA2/WPA3 connect, 5 GHz, `itlwm_he=1` (Wi-Fi 6) |
| WPA3 | `-itlwmwpa3` set; a WPA3-Personal (SAE/H2E) AP joins |
| Throughput | ~300+ Mbps down on 5 GHz with `-itlawdlnocoexmulti` |
| AirDrop | Mac ↔ iPhone, 1-4 s to connect; Handoff/Universal Clipboard |
| AWDL | `ifconfig awdl0` exists, `ItlwmAWDLBuildCheck` in ioreg |
| Experimental AirDrop | `-itlawdlamsdurx`, `-itlawdlamsdutx`, `-itlawdlpeerhandoff`, `-btleadvnodupfilter` in boot-args; `ITLAWDLAmsduRx`/`Tx` and `ITLAWDLCoexPeerHandoff*` in ioreg |
| BTLEAdvFixup | loaded, `-btleadv` in boot-args, no panic at boot |
| Bluetooth | AX211 appears, mouse/keyboard/TWS pair |
| Boot stall | if Wi-Fi never scans, toggle it once. Upstream issue #20 covers this stall |

If AirDrop fails after a macOS update, boot once without `-btleadv` before
updating, then re-enable it.

## Power / sleep

```sh
sudo pmset -a disablesleep 0
pmset -g
pmset sleepnow
./vendor/S0ixStandby/macos/s0ix-status.sh
```

| Check | Expected |
|---|---|
| Sleep enabled | `pmset -g` reports `SleepDisabled 0`; `pmset sleepnow` enters Deep Idle |
| CPUID spoof | `sysctl -n machdep.cpu.model` reports 126 (Ice Lake), 10 cores / 12 threads |
| Package C-state | PC10 > 90 % at idle (`s0ix-status.sh`) |
| Sleep | enters sleep, fan stops |
| Wake | power button; lid if possible |
| Input wake | keyboard and trackpad wake the machine from Deep Idle (`DeepIdleInputWake` loaded) |
| GPU after wake | Metal still works, no panic, no GT reset |
| Experimental S0ix | `-s0ixhdapm`, `-s0ixishpm`, `-s0ixl12`, `-s0ixclkpm` in boot-args; no Wi-Fi/audio loss after wake |
| Battery | percentage + time remaining (ECEnabler + SMCBatteryManager) |
| Fan / temps | `SMCDellDDV` loaded; fan RPM in iStat/Mac Fan (`-ddvoff` to compare) |
| Ambient light | `kextstat | grep SMCLightSensor`; `ioreg -l | grep -i ambient` reports the `ALS0` device |
| Scheduler | `IntelHybridCores` loaded; `hcpower=4,2` in boot-args |
| Idle power | `powermetrics --samplers cpu_power` sane |

Test one hour first, then overnight. The reference only proved 30 minutes, and
lid-triggered sleep, multi-hour sleep and sleep with the charger connected are
still unproven on this model. `LID0._PRW` arms lid wake; `-s0ixecwake` is the
heavier EC-wake mode and stays off.

## USB / storage / camera

| Check | Expected |
|---|---|
| PCH controller | `ioreg -rc AppleUSBXHCISPT` shows `8086:51ed` |
| Ports | `ioreg -rc AppleUSBHostPort` lists the PCH and `TXHC` controllers |
| USB-A | USB 2 device on `HS03`; USB 3 device on `SS01` |
| USB-C | data on both ports (`TXHC`); unproven on Tahoe |
| Bluetooth | AX211 on `HS10`; the no-map stack uses the hardware port descriptors |
| Camera | UVC works in Photo Booth (`HS06`) |
| NVMe | `diskutil list`, TRIM, no I/O errors |
| Fingerprint | **not supported** (BCM58200 is Linux-only, `HS08`) |

If USB-A dies after a change, confirm the controller bound with
`ioreg -rc AppleUSBXHCISPT`; do not add a custom map unless the no-map stack
cannot see the device.
