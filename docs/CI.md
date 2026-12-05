# CI

Both workflows run on GitHub's `macos-26-intel` runner (x86_64 macOS 26).
They use `contents: read`, a concurrency group per workflow/ref, and
`workflow_dispatch`. Path filters keep documentation and unrelated changes
from starting a build.

| Workflow | Artifact | Purpose |
|---|---|---|
| `build-kexts.yml` | `7430-EFI`, `7430-custom-kexts` | ACPI, kexts from source, EFI assembly and verification |
| `build-graphics.yml` | `7430-graphics` | Patched, signed WhateverXe Graphics bundle |

This project uses **MacPorts**, not Homebrew. `build-kexts.yml` installs
the latest macports-base release for Tahoe, then `acpica` with
`sudo /opt/local/bin/port install acpica`. The MacPorts distfiles cache is
deliberately not used: a fresh runner has no `/opt/local` before MacPorts is
installed, so `actions/cache` cannot restore that path. `build-graphics.yml`
needs no package manager: it uses the macOS-provided `codesign`, `security`,
`pkgutil` and `shasum`.

## Caches

Both workflows cache the pinned inputs and the expensive build output:

- `vendor/releases` keyed on `deps/releases.lock.json`.
- every pinned `vendor/<repo>` git checkout keyed on `deps/sources.lock`.
- `out/DerivedData` in `build-kexts.yml`, keyed on both lock files, so
  `xcodebuild` reuses object files and link products across runs.

The pinned git sources are the bulk of the checkout cost, so caching them
avoids re-cloning every upstream on each run. A final step resets and cleans
the vendor trees, so the saved cache contains pristine checkouts instead of
build products.

## build-kexts.yml

Runs on push to `main`, on pull requests, and on manual dispatch when one of
these changes:

```
src/acpi/**
src/kexts/**
src/patches/**
config/**
deps/**
scripts/00-fetch-deps.py
scripts/01-build-acpi.py
scripts/02-build-kexts.py
scripts/04-personalize.py
scripts/05-make-efi.py
scripts/06-verify.py
scripts/07-test-hardware.py
scripts/hwtest/**
scripts/lib/acpi_build.py
scripts/lib/amfi_*.py
scripts/lib/build_*.py
scripts/lib/cli.py
scripts/lib/deps_*.py
scripts/lib/efi_*.py
scripts/lib/hwtest_*.py
scripts/lib/patch_series.py
scripts/lib/paths.py
scripts/lib/personalize.py
scripts/lib/verify_*.py
.github/workflows/build-kexts.yml
```

The job fetches the pinned sources and releases, compiles every SSDT, builds
every kext from its pinned source commit, stages the binary-only AMFIPass
release, assembles the EFI and runs `scripts/06-verify.py`. Exit code 2 is accepted because CI has no local SMBIOS
serial; any other non-zero code fails the job. `scripts/04-personalize.py` is
not run in CI, so no serial is ever uploaded.

`06-verify.py` also enforces repository conventions: patch series must use
`<project>/<category>/<patch>.patch`, every patch must be listed in its series
and in `src/patches/README.md`, top-level scripts must be executable with the
Python shebang, script references and Markdown links must resolve, and the
ACPI/kext sources must stay wired into the build.

Before upload, each artifact gets a `SHA256SUMS` file at its root. The paths
inside are relative to the artifact root, so the file verifies from a fresh
download:

```sh
tmp="$(mktemp)"
( cd out/EFI && find . -type f -print0 | sort -z | xargs -0 shasum -a 256 ) > "$tmp"
mv "$tmp" out/EFI/SHA256SUMS
( cd out/EFI && shasum -a 256 -c SHA256SUMS )
```

The same command is run for `out/kexts`. Both `SHA256SUMS` files are included
in the uploaded artifacts.

Reproduce locally on macOS with Xcode command-line tools:

