"""Deterministic in-place patch for the WhateverXe Graphics impostor dylib."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import struct
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from .paths import ROOT, VENDOR

SPEC_PATH = ROOT / "src" / "graphics" / "impostor" / "patch.json"
DEFAULT_OUT = ROOT / "out" / "graphics"


class PatchError(RuntimeError):
    """The input does not match the reviewed binary or the patch spec."""


@dataclass
class PatchResult:
    dylib: Path
    input_sha256: str
    output_sha256: str
    already_patched: bool
    changed_ranges: list[tuple[int, int]] = field(default_factory=list)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_spec(path: Path = SPEC_PATH) -> dict:
    if not path.is_file():
        raise PatchError(f"missing patch spec {path}")
    try:
        spec = json.loads(path.read_text())
    except json.JSONDecodeError as exc:
        raise PatchError(f"{path}: {exc}") from exc
    _validate_spec(spec)
    return spec


def _validate_spec(spec: dict) -> None:
    if spec.get("schema") != 1:
        raise PatchError("patch spec: expected schema 1")
    for key in ("release", "target", "patches", "validation"):
        if key not in spec:
            raise PatchError(f"patch spec: missing {key}")
    target = spec["target"]
    for key in ("bundle_path", "dylib_path", "sha256", "patched_sha256", "size"):
        if key not in target:
            raise PatchError(f"patch spec: target is missing {key}")
    if not spec["patches"]:
        raise PatchError("patch spec: no patches")
    for patch in spec["patches"]:
        for key in ("id", "file_offset", "length", "original_hex", "patched_hex"):
            if key not in patch:
                raise PatchError(f"patch spec: entry is missing {key}")
        if len(bytes.fromhex(patch["original_hex"])) != patch["length"]:
            raise PatchError(f"patch {patch['id']}: original_hex length mismatch")
        if len(bytes.fromhex(patch["patched_hex"])) != patch["length"]:
            raise PatchError(f"patch {patch['id']}: patched_hex length mismatch")


def default_input(spec: dict) -> Path:
    release = spec["release"]
    return (VENDOR / "releases" / release["name"] / "payload" / release["asset"])


def _macho_matches(data: bytes, spec: dict) -> None:
    target = spec["target"]
    if len(data) != target["size"]:
        raise PatchError(
            f"impostor.dylib is {len(data)} bytes; spec expects {target['size']}"
        )
    if len(data) < 32:
        raise PatchError("impostor.dylib is too small to be a Mach-O")
    magic, cputype, cpusubtype, filetype = struct.unpack_from("<IiiI", data, 0)
    wanted = target["macho"]
    for label, actual, expected in (
        ("magic", magic, int(wanted["magic"], 0)),
        ("cputype", cputype, int(wanted["cputype"], 0)),
        ("cpusubtype", cpusubtype, int(wanted["cpusubtype"], 0)),
        ("filetype", filetype, wanted["filetype"]),
    ):
        if actual != expected:
            raise PatchError(
                f"impostor.dylib {label} 0x{actual:x} does not match spec 0x{expected:x}"
            )


def _patch_status(data: bytes, patch: dict) -> str:
    offset = patch["file_offset"]
    length = patch["length"]
    if offset < 0 or offset + length > len(data):
        raise PatchError(f"patch {patch['id']}: range is outside the file")

    before = bytes.fromhex(patch.get("context_before_hex", ""))
    after = bytes.fromhex(patch.get("context_after_hex", ""))
    if before and data[offset - len(before):offset] != before:
        raise PatchError(f"patch {patch['id']}: bytes before the range do not match")
    if after and data[offset + length:offset + length + len(after)] != after:
        raise PatchError(f"patch {patch['id']}: bytes after the range do not match")

    current = data[offset:offset + length]
    if current == bytes.fromhex(patch["original_hex"]):
        return "original"
    if current == bytes.fromhex(patch["patched_hex"]):
        return "patched"
    raise PatchError(
        f"patch {patch['id']}: current bytes are neither the reviewed original "
        f"nor the known patched form at file offset 0x{offset:x}"
    )


def verify_outside_unchanged(before: bytes, after: bytes, ranges: list[tuple[int, int]]) -> None:
    if len(before) != len(after):
        raise PatchError("patched file length changed")
    cursor = 0
    for start, end in sorted(ranges):
        if before[cursor:start] != after[cursor:start]:
            raise PatchError(f"bytes outside the patch ranges changed at 0x{cursor:x}")
        cursor = end
    if before[cursor:] != after[cursor:]:
        raise PatchError(f"bytes outside the patch ranges changed at 0x{cursor:x}")


def verify_patch(path: Path, spec: dict) -> None:
    data = path.read_bytes()
    _macho_matches(data, spec)
    digest = sha256_file(path)
    if digest != spec["target"]["patched_sha256"]:
        raise PatchError(
            f"patched dylib hash {digest} does not match spec "
            f"{spec['target']['patched_sha256']}"
        )
    for patch in spec["patches"]:
        if _patch_status(data, patch) != "patched":
            raise PatchError(f"patch {patch['id']}: range is not in patched form")

    validation = spec["validation"]
    for function, extent in validation["functions"].items():
        start = int(extent["start"], 0)
        end = int(extent["end"], 0)
        for forbidden in validation["forbidden_call_stubs"]:
            stub = int(forbidden["stub_address"], 0)
            for index in range(start, end - 4):
                if data[index] == 0xE8:
                    displacement = struct.unpack_from("<i", data, index + 1)[0]
                    if index + 5 + displacement == stub:
                        raise PatchError(
                            f"{function} still calls {forbidden['symbol']} at "
                            f"0x{index:x}"
                        )


def _write_atomic(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".patched")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def apply_patch(dylib: Path, spec: dict) -> PatchResult:
    data = dylib.read_bytes()
    _macho_matches(data, spec)
    input_digest = hashlib.sha256(data).hexdigest()
    expected_original = spec["target"]["sha256"]
    expected_patched = spec["target"]["patched_sha256"]

    if input_digest == expected_patched:
        already = True
    elif input_digest == expected_original:
        already = False
    else:
        raise PatchError(
            "refusing unknown impostor.dylib: "
            f"sha256 {input_digest}, expected {expected_original} "
            f"(or the patched {expected_patched})"
        )

    statuses = [_patch_status(data, patch) for patch in spec["patches"]]
    wanted = "patched" if already else "original"
    for patch, status in zip(spec["patches"], statuses):
        if status != wanted:
            raise PatchError(
                f"patch {patch['id']}: file is {status}, expected {wanted}; "
                "refusing a partially patched dylib"
            )

    if already:
        verify_patch(dylib, spec)
        return PatchResult(dylib, input_digest, input_digest, True, [])

    patched = bytearray(data)
    ranges = []
    for patch in spec["patches"]:
        start = patch["file_offset"]
        end = start + patch["length"]
        patched[start:end] = bytes.fromhex(patch["patched_hex"])
        ranges.append((start, end))

    output = bytes(patched)
    output_digest = hashlib.sha256(output).hexdigest()
    if output_digest != expected_patched:
        raise PatchError(
            f"internal error: patched hash {output_digest} does not match spec "
            f"{expected_patched}"
        )
    if spec["validation"].get("outside_patch_ranges_identical", True):
        verify_outside_unchanged(data, output, ranges)

    _write_atomic(dylib, output)
    verify_patch(dylib, spec)
    return PatchResult(dylib, input_digest, output_digest, False, ranges)


def _bundle_relative_paths(spec: dict) -> tuple[Path, Path]:
    bundle = Path(spec["target"]["bundle_path"])
    dylib = Path(spec["target"]["dylib_path"])
    try:
        inner = dylib.relative_to(bundle)
    except ValueError as exc:
        raise PatchError("spec: dylib_path is not inside bundle_path") from exc
    return bundle, inner


def patch_bundle(bundle: Path, spec: dict) -> PatchResult:
    _, inner = _bundle_relative_paths(spec)
    dylib = bundle / inner
    if not dylib.is_file():
        raise PatchError(f"missing {dylib}")
    return apply_patch(dylib, spec)


def _find_payload_bundle(expanded: Path, spec: dict) -> Path:
    bundle_rel = Path(spec["target"]["bundle_path"])
    component = spec["release"].get("pkg_component")
    candidates = [
        path for path in expanded.rglob(bundle_rel.name)
        if path.is_dir() and path.parts[-len(bundle_rel.parts):] == bundle_rel.parts
    ]
    if component:
        preferred = [path for path in candidates if component in path.parts]
        if preferred:
            candidates = preferred
    if len(candidates) != 1:
        listing = "\n".join(f"  {path}" for path in candidates) or "  none"
        raise PatchError(
            f"package does not contain exactly one {bundle_rel.name}; found:\n{listing}"
        )
    return candidates[0]


def _extract_pkg(pkg: Path, spec: dict, work: Path) -> Path:
    expected = spec["release"]["sha256"]
    actual = sha256_file(pkg)
    if actual != expected:
        raise PatchError(
            f"refusing unknown package {pkg}: sha256 {actual}, expected {expected}"
        )
    if not shutil.which("pkgutil"):
        raise PatchError("pkgutil is required to read the WhateverXe-Graphics package")
    expanded = work / "pkg-expanded"
    proc = subprocess.run(
        ["pkgutil", "--expand-full", str(pkg), str(expanded)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if proc.returncode != 0:
        detail = proc.stderr.decode("utf-8", "replace").strip()
        raise PatchError(f"pkgutil --expand-full failed: {detail}")
    return _find_payload_bundle(expanded, spec)


def resolve_input(path: Path, spec: dict, work: Path) -> Path:
    """Return a bundle directory from a .pkg or an existing .bundle."""
    path = path.expanduser()
    if not path.exists():
        raise PatchError(f"input does not exist: {path}")
    if path.is_dir():
        if path.suffix != ".bundle":
            raise PatchError(f"input directory is not a .bundle: {path}")
        return path
    if path.suffix == ".pkg":
        bundle = _extract_pkg(path, spec, work)
        _, inner = _bundle_relative_paths(spec)
        dylib = bundle / inner
        actual = sha256_file(dylib)
        if actual not in (spec["target"]["sha256"], spec["target"]["patched_sha256"]):
            raise PatchError(
                f"refusing unknown impostor.dylib in {path}: sha256 {actual}"
            )
        return bundle
    raise PatchError(f"input must be a .pkg or a .bundle directory: {path}")


def stage_bundle(source: Path, destination: Path) -> Path:
    if destination.exists():
        shutil.rmtree(destination)
    shutil.copytree(source, destination, symlinks=True)
    return destination


def make_workdir() -> tempfile.TemporaryDirectory:
    return tempfile.TemporaryDirectory(prefix="7430-graphics-")
