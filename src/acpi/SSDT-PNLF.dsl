/*
 * SSDT-PNLF adds the backlight device for the internal eDP panel.
 * Derived from Aniket601/Universal-AlderLake-IrisXe (BSD-3-Clause).
 * The 7430 has GFX0 under \_SB.PC00 with only _ADR; adding PNLF is safe.
 */
DefinitionBlock ("", "SSDT", 2, "7430", "PNLF", 0x00000000)
{
    External (_SB_.PC00.GFX0, DeviceObj)

    Scope (\_SB.PC00.GFX0)
    {
        Device (PNLF)
        {
            Name (_HID, EisaId ("APP0002"))
            Name (_CID, "backlight")
            Name (_UID, 0x13)

            Method (_STA, 0, NotSerialized)
            {
                If (_OSI ("Darwin"))
                {
                    Return (0x0B)
                }
                Return (Zero)
            }
        }
    }
}
