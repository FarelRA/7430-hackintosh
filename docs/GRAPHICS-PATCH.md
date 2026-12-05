# WhateverXe Graphics `impostor.dylib` patch

`AppleIntelTGLGraphicsMTLDriver.bundle/Contents/MacOS/impostor.dylib` is the
guest-side shim in WhateverXe-Graphics 0.4.6. Its `_render` and `_renderPass`
wrappers call the native driver, then ask dyld who the caller was:

```text
movq  0x8(%rbp), %rdi        ; caller return address
...
callq _dladdr
...
callq _strlen
cmpq  $0x53, %rax
...
callq _strcmp                ; ".../AppleIntelTGLGraphicsMTLDriver"
...
```

Only callers inside `AppleIntelTGLGraphicsMTLDriver` take the descriptor/TLS
copy (`_renderPass`) or the `0xd0` field fixup (`_render`); every other caller
must receive the real descriptor. The check runs on every Metal render pass
and samples as `dyld3::MachOLoaded::findClosestSymbol`.

The patch replaces `dladdr`/`strlen`/`strcmp` with the bundle's precise
shared-cache predicate, `_xe_inSharedCache`, which the installer already uses
to patch `inDSC` in `descriptor.dylib`:

```text
movq  0x8(%rbp), %rdi        ; caller return address
callq _xe_inSharedCache
testb %al, %al
jne   real_descriptor        ; shared-cache caller: return the real struct
jmp   descriptor_fixup       ; driver caller: translate + 0xd0 fixup
```

This keeps the hot-path win (no `dladdr`, `strlen` or `strcmp`) without
forcing the translation on Metal.framework. The native call, descriptor/TLS
copy and `0xd0` fixup stay intact.

Do **not** jump unconditionally to the fixup body. `_descriptorPrivate` would
return the old-layout thread-local copy to Metal.framework's own serializer,
which crashes WindowServer in `_MTLCreateRenderPipelineScriptFromDescriptor`
(`createLinkedFunctions` / `createPipelineBufferDescriptorVector`) and leaves
the panel black.

There is no wrapper and no dylib injection. The patch is applied in place to
the bundle from the pinned package.

## Reviewed binary

| Item | Value |
|---|---|
| Package | `WhateverXe-Graphics-0.4.6.pkg` |
| Package SHA-256 | `70d5045937c3d34dabf6c5b7faf001bec904f6c64b6c1d4d0d350bea62200933` |
| Package component | `Tahoe.pkg` |
| File | `Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle/Contents/MacOS/impostor.dylib` |
| Architecture | x86_64, `MH_DYLIB` |
| Original size | 29696 bytes |
| Original SHA-256 | `cd415a30e111d9ad48e6dd1936d848c1e809821aa3770c93ae7c759a4454567c` |
| Patched SHA-256 | `15d85f4c2997d9dfffc59fa9712ffa001c226c26e740dac2e64196920a618703` |

The spec is `src/graphics/impostor/patch.json`. The patcher verifies the
package hash, the dylib hash, the Mach-O header, the bytes before and after
each range, and the exact original/patched bytes. Any other input is refused.

## Exact patch

`__TEXT` is at file offset 0 in this dylib, so the virtual addresses below are
also file offsets. Both ranges are 84 bytes (`0x54`).

| Function | Patch range | Target | Meaning |
|---|---|---|---|
| `_render` | `0x15ad..0x1601` | `0x1650` / `0x1601` | shared-cache caller returns the real struct; driver caller enters the `0xe0`/`0xd0` fixup |
| `_renderPass` | `0x1684..0x16d8` | `0x170c` / `0x16d8` | shared-cache caller returns the real struct; driver caller enters the TLS copy |

Both ranges use the same shape; only the relative offsets differ:

```text
48 8b 7d 08        movq 0x8(%rbp), %rdi   ; caller return address
e8 <rel32>         callq _xe_inSharedCache
84 c0              testb %al, %al
0f 85 <rel32>      jne real_descriptor
e9 <rel32>         jmp descriptor_fixup
90 ...             nop padding to 84 bytes
```

`_render` returns to `0x1650` (real descriptor) or jumps to `0x1601` (fixup);
`_renderPass` returns to `0x170c` or jumps to `0x16d8` (TLS copy).

`_render` original bytes:

```text
488b7d080f57c00f2945d00f2945c0488d75c0e8a202000085c00f95c04c8b65c04d85e40f95c120c180f90175754c89e7e8020300004883f8537667498d3c044883c7ac488d35a7040000e8e202000085c0754f
```

`_renderPass` original bytes:

```text
488b7d080f57c00f2945e00f2945d0488d75d0e8cb01000085c00f95c04c8b75d04d85f60f95c120c180f901755a4c89f7e82b0200004883f853764c498d3c064883c7ac488d35d0030000e80b02000085c07534
```

Patched `_render` bytes:

```text
488b7d08e8dafaffff84c00f8592000000e93e0000009090909090909090909090909090909090909090909090909090909090909090909090909090909090909090909090909090909090909090909090909090
```

