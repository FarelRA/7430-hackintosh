/*
 * SSDT-GPI0 — keep the Intel GPIO controller (INTC1055) present under Darwin.
 *
 * The DSDT's GPI0._STA returns 0x08 (present but not enabled/decoding) when
 * GPHD == 1, which hides the controller from VoodooGPIO.  Force 0x0F on macOS.
 *
 * Requires the OpenCore rename GPI0 _STA -> XSTA (see acpi/README.md).
 */
DefinitionBlock ("", "SSDT", 2, "7430", "GPI0", 0x00000000)
{
    External (_SB_.GPI0, DeviceObj)
    External (_SB_.GPI0.XSTA, MethodObj)

    Scope (\_SB.GPI0)
    {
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
