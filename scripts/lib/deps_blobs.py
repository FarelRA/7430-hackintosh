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


def entry_url(entry: dict) -> str:
    """Return the pinned download URL for one release entry.

    ``path`` selects a file from the repository tree at ``commit`` (or
    ``tag``) instead of a release asset. This is how binary payloads that are
    only published inside another project, such as AMFIPass in OCLP, stay
    pinned without pulling the whole application package.
    """
    ref = entry.get("commit") or entry["tag"]
    if entry.get("path"):
        return (f"https://raw.githubusercontent.com/{entry['repo']}/{ref}/"
                f"{entry['path']}")
    return f"https://github.com/{entry['repo']}/releases/download/{ref}/{entry['asset']}"


def fetch_releases(force: bool) -> int:
    entries = json.loads(RELEASES_JSON.read_text())
    RELEASES.mkdir(parents=True, exist_ok=True)
    lock = {}
    failed = 0
    previous = {}
    if RELEASES_LOCK.is_file() and not force:
        try:
            previous = json.loads(RELEASES_LOCK.read_text())
        except json.JSONDecodeError:
            previous = {}

    for entry in entries:
        name = entry["name"]
        ref = entry.get("commit") or entry["tag"]
        url = entry_url(entry)
        out_dir = RELEASES / name
        out_dir.mkdir(parents=True, exist_ok=True)
        archive = out_dir / entry["asset"]

        print(f"· {name} ({entry['repo']} {ref})")
        try:
            downloaded = force or not archive.is_file()
            if downloaded:
                download(url, archive)
            digest = file_sha256(archive)
            expected = previous.get(name, {}).get("sha256")
            # A restored CI cache can contain a truncated archive. Treat a
            # mismatch on an existing file as cache damage and download once
            # more; a genuine upstream change still fails after that.
            if expected and expected != digest and not downloaded:
                print(f"  cached {entry['asset']} does not match the pin; re-downloading")
                download(url, archive)
                digest = file_sha256(archive)
            if expected and expected != digest:
                raise ValueError(
                    f"sha256 mismatch for {entry['asset']}: "
                    f"expected {expected}, got {digest}; use --force only "
                    "after updating deps/releases.json deliberately"
                )
            materialize(archive, out_dir / "payload", force)
            locked = {
                "repo": entry["repo"],
                "asset": entry["asset"],
                "sha256": digest,
            }
            if entry.get("commit"):
                locked["commit"] = entry["commit"]
            else:
                locked["tag"] = entry["tag"]
            if entry.get("path"):
                locked["path"] = entry["path"]
            lock[name] = locked
            print(f"  sha256 {digest[:16]}…")
        except Exception as exc:  # noqa: BLE001 - report and keep going
            print(f"  FAILED: {exc}", file=sys.stderr)
            failed += 1

    RELEASES_LOCK.write_text(json.dumps(lock, indent=2, sort_keys=True) + "\n")
    print(f"\n{len(lock)} release(s) in {RELEASES}")
    return 1 if failed else 0
