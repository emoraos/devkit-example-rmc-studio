#!/usr/bin/env python3
"""Check that the English and Chinese READMEs keep the same structure.

File version: 0.2.0
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
README_FILES = ("README.md", "README.zh-CN.md")
REQUIRED_COMMANDS = (
    "python -m pip install -e .",
    "python -m unittest discover -s tests -v",
    "node --test tests/*.test.mjs",
    "python tools/version_manifest.py --check",
)


def shape(path: Path) -> tuple[Counter[int], tuple[str, ...], int]:
    text = path.read_text(encoding="utf-8")
    headings = Counter(
        len(match.group(1))
        for match in re.finditer(r"^(#{1,6})\s", text, flags=re.MULTILINE)
    )
    fences = tuple(
        match.group(1).strip()
        for match in re.finditer(r"^```([^\n]*)$", text, flags=re.MULTILINE)
    )
    for command in REQUIRED_COMMANDS:
        if command not in text:
            raise SystemExit(f"{path.name} is missing command: {command}")
    return headings, fences, text.count("\n| ---")


def main() -> None:
    shapes = {name: shape(ROOT / name) for name in README_FILES}
    if shapes[README_FILES[0]] != shapes[README_FILES[1]]:
        raise SystemExit(
            "README heading levels, fence languages or table counts differ: "
            + repr({name: value for name, value in shapes.items()})
        )
    print("English and Chinese README structures match")


if __name__ == "__main__":
    main()