Patched `_renderPass` bytes:

```text
488b7d08e803faffff84c00f8577000000e93e0000009090909090909090909090909090909090909090909090909090909090909090909090909090909090909090909090909090909090909090909090909090
```

Only those two ranges differ. The patcher asserts this before signing with a
byte-for-byte comparison outside the ranges.

## Build

Unsigned (PR validation; not installable under AMFI):

```sh
./scripts/03-build-graphics.py --unsigned
```

Signed:

```sh
export GRAPHICS_CA_CERT="$PWD/local/amfi-ca/chain.pem"  # leaf + intermediates + root
export GRAPHICS_CA_KEY="$PWD/local/amfi-ca/leaf.key"
./scripts/03-build-graphics.py
```

or pass `--ca-cert` / `--ca-key`. The certificate PEM must be a chain in
leaf-to-root order; `config/amfi-anchor.json` must contain the root CA with
`"enabled": true`. With no matching enabled anchor the build fails closed.

Defaults:

- input: `vendor/releases/whateverxe-graphics/payload/WhateverXe-Graphics-0.4.6.pkg`
- output: `out/graphics/`
- output bundle: `out/graphics/AppleIntelTGLGraphicsMTLDriver.bundle`
- `out/graphics/install.py` and `out/graphics/SHA256SUMS`

`--input` accepts the pinned `.pkg` or an already extracted `.bundle`.
Re-running on a patched dylib is idempotent: the ranges are detected and the
file is not rewritten.

## Signing

Signing uses `/usr/bin/codesign` only. No Homebrew, MacPorts or rcodesign
package is involved.

The codesign helper does this in a temporary directory:

```sh
# 1. turn the leaf key + chain into one PKCS#12 identity
/usr/bin/openssl pkcs12 -export -inkey leaf.key.pem -in leaf.pem \
  -certfile chain.pem -out signing.p12 -passout pass:"$PASSWORD" \
  -macalg sha1 -keypbe PBE-SHA1-3DES -certpbe PBE-SHA1-3DES

# 2. throw-away identity keychain
security create-keychain -p "$PASSWORD" "$TMP/signing.keychain-db"
security set-keychain-settings -lut 21600 "$TMP/signing.keychain-db"
security unlock-keychain -p "$PASSWORD" "$TMP/signing.keychain-db"
security import signing.p12 -k "$TMP/signing.keychain-db" -P "$PASSWORD" \
  -A -T /usr/bin/codesign
security set-key-partition-list -S apple-tool:,apple: -s -k "$PASSWORD" \
  "$TMP/signing.keychain-db"

# 3. the temporary keychain must be in the user search list
security list-keychains -d user -s "$TMP/signing.keychain-db" \
  $(security list-keychains -d user | tr -d '"')

# 4. codesign's identity is the SHA-1 from the identity list
security find-identity -p codesigning "$TMP/signing.keychain-db"
codesign --force --deep --sign "$SHA1" \
  --keychain "$TMP/signing.keychain-db" --timestamp=none \
  AppleIntelTGLGraphicsMTLDriver.bundle

# 5. verify before cleanup
codesign --verify --strict --verbose=2 AppleIntelTGLGraphicsMTLDriver.bundle
```

Cleanup restores the original keychain search list and deletes the temporary
keychain, even if signing fails.

`security find-identity -v` reports zero valid identities because the CA is
not in the build machine's trust store. That is intentional: `codesign` still
accepts the imported identity, and AMFI trust comes from the matching
`AMFIAnchor` provider plus `AMFIPass` at boot. No trust setting is added or
removed.

`codesign --deep` re-signs the nested code and the main
`AppleIntelTGLGraphicsMTLDriver` binary with the project CA. That removes the
original OCLP platform-binary property from the main driver, so WindowServer
rejects a plain re-signed bundle with:

```text
mapping process is a platform binary, but mapped file is not
```

`AMFIAnchor` grants CoreTrust exec trust for the same CA. `AMFIPass` 1.4.1 is
still loaded, but on macOS 26.7.3 the library-validation gate that produces
that error is cleared by the `Kernel > Patch` entries described below. Keep
AMFIPass, both kernel patches and the anchor enabled; do not fall back to
`amfi=0x80`.

The `--timestamp=none` flag keeps the build offline and deterministic. The
bundle is re-sealed with `--deep`, which signs the nested `CS`,
`descriptor.dylib`, `impostor.dylib` and `libigdmd.dylib` before the bundle
resource seal.

`--unsigned` leaves the old embedded signature and `_CodeSignature` in place.
That is intentional: the dylib must stay byte-identical outside the two patch
ranges for the PR check. The result is not installable under AMFI, so
`install.py` refuses it.

## AMFI anchor

`config/amfi-anchor.json` is the public half of the signing identity:

```json
{
  "schema": 1,
  "anchors": [
    {
      "name": "Example Root CA",
      "SPKI": "<base64 DER SubjectPublicKeyInfo>",
      "SKID": "<40 hex digits>",
      "enabled": true
    }
  ]
}
```

