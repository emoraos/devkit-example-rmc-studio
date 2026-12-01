#!/usr/bin/env python3
"""Create or verify per-file release versions.

File version: 0.2.1
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = Path("VERSION_MANIFEST.json")
SCHEMA = "emoraos.file-version-manifest/1"
COMMENTABLE = {".css", ".html", ".js", ".mjs", ".py", ".toml"}
VERSION = r"[0-9]+\.[0-9]+\.[0-9]+"
HEADER = re.compile(r"File version: (" + VERSION + r")(?![0-9.])")
EXCLUDED_PARTS = {
    ".git",
    ".pytest_cache",
    ".venv",
    "__pycache__",
    "build",
    "dist",
}


def release() -> str:
    value = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    if re.fullmatch(VERSION, value) is None:
        raise SystemExit(f"VERSION is not semantic: {value!r}")
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    project = re.search(r"^\[project\]\s*\n([^\[]+)", pyproject, re.MULTILINE)
    declared = re.search(r'^version\s*=\s*"([^"]+)"', project[1], re.MULTILINE) if project else None
    if declared is None or declared[1] != value:
        raise SystemExit("VERSION and pyproject.toml project.version differ")
    return value


def git_files() -> list[str] | None:
    top = Path(
        subprocess.check_output(
            ["git", "-C", str(ROOT), "rev-parse", "--show-toplevel"],
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
    ).resolve()
    if top != ROOT:
        return None
    output = subprocess.check_output(
        [
            "git",
            "-C",
            str(ROOT),
            "ls-files",
            "--cached",
            "--others",
            "--exclude-standard",
            "-z",
        ]
    )
    return sorted({
        name.decode("utf-8")
        for name in output.split(b"\0")
        if name and (ROOT / name.decode("utf-8")).is_file()
    })


def archive_files() -> list[str]:
    names = []
    for path in ROOT.rglob("*"):
        relative = path.relative_to(ROOT)
        if not path.is_file() or EXCLUDED_PARTS.intersection(relative.parts):
            continue
        if path.suffix == ".pyc" or any(part.endswith(".egg-info") for part in relative.parts):
            continue
        names.append(relative.as_posix())
    return names


def files() -> list[str]:
    try:
        names = git_files()
    except (FileNotFoundError, subprocess.CalledProcessError):
        names = None
    if names is None:
        names = archive_files()
    names = set(names)
    names.add(MANIFEST.as_posix())
    return sorted(names)


def source_version(path: str) -> str | None:
    if Path(path).suffix not in COMMENTABLE:
        return None
    data = (ROOT / path).read_text(encoding="utf-8")
    match = HEADER.search(data[:4096])
    if match is None:
        raise ValueError(f"{path}: missing File version marker")
    return match[1]


def version_file() -> dict:
    return json.loads((ROOT / MANIFEST).read_text(encoding="utf-8"))


def write(version: str, changed: set[str]) -> None:
    old = version_file().get("files", {}) if (ROOT / MANIFEST).exists() else {}
    paths = set(files())
    if unknown := changed - paths:
        raise ValueError("Unknown changed files: " + ", ".join(sorted(unknown)))
    changed |= {"VERSION", MANIFEST.as_posix()}
    entries = {}
    for path in sorted(paths):
        marked = source_version(path)
        if marked is not None and path in changed and marked != version:
            raise ValueError(f"{path}: update its File version marker to {version}")
        stored = old.get(path, {}).get("version", version)
        entries[path] = {"version": marked or (version if path in changed else stored)}
    value = {"schema": SCHEMA, "release": version, "files": entries}
    (ROOT / MANIFEST).write_text(
        json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def check(version: str) -> None:
    try:
        value = version_file()
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise SystemExit(f"Cannot read {MANIFEST}: {error}") from error
    if value.get("schema") != SCHEMA or value.get("release") != version:
        raise SystemExit("Version manifest schema or release does not match")
    entries = value.get("files")
    if not isinstance(entries, dict):
        raise SystemExit("Version manifest files must be an object")
    actual = set(files())
    listed = set(entries)
    missing = sorted(actual - listed)
    stale = sorted(listed - actual)
    if missing:
        raise SystemExit("Files missing from version manifest: " + ", ".join(missing))
    if stale:
        raise SystemExit("Stale version manifest entries: " + ", ".join(stale))
    errors = []
    for file in actual:
        entry = entries[file]
        if not isinstance(entry, dict):
            errors.append(f"{file}: entry is not an object")
            continue
        file_version = entry.get("version")
        if not isinstance(file_version, str) or re.fullmatch(VERSION, file_version) is None:
            errors.append(f"{file}: invalid version")
            continue
        try:
            annotated = source_version(file)
            if annotated is not None and annotated != file_version:
                errors.append(f"{file}: source and manifest versions differ")
        except ValueError as error:
            errors.append(str(error))
    if errors:
        raise SystemExit("\n".join(errors))
    print(f"Version manifest covers {len(actual)} files at release {version}")


def main() -> None:
    parser = argparse.ArgumentParser()
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--write", action="store_true")
    action.add_argument("--check", action="store_true")
    parser.add_argument("--changed", nargs="+", default=[], metavar="PATH",
                        help="tracked files revised for this release that carry no source marker")
    args = parser.parse_args()
    if args.changed and not args.write:
        parser.error("--changed requires --write")
    version = release()
    if args.write:
        write(version, set(args.changed))
        print(f"Wrote {MANIFEST} for release {version}")
        return
    try:
        check(version)
    except SystemExit as error:
        print(error, file=sys.stderr)
        raise


if __name__ == "__main__":
    main()
