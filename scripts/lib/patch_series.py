"""Patch-series layout rules shared by the build and verification."""
from __future__ import annotations

from pathlib import Path

PATCH_SUFFIX = ".patch"
SERIES_NAME = "series"


class PatchConventionError(ValueError):
    """A patch series or patch file breaks the repository layout."""


def read_series(series: Path) -> list[str]:
    """Read and validate the entries of one project's ``series`` file.

    Every entry must be ``<category>/<patch>.patch`` relative to the project
    directory.  A flat patch at the project root, an absolute path, ``..`` or
    a duplicate entry is rejected.
    """
    if not series.is_file():
        raise PatchConventionError(f"missing patch series {series}")

    entries: list[str] = []
    for lineno, raw in enumerate(series.read_text().splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue

        rel = Path(line)
        if rel.is_absolute() or ".." in rel.parts:
            raise PatchConventionError(
                f"{series}:{lineno}: patch path must be relative and stay "
                f"inside the project: {line}")
        if len(rel.parts) != 2:
            raise PatchConventionError(
                f"{series}:{lineno}: expected <category>/<patch>.patch, got {line}")
        if rel.suffix != PATCH_SUFFIX:
            raise PatchConventionError(
                f"{series}:{lineno}: patch name must end with {PATCH_SUFFIX}: {line}")
        if line in entries:
            raise PatchConventionError(
                f"{series}:{lineno}: duplicate patch entry: {line}")
        entries.append(line)

    if not entries:
        raise PatchConventionError(f"{series}: no patches listed")
    return entries


def check_project(project: Path) -> list[str]:
    """Return every layout error for one ``src/patches/<project>`` tree."""
    series = project / SERIES_NAME
    try:
        entries = read_series(series)
    except PatchConventionError as exc:
        return [str(exc)]

    errors: list[str] = []
    listed = set(entries)
    for entry in entries:
        if not (project / entry).is_file():
            errors.append(f"{series}: listed patch does not exist: {entry}")

    for path in sorted(project.rglob(f"*{PATCH_SUFFIX}")):
        rel = path.relative_to(project)
        if len(rel.parts) != 2:
            errors.append(
                f"{path}: patch must live at <category>/<patch>{PATCH_SUFFIX}")
        elif rel.as_posix() not in listed:
            errors.append(f"{path}: not listed in {series}")

    return errors


def check_tree(patches: Path) -> list[str]:
    """Return every layout error under the repository ``src/patches`` tree."""
    if not patches.is_dir():
        return [f"{patches}: patch directory is missing"]

    projects = sorted(path for path in patches.iterdir() if path.is_dir())
    if not projects:
        return [f"{patches}: no patch projects"]

    errors: list[str] = []
    for project in projects:
        if not (project / SERIES_NAME).is_file():
            errors.append(f"{project}: missing {SERIES_NAME}")
            continue
        errors.extend(check_project(project))
    return errors
