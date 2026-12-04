"""Repository-wide convention checks for scripts/06-verify.py."""
from __future__ import annotations

import json
import os
import plistlib
import re
from pathlib import Path

from .efi_constants import ACPI_ORDER
from .patch_series import PatchConventionError, check_tree, read_series
from .paths import ROOT, SRC

SKIP_DIRS = {".git", "vendor", "out", "__pycache__"}
TEXT_SUFFIXES = {
    ".md", ".py", ".yml", ".yaml", ".plist", ".json", ".sh", ".txt",
    ".dsl", ".cpp", ".hpp", ".c", ".h", ".m",
}
BACKUP_NAMES = re.compile(
    r"(?:~$|\.(?:bak|old|orig|rej|swp|swo|tmp|temp)$|^\.DS_Store$)", re.I)
STALE_SCRIPT_NAMES = {
    "00-personalize.py": "04-personalize.py",
    "01-fetch-deps.py": "00-fetch-deps.py",
    "03-build-kexts.py": "02-build-kexts.py",
    "04-make-efi.py": "05-make-efi.py",
    "05-verify.py": "06-verify.py",
}
SCRIPT_REF = re.compile(r"(?:^|[\s(])(?:\./)?scripts/([0-9]{2}-[A-Za-z0-9_.-]+\.py)")
PYTHON_SCRIPT_REF = re.compile(r"python3\s+(?:\./)?scripts/([0-9]{2}-[A-Za-z0-9_.-]+\.py)")
MARKDOWN_LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)")
ABSOLUTE_PATHS = ("/home/", "/Users/", "/tmp/opencode")
SELF = Path(__file__).resolve()


def repo_files() -> list[Path]:
    """Tracked-style repository files, excluding generated and personal trees."""
    files: list[Path] = []
    for path in ROOT.rglob("*"):
        if path.is_dir():
            continue
        rel = path.relative_to(ROOT)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        if rel.parts[0] == "local" and rel.name != "README.md":
            continue
        files.append(path)
    return sorted(files)


def text_files(files: list[Path]) -> list[tuple[Path, str]]:
    result: list[tuple[Path, str]] = []
    for path in files:
        if path.suffix not in TEXT_SUFFIXES:
            continue
        try:
            result.append((path, path.read_text(encoding="utf-8")))
        except UnicodeDecodeError:
            continue
    return result


def rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def check_hygiene(files: list[Path]) -> list[str]:
    return [f"{rel(path)}: backup or temporary file" for path in files
            if BACKUP_NAMES.search(path.name)]


def check_scripts(files: list[Path], texts: list[tuple[Path, str]]) -> list[str]:
    errors: list[str] = []
    prefixes: dict[str, str] = {}
    for path in sorted((ROOT / "scripts").glob("*.py")):
        if not re.fullmatch(r"[0-9]{2}-[a-z0-9-]+\.py", path.name):
            errors.append(f"{rel(path)}: expected NN-name.py")
        prefix = path.name[:2]
        if prefix in prefixes:
            errors.append(f"{rel(path)}: duplicate script number {prefix} "
                          f"(also {prefixes[prefix]})")
        prefixes[prefix] = path.name
        if not os.access(path, os.X_OK):
            errors.append(f"{rel(path)}: script is not executable")
        first = path.read_text(encoding="utf-8").splitlines()
        if not first or first[0] != "#!/usr/bin/env python3":
            errors.append(f"{rel(path)}: missing #!/usr/bin/env python3 shebang")

    for path, text in texts:
        if path.resolve() == SELF:
            continue
        for match in SCRIPT_REF.finditer(text):
            target = ROOT / "scripts" / match.group(1)
            if not target.is_file():
                errors.append(f"{rel(path)}: references missing script {match.group(1)}")
        for match in PYTHON_SCRIPT_REF.finditer(text):
            errors.append(f"{rel(path)}: invoke executable script as "
                          f"./scripts/{match.group(1)}, not with python3")
        for old, new in STALE_SCRIPT_NAMES.items():
            if old in text:
                errors.append(f"{rel(path)}: stale script name {old} (use {new})")
        for absolute in ABSOLUTE_PATHS:
            if absolute in text:
                errors.append(f"{rel(path)}: host-specific path {absolute}")

    combined = "\n".join(text for _, text in texts)
    for path in sorted((ROOT / "scripts").glob("*.py")):
        if path.name not in combined and path.stem not in combined:
            errors.append(f"{rel(path)}: script is not referenced anywhere")

    for path in sorted((ROOT / "scripts" / "lib").glob("*.py")):
        if path.stem == "__init__":
            continue
        if path.stem not in combined:
            errors.append(f"{rel(path)}: module is not referenced anywhere")
    return errors


