#!/usr/bin/env python3
"""Read and validate AMFIAnchor provider configuration.

The repository keeps one public signing anchor in ``config/amfi-anchor.json``.
The anchor is the root CA that must also be installed as an AMFIAnchor
provider kext; re-signing a payload with a different chain produces a binary
that AMFI will refuse to load.

This module only implements the public-anchor half.  Run it directly to turn a
CA certificate into the JSON anchor entry::

    python3 scripts/lib/amfi_anchor.py --cert root.cert.pem --name "My Root CA"

It uses ``openssl`` for certificate parsing so it does not need a Python
cryptography package.
"""
from __future__ import annotations

import argparse
import base64
import json
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "amfi-anchor.json"
SCHEMA_VERSION = 1
PEM_CERT_RE = re.compile(
    rb"-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----\s*", re.DOTALL
)
SKID_RE = re.compile(
    r"X509v3 Subject Key Identifier:\s*\n\s*([0-9A-Fa-f:]+)", re.IGNORECASE
)
CN_RE = re.compile(r"(?:^|[,/])CN=([^,/\n]+)")


class AnchorError(RuntimeError):
    """The anchor config or certificate cannot be used."""


@dataclass(frozen=True)
class Anchor:
    name: str
    spki: str
    skid: str
    enabled: bool


