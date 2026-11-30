/*
 * Ambient Light Sensor device for SMCLightSensor.
 *
 * The 7430 DSDT has no ACPI0008 device, so macOS gets no ALS and backlight
 * automation has nothing to read. This declares a Darwin-only sensor with a
 * fixed illuminance (0x012C); SMCLightSensor then exposes it through SMC.
 *
 * From acidanthera/OpenCorePkg, Docs/AcpiSamples/Source/SSDT-ALS0.dsl
 * (BSD-3-Clause).
 */
DefinitionBlock ("", "SSDT", 2, "ACDT", "ALS0", 0x00000000)
{
    Scope (_SB)
    {
        Device (ALS0)
        {
            Name (_HID, "ACPI0008" /* Ambient Light Sensor Device */)  // _HID: Hardware ID
            Name (_CID, "smc-als")  // _CID: Compatible ID
            Name (_ALI, 0x012C)  // _ALI: Ambient Light Illuminance
            Name (_ALR, Package (0x01)  // _ALR: Ambient Light Response
            {
                Package (0x02)
                {
                    0x64,
                    0x012C
                }
            })
            Method (_STA, 0, NotSerialized)  // _STA: Status
            {
                If (_OSI ("Darwin"))
                {
                    Return (0x0F)
                }
                Else
                {
                    Return (Zero)
                }
            }
        }
    }
}
