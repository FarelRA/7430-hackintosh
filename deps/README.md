# Pinned dependencies

How the build stays reproducible. Start at the [README](../README.md); the
component list and build steps are in [INSTALL](../docs/INSTALL.md).

Two lock files drive everything:

| File | Contents |
|---|---|
| `sources.lock` | git commit for every source tree under `vendor/` |
| `releases.lock.json` | tag, asset name and SHA-256 for every release binary |

`scripts/fetch-deps.sh` reads both: it clones/fetches each source, checks out
the pinned commit, links `MacKernelSDK` into each consumer, then calls
`scripts/fetch-releases.py` for the binaries.

## What is built

Everything in the EFI is compiled from the **tip of its default branch**, not
from the last tag — that is what the reference 1265U build runs (Lilu 1.7.3,
VoodooPS2 2.3.8, …). Exact commits are in `sources.lock`.

Only two things are release binaries:

| Release | Why |
|---|---|
| OpenCorePkg 1.0.8 | the bootloader itself |
| WhateverXe-Graphics 0.4.5 | signed Apple driver payloads, installed inside macOS |

`XHCI-unsupported.kext` is ours (`src/kexts/`), and `UTBMap.kext` is
generated from `src/usb/ports.json`; neither is downloaded.

## Updating

To move every source tree to the tip of its default branch and rewrite the
lock:

```sh
./scripts/fetch-deps.sh --latest
```

For the two release binaries, bump `tag`/`asset` in `releases.json` and run:

```sh
./scripts/fetch-releases.py --force
```

Then rebuild (`./scripts/build-kexts.sh`), run `./scripts/make-efi.py` and
`./scripts/verify.sh`. CI rebuilds everything from the locks.
