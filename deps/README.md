# Pinned dependencies

How the build stays reproducible. Start at the [README](../README.md); the
component list and build steps are in [INSTALL](../docs/INSTALL.md).

Two lock files drive everything:

| File | Contents |
|---|---|
| `sources.lock` | git commit for every source tree under `vendor/` |
| `releases.lock.json` | tag or commit, asset name and SHA-256 for every release binary |

`scripts/00-fetch-deps.py` reads both: it clones/fetches each source, moves it
to the default branch tip (or the locked commit with `--pinned`), links
`MacKernelSDK` into each consumer, then downloads the release binaries. A
download that does not match the SHA-256 in `releases.lock.json` fails instead
of rewriting the lock; `--force` is the deliberate update path.

## What is built

Every compiled component in the EFI comes from the **tip of its default
branch**, not from the last tag. That is what the reference 1265U build runs (Lilu 1.7.3,
VoodooPS2 2.3.8, …). Exact commits are in `sources.lock`.

Only these components are release binaries:

| Release | Why |
|---|---|
| OpenCorePkg 1.0.8 | the bootloader itself |
| WhateverXe-Graphics 0.4.6 | signed Apple driver payloads, installed inside macOS |
| AMFIPass 1.4.1 | binary-only Lilu plugin from the OCLP payloads; no public source tree |

`AMFIPass.kext` is copied from the pinned archive by
`scripts/02-build-kexts.py`. It is the only kext that is not compiled from
`vendor/`, because OCLP publishes it as a signed binary only. Its entry in
`releases.json` uses `commit` and `path` instead of `tag`, so the zip is read
from the OCLP repository tree at an exact commit:

```json
{
  "name": "amfipass",
  "repo": "dortania/OpenCore-Legacy-Patcher",
  "commit": "<commit>",
  "asset": "AMFIPass-v1.4.1-RELEASE.zip",
  "path": "payloads/Kexts/Acidanthera/AMFIPass-v1.4.1-RELEASE.zip"
}
```

`XHCI-unsupported.kext` and `UTBDefault.kext` are built from the plist
sources in `src/kexts/`; neither is downloaded.

## Updating

By default every source tree moves to the tip of its default branch and the
lock is rewritten:

```sh
./scripts/00-fetch-deps.py
```

Use the locked commits instead:

```sh
./scripts/00-fetch-deps.py --pinned
```

For the release binaries, bump `tag`/`commit`, `path` and `asset` in
`releases.json` and run:

```sh
./scripts/00-fetch-deps.py --force
```

Then rebuild (`./scripts/02-build-kexts.py`), run `./scripts/05-make-efi.py` and
`./scripts/06-verify.py`. CI rebuilds everything from the locks.
