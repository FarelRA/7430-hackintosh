/*
 * SSDT-AWAC — disable the ACPI000E wake alarm and fall back to the legacy RTC.
 * Derived from OpenCore's SSDT-AWAC-DISABLE.dsl (BSD-3-Clause).
 *
 * Our DSDT has a root GNVS field STAS; Device (AWAC) gates its _STA on it.
 * Setting STAS=1 under Darwin makes AWAC disappear and the RTC surface.
 */
DefinitionBlock ("", "SSDT", 2, "ACDT", "NOAWAC", 0x00000000)
{
    External (STAS, IntObj)

    Scope (\)
    {
        Method (_INI, 0, NotSerialized)
        {
            If (_OSI ("Darwin"))
            {
                STAS = One
            }
        }
    }
}