def check_patches() -> list[str]:
    errors = check_tree(SRC / "patches")
    build = (ROOT / "scripts" / "lib" / "build_common.py").read_text()
    readme = (SRC / "patches" / "README.md").read_text()

    for project in sorted(path for path in (SRC / "patches").iterdir() if path.is_dir()):
        if project.name.lower() not in build.lower():
            errors.append(f"{rel(project)}: patch project is not wired into build_common.py")
        try:
            entries = read_series(project / "series")
        except PatchConventionError as exc:
            errors.append(str(exc))
            continue

        numbered = []
        for entry in entries:
            match = re.match(r"(\d+)-", Path(entry).name)
            if match:
                numbered.append(int(match.group(1)))
        if numbered != sorted(numbered):
            errors.append(f"{rel(project / 'series')}: numbered patches are out of order")

        section = readme.split(f"## {project.name}", 1)
        section_text = section[1].split("\n## ", 1)[0] if len(section) == 2 else ""
        for entry in entries:
            if entry not in section_text:
                errors.append(f"{rel(project / 'series')}: {entry} is missing from "
                              f"{rel(SRC / 'patches' / 'README.md')}")
        for match in re.finditer(r"`([^`]+\.patch)`", section_text):
            if not (project / match.group(1)).is_file():
                errors.append(f"{rel(SRC / 'patches' / 'README.md')}: stale patch row "
                              f"{match.group(1)}")
    return errors


def check_sources() -> list[str]:
    errors: list[str] = []
    acpi = ROOT / "src" / "acpi"
    expected = {name[:-4] + ".dsl" for name in ACPI_ORDER}
    actual = {path.name for path in acpi.glob("*.dsl")}
    for name in sorted(expected - actual):
        errors.append(f"src/acpi/{name}: listed in ACPI_ORDER but missing")
    for name in sorted(actual - expected):
        errors.append(f"src/acpi/{name}: not listed in ACPI_ORDER")

    build_text = "\n".join(
        path.read_text()
        for path in (ROOT / "scripts" / "lib").glob("build_*.py")
    )
    for path in sorted((SRC / "kexts").iterdir()):
        if path.is_dir() and path.name not in build_text:
            errors.append(f"{rel(path)}: kext source is not referenced by a build module")
    return errors


def check_syntax(files: list[Path], texts: list[tuple[Path, str]]) -> list[str]:
    errors: list[str] = []
    for path in files:
        if path.suffix == ".py":
            try:
                compile(path.read_text(encoding="utf-8"), str(path), "exec")
            except SyntaxError as exc:
                errors.append(f"{rel(path)}: {exc}")
        elif path.suffix == ".json":
            try:
                json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                errors.append(f"{rel(path)}: {exc}")
        elif path.suffix == ".plist":
            try:
                with path.open("rb") as handle:
                    plistlib.load(handle)
            except Exception as exc:
                errors.append(f"{rel(path)}: {exc}")

    for path, text in texts:
        if "\r\n" in text:
            errors.append(f"{rel(path)}: CRLF line endings")
        if text and not text.endswith("\n"):
            errors.append(f"{rel(path)}: missing final newline")
        if path.suffix != ".patch":
            for lineno, line in enumerate(text.splitlines(), 1):
                if line.rstrip() != line:
                    errors.append(f"{rel(path)}:{lineno}: trailing whitespace")
                    break

    for path in files:
        if path.suffix != ".md":
            continue
        text = path.read_text(encoding="utf-8")
        for match in MARKDOWN_LINK.finditer(text):
            target = match.group(1)
            if target.startswith(("http://", "https://", "mailto:", "#", "<")):
                continue
            target = target.split("#", 1)[0]
            if target and not (path.parent / target).exists():
                errors.append(f"{rel(path)}: broken link {match.group(1)}")

    readme = (ROOT / "README.md").read_text()
    for path in sorted((ROOT / "docs").glob("*.md")):
        if path.name not in readme:
            errors.append(f"{rel(path)}: not linked from README.md")
    return errors


def check_conventions() -> list[tuple[bool, str]]:
    """Return every repository convention violation."""
    files = repo_files()
    texts = text_files(files)
    errors = [
        *check_hygiene(files),
        *check_scripts(files, texts),
        *check_patches(),
        *check_sources(),
        *check_syntax(files, texts),
    ]
    if errors:
        return [(False, error) for error in errors]
    return [(True, "repository conventions are consistent")]
