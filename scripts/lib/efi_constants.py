"""Static tables and hardware values used to assemble the EFI."""
from __future__ import annotations

import base64
from .paths import ROOT

RELEASES = ROOT / "vendor" / "releases"
DEFAULT_OUT = ROOT / "out" / "EFI"
TEMPLATE = ROOT / "config" / "config.template.plist"
DEFAULT_SMBIOS = ROOT / "local" / "smbios.env"

# Order matters. WEX after Lilu, AMFIAnchor after Lilu, AMFIPass after
# AMFIAnchor and its injector, AppleALC before SimpleHDA, VoodooI2C before
# VoodooI2CHID before VoodooInjector.
# (Bundle name, MinKernel, MaxKernel)
KEXTS = [
    ("Lilu.kext", "", ""),
    ("VirtualSMC.kext", "", ""),
    ("SMCBatteryManager.kext", "", ""),
    ("SMCProcessor.kext", "", ""),
    ("SMCLightSensor.kext", "", ""),
    ("SMCDellDDV.kext", "", ""),
    ("WhateverXe.kext", "", ""),
    ("AMFIAnchor.kext", "20.0.0", "25.99.99"),
    ("AMFIAnchorInjector.kext", "20.0.0", "25.99.99"),
    # No MinKernel/MaxKernel: AMFIPass carries its own version checks and
    # the pinned 1.4.1 build needs -amfipassbeta on Darwin 24 and later.
    ("AMFIPass.kext", "", ""),
    ("NVMeFix.kext", "", ""),
    ("ECEnabler.kext", "", ""),
    ("RestrictEvents.kext", "", ""),
    ("CpuTscSync.kext", "", ""),
    ("IntelHybridCores.kext", "", ""),
    ("AppleALC.kext", "", ""),
    ("SimpleHDA.kext", "25.0.0", ""),
    ("VoodooInput.kext", "", ""),
    ("VoodooI2C.kext", "", ""),
    ("VoodooI2CHID.kext", "", ""),
    ("VoodooInjector.kext", "", ""),
    ("VoodooPS2Controller.kext", "", ""),
    ("XHCI-unsupported.kext", "", ""),
    ("USBToolBox.kext", "", ""),
    ("UTBDefault.kext", "", ""),
    ("ForbiddenItlwm.kext", "25.0.0", ""),
    ("IntelBluetoothFirmware.kext", "", ""),
    # BTLEAdvFixup replaces IntelBTPatcher: both hook the same function and
    # Lilu panics if two plugins do. Do not ship IntelBTPatcher alongside it.
    ("BTLEAdvFixup.kext", "25.0.0", ""),
    ("BlueToolFixup.kext", "21.0.0", ""),
    ("BrightnessKeys.kext", "", ""),
    ("S0ixStandby.kext", "", ""),
    # Keyboard/trackpad wake from Deep Idle; needs Lilu, VoodooPS2 and VoodooI2C.
    ("DeepIdleInputWake.kext", "", ""),
]

# Plugins that live inside a parent kext. Added only when present.
PLUGINS = [
    ("VoodooI2C.kext", "VoodooI2CServices.kext"),
    ("VoodooI2C.kext", "VoodooGPIO.kext"),
    ("VoodooPS2Controller.kext", "VoodooPS2Keyboard.kext"),
]

ACPI_ORDER = [
    "SSDT-PLUG-ALT.aml",
    "SSDT-AWAC.aml",
    "SSDT-EC-USBX.aml",
    "SSDT-GPI0.aml",
    "SSDT-PNLF.aml",
    "SSDT-XOSI.aml",
    "SSDT-7430-I2C.aml",
    "SSDT-DEEPIDLE.aml",
    "SSDT-ALS0.aml",
]

