"""CLI orchestration for scripts/01-fetch-deps.py."""
from __future__ import annotations

import argparse

from .cli import die, run
from .deps_blobs import fetch_blobs, fetch_releases
from .deps_sources import (
    DEPS,
    LINK_SDK,
    LOCK,
    SOURCES,
    clone,
    link_sdk,
    read_lock,
    write_lock,
)


def main(description: str) -> int:
    ap = argparse.ArgumentParser(description=description)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--latest", action="store_true",
                      help="move every source to the tip of its default branch (default)")
    mode.add_argument("--pinned", action="store_true",
                      help="use the commits in deps/sources.lock")
    ap.add_argument("--only", metavar="NAME",
                    help="limit source work to one repository (release binaries are skipped)")
    ap.add_argument("--force", action="store_true",
                    help="re-download release binaries")
    args = ap.parse_args()

    sources = SOURCES
    if args.only:
        sources = [entry for entry in SOURCES if entry[0] == args.only]
        if not sources:
            die(f"unknown source: {args.only}")
    latest = not args.pinned

    DEPS.mkdir(parents=True, exist_ok=True)
    pins = read_lock()
    for name, url in sources:
        pins[name] = clone(name, url, latest, pins)

    if args.only == "VoodooI2C" or (not args.only and (DEPS / "VoodooI2C" / ".gitmodules").is_file()):
        if (DEPS / "VoodooI2C" / ".gitmodules").is_file():
            run(["git", "-C", str(DEPS / "VoodooI2C"), "submodule", "update",
                 "--init", "--recursive", "--depth", "1"])

    # Build systems expect MacKernelSDK inside the consumer repo.
    for repo in LINK_SDK:
        if not args.only or args.only == repo:
            link_sdk(repo)

    if not args.only:
        if fetch_releases(args.force) != 0:
            return 1
        if fetch_blobs(args.force) != 0:
            return 1

    write_lock(pins)

    print()
    print(f"sources pinned in {LOCK}; release hashes in deps/releases.lock.json")
    return 0
