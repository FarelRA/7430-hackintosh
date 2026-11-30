# Pinned dependencies

Two lock files make the build reproducible:

| File | Contents |
|---|---|
| `sources.lock` | git commit for every source tree under `vendor/` |
| `releases.lock.json` | tag, asset name and SHA-256 for every release binary |

`scripts/fetch-deps.sh` reads both: it clones/fetches each source, checks out
the pinned commit, then calls `scripts/fetch-releases.py` for the binaries.

## Current versions

| Component | Pin | Notes |
|---|---|---|
| OpenCorePkg | 1.0.8 | bootloader |
| Lilu | 1.7.2 | binary + SDK for AppleALC |
| VirtualSMC | 1.3.8 | + SMCBatteryManager / SMCProcessor / SMCDellSensors |
| WhateverXe | 0.8.6 | graphics kext |
| WhateverXe-Graphics | 0.4.5 | signed payload pkg, installed in macOS |
| AMFIAnchor | 0.1.2 | + codeless injector |
| AppleALC | 1.9.8 (source) | built with layout 143 |
| VoodooI2C | v2.9.1 (source) | built with the in-tree HID satellite |
| VoodooInjector | main (source) | codeless, our personalities |
| S0ixStandby | main (source) | plain-clang build |
| NVMeFix | 1.1.3 | |
| RestrictEvents | 1.1.6 | |
| BrightnessKeys | 1.0.3 | |
| CpuTscSync | 1.1.2 | |
| CpuTopologyRebuild | 2.0.2 | |
| ECEnabler | 1.0.6 | battery EC fields |
| USBToolBox | 1.2.0 | UTBMap still generated per machine |
| VoodooPS2 | 2.3.7 | keyboard |
| VoodooInput | 1.1.6 | standalone plugin + VoodooI2C Debug SDK headers |
| BrcmPatchRAM | 2.7.2 | BlueToolFixup |
| IntelBluetoothFirmware | v2.4.0 | AX211 |
| AirportItlwm-Tahoe | v2.4.0-alpha | only Tahoe build |
| SimpleHDA | v1.0.2 | restores AppleHDA on Tahoe |
| XHCI-unsupported | ours | `kexts/`, binds `AppleUSBXHCISPT` to `8086:51ed` |
| UTBMap | generated | from `usb/ports.json`, not a download |

## Updating

1. Find the newest **stable** release/tag:

   ```sh
   gh api repos/OWNER/REPO/releases/latest --jq '.tag_name'
   git ls-remote --tags https://github.com/OWNER/REPO 'refs/tags/TAG^{}'
   ```

2. For a release binary, bump `tag`/`asset` in `releases.json`, then:

   ```sh
   ./scripts/fetch-releases.py --force
   ```

3. For a source build, check out the tag locally and regenerate the lock:

   ```sh
   git -C vendor/REPO fetch --tags
   git -C vendor/REPO checkout TAG
   ./scripts/fetch-deps.sh          # rewrites sources.lock
   ```

4. Rebuild (`./scripts/build-kexts.sh`), run `./scripts/make-efi.py` and
   `./scripts/verify.sh`, then push. CI re-downloads/rebuilds from the locks.

Keep alpha/prerelease pins only where there is no stable alternative
(`AirportItlwm-Tahoe` on macOS 26).
