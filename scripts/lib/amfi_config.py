"""Parse config/amfi-anchor.json for injector assembly and verification.

Two shapes are accepted:

* current: ``{"schema": 1, "anchors": [{name, SPKI, SKID, enabled}, ...]}``
* legacy: one top-level ``{name, SPKI, SKID, Enabled}`` object

Disabled entries are returned so callers can report them, but only enabled
entries are injected. ``b00t0x`` is the stock anchor and may not be replaced.
"""
from __future__ import annotations

import base64
import binascii
import json
from dataclasses import dataclass
from pathlib import Path

BUILTIN_ANCHOR = "b00t0x"


class AnchorConfigError(RuntimeError):
    """The anchor config cannot be used."""


@dataclass(frozen=True)
class Anchor:
    name: str
    spki: bytes
    skid: bytes
    enabled: bool


def _enabled(entry: dict, label: str) -> bool:
    for key in ("enabled", "Enabled"):
        if key in entry:
            value = entry[key]
            if not isinstance(value, bool):
                raise AnchorConfigError(f"{label}: enabled must be true or false")
            return value
    return True


def _entry(entry: object, index: int, path: Path) -> Anchor:
    if not isinstance(entry, dict):
        raise AnchorConfigError(f"{path}: anchor {index + 1} must be an object")

    name = entry.get("name")
    if not isinstance(name, str) or not name.strip():
        raise AnchorConfigError(f"{path}: anchor {index + 1} has no name")
    name = name.strip()
    label = f"{path}: anchor {name!r}"

    spki = entry.get("SPKI")
    if not isinstance(spki, str) or not spki.strip():
        raise AnchorConfigError(f"{label} has no SPKI")
    try:
        spki_bytes = base64.b64decode(spki.strip(), validate=True)
    except (binascii.Error, ValueError) as exc:
        raise AnchorConfigError(f"{label}: SPKI is not valid base64: {exc}") from exc

    skid = entry.get("SKID")
    if not isinstance(skid, str) or not skid.strip():
        raise AnchorConfigError(f"{label} has no SKID")
    try:
        skid_bytes = bytes.fromhex(skid.strip())
    except ValueError as exc:
        raise AnchorConfigError(f"{label}: SKID is not valid hex: {exc}") from exc

    if name == BUILTIN_ANCHOR:
        raise AnchorConfigError(
            f"{label}: name {BUILTIN_ANCHOR!r} would replace the built-in "
            "anchor; choose another name"
        )
    return Anchor(name=name, spki=spki_bytes, skid=skid_bytes,
                  enabled=_enabled(entry, label))


def read_anchors(path: Path) -> list[Anchor]:
    """Return every anchor from either supported schema."""
    try:
        data = json.loads(path.read_text())
    except json.JSONDecodeError as exc:
        raise AnchorConfigError(f"{path}: not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise AnchorConfigError(f"{path}: must contain a JSON object")

    if "anchors" in data:
        entries = data["anchors"]
        if not isinstance(entries, list):
            raise AnchorConfigError(f"{path}: anchors must be a list")
    else:
        if not any(key in data for key in ("name", "SPKI", "SKID")):
            return []
        entries = [data]

    anchors = [_entry(entry, index, path) for index, entry in enumerate(entries)]
    names = [anchor.name for anchor in anchors]
    duplicates = sorted({name for name in names if names.count(name) > 1})
    if duplicates:
        raise AnchorConfigError(
            f"{path}: duplicate anchor name(s): {', '.join(duplicates)}"
        )
    return anchors
