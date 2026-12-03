"""Release binaries for scripts/00-fetch-deps.py."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

from .paths import ROOT, VENDOR

RELEASES = VENDOR / "releases"
RELEASES_JSON = ROOT / "deps" / "releases.json"
RELEASES_LOCK = ROOT / "deps" / "releases.lock.json"


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(url: str, out: Path) -> None:
    tmp = out.with_name(out.name + ".part")
    print(f"  ↓ {url}")
    request = urllib.request.Request(url, headers={"User-Agent": "7430-hackintosh-fetch"})
    with urllib.request.urlopen(request, timeout=120) as response, open(tmp, "wb") as f:
        shutil.copyfileobj(response, f)
    os.replace(tmp, out)


def materialize(archive: Path, dest: Path, force: bool) -> None:
    """Extract a zip, or copy a single-file asset (pkg/dmg) into payload/."""
    marker = dest / ".extracted"
    current = archive.name
    if marker.exists() and not force:
        try:
            if marker.read_text().strip() == current:
                return
        except OSError:
            pass
    if dest.is_dir():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    if zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as z:
            z.extractall(dest)
    else:
        shutil.copy2(archive, dest / archive.name)
    marker.write_text(archive.name + "\n")


def fetch_releases(force: bool) -> int:
    entries = json.loads(RELEASES_JSON.read_text())
    RELEASES.mkdir(parents=True, exist_ok=True)
    lock = {}
    failed = 0

    for entry in entries:
        name = entry["name"]
        url = f"https://github.com/{entry['repo']}/releases/download/{entry['tag']}/{entry['asset']}"
        out_dir = RELEASES / name
        out_dir.mkdir(parents=True, exist_ok=True)
        archive = out_dir / entry["asset"]

        print(f"· {name} ({entry['repo']} {entry['tag']})")
        try:
            if force or not archive.is_file():
                download(url, archive)
            digest = file_sha256(archive)
            materialize(archive, out_dir / "payload", force)
            lock[name] = {
                "repo": entry["repo"],
                "tag": entry["tag"],
                "asset": entry["asset"],
                "sha256": digest,
            }
            print(f"  sha256 {digest[:16]}…")
        except Exception as exc:  # noqa: BLE001 - report and keep going
            print(f"  FAILED: {exc}", file=sys.stderr)
            failed += 1

    RELEASES_LOCK.write_text(json.dumps(lock, indent=2, sort_keys=True))
    print(f"\n{len(lock)} release(s) in {RELEASES}")
    return 1 if failed else 0
