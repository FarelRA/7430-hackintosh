#!/usr/bin/env bash
# Copy src/audio/{layout,Platforms}143.xml into the fetched AppleALC tree
# and register layout-id 143. Called by build-kexts.sh before AppleALC builds.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEST="$ROOT/vendor/AppleALC/Resources/ALC289"
[ -d "$DEST" ] || { echo "AppleALC not fetched"; exit 1; }

cp "$ROOT/src/audio/layout143.xml" "$DEST/"
cp "$ROOT/src/audio/Platforms143.xml" "$DEST/"

python3 - "$DEST/Info.plist" <<'PY'
import plistlib, sys
p = sys.argv[1]
d = plistlib.load(open(p, 'rb'))
for key, path in (('Layouts', 'layout143.xml.zlib'), ('Platforms', 'Platforms143.xml.zlib')):
    arr = d['Files'][key]
    if not any(x.get('Id') == 143 for x in arr):
        arr.append({'Comment': 'Dell Latitude 7430 2-in-1 (ALC289, custom)', 'Id': 143, 'Path': path})
plistlib.dump(d, open(p, 'wb'))
PY

rm -f "$DEST"/layout143.xml.zlib* "$DEST"/Platforms143.xml.zlib* \
      "$DEST"/layout143.xml.md5 "$DEST"/Platforms143.xml.md5
echo "applied ALC289 layout 143"