def _openssl(*args: str, input_data: bytes | None = None) -> bytes:
    try:
        proc = subprocess.run(
            ["openssl", *args],
            input=input_data,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
    except OSError as exc:
        raise AnchorError(f"cannot run openssl: {exc}") from exc
    if proc.returncode != 0:
        detail = proc.stderr.decode("utf-8", "replace").strip()
        raise AnchorError(f"openssl {' '.join(args)} failed: {detail}")
    return proc.stdout


def split_pem_certificates(data: bytes) -> list[bytes]:
    blocks = [match.group(0).rstrip() + b"\n" for match in PEM_CERT_RE.finditer(data)]
    if not blocks:
        raise AnchorError("no PEM certificate found")
    return blocks


def _certificate_text(cert_pem: bytes) -> str:
    return _openssl("x509", "-noout", "-text", "-inform", "PEM",
                    input_data=cert_pem).decode("utf-8", "replace")


def certificate_info(cert_pem: bytes) -> dict:
    text = _certificate_text(cert_pem)
    skid_match = SKID_RE.search(text)
    if not skid_match:
        raise AnchorError("certificate has no X509v3 Subject Key Identifier")
    skid = skid_match.group(1).replace(":", "").lower()
    if len(skid) != 40:
        raise AnchorError(f"subject key identifier is {len(skid) // 2} bytes, expected 20")

    public_pem = _openssl("x509", "-pubkey", "-noout", "-inform", "PEM",
                          input_data=cert_pem)
    public_der = _openssl("pkey", "-pubin", "-outform", "DER", input_data=public_pem)
    if not 64 <= len(public_der) <= 1024:
        raise AnchorError(f"public key is {len(public_der)} bytes, expected 64..1024")

    subject = _openssl("x509", "-noout", "-subject", "-nameopt", "RFC2253",
                       "-inform", "PEM", input_data=cert_pem).decode("utf-8", "replace")
    cn_match = CN_RE.search(subject)
    return {
        "subject_cn": cn_match.group(1).strip() if cn_match else "",
        "skid": skid,
        "spki_b64": base64.b64encode(public_der).decode("ascii"),
        "is_ca": "CA:TRUE" in text,
    }


def chain_infos(cert_path: Path) -> list[dict]:
    return [certificate_info(block) for block in split_pem_certificates(cert_path.read_bytes())]


def verify_chain(cert_path: Path) -> list[dict]:
    """Verify a leaf -> intermediates -> root PEM bundle with openssl."""
    blocks = split_pem_certificates(cert_path.read_bytes())
    infos = [certificate_info(block) for block in blocks]
    with tempfile.TemporaryDirectory(prefix="7430-amfi-chain-") as tmp:
        paths = []
        for index, block in enumerate(blocks):
            path = Path(tmp) / f"cert-{index}.pem"
            path.write_bytes(block)
            paths.append(path)
        if len(paths) == 1:
            _openssl("verify", "-CAfile", str(paths[0]), str(paths[0]))
        elif len(paths) == 2:
            _openssl("verify", "-CAfile", str(paths[-1]), str(paths[0]))
        else:
            untrusted = Path(tmp) / "untrusted.pem"
            untrusted.write_bytes(b"\n".join(blocks[1:-1]) + b"\n")
            _openssl("verify", "-CAfile", str(paths[-1]),
                     "-untrusted", str(untrusted), str(paths[0]))
    return infos


def anchor_from_certificate(cert_path: Path, name: str | None = None) -> dict:
    """Build one anchor entry from the root certificate in a PEM chain."""
    blocks = split_pem_certificates(cert_path.read_bytes())
    root = blocks[-1]
    info = certificate_info(root)
    if not info["is_ca"]:
        raise AnchorError("the last certificate in the PEM file is not a CA (CA:TRUE)")
    if len(blocks) > 1:
        verify_chain(cert_path)
    return {
        "name": name or info["subject_cn"] or "AMFI signing root",
        "SPKI": info["spki_b64"],
        "SKID": info["skid"],
        "enabled": True,
    }


def key_matches_certificate(cert_path: Path, key_path: Path) -> bool:
    cert_public = _openssl("x509", "-in", str(cert_path), "-pubkey", "-noout")
    key_public = _openssl("pkey", "-in", str(key_path), "-pubout")
    return cert_public.strip() == key_public.strip()


def _validate_anchor_entry(entry: dict) -> Anchor:
    try:
        name = entry["name"]
        spki_b64 = entry["SPKI"]
        skid = entry["SKID"]
        enabled = entry["enabled"]
    except KeyError as exc:
        raise AnchorError(f"anchor is missing field {exc.args[0]}") from exc
    if not isinstance(name, str) or not name.strip():
        raise AnchorError("anchor name must be a non-empty string")
    if not isinstance(spki_b64, str):
        raise AnchorError(f"anchor {name!r}: SPKI must be a base64 string")
    try:
        spki = base64.b64decode(spki_b64, validate=True)
    except (ValueError, TypeError) as exc:
        raise AnchorError(f"anchor {name!r}: SPKI is not valid base64") from exc
    if not 64 <= len(spki) <= 1024:
        raise AnchorError(f"anchor {name!r}: SPKI is {len(spki)} bytes, expected 64..1024")
    if not isinstance(skid, str) or not re.fullmatch(r"[0-9A-Fa-f]{40}", skid):
        raise AnchorError(f"anchor {name!r}: SKID must be 40 hex digits (20 bytes)")
    if not isinstance(enabled, bool):
        raise AnchorError(f"anchor {name!r}: enabled must be true or false")
    return Anchor(name=name, spki=spki_b64, skid=skid.lower(), enabled=enabled)


def load_config(path: Path = CONFIG_PATH) -> list[Anchor]:
    if not path.is_file():
        raise AnchorError(f"missing anchor config {path}")
    try:
        data = json.loads(path.read_text())
    except json.JSONDecodeError as exc:
        raise AnchorError(f"{path}: {exc}") from exc
    if not isinstance(data, dict) or data.get("schema") != SCHEMA_VERSION:
        raise AnchorError(f"{path}: expected schema {SCHEMA_VERSION}")
    anchors = data.get("anchors")
    if not isinstance(anchors, list) or not anchors:
        raise AnchorError(f"{path}: anchors must be a non-empty list")
    parsed = [_validate_anchor_entry(entry) for entry in anchors]
    names = [anchor.name for anchor in parsed]
    duplicates = sorted({name for name in names if names.count(name) > 1})
    if duplicates:
        raise AnchorError(f"{path}: duplicate anchor name(s): {', '.join(duplicates)}")
    return parsed


def select_anchor(config_path: Path, cert_path: Path, name: str | None = None) -> Anchor:
    """Return the enabled anchor whose SKID appears in the signing chain."""
    anchors = load_config(config_path)
    enabled = [anchor for anchor in anchors if anchor.enabled]
    if name:
        enabled = [anchor for anchor in enabled if anchor.name == name]
        if not enabled:
            raise AnchorError(
                f"no enabled anchor named {name!r} in {config_path}"
            )
    if not enabled:
        raise AnchorError(
            f"{config_path} has no enabled anchor; compute one with "
            "python3 scripts/lib/amfi_anchor.py --cert <root.pem>"
        )

    verify_chain(cert_path)
    chain_skids = {info["skid"] for info in chain_infos(cert_path)}
    matches = [anchor for anchor in enabled if anchor.skid in chain_skids]
    if not matches:
        known = ", ".join(anchor.name for anchor in enabled)
        raise AnchorError(
            f"no enabled anchor matches the signing chain; enabled: {known}. "
            "The config anchor must be the root CA of the certificate passed "
            "with --ca-cert."
        )
    if len(matches) > 1:
        known = ", ".join(anchor.name for anchor in matches)
        raise AnchorError(f"several anchors match the chain ({known}); pass --anchor NAME")
    return matches[0]


def _main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cert", required=True, type=Path,
                    help="public CA certificate, PEM or DER")
    ap.add_argument("--name", help="anchor name (default: root certificate CN)")
    ap.add_argument("--full-config", action="store_true",
                    help="print a complete config/amfi-anchor.json document")
    args = ap.parse_args(argv)

    try:
        anchor = anchor_from_certificate(args.cert, args.name)
    except (AnchorError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if args.full_config:
        print(json.dumps({
            "schema": SCHEMA_VERSION,
            "comment": "Generated from the public root CA. Install the matching "
                       "AMFIAnchor provider kext before booting this payload.",
            "anchors": [anchor],
        }, indent=2))
    else:
        print(json.dumps(anchor, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
