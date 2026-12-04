"""Shared state and read-only probes for scripts/07-test-hardware.py."""
from __future__ import annotations

import json
import plistlib
import re
import subprocess

from .paths import OUT, SCRIPTS

HWTEST_OUT = OUT / "hwtest"
HW_SOURCES = SCRIPTS / "hwtest"


class Context:
    """Results and environment shared by every hardware-test module."""

    def __init__(self) -> None:
        self.results: list[dict] = []
        self.section = "general"
        self.have_sudo = False
        self.boot_time = 0

    def add(self, name: str, status: str, detail: str = "") -> None:
        self.results.append({"section": self.section, "name": name,
                             "status": status, "detail": str(detail)})
        print(f"[{status:4}] {name}" + (f" - {detail}" if detail else ""))

    def check(self, name: str, cond, detail: str = "",
              warn: bool = False, skip: bool = False) -> bool:
        if skip:
            self.add(name, "SKIP", detail)
        elif cond:
            self.add(name, "PASS", detail)
        else:
            self.add(name, "WARN" if warn else "FAIL", detail)
        return bool(cond)

    def info(self, name: str, detail: str = "") -> None:
        self.add(name, "INFO", detail)


def run(cmd, timeout=60, sudo=False, text=True):
    if sudo:
        cmd = ["sudo", "-n"] + list(cmd)
    try:
        proc = subprocess.run(cmd, capture_output=True, text=text, timeout=timeout)
        return proc.returncode, proc.stdout or "", proc.stderr or ""
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout or ""
        err = exc.stderr or "timeout"
        if isinstance(out, bytes):
            out = out.decode(errors="replace")
        if isinstance(err, bytes):
            err = err.decode(errors="replace")
        return 124, out, err
    except FileNotFoundError:
        return 127, "", f"not found: {cmd[0]}"


def sysctl(key, default=""):
    rc, out, _ = run(["sysctl", "-n", key], timeout=10)
    return out.strip() if rc == 0 else default


def sp_json(kind):
    rc, out, _ = run(["system_profiler", "-json", kind], timeout=90)
    if rc != 0 or not out.strip():
        return None
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        return None


def ioreg_plist(cls):
    rc, out, _ = run(["ioreg", "-a", "-l", "-r", "-c", cls], timeout=30)
    if rc != 0 or not out.strip():
        return []
    try:
        data = plistlib.loads(out.encode())
    except Exception:
        return []
    if isinstance(data, dict):
        return [data]
    return data if isinstance(data, list) else []


def ioreg_text(cls):
    rc, out, _ = run(["ioreg", "-r", "-c", cls, "-l", "-w0"], timeout=30)
    return out if rc == 0 else ""


def root_props():
    """Global IORegistry properties (SimpleHDAState, BTLEAdv*, WEX*, ITLAWDL*)."""
    rc, out, _ = run(["ioreg", "-a", "-l", "-d", "1"], timeout=30)
    if rc != 0 or not out.strip():
        return {}
    try:
        data = plistlib.loads(out.encode())
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def loaded():
    rc, out, _ = run(["kmutil", "showloaded"], timeout=30)
    return out if rc == 0 else ""


def kext_version(bundle: str, loaded_text: str):
    match = re.search(rf"{re.escape(bundle)}\s+\(([^)]+)\)", loaded_text)
    return match.group(1) if match else None


def kext_loaded(bundle: str, loaded_text: str):
    return bundle in loaded_text


def boot_seconds():
    rc, out, _ = run(["sysctl", "-n", "kern.boottime"], timeout=10)
    match = re.search(r"sec\s*=\s*(\d+)", out)
    return int(match.group(1)) if match else 0
