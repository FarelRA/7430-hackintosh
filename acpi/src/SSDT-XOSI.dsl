/*
 * SSDT-XOSI — make the firmware take its modern Windows path on macOS.
 *
 * Why we need it on the 7430: the touchpad/touchscreen _CRS methods check
 * "OSYS < 0x07DC". OSYS is set from _OSI("Windows ...") in the DSDT's _INI.
 * Without this, macOS leaves OSYS low and _CRS returns the dummy APIC
 * interrupt (SBFI) instead of the GPIO interrupt (SBFG) that VoodooI2C wants.
 *
 * Pair with the OpenCore ACPI rename _OSI -> XOSI.
 */
DefinitionBlock ("", "SSDT", 2, "7430", "XOSI", 0x00000000)
{
    Method (XOSI, 1, NotSerialized)
    {
        If (_OSI ("Darwin"))
        {
            If (Arg0 == "Windows 2001")    { Return (One) }
            If (Arg0 == "Windows 2001 SP1"){ Return (One) }
            If (Arg0 == "Windows 2001 SP2"){ Return (One) }
            If (Arg0 == "Windows 2001.1")  { Return (One) }
            If (Arg0 == "Windows 2006")    { Return (One) }
            If (Arg0 == "Windows 2009")    { Return (One) }
            If (Arg0 == "Windows 2012")    { Return (One) }
            If (Arg0 == "Windows 2013")    { Return (One) }
            If (Arg0 == "Windows 2015")    { Return (One) }
            If (Arg0 == "Windows 2016")    { Return (One) }
            If (Arg0 == "Windows 2017")    { Return (One) }
            If (Arg0 == "Windows 2018")    { Return (One) }
            If (Arg0 == "Windows 2019")    { Return (One) }
            If (Arg0 == "Windows 2020")    { Return (One) }
        }
        Return (_OSI (Arg0))
    }
}
