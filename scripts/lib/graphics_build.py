"""CLI orchestration for scripts/03-build-graphics.py."""
from __future__ import annotations

import argparse
import os
import shutil
import sys
from pathlib import Path

from .graphics_patch import (
    DEFAULT_OUT,
    PatchError,
    default_input,
    load_spec,
    make_workdir,
    patch_bundle,
    resolve_input,
    sha256_file,
    stage_bundle,
)
from .graphics_sign import SignError, sign_bundle
from .paths import CONFIG, ROOT


def _write_install_script(path: Path, bundle_name: str, dylib_sha256: str,
                          mode: str) -> None:
    signed = "True" if mode == "signed" else "False"
    script = f'''#!/usr/bin/env python3
"""Install the patched AppleIntelTGLGraphicsMTLDriver bundle."""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "{bundle_name}"
DEST = Path("/Library/GPUBundles") / "{bundle_name}"
EXPECTED_DYLIB_SHA256 = "{dylib_sha256}"
SIGNED = {signed}


def run(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, check=False)
    if proc.returncode != 0:
        raise SystemExit(f"error: {{' '.join(cmd)}} failed")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_sums() -> None:
    sums = HERE / "SHA256SUMS"
    if not sums.is_file():
        raise SystemExit(f"error: missing {{sums}}")
    for line in sums.read_text().splitlines():
        if not line.strip():
            continue
        digest, relative = line.split(maxsplit=1)
        target = HERE / relative
        if not target.is_file():
            raise SystemExit(f"error: missing {{target}}")
        actual = sha256(target)
        if actual != digest:
            raise SystemExit(
                f"error: hash mismatch for {{relative}}\\n"
                f"  expected {{digest}}\\n  actual   {{actual}}"
            )


def main() -> int:
    if os.geteuid() != 0:
        raise SystemExit("error: run as root (sudo python3 " + str(Path(__file__)) + ")")
    if not SOURCE.is_dir():
        raise SystemExit(f"error: missing {{SOURCE}}")

    verify_sums()

    actual = sha256(SOURCE / "Contents" / "MacOS" / "impostor.dylib")
    if actual != EXPECTED_DYLIB_SHA256:
        raise SystemExit(
            "error: impostor.dylib hash mismatch\\n"
            f"  expected {{EXPECTED_DYLIB_SHA256}}\\n  actual   {{actual}}"
        )

    if SIGNED:
        run(["codesign", "--verify", "--strict", str(SOURCE)])
    elif os.environ.get("ALLOW_UNSIGNED") != "1":
        raise SystemExit(
            "error: this build is unsigned and is for PR validation only\\n"
            "       set ALLOW_UNSIGNED=1 to install it anyway (AMFI will reject it)"
        )

    DEST.parent.mkdir(parents=True, exist_ok=True)
    if DEST.exists():
        shutil.rmtree(DEST)
    run(["ditto", str(SOURCE), str(DEST)])
    run(["chown", "-R", "root:wheel", str(DEST)])

    if SIGNED:
        run(["codesign", "--verify", "--strict", str(DEST)])
    print(f"installed {{DEST}}")
    print("reboot to load the patched Metal driver")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''
    path.write_text(script)
    path.chmod(0o755)


def _write_sha256sums(root: Path) -> Path:
    output = root / "SHA256SUMS"
    lines = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.is_symlink() or path == output:
            continue
        relative = path.relative_to(root).as_posix()
        lines.append(f"{sha256_file(path)}  {relative}")
    output.write_text("\n".join(lines) + "\n")
    return output


def main(description: str) -> int:
    ap = argparse.ArgumentParser(description=description)
    ap.add_argument("--input", type=Path,
                    help="WhateverXe-Graphics .pkg or .bundle (default: pinned release)")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT,
                    help=f"output directory (default: {DEFAULT_OUT.relative_to(ROOT)})")
    ap.add_argument("--ca-cert", type=Path,
                    help="PEM certificate chain (leaf, intermediates, root); "
                         "env GRAPHICS_CA_CERT")
    ap.add_argument("--ca-key", type=Path,
                    help="PEM private key for the leaf certificate; env GRAPHICS_CA_KEY")
    ap.add_argument("--unsigned", action="store_true",
                    help="skip signing and codesign verification (PR validation)")
    ap.add_argument("--anchor-config", type=Path, default=CONFIG / "amfi-anchor.json",
                    help="AMFIAnchor provider config (default: config/amfi-anchor.json)")
    ap.add_argument("--anchor", help="enabled anchor name to use when several match")
    ap.add_argument("--rcodesign", nargs="?", const="rcodesign", metavar="PATH",
                    help="optional rcodesign 0.29.0 path; default is /usr/bin/codesign")
    args = ap.parse_args()

    if args.unsigned and args.rcodesign:
        print("error: --unsigned cannot be combined with --rcodesign", file=sys.stderr)
        return 1
    if args.unsigned and (args.ca_cert or args.ca_key):
        print("error: --unsigned cannot be combined with --ca-cert/--ca-key",
              file=sys.stderr)
        return 1

    cert = args.ca_cert
    key = args.ca_key
    if not args.unsigned:
        cert = cert or (Path(os.environ["GRAPHICS_CA_CERT"])
                        if os.environ.get("GRAPHICS_CA_CERT") else None)
        key = key or (Path(os.environ["GRAPHICS_CA_KEY"])
                      if os.environ.get("GRAPHICS_CA_KEY") else None)
        if cert is None or key is None:
            print(
                "error: signing needs --ca-cert and --ca-key (or "
                "GRAPHICS_CA_CERT / GRAPHICS_CA_KEY).\n"
                "       Use --unsigned for PR validation.",
                file=sys.stderr,
            )
            return 1

    out = args.out
    if not out.is_absolute():
        out = (Path.cwd() / out).resolve()
    build_root = out.parent / f"{out.name}.tmp"

    try:
        spec = load_spec()
        source = args.input or default_input(spec)
        if not source.exists():
            print(
                f"error: input not found: {source}\n"
                "       Run ./scripts/00-fetch-deps.py first, or pass --input.",
                file=sys.stderr,
            )
            return 1

        print(f"[graphics] input {source}")
        with make_workdir() as tmp:
            work = Path(tmp)
            bundle = resolve_input(source, spec, work)
            staged = stage_bundle(
                bundle, work / spec["target"]["bundle_path"].split("/")[-1]
            )
            result = patch_bundle(staged, spec)

            print(f"  input  sha256 {result.input_sha256}")
            print(f"  patched sha256 {result.output_sha256}")
            if result.already_patched:
                print("  patch already present; not rewriting the dylib")
            else:
                for start, end in result.changed_ranges:
                    print(f"  patched file range 0x{start:x}..0x{end:x}")

            shutil.rmtree(build_root, ignore_errors=True)
            build_root.mkdir(parents=True)
            try:
                dest_bundle = build_root / staged.name
                shutil.copytree(staged, dest_bundle, symlinks=True)

                signed = sign_bundle(
                    dest_bundle, cert, key, args.anchor_config, args.anchor,
                    args.unsigned, args.rcodesign,
                )
                installed_hash = sha256_file(
                    dest_bundle / "Contents" / "MacOS" / "impostor.dylib"
                )
                mode = "signed" if signed["mode"] != "unsigned" else "unsigned"
                _write_install_script(build_root / "install.py", staged.name,
                                      installed_hash, mode)
                _write_sha256sums(build_root)

                shutil.rmtree(out, ignore_errors=True)
                os.replace(build_root, out)
            except Exception:
                shutil.rmtree(build_root, ignore_errors=True)
                raise
    except (PatchError, SignError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print()
    print(f"output: {out}")
    print(f"  bundle  {out / staged.name}")
    print(f"  dylib   sha256 {installed_hash}")
    if signed["mode"] == "unsigned":
        print("  signing  SKIPPED (--unsigned); not installable under AMFI")
    else:
        print(f"  signing  {signed['mode']} (anchor: {signed['anchor']})")
        for authority in signed["authorities"]:
            print(f"           {authority}")
    return 0
