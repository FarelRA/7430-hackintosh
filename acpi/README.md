# ACPI pack for the Latitude 7430 2-in-1

Everything here is authored from **our own DSDT dump** (`acpi/dsdt.dat` /
`acpi/dsdt.dsl`, both gitignored). Only the `.dsl` sources are committed.

## Files

| SSDT | Purpose | Depends on rename |
|---|---|---|
| `SSDT-PLUG-ALT` | 64 `Processor` objects with `plugin-type=1` for XCPM (the DSDT declares `PR00..PR3F` as `ACPI0007` devices) | — |
| `SSDT-AWAC` | `STAS=1` under Darwin, disabling AWAC and exposing the legacy RTC | — |
| `SSDT-EC-USBX` | fake `EC` (`ACID0001`) + `USBX` power properties | — |
| `SSDT-GPI0` | force `GPI0._STA = 0x0F` under Darwin | `GPI0 _STA`→`XSTA` |
| `SSDT-PNLF` | backlight device under `\_SB.PC00.GFX0` | — |
| `SSDT-XOSI` | report Windows `_OSI` strings as true so `OSYS >= 0x07DC` | `_OSI`→`XOSI` |
| `SSDT-7430-I2C` | call the original `_INI` and force `_STA` on `TPD0`/`TPL0` under Darwin | `_INI`→`XINI`, `_STA`→`XSTA` on both |
| `SSDT-DEEPIDLE` | Deep Idle (`\_SB.LPS0`, `\_GPE.LXEN`) for S0ix sleep | — |

`SSDT-PLUG-ALT.dsl` is the sample from OpenCorePkg
(`Docs/AcpiSamples/Source/SSDT-PLUG-ALT.dsl`, BSD-3-Clause).

## Why `_INI` must be kept

`TPD0._INI` and `TPL0._INI` are not just status checks: they program `INT1`,
`INT2`, `BADR`, `SPED` and (for `TPL0`) `_HID`. Forcing `_STA` alone gives a
present device with a zero I2C address. So the config renames `_INI` to `XINI`
and `SSDT-7430-I2C` calls `XINI()` unconditionally.

## OpenCore `ACPI > Patch` entries

These are raw AML byte patches. `scripts/make-efi.py` writes them into
`config.plist`; `scripts/verify.sh` checks that each `Find` still occurs
exactly the expected number of times in the local dump.

### 1. `_OSI` → `XOSI` (all tables)

```text
Find:    5F 4F 53 49
Replace: 58 4F 53 49
Count:   0
```

### 2. `TPD0._INI` → `XINI`

```text
Find:    5F 49 4E 49 00 A0 08 5B 12 54 50 48 44
Replace: 58 49 4E 49 00 A0 08 5B 12 54 50 48 44
Count:   1
```

### 3. `TPL0._INI` → `XINI`

```text
Find:    5F 49 4E 49 00 A0 12 95 4F 53 59 53
Replace: 58 49 4E 49 00 A0 12 95 4F 53 59 53
Count:   1
```

### 4. `TPD0._STA` → `XSTA`

```text
Find:    5F 53 54 41 00 A0 13 90 92 93 54 50 44 54
Replace: 58 53 54 41 00 A0 13 90 92 93 54 50 44 54
Count:   1
```

### 5. `TPL0._STA` → `XSTA`

```text
Find:    5F 53 54 41 00 A0 18 93 47 47 49 56 0C 05 00 02 09 01
Replace: 58 53 54 41 00 A0 18 93 47 47 49 56 0C 05 00 02 09 01
Count:   1
```

### 6. `GPI0._STA` → `XSTA`

```text
Find:    14 5F 53 54 41 00 A0 0A 93 47 50 48 44 01
Replace: 14 58 53 54 41 00 A0 0A 93 47 50 48 44 01
Count:   1
```

## Why `SSDT-XOSI` is required

The DSDT's `_CRS`:

```text
If (OSYS < 0x07DC) { Return (SBFI) }        // dummy APIC interrupt
If (TPDM == 0)     { Return (I2CM + SBFG) } // GpioInt  ← what we want
Return (I2CM + SBFI)
```

`OSYS` is set from `_OSI("Windows 2015")` in the DSDT `_INI`. Without
`XOSI`, macOS leaves it at `0x03E8` and the touch devices get the dummy
interrupt. The original `_CRS` is kept; no `_CRS` rename is needed.

## Verify after boot

```sh
ioreg -lw0 -p IOACPIPlane | grep -E 'TPD0|TPL0' -A8
ioreg -rc AppleIntelLpssI2CController
ioreg -rc VoodooI2CHIDDevice
ioreg -rc VoodooGPIOTigerLakeLP
```
