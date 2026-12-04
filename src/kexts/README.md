# Kext sources

Every entry is a lowercase, hyphenated source directory without a suffix.
`scripts/02-build-kexts.py` produces the `.kext` bundle in `out/kexts/`.

| Entry | Kind | Built by |
|---|---|---|
| `smcdellddv/` | C++ source tree | `02-build-kexts.py` |
| `voodooinjector/` | plist source tree | `02-build-kexts.py` |
| `xhci-unsupported/` | plist source tree | `02-build-kexts.py` |
| `utbdefault/` | plist source tree | `02-build-kexts.py` |

Source trees may contain `build.py`, `Info.plist` and their own C++ sources.
Plist-only trees contain just `Info.plist`; the build wraps it in the bundle.
