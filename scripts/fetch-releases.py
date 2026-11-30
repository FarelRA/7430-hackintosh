#!/usr/bin/env python3
"""Download the pinned upstream release assets into vendor/releases/.

Linux/macOS, standard library only. Re-running is cheap: existing files are
kept unless --force is given. Extraction happens into
vendor/releases/<name>/ so make-efi.py can find the kexts by name.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANIFEST = os.path.join(ROOT, "deps", "releases.json")
DEST = os.path.join(ROOT, "vendor", "releases")


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(url: str, out: str) -> None:
    tmp = out + ".part"
    print(f"  ↓ {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "7430-hackintosh-fetch"})
    with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:
        shutil.copyfileobj(r, f)
    os.replace(tmp, out)


def materialize(archive: str, dest: str, force: bool) -> None:
    """Extract a zip, or copy a single-file asset (pkg/dmg) into payload/."""
    marker = os.path.join(dest, ".extracted")
    current = os.path.basename(archive)
    if os.path.exists(marker) and not force:
        try:
            if open(marker).read().strip() == current:
                return
        except OSError:
            pass
    if os.path.isdir(dest):
        shutil.rmtree(dest)
    os.makedirs(dest)
    if zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as z:
            z.extractall(dest)
    else:
        shutil.copy2(archive, os.path.join(dest, os.path.basename(archive)))
    with open(marker, "w") as f:
        f.write(os.path.basename(archive) + "\n")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="re-download and re-extract")
    args = ap.parse_args()

    entries = json.load(open(MANIFEST))
    os.makedirs(DEST, exist_ok=True)
    lock = {}
    failed = 0

    for e in entries:
        name = e["name"]
        url = f"https://github.com/{e['repo']}/releases/download/{e['tag']}/{e['asset']}"
        out_dir = os.path.join(DEST, name)
        os.makedirs(out_dir, exist_ok=True)
        archive = os.path.join(out_dir, e["asset"])

        print(f"· {name} ({e['repo']} {e['tag']})")
        try:
            if args.force or not os.path.isfile(archive):
                download(url, archive)
            digest = sha256(archive)
            materialize(archive, os.path.join(out_dir, "payload"), args.force)
            lock[name] = {
                "repo": e["repo"],
                "tag": e["tag"],
                "asset": e["asset"],
                "sha256": digest,
            }
            print(f"  sha256 {digest[:16]}…")
        except Exception as exc:  # noqa: BLE001 - report and keep going
            print(f"  FAILED: {exc}", file=sys.stderr)
            failed += 1

    lock_path = os.path.join(ROOT, "deps", "releases.lock.json")
    json.dump(lock, open(lock_path, "w"), indent=2, sort_keys=True)
    print(f"\n{len(lock)} release(s) in {DEST}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
