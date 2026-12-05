# Local input data

This directory holds this machine's own input data. Everything except this
README is gitignored and must never be committed.

| File | What it is | How to produce it |
|---|---|---|
| `dsdt.dat` | your own DSDT dump from the Latitude 7430 | on Linux, `sudo acpidump -b` (writes `dsdt.dat`), then `iasl -d dsdt.dat` |
| `smbios.env` | serial, MLB, UUID and ROM | `./scripts/04-personalize.py` (0600) |
| `amfi-ca/` | CA and leaf key that sign the Graphics bundle | see `docs/GRAPHICS-PATCH.md`, "AMFI anchor" |

`06-verify.py` reads `local/dsdt.dat` by default (`--dsdt PATH` overrides it)
to check the OpenCore AML renames against the dump. `05-make-efi.py`
auto-detects `local/smbios.env`; `04-personalize.py --file PATH` and
`05-make-efi.py --smbios-file PATH` override it.
