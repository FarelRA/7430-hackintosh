# Custom ALC289 layout (layout-id 143)

`layout143.xml` is AppleALC's ALC289 `layout13` (Dell XPS 15 9500) with
`LayoutID` changed to **143**; `Platforms143.xml` is `Platforms13.xml`. The
node map matches our own codec dump closely, so this is the right starting
point; only the machine-specific pin verbs and mic routing still need tuning.

Layout 13 references `PathMapID 13`, so the `PathMapID` inside both files is
intentionally left at 13. AppleALC selects the platform by the file's `Id`
(143) and the layout XML points at the matching `PathMapID`.

## Our codec graph

From `audio/alc289-codec.txt` (Realtek ALC289, subsystem `1028:0B0C`):

| Function | Pin | Path |
|---|---|---|
| Internal speaker | `0x14` | → DAC `0x02` |
| Headphone jack | `0x21` | → DAC `0x03` (headphone volume control) |
| Internal mic | `0x12` | → mux `0x24` → ADC `0x07` |
| Headset mic | `0x19` | → mixer `0x23` → ADC `0x08` |
| Headphone mic (alt) | `0x1b` | → ADC `0x09` path |
| Line out | `0x16` | present but not wired on this chassis |

Layout 13's paths are:

```text
input  0: 0x07 -> 0x24 -> 0x12        (internal mic)   ✓
input  1: 0x08 -> 0x23 -> 0x13/0x19   (headset mic)    ✓
output 0: 0x14 -> 0x02, 0x21 -> 0x03  (speaker + HP)   ✓
```

## Tahoe note

macOS 26 removed `AppleHDA.kext`. Load `SimpleHDA.kext` **after** AppleALC:
`Lilu → AppleALC → SimpleHDA`. `Kernel > Quirks > DisableLinkeditJettison`
must be true.

## Next iteration

1. Boot with `alcid=143`, check speakers → internal mic → headphone → headset mic.
2. A/B with stock `13` and `93`.
3. If the jack or headset mic misbehaves, copy the pin defaults from
   `audio/alc289-codec.txt` into the AppleALC pin verbs for `1028:0B0C` and
   adjust `Platforms143.xml` node `0x19`/`0x1b`.
4. Use `alcverbs=1` + `alc-verb` to probe individual nodes while testing.