# AML byte patches, see docs/DESIGN.md. Each Find is unique in the 7430 DSDT.
ACPI_PATCHES = [
    {
        "Comment": "_OSI to XOSI rename (all tables)",
        "Find": bytes.fromhex("5F4F5349"),
        "Replace": bytes.fromhex("584F5349"),
        "Count": 0,
    },
    {
        "Comment": "TPD0 _INI to XINI (ALPS touchpad init)",
        "Find": bytes.fromhex("5F494E4900A0085B12 54504844".replace(" ", "")),
        "Replace": bytes.fromhex("58494E4900A0085B12 54504844".replace(" ", "")),
        "Count": 1,
    },
    {
        "Comment": "TPL0 _INI to XINI (Wacom touchscreen init)",
        "Find": bytes.fromhex("5F494E4900A01295 4F535953".replace(" ", "")),
        "Replace": bytes.fromhex("58494E4900A01295 4F535953".replace(" ", "")),
        "Count": 1,
    },
    {
        "Comment": "TPD0 _STA to XSTA (ALPS touchpad)",
        "Find": bytes.fromhex("5F53544100A01390 92935450 4454".replace(" ", "")),
        "Replace": bytes.fromhex("5853544100A01390 92935450 4454".replace(" ", "")),
        "Count": 1,
    },
    {
        "Comment": "TPL0 _STA to XSTA (Wacom touchscreen)",
        "Find": bytes.fromhex("5F53544100A01893 47474956 0C050002 0901".replace(" ", "")),
        "Replace": bytes.fromhex("5853544100A01893 47474956 0C050002 0901".replace(" ", "")),
        "Count": 1,
    },
    {
        "Comment": "GPI0 _STA to XSTA (Intel GPIO controller)",
        "Find": bytes.fromhex("145F53544100A00A93 47504844 01".replace(" ", "")),
        "Replace": bytes.fromhex("145853544100A00A93 47504844 01".replace(" ", "")),
        "Count": 1,
    },
]

# OCLP's non-``amfi=0x80`` library-validation path. AMFIPass 1.4.1 alone does
# not clear ``cs_require_lv`` on macOS 26.7.3 (WindowServer still logs
# ``mapping process is a platform binary, but mapped file is not`` and refuses
# to map the re-signed MTL driver), so the same two kernel patches OCLP enables
# are required. The first replaces ``cs_require_lv`` with ``return 0``; the
# second forces the ``_csr_check`` result inside AMFI's
# ``_vnode_check_signature`` to success.
KERNEL_PATCHES = [
    {
        "Arch": "x86_64",
        "Base": "_cs_require_lv",
        "BaseSkip": 0,
        "Comment": "Disable Library Validation Enforcement",
        "Count": 0,
        "Enabled": True,
        "Find": b"",
        "Identifier": "kernel",
        "Limit": 0,
        "Mask": b"",
        "MaxKernel": "",
        "MinKernel": "20.0.0",
        "Replace": bytes.fromhex("b800000000c3"),
        "ReplaceMask": b"",
        "Skip": 0,
    },
    {
        "Arch": "x86_64",
        "Base": "__ZL22_vnode_check_signatureP5vnodeP5labeliP7cs_blobPjS5_ijPPcPm",
        "BaseSkip": 0,
        "Comment": "Disable _csr_check() in _vnode_check_signature",
        "Count": 1,
        "Enabled": True,
        "Find": bytes.fromhex("01000000e80000000085c075"),
        "Identifier": "com.apple.driver.AppleMobileFileIntegrity",
        "Limit": 0,
        "Mask": bytes.fromhex("ffffffffff00000000ffffff"),
        "MaxKernel": "",
        "MinKernel": "22.0.0",
        "Replace": bytes.fromhex("01000000b80100000085c075"),
        "ReplaceMask": b"",
        "Skip": 0,
    },
]

DRIVERS = ["OpenRuntime.efi", "ResetNvramEntry.efi", "OpenHfsPlus.efi"]
TOOLS = ["OpenShell.efi"]

GPU_PATH = "PciRoot(0x0)/Pci(0x2,0x0)"
AUDIO_PATH = "PciRoot(0x0)/Pci(0x1F,0x3)"
# ISHD._ADR is 0x00120000 on this unit (00:12.0), not 0x17.0.
ISH_PATH = "PciRoot(0x0)/Pci(0x12,0x0)"
# The 7430's ALC289 layout, verified on the same model with AppleALC.
AUDIO_LAYOUT = 93
AUDIO_CODEC_ID = 0x10EC0289

STOLEN_MEM_60MB = bytes.fromhex("0000C003")

# Ice Lake-U (family 6, model 0x7E) as MacBookPro16,2 reports it. Used to
# unlock PC10/S0ix on Alder Lake; see docs/DESIGN.md.
ICE_LAKE_CPUID = base64.b64decode("5QYHAAAAgAAAAAAAAAAAAA==")
CPUID_MASK = base64.b64decode("/////wAA/wAAAAAAAAAAAA==")
