#!/usr/bin/env bash
# Sanity checks for the ACPI pack, the config and the assembled EFI.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
EFI="$ROOT/out/EFI"
CFG="$EFI/EFI/OC/config.plist"
fail=0
warn=0

ok()   { echo "  ok   $*"; }
bad()  { echo "  FAIL $*"; fail=1; }
note() { echo "  warn $*"; warn=1; }

echo "== ACPI sources =="
if command -v iasl >/dev/null; then
  "$ROOT/scripts/build-acpi.sh" >/dev/null || bad "iasl compile"
  ok "all SSDTs compile"
else
  note "iasl not installed; skipping compile"
fi

echo "== ACPI renames vs. the local DSDT dump =="
if [ -f "$ROOT/acpi/dsdt.dat" ]; then
  python3 - "$ROOT" <<'PY'
import sys, importlib.util
root = sys.argv[1]
spec = importlib.util.spec_from_file_location("makeefi", root + "/scripts/make-efi.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
data = open(root + "/acpi/dsdt.dat", "rb").read()
for p in m.ACPI_PATCHES:
    if len(p["Find"]) != len(p["Replace"]):
        print(f"  FAIL {p['Comment']}: Find/Replace length differ"); sys.exit(1)
    n = data.count(p["Find"])
    if p["Count"] == 0:
        print(f"  ok   {p['Comment']}: {n} occurrence(s), count=0")
    elif n != p["Count"]:
        print(f"  FAIL {p['Comment']}: expected {p['Count']}, found {n}")
        sys.exit(1)
    else:
        print(f"  ok   {p['Comment']}: {n} occurrence(s)")
PY
else
  note "no acpi/dsdt.dat dump; cannot verify rename uniqueness"
fi

echo "== config.plist =="
if [ -f "$CFG" ]; then
  set +e
  python3 - "$ROOT" "$CFG" "$EFI" <<'PY'
import importlib.util, os, plistlib, sys
root, cfg_path, efi = sys.argv[1], sys.argv[2], sys.argv[3]
spec = importlib.util.spec_from_file_location("makeefi", root + "/scripts/make-efi.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
d = plistlib.load(open(cfg_path, "rb"))
acpi_dir = os.path.join(efi, "EFI", "OC", "ACPI")
kext_dir = os.path.join(efi, "EFI", "OC", "Kexts")

fail = False
have_acpi = {a["Path"] for a in d["ACPI"]["Add"]}
missing = [a for a in m.ACPI_ORDER if a not in have_acpi or not os.path.isfile(os.path.join(acpi_dir, a))]
if missing:
    fail = True
    print(f"  FAIL ACPI files ({len(m.ACPI_ORDER) - len(missing)}/{len(m.ACPI_ORDER)})")
    for x in missing: print("        missing:", x)
else:
    print(f"  ok   all {len(m.ACPI_ORDER)} ACPI files present")

have_kexts = {k["BundlePath"] for k in d["Kernel"]["Add"]}
missing = [k for k, _, _ in m.KEXTS if k not in have_kexts]
if missing:
    fail = True
    print(f"  FAIL kexts ({len(m.KEXTS) - len(missing)}/{len(m.KEXTS)})")
    for x in missing: print("        missing:", x)
else:
    print(f"  ok   all {len(m.KEXTS)} required kexts present")

bad_exec = []
for k in d["Kernel"]["Add"]:
    ep = k.get("ExecutablePath") or ""
    if ep and not os.path.isfile(os.path.join(kext_dir, k["BundlePath"], ep)):
        bad_exec.append((k["BundlePath"], ep))
if bad_exec:
    fail = True
    for bundle, ep in bad_exec:
        print(f"  FAIL missing executable {ep} in {bundle}")
else:
    print("  ok   all declared kext executables exist")

ids = {}
dups = []
for k in d["Kernel"]["Add"]:
    info = os.path.join(kext_dir, k["BundlePath"], "Contents", "Info.plist")
    if not os.path.isfile(info):
        continue
    ident = plistlib.load(open(info, "rb")).get("CFBundleIdentifier")
    if ident in ids:
        dups.append((ident, ids[ident], k["BundlePath"]))
    ids[ident] = k["BundlePath"]
if dups:
    fail = True
    for ident, a, b in dups:
        print("  FAIL duplicate bundle id", ident, "in", a, "and", b)
else:
    print("  ok   no duplicate kext bundle identifiers")

nv = d["NVRAM"]["Add"]["7C436110-AB2A-4BBB-A880-FE41995C9F82"]
if nv["csr-active-config"].hex() == "03080000":
    print("  ok   csr-active-config 0x803")
else:
    fail = True
    print("  FAIL csr-active-config is", nv["csr-active-config"].hex())

ba = nv.get("boot-args", "")
required_flags = [
    "-allow3d", "-disablegfxfirmware", "-igfxdvmt", "-wex-s0-csb-resync",
    "-s0ixnogpureset", "-btleadv", "itlwm_he=1", "npci=0x2000",
    "hcpower=4,2",
]
missing_flags = [f for f in required_flags if f not in ba]
if missing_flags:
    fail = True
    print("  FAIL boot-args missing:", " ".join(missing_flags))
else:
    print("  ok   boot-args carry the WEX / S0ix / Wi-Fi flags")

if "-s0ixecwake" in ba:
    fail = True
    print("  FAIL -s0ixecwake is set; LID0._PRW is the wake source, EC wake is not needed")
else:
    print("  ok   lid wake from LID0._PRW (no experimental EC wake)")

props = d["DeviceProperties"]["Add"]
if props.get(m.ISH_PATH, {}).get("compatible") == "pci8086,a182":
    print("  ok   ISH compatible string (pci8086,a182)")
else:
    fail = True
    print("  FAIL ISH compatible string missing")
if props.get(m.AUDIO_PATH, {}).get("AFGLowPowerState") == b"\x00\x00\x00\x00":
    print("  ok   audio AFGLowPowerState")
else:
    fail = True
    print("  FAIL audio AFGLowPowerState missing")

if d["Kernel"].get("Emulate", {}).get("Cpuid1Data") == m.ICE_LAKE_CPUID:
    print("  ok   Ice Lake CPUID spoof for PC10/S0ix")
else:
    fail = True
    print("  FAIL Ice Lake CPUID spoof is not set (S0ix stays at PC6)")

if "ForbiddenItlwm.kext" in have_kexts and "BTLEAdvFixup.kext" in have_kexts:
    print("  ok   ForbiddenItlwm + BTLEAdvFixup")
else:
    fail = True
    print("  FAIL ForbiddenItlwm/BTLEAdvFixup missing")
if "AirportItlwm.kext" in have_kexts:
    fail = True
    print("  FAIL AirportItlwm and ForbiddenItlwm must not be loaded together")
if "IntelBTPatcher.kext" in have_kexts:
    fail = True
    print("  FAIL IntelBTPatcher hooks the same function as BTLEAdvFixup")

if d["Kernel"]["Quirks"].get("XhciPortLimit") is False:
    print("  ok   XhciPortLimit is off (map is under 15 ports)")
else:
    fail = True
    print("  FAIL XhciPortLimit must be false once a USB map is used")

xhci = os.path.join(kext_dir, "XHCI-unsupported.kext", "Contents", "Info.plist")
if os.path.isfile(xhci):
    xd = plistlib.load(open(xhci, "rb"))
    match = " ".join(
        p.get("IOPCIPrimaryMatch", "") for p in xd.get("IOKitPersonalities", {}).values()
    )
    if "0x51ed8086" in match:
        print("  ok   XHCI-unsupported claims the ADL-P PCH controller (8086:51ed)")
    else:
        fail = True
        print("  FAIL XHCI-unsupported does not claim 8086:51ed")
else:
    fail = True
    print("  FAIL XHCI-unsupported.kext is missing")

utb = os.path.join(kext_dir, "UTBMap.kext", "Contents", "Info.plist")
if os.path.isfile(utb):
    ud = plistlib.load(open(utb, "rb"))
    problems = []
    per = ud.get("IOKitPersonalities", {})
    if "XHCI" not in per:
        problems.append("no XHCI personality")
    for name, body in per.items():
        props = body.get("IOProviderMergeProperties", {})
        ports = props.get("ports", {})
        nums = [int.from_bytes(v["port"], "little") for v in ports.values()]
        if not nums:
            problems.append(f"{name}: no ports")
            continue
        if len(nums) > 15:
            problems.append(f"{name}: {len(nums)} ports (>15)")
        if len(set(nums)) != len(nums):
            problems.append(f"{name}: duplicate port numbers")
        if int.from_bytes(props.get("port-count", b"\0\0\0\0"), "little") != max(nums):
            problems.append(f"{name}: port-count mismatch")
    if "XHCI" in per:
        p = per["XHCI"]["IOProviderMergeProperties"]["ports"]
        internal = {int.from_bytes(v["port"], "little") for v in p.values()
                    if v.get("UsbConnector") == 255}
        if not {6, 8, 10}.issubset(internal):
            problems.append("webcam/fingerprint/Bluetooth (6,8,10) are not all internal")
    if problems:
        fail = True
        for p in problems:
            print("  FAIL USB map:", p)
    else:
        print(f"  ok   UTBMap: {len(per)} controller(s), ports within the 15-port limit")
else:
    fail = True
    print("  FAIL UTBMap.kext is missing")

serial = d["PlatformInfo"]["Generic"]["SystemSerialNumber"]
placeholder = "GENERATE" in serial or len(serial) < 10
if placeholder:
    print("  warn SMBIOS serial is a placeholder; run GenSMBIOS before real use")
elif fail:
    print("  SMBIOS serial is set")

sys.exit(1 if fail else (2 if placeholder else 0))
PY
  rc=$?
  set -e
  [ "$rc" -eq 1 ] && fail=1
  [ "$rc" -eq 2 ] && warn=1
else
  note "config.plist not generated; run scripts/make-efi.py"
fi

echo "== EFI layout =="
for f in EFI/BOOT/BOOTx64.efi EFI/OC/OpenCore.efi EFI/OC/Drivers/OpenRuntime.efi; do
  [ -f "$EFI/$f" ] && ok "$f" || bad "missing $f"
done

echo
if [ "$fail" -ne 0 ]; then echo "verify: FAILED"; exit 1; fi
[ "$warn" -ne 0 ] && echo "verify: passed with warnings" || echo "verify: passed"
