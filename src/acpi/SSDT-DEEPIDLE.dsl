/*
 * SSDT-DEEPIDLE — advertise Apple Deep Idle (S0 sleep) to AppleACPIPlatform.
 * From labrouss/S0ixStandby (BSD-3-Clause).
 *
 * The 7430 exposes PEPD (_CID PNP0D80) and has no usable ACPI S3. With
 * LPS0/LXEN returning One under Darwin, macOS publishes
 * IOPMDeepIdleSupported and can sleep with type 7.
 */
DefinitionBlock ("", "SSDT", 2, "S0IX", "DEEPIDLE", 0x00001000)
{
    Scope (\_SB)
    {
        Method (LPS0, 0, NotSerialized)
        {
            If (_OSI ("Darwin"))
            {
                Return (One)
            }
            Return (Zero)
        }
    }

    Scope (\_GPE)
    {
        Method (LXEN, 0, NotSerialized)
        {
            If (_OSI ("Darwin"))
            {
                Return (One)
            }
            Return (Zero)
        }
    }
}