The checked-in file contains the project root anchor with `"enabled": true`.
Compute a replacement anchor from the public root certificate:

```sh
python3 scripts/lib/amfi_anchor.py \
  --cert local/root.cert.pem --name "Example Root CA" --full-config \
  > config/amfi-anchor.json
```

The helper reads the root SKID and SPKI with `openssl`, verifies a supplied
leaf-to-root chain, and emits the JSON. The matching AMFIAnchor provider
kext must also be in the EFI; a valid code signature alone does not make
AMFI trust the payload.

Two AMFI gates matter for this bundle. AMFIAnchor and its injector cover the
CoreTrust exec policy, which is the path the original OCLP-signed driver
already used. AMFIPass 1.4.1 is in `Kernel > Add` with no kernel range and
`-amfipassbeta` is in `boot-args` because the pinned 1.4.1 build needs it on
Darwin 24 and later. On macOS 26.7.3 that is not enough: AMFIPass does not
clear `cs_require_lv`, so WindowServer still refuses to map the re-signed
bundle. `Kernel > Patch` therefore carries OCLP's `Disable Library Validation
Enforcement` (`_cs_require_lv` -> `return 0`) and `Disable _csr_check() in
_vnode_check_signature` patches. Keep both enabled together with AMFIPass;
do not fall back to `amfi=0x80`.

The project CA and leaf live in `local/amfi-ca/` (`ca.key`, `ca.pem`,
`leaf.key`, `leaf.pem`, `chain.pem`). `local/` is gitignored, so back up the
private keys; losing `leaf.key` means the checked-in anchor can no longer sign
a payload until the CA is rotated in `config/amfi-anchor.json`.

## Verification

```sh
# hashes
shasum -a 256 out/graphics/AppleIntelTGLGraphicsMTLDriver.bundle/Contents/MacOS/impostor.dylib
shasum -a 256 -c out/graphics/SHA256SUMS

# signature
codesign --verify --strict --verbose=2 \
  out/graphics/AppleIntelTGLGraphicsMTLDriver.bundle
codesign -dvvv out/graphics/AppleIntelTGLGraphicsMTLDriver.bundle | grep Authority

# shared-cache predicate, no dladdr/strlen/strcmp in either wrapper
otool -tvV out/graphics/AppleIntelTGLGraphicsMTLDriver.bundle/Contents/MacOS/impostor.dylib |
  sed -n '/_render:/,/_xe_install_descriptor_placement.cold.1:/p' |
  grep -E 'dladdr|strlen|strcmp|_xe_inSharedCache|jne\s+0x1650|jne\s+0x170c|jmp\s+0x1601|jmp\s+0x16d8'
```

Expected: two `call _xe_inSharedCache` sites, `jne 0x1650` / `jne 0x170c` and
`jmp 0x1601` / `jmp 0x16d8`, and no `dladdr`, `strlen` or `strcmp` call
between `_render` and the end of `_renderPass`.

For the unsigned PR check, compare the original and patched dylibs directly:

```sh
python3 - <<'PY'
from pathlib import Path
a = Path("original/impostor.dylib").read_bytes()
b = Path("out/graphics/AppleIntelTGLGraphicsMTLDriver.bundle/Contents/MacOS/impostor.dylib").read_bytes()
ranges = [(0x15ad, 0x1601), (0x1684, 0x16d8)]
cursor = 0
for start, end in ranges:
    assert a[cursor:start] == b[cursor:start]
    cursor = end
assert a[cursor:] == b[cursor:]
print("outside ranges identical")
PY
```

## After a Graphics update

The patch is tied to the exact 0.4.6 binary. A new WhateverXe-Graphics release
changes the hash, and the patcher refuses it instead of applying stale offsets.
After an update:

1. extract the new Tahoe bundle and hash `impostor.dylib`;
2. disassemble `_render` and `_renderPass` and confirm the caller check and
   the `_xe_inSharedCache` predicate are still present and identical in shape;
3. update `src/graphics/impostor/patch.json` (input hash, patched hash, offsets,
   original/patched bytes, contexts);
4. rebuild unsigned, then signed; re-check the disassembly and byte ranges;
5. if upstream removes the check in source, drop this patch instead of
   re-applying it.

Do not apply the old spec to a new binary by editing only the SHA-256. The
offsets and the 84-byte ranges are part of the reviewed change.

## Limitations

- Tested only against WhateverXe-Graphics 0.4.6 on x86_64 Tahoe.
- The patch was verified by disassembly and byte comparison, not by a live
  Metal workload on this machine.
- The codesign path was exercised with the project's local CA/leaf. AMFI
  acceptance on boot still needs AMFIAnchor, its injector, AMFIPass and a
  hardware boot.
- `codesign --verify --strict` proves the bundle seal and signature are
  intact. It does not prove AMFI/CoreTrust will accept the anchor; that needs
  the matching AMFIAnchor provider, AMFIPass and a boot test.