```sh
sudo /opt/local/bin/port install acpica
./scripts/00-fetch-deps.py --pinned
./scripts/01-build-acpi.py
./scripts/02-build-kexts.py
./scripts/05-make-efi.py
./scripts/06-verify.py || [ "$?" -eq 2 ]
```

## build-graphics.yml

Runs on push to `main`, on pull requests, and on manual dispatch when one of
these changes:

```
src/graphics/**
config/amfi-anchor.json
deps/releases.json
deps/releases.lock.json
scripts/00-fetch-deps.py
scripts/03-build-graphics.py
scripts/lib/graphics_*.py
scripts/lib/amfi_*.py
scripts/lib/deps_*.py
scripts/lib/paths.py
.github/workflows/build-graphics.yml
```

The job downloads the pinned WhateverXe-Graphics package, patches
`impostor.dylib`, re-seals and signs
`AppleIntelTGLGraphicsMTLDriver.bundle`, writes `install.py` and
`SHA256SUMS`, then verifies the hashes and, for signed builds, the signature.
The upload is the whole `out/graphics` directory as artifact `7430-graphics`.

### Signing tool

Signing uses the built-in **`/usr/bin/codesign`** with a throw-away keychain
created and deleted by `scripts/03-build-graphics.py`; it also imports the
leaf key and certificate chain with `security` in a temporary directory.
No trust setting is changed on the runner; `codesign` accepts the imported
identity and AMFI trust comes from AMFIAnchor and AMFIPass at boot. No
Homebrew, MacPorts or rcodesign package is installed.

### Secrets

Configure both repository secrets:

| Secret | Contents |
|---|---|
| `AMFI_CA_CERT_PEM` | PEM certificate chain: leaf, intermediates, root CA (`local/amfi-ca/chain.pem`) |
| `AMFI_CA_KEY_PEM` | PEM private key for the leaf certificate (`local/amfi-ca/leaf.key`) |

The workflow writes them to `$RUNNER_TEMP/amfi-signing` with `umask 077`
(mode `0600`) and removes that directory in an `if: always()` step. The build
script uses its own `mktemp` keychain and deletes it on success or failure.
Neither the key nor the certificate is printed or uploaded.

The root CA in `AMFI_CA_CERT_PEM` must also appear as an enabled anchor in
`config/amfi-anchor.json`; otherwise signing fails closed. The checked-in file
contains the project root anchor; replace it only when rotating the CA.

### Pull requests vs. main

| Event | Signing |
|---|---|
| Push to `main` | Required; missing secrets fail before the build |
| `workflow_dispatch` | Required; missing secrets fail before the build |
| `pull_request` | Signed when both secrets are available; otherwise `--unsigned` with a warning |

An unsigned PR artifact is for build validation only. It is not installable
while AMFI is enabled and is never uploaded as a production build. A signed
PR still fails if the certificate chain does not match an enabled anchor.

### Verify and reproduce locally

```sh
./scripts/00-fetch-deps.py --pinned

# Signed build. Keep both files outside the repository and mode 0600.
./scripts/03-build-graphics.py \
  --ca-cert /secure/amfi-ca-chain.pem \
  --ca-key /secure/amfi-ca-key.pem

codesign --verify --strict out/graphics/*.bundle
( cd out/graphics && shasum -a 256 -c SHA256SUMS )
```

Or use the environment variables the script also accepts:

```sh
export GRAPHICS_CA_CERT=/secure/amfi-ca-chain.pem
export GRAPHICS_CA_KEY=/secure/amfi-ca-key.pem
./scripts/03-build-graphics.py
```

For an unsigned PR-style build:

```sh
./scripts/03-build-graphics.py --unsigned
( cd out/graphics && shasum -a 256 -c SHA256SUMS )
```

`--unsigned` cannot be combined with `--ca-cert`/`--ca-key`. The generated
`install.py` refuses an unsigned bundle, and AMFI would reject it anyway.
