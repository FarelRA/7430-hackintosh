# Kext sources

Two naming rules apply here.

- A source tree that `scripts/03-build-kexts.py` compiles is a lowercase,
  hyphenated directory without a suffix. Example: `smcdellddv/`.
- A ready codeless bundle keeps its final bundle name and the `.kext` suffix.
  Example: `XHCI-unsupported.kext/`.

| Entry | Kind | Built by |
|---|---|---|
| `smcdellddv/` | source tree | `03-build-kexts.py` |
| `voodooinjector/` | source tree | `03-build-kexts.py` |
| `XHCI-unsupported.kext/` | ready bundle | copied into `out/kexts` |

Source trees may contain `build.py`, `Info.plist` and their own C++ sources.
Ready bundles are copied as-is and contain only `Contents/Info.plist`.
