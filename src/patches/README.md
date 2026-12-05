# Source patches

Vendor sources are pinned by `deps/sources.lock` and fetched by
`scripts/00-fetch-deps.py`. The patches here adapt those sources to the
Latitude 7430. Each project has a `series` file that lists its patches in
application order. The build resets the project to its pinned commit and
applies the series once.

Patches contain source changes only. They do not add, remove or edit tests.

## Layout

```
src/patches/<project>/<category>/<patch>
```

`<project>` is the upstream source tree the patch applies to. `<category>` is
the feature area. The patch name describes the change. Flat patches at the
project root are rejected; every `series` entry must be
`<category>/<patch>.patch`. `scripts/02-build-kexts.py` and
`scripts/06-verify.py` enforce this for every project.

## whateverxe

| Patch | Change |
|---|---|
| `power/01-deep-idle-csb-retention.patch` | keep the GPU context status buffer across Deep Idle |
| `display/02-edp-optional-link-rate.patch` | read the panel's eDP 1.4 optional-rate table and restore the PHY and core registers after power loss |
| `display/03-edp-firmware-trained-mode.patch` | keep the firmware-trained link and skip the donor's retrain |
| `display/04-edp-display-sleep-blank.patch` | stop scanout on display sleep without tearing down the link |
| `graphics/05-memory-controller-bypass.patch` | bypass the memory-controller path |
| `graphics/06-render-engine-without-posh.patch` | run the render engine without POSH |
| `graphics/07-gpu-reset-recovery.patch` | restore the render-domain registers that a GDRST wipes, halt the sibling engine and complete an orphan stamp |
| `graphics/08-posh-buffer-leak-fix.patch` | free the POSH buffer the Metal driver leaks |
| `media/09-va-null-slot-guard.patch` | skip empty renderer slots in the VA plug-in |
| `runtime/10-page-in-patcher.patch` | edit validated user pages once for the VA and POSH fixes |
| `media/11-va-runtime-guards.patch` | route the VA guards and the no-GVA start path |
| `graphics/12-display13-host-rps.patch` | install host RPS for Display13 paths that do not set the Alder Lake-N request |
| `graphics/13-submit-irq-hotpath.patch` | cache the TGL diagnostic and render-wake boot arguments on the submit/IRQ hot path |
| `graphics/14-csb12-teardown.patch` | drain in-flight context and task teardown writes before mappings are freed |
| `graphics/15-tgl-fence-kick.patch` | re-check a missed IOAccelFenceMachine flush-notify after a short delay |

## voodoops2

| Patch | Change |
|---|---|
| `input/ps2-shutdown-state-fix.patch` | hand the 8042 controller back in firmware state on a warm restart |

## applealc

| Patch | Change |
|---|---|
| `runtime/01-runtime-applehda-routes.patch` | install AppleHDA's power, pin-config, layout and platform hooks at image registration and resolve the codec list lazily in the resource callbacks |
| `pinconfig/02-alc289-output-enable.patch` | add the ALC289 layout 93 pin-output enables to the boot and wake config |

AppleALC owns every ALC289 policy hook. SimpleHDA is intentionally not
patched: it only restores the AppleHDA binary, resources and HAL redirect.

## Applying a series by hand

```sh
cd vendor/WhateverXe
while read -r patch; do
  case "$patch" in ''|'#'*) continue ;; esac
  git apply --whitespace=nowarn "../../src/patches/whateverxe/$patch"
done < ../../src/patches/whateverxe/series
```

`scripts/02-build-kexts.py` performs the same loop after it resets the tree to
the pinned commit.
