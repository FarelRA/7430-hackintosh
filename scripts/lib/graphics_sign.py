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

RCODESIGN_REQUIRED = "0.29.0"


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


def _sign_rcodesign(rcodesign: str, bundle: Path, cert: Path, key: Path) -> None:
    blocks = split_pem_certificates(cert.read_bytes())
    with tempfile.TemporaryDirectory(prefix="7430-rcodesign-") as tmp:
        cert_args = []
        for index, block in enumerate(blocks):
            path = Path(tmp) / f"cert-{index}.pem"
            path.write_bytes(block)
            cert_args.extend(["--pem-file", str(path)])
        _run([
            rcodesign, "sign",
            "-C", "/dev/null",
            "--timestamp-url", "none",
            "--pem-file", str(key),
            *cert_args,
            str(bundle),
        ])


def _user_keychains() -> list[str]:
    text = _text(_run(["security", "list-keychains", "-d", "user"], check=False))
    return [
        line.strip().strip('"')
        for line in text.splitlines()
        if line.strip()
    ]


def _login_keychain() -> Path:
    text = _text(_run(["security", "default-keychain", "-d", "user"], check=False))
    path = text.strip().strip('"')
    if path:
        return Path(path)
    return Path.home() / "Library" / "Keychains" / "login.keychain-db"


def _find_identity(keychain: Path, valid_only: bool = True) -> str | None:
    cmd = ["security", "find-identity", "-p", "codesigning", str(keychain)]
    if valid_only:
        cmd.insert(2, "-v")
    text = _text(_run(cmd, check=False))
    match = re.search(r"\b([0-9A-Fa-f]{40})\b", text)
    return match.group(1) if match else None


def _sign_codesign(bundle: Path, cert: Path, key: Path) -> None:
    """Sign with /usr/bin/codesign using a throw-away keychain.

    The PKCS#12 intermediate is only used because ``security import`` treats a
    key+chain bundle as one identity.  Everything lives under a temporary
    directory and the keychain is deleted even when signing fails.
    """
    if not shutil.which("codesign") or not shutil.which("security"):
        raise SignError("codesign and security are required for the default signing path")

    blocks = split_pem_certificates(cert.read_bytes())
    with tempfile.TemporaryDirectory(prefix="7430-codesign-") as tmp:
        tmpdir = Path(tmp)
        leaf = tmpdir / "leaf.pem"
        chain = tmpdir / "chain.pem"
        ca = tmpdir / "ca.pem"
        p12 = tmpdir / "signing.p12"
        # security creates/uses the modern .keychain-db suffix.
        keychain = tmpdir / "signing.keychain-db"
        password = secrets.token_hex(16)

        leaf.write_bytes(blocks[0])
        chain.write_bytes(b"\n".join(blocks[1:]) + b"\n" if len(blocks) > 1 else b"")
        ca.write_bytes(blocks[-1])
        p12_cmd = [
            "openssl", "pkcs12", "-export",
            "-inkey", str(key), "-in", str(leaf),
            "-out", str(p12), "-passout", f"pass:{password}",
        ]
        if len(blocks) > 1:
            p12_cmd.extend(["-certfile", str(chain)])
        _run(p12_cmd)

        login = _login_keychain()
        created = False
        search_list = _user_keychains()
        search_changed = False
        trust_added = False
        try:
            # The login keychain holds the trust setting.  It is normally
            # already unlocked in a CI session; an unlock failure is not fatal
            # because the import below reports the real problem.
            if login.is_file():
                unlocked = _run(["security", "unlock-keychain", str(login)], check=False)
                if unlocked.returncode != 0:
                    # CI login keychains normally have an empty password.
                    _run(["security", "unlock-keychain", "-p", "", str(login)],
                         check=False)
            else:
                print(f"  warn login keychain not found at {login}")

            _run(["security", "create-keychain", "-p", password, str(keychain)])
            created = True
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
            ], check=False)

            # Trust evaluation looks at the user's keychain search list, not
            # just --keychain.  Add the throw-away keychain for the duration of
            # signing, then restore the exact original list in finally.
            if search_list and str(keychain) not in search_list:
                _run([
                    "security", "list-keychains", "-d", "user", "-s",
                    str(keychain), *search_list,
                ])
                search_changed = True

            identity = _find_identity(keychain, valid_only=True)
            if not identity:
                # A leaf in a temporary keychain is not a *valid* identity
                # until its CA is trusted by the login keychain.  Try the
                # admin domain first, then the user domain.
                admin = _run([
                    "security", "add-trusted-cert", "-d", "-r", "trustRoot",
                    "-p", "codeSign", "-k", str(login), str(ca),
                ], check=False)
                if admin.returncode == 0:
                    trust_added = True
                identity = _find_identity(keychain, valid_only=True)
                if not identity:
                    user = _run([
                        "security", "add-trusted-cert", "-r", "trustRoot",
                        "-p", "codeSign", "-k", str(login), str(ca),
                    ], check=False)
                    if user.returncode == 0:
                        trust_added = True
                    identity = _find_identity(keychain, valid_only=True)
            if not identity:
                # codesign can still use an untrusted leaf; -v only filters it.
                identity = _find_identity(keychain, valid_only=False)
            if not identity:
                raise SignError(
                    "no code-signing identity in the temporary keychain; "
                    f"could not trust {ca} in {login}"
                )

            _run([
                "codesign", "--force", "--deep",
                "--sign", identity, "--keychain", str(keychain),
                "--timestamp=none", str(bundle),
            ])
            # Verify before removing the trust setting.
            verify_bundle(bundle)
        finally:
            if trust_added:
                _run(["security", "remove-trusted-cert", "-d", str(ca)], check=False)
                _run(["security", "remove-trusted-cert", str(ca)], check=False)
            if search_changed:
                _run([
                    "security", "list-keychains", "-d", "user", "-s", *search_list,
                ], check=False)
            if created:
                _run(["security", "delete-keychain", str(keychain)], check=False)


def sign_bundle(
    bundle: Path,
    cert: Path | None,
    key: Path | None,
    anchor_config: Path,
    anchor_name: str | None,
    unsigned: bool,
    rcodesign: str | None = None,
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

    if rcodesign:
        path = shutil.which(rcodesign) or rcodesign
        if not Path(path).is_file():
            raise SignError(f"--rcodesign path does not exist: {rcodesign}")
        version = _text(_run([path, "--version"], check=False))
        if RCODESIGN_REQUIRED not in version:
            raise SignError(
                f"rcodesign {RCODESIGN_REQUIRED} is required, got {version.strip()!r}"
            )
        signer = "rcodesign"
        _sign_rcodesign(path, bundle, cert, key)
        verify = _run([path, "verify", str(bundle)], check=False)
        if verify.returncode != 0:
            raise SignError(f"rcodesign verify failed: {_text(verify).strip()}")
    else:
        signer = "codesign"
        _sign_codesign(bundle, cert, key)

    verify_bundle(bundle)
    authorities = []
    info = _text(_run(["codesign", "-dvvv", str(bundle)], check=False))
    for line in info.splitlines():
        if line.startswith("Authority="):
            authorities.append(line.split("=", 1)[1])
    return {"mode": signer, "anchor": anchor.name, "authorities": authorities}


def verify_bundle(bundle: Path) -> None:
    proc = _run(["codesign", "--verify", "--strict", "--verbose=2", str(bundle)],
                check=False)
    if proc.returncode != 0:
        raise SignError(f"codesign --verify --strict failed: {_text(proc).strip()}")
