/*
 * SSDT-7430-I2C — keep the Latitude 7430 2-in-1 I2C-HID devices visible under Darwin.
 *
 * Touchpad:    ALPS  0488:101A at \_SB.PC00.I2C1.TPD0  (_CID PNP0C50)
 * Touchscreen: Wacom 056A:498D at \_SB.PC00.I2C0.TPL0  (_CID PNP0C50)
 *
 * The DSDT gates both _STA methods on BIOS/EC variables (TPDT/TPLT, I2CN) and
 * TPL0 additionally disables itself when GGIV(0x09020005) == 1.  The matching
 * _INI methods are also gated and do real work: they program INT1/INT2, BADR,
 * SPED and (for TPL0) _HID.  So we rename _INI -> XINI and _STA -> XSTA and
 * re-expose both under Darwin: force _STA = 0x0F, but always run the original
 * initialisation so _CRS returns a valid I2C address and speed.
 *
 * The original _CRS is left untouched.  SSDT-XOSI keeps OSYS >= 0x07DC, so
 * _CRS returns the GpioInt template (SBFG) instead of the dummy APIC one
 * (SBFI) whenever the firmware reports TPLM/TPDM == 0.
 *
 * Requires OpenCore ACPI renames (see docs/DESIGN.md):
 *   TPD0 _INI -> XINI, TPD0 _STA -> XSTA
 *   TPL0 _INI -> XINI, TPL0 _STA -> XSTA
 */
DefinitionBlock ("", "SSDT", 2, "7430", "I2C", 0x00001000)
{
    External (_SB_.PC00.I2C0.TPL0, DeviceObj)
    External (_SB_.PC00.I2C1.TPD0, DeviceObj)
    External (_SB_.PC00.I2C0.TPL0.XINI, MethodObj)
    External (_SB_.PC00.I2C1.TPD0.XINI, MethodObj)
    External (_SB_.PC00.I2C0.TPL0.XSTA, MethodObj)
    External (_SB_.PC00.I2C1.TPD0.XSTA, MethodObj)

    Scope (\_SB.PC00.I2C0.TPL0)
    {
        Method (_INI, 0, NotSerialized)
        {
            XINI ()
        }

        Method (_STA, 0, NotSerialized)
        {
            If (_OSI ("Darwin"))
            {
                Return (0x0F)
            }
            Return (XSTA ())
        }
    }

    Scope (\_SB.PC00.I2C1.TPD0)
    {
        Method (_INI, 0, NotSerialized)
        {
            XINI ()
        }

        Method (_STA, 0, NotSerialized)
        {
            If (_OSI ("Darwin"))
            {
                Return (0x0F)
            }
            Return (XSTA ())
        }
    }
}
