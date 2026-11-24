#!/usr/bin/env python3
"""Create or verify per-file release versions.

File version: 0.2.0
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import tomllib

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = Path("VERSION_MANIFEST.json")
SCHEMA = "emoraos.file-version-manifest/1"
COMMENTABLE = {".css", ".html", ".js", ".mjs", ".py", ".toml"}
EXCLUDED_PARTS = {
    ".git",
    ".pytest_cache",
    ".venv",
    "__pycache__",
    "build",
    "dist",
}
OLD_VERSIONS = {
    "LICENSE": "0.1.0",
    "requirements.txt": "0.1.0",
}


def release() -> str:
    value = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", value)
    if match is None:
        raise SystemExit(f"VERSION is not semantic: {value!r}")
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    if pyproject["project"]["version"] != value:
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


def marker(path: str, version: str) -> str | None:
    if Path(path).suffix not in COMMENTABLE:
        return None
    data = (ROOT / path).read_text(encoding="utf-8")
    expected = f"File version: {version}"
    return None if expected in data[:4096] else expected


def expected(version: str) -> dict[str, object]:
    return {
        "schema": SCHEMA,
        "release": version,
        "files": {
            path: {"version": OLD_VERSIONS.get(path, version)}
            for path in files()
        },
    }


def write(version: str) -> None:
    value = expected(version)
    (ROOT / MANIFEST).write_text(
        json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def check(version: str) -> None:
    path = ROOT / MANIFEST
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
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
        if not isinstance(file_version, str) or re.fullmatch(
            r"\d+\.\d+\.\d+", file_version
        ) is None:
            errors.append(f"{file}: invalid version")
            continue
        expected_marker = marker(file, file_version)
        if expected_marker is not None:
            errors.append(f"{file}: missing {expected_marker!r}")
    if errors:
        raise SystemExit("\n".join(errors))
    print(f"Version manifest covers {len(actual)} files at release {version}")


def main() -> None:
    parser = argparse.ArgumentParser()
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--write", action="store_true")
    action.add_argument("--check", action="store_true")
    args = parser.parse_args()
    version = release()
    if args.write:
        write(version)
        print(f"Wrote {MANIFEST} for release {version}")
        return
    try:
        check(version)
    except SystemExit as error:
        print(error, file=sys.stderr)
        raise


if __name__ == "__main__":
    main()
