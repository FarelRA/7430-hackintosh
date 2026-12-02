# Pinned dependencies

How the build stays reproducible. Start at the [README](../README.md); the
component list and build steps are in [INSTALL](../docs/INSTALL.md).

Two lock files drive everything:

| File | Contents |
|---|---|
| `sources.lock` | git commit for every source tree under `vendor/` |
| `releases.lock.json` | tag, asset name and SHA-256 for every release binary |

`scripts/01-fetch-deps.py` reads both: it clones/fetches each source, moves it
to the default branch tip (or the locked commit with `--pinned`), links
`MacKernelSDK` into each consumer, then downloads the release binaries. It
also fetches one pinned single-file asset — the OcBinaryData boot chime —
into `vendor/ocbinarydata/` and verifies its SHA-256.

## What is built

Everything in the EFI is compiled from the **tip of its default branch**, not
from the last tag — that is what the reference 1265U build runs (Lilu 1.7.3,
VoodooPS2 2.3.8, …). Exact commits are in `sources.lock`.

Only two things are release binaries:

| Release | Why |
|---|---|
| OpenCorePkg 1.0.8 | the bootloader itself |
| WhateverXe-Graphics 0.4.6 | signed Apple driver payloads, installed inside macOS |

`XHCI-unsupported.kext` is ours (`src/kexts/`), and `UTBMap.kext` is
generated from `src/usb/ports.json`; neither is downloaded.

## Updating

By default every source tree moves to the tip of its default branch and the
lock is rewritten:

```sh
./scripts/01-fetch-deps.py
```

Use the locked commits instead:

```sh
./scripts/01-fetch-deps.py --pinned
```

For the two release binaries, bump `tag`/`asset` in `releases.json` and run:

```sh
./scripts/01-fetch-deps.py --force
```

Then rebuild (`./scripts/03-build-kexts.py`), run `./scripts/04-make-efi.py` and
`./scripts/05-verify.py`. CI rebuilds everything from the locks.
