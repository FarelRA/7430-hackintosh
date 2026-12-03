"""Sign and re-seal a patched AppleIntelTGLGraphicsMTLDriver.bundle."""
from __future__ import annotations

import re
import secrets
import shutil
import subprocess
import tempfile
from pathlib import Path

from .amfi_anchor import (
    AnchorError,
    key_matches_certificate,
    select_anchor,
    split_pem_certificates,
)


class SignError(RuntimeError):
    """The bundle could not be signed or verified."""


def _run(cmd: list[str], *, check: bool = True) -> subprocess.CompletedProcess:
    proc = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if check and proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).decode("utf-8", "replace").strip()
        raise SignError(f"{' '.join(cmd)} failed: {detail}")
    return proc


def _text(proc: subprocess.CompletedProcess) -> str:
    return (proc.stdout + proc.stderr).decode("utf-8", "replace")


def _user_keychains() -> list[str]:
    text = _text(_run(["security", "list-keychains", "-d", "user"]))
    return [
        line.strip().strip('"')
        for line in text.splitlines()
        if line.strip()
    ]


def _find_identity(keychain: Path) -> str | None:
    text = _text(_run([
        "security", "find-identity", "-v", "-p", "codesigning", str(keychain),
    ]))
    match = re.search(r"\b([0-9A-Fa-f]{40})\b", text)
    return match.group(1) if match else None


def _sign_codesign(bundle: Path, cert: Path, key: Path) -> None:
    """Sign with /usr/bin/codesign using a throw-away keychain.

    The PKCS#12 intermediate is only used because ``security import`` treats a
    key+chain bundle as one identity.  Everything lives under a temporary
    directory and the keychain is deleted even when signing fails.
    """
    for tool in ("codesign", "security", "sudo"):
        if not shutil.which(tool):
            raise SignError(f"{tool} is required for signing")
    if not Path("/usr/bin/openssl").is_file():
        raise SignError("/usr/bin/openssl is required for signing")

    blocks = split_pem_certificates(cert.read_bytes())
    with tempfile.TemporaryDirectory(prefix="7430-codesign-") as tmp:
        tmpdir = Path(tmp)
        leaf = tmpdir / "leaf.pem"
        chain = tmpdir / "chain.pem"
        ca = tmpdir / "ca.pem"
        p12 = tmpdir / "signing.p12"
        keychain = tmpdir / "signing.keychain-db"
        password = secrets.token_hex(16)

        leaf.write_bytes(blocks[0])
        chain.write_bytes(b"\n".join(blocks[1:]) + b"\n" if len(blocks) > 1 else b"")
        ca.write_bytes(blocks[-1])
        p12_cmd = [
            "/usr/bin/openssl", "pkcs12", "-export",
            "-inkey", str(key), "-in", str(leaf),
            "-out", str(p12), "-passout", f"pass:{password}",
            "-macalg", "sha1",
            "-keypbe", "PBE-SHA1-3DES",
            "-certpbe", "PBE-SHA1-3DES",
        ]
        if len(blocks) > 1:
            p12_cmd.extend(["-certfile", str(chain)])
        _run(p12_cmd)

        search_list = _user_keychains()
        trust_added = False
        try:
            _run(["security", "create-keychain", "-p", password, str(keychain)])
            _run(["security", "set-keychain-settings", "-lut", "21600", str(keychain)])
            _run(["security", "unlock-keychain", "-p", password, str(keychain)])
            _run([
                "security", "import", str(p12),
                "-k", str(keychain), "-P", password, "-A",
                "-T", "/usr/bin/codesign",
            ])
            _run([
                "security", "set-key-partition-list",
                "-S", "apple-tool:,apple:", "-s", "-k", password, str(keychain),
            ])

            _run([
                "security", "list-keychains", "-d", "user", "-s",
                str(keychain), *search_list,
            ])

            # The leaf in the temporary keychain is only a *valid* identity
            # after the system trust store trusts its CA.  The admin domain
            # needs no GUI authorization when written with sudo.
            _run([
                "sudo", "security", "add-trusted-cert", "-d", "-r", "trustRoot",
                "-p", "codeSign", "-k", "/Library/Keychains/System.keychain",
                str(ca),
            ])
            trust_added = True

            identity = _find_identity(keychain)
            if not identity:
                raise SignError(
                    "no valid code-signing identity in the temporary keychain"
                )

            _run([
                "codesign", "--force", "--deep",
                "--sign", identity, "--keychain", str(keychain),
                "--timestamp=none", str(bundle),
            ])
            verify_bundle(bundle)
        finally:
            if trust_added:
                _run([
                    "sudo", "security", "remove-trusted-cert", "-d", str(ca),
                ], check=False)
            _run([
                "security", "list-keychains", "-d", "user", "-s", *search_list,
            ], check=False)
            _run(["security", "delete-keychain", str(keychain)], check=False)


def sign_bundle(
    bundle: Path,
    cert: Path | None,
    key: Path | None,
    anchor_config: Path,
    anchor_name: str | None,
    unsigned: bool,
) -> dict:
    if unsigned:
        return {"mode": "unsigned", "anchor": None, "authorities": []}

    if cert is None or key is None:
        raise SignError(
            "signing requires --ca-cert and --ca-key (or GRAPHICS_CA_CERT / "
            "GRAPHICS_CA_KEY); pass --unsigned for PR validation"
        )
    for path, label in ((cert, "CA certificate"), (key, "CA private key")):
        if not path.is_file():
            raise SignError(f"{label} not found: {path}")

    try:
        anchor = select_anchor(anchor_config, cert, anchor_name)
        if not key_matches_certificate(cert, key):
            raise SignError("--ca-key does not match the leaf certificate in --ca-cert")
    except AnchorError as exc:
        raise SignError(str(exc)) from exc

    _sign_codesign(bundle, cert, key)
    verify_bundle(bundle)
    authorities = []
    info = _text(_run(["codesign", "-dvvv", str(bundle)], check=False))
    for line in info.splitlines():
        if line.startswith("Authority="):
            authorities.append(line.split("=", 1)[1])
    return {"mode": "codesign", "anchor": anchor.name, "authorities": authorities}


def verify_bundle(bundle: Path) -> None:
    proc = _run(["codesign", "--verify", "--strict", "--verbose=2", str(bundle)],
                check=False)
    if proc.returncode != 0:
        raise SignError(f"codesign --verify --strict failed: {_text(proc).strip()}")
