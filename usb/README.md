# USB map

`ports.json` is the source of truth; `scripts/make-utbmap.py` turns it into
`out/kexts/UTBMap.kext`, and `scripts/make-efi.py` regenerates it on every
assembly. Nothing here is hand-edited in the EFI.

## Why a map is required

Two things break USB on this machine without one:

1. **The firmware declares 24 ports.** `\_SB.PC00.XHCI.RHUB` has
   `HS01..HS14` and `SS01..SS10`; the controller only has 12 USB2 and 4 USB3
   ports. macOS stops at 15 ports per controller, so the SuperSpeed ports —
   which are declared last — fall off the end.
2. **`8086:51ed` is not in Apple's xHCI list.** `XHCI-unsupported.kext`
   injects the `AppleUSBXHCISPT` personality for the Alder Lake-P PCH
   controller. Without it macOS never attaches `AppleUSBXHCI` to the PCH and
   only the Thunderbolt controller is visible.

`USBToolBox.kext` removes the ACPI port definitions and injects the map, so the
`port` numbers below are the **hardware** indexes, not the ACPI `_ADR` values.

## What the hardware actually has

Read from `/sys/kernel/debug/usb/xhci/` on this laptop (see
`scripts/probe-usb.sh`):

| Controller | Ports | Notes |
|---|---|---|
| `00:14.0` PCH, `8086:51ed` | 1–12 USB2, 13–16 USB3 | 16 ports total |
| `00:0d.0` Thunderbolt, `8086:461e` | 1 USB2, 2 USB3 | the two USB-C ports |

The ACPI namespace at runtime is `HS01..HS10`, `USR1`, `USR2`, `SS01..SS04`.
`USR1`/`USR2` are USB redirection ports (hardware indexes 11 and 12), not
physical connectors, so they are not mapped.

Internal devices, confirmed on both Linux and the live port registers:

| Port | Device |
|---|---|
| 6 | Integrated webcam `0c45:6a18` |
| 8 | Broadcom BCM58200 ControlVault (fingerprint + smartcard) |
| 10 | Intel AX211 Bluetooth `8087:0033` |

These three **must** be `UsbConnector = 255` (internal), or macOS powers the
Bluetooth radio down as if it were removable.

## The map

| Port | Name | Type |
|---|---|---|
| 1–5, 7, 9 | `HS01`–`HS05`, `HS07`, `HS09` | 0, USB 2 Type-A |
| 3 | `HS03` | 3, USB 3 Type-A — the USB-A port |
| 6, 8, 10 | `HS06`, `HS08`, `HS10` | 255, internal |
| 13–15 | `SS01`–`SS03` | 3, USB 3 Type-A |
| `TXHC` 1–3 | `HS01`, `SS01`, `SS02` | 9, USB-C |

Port 16 (`SS04`) is dropped: with 13 PCH ports plus 3 Thunderbolt ports the
controller stays inside the 15-port limit without it.

## Verifying the USB-A port

The one assignment that cannot be read from registers is which USB2 port the
USB-A connector uses. `usb/ports.json` follows the published 7430 EFI, where
a mouse enumerated on port 3. To confirm on this machine:

```sh
./scripts/probe-usb.sh              # baseline
# plug a USB stick into the USB-A port
./scripts/probe-usb.sh              # the port that turns CCS is the answer
```

If it is not port 3, edit `usb/ports.json`, run `python3 scripts/make-efi.py`,
and re-run `./scripts/verify.sh`.

## Changing the map

Keep the map at or below 15 ports per controller. `verify.sh` rejects a larger
map, duplicate port numbers, a wrong `port-count`, a missing `XHCI`
personality, and internal ports that are not marked 255.
