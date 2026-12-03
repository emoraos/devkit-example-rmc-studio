#!/usr/bin/env python3
"""Build deterministic Manager launcher-1 assets from a fixed Git tree.

File version: 0.5.6
"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

DEMOS = ("linux-x86_64", "windows-x86_64")
ROOT_FILES = ("launch.py", "LICENSE", "THIRD_PARTY_NOTICES.md", "VERSION")


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args])


def source_resources(repo, commit):
    entries = git(repo, "ls-tree", "-rz", commit, "--", *ROOT_FILES, "rmc_studio")
    files = {}
    for entry in entries.split(b"\0"):
        if not entry:
            continue
        metadata, name = entry.decode().split("\t", 1)
        mode, kind, oid = metadata.split()
        if kind != "blob" or mode not in {"100644", "100755"}:
            raise ValueError(f"Unsupported resource type: {name}")
        if not re.fullmatch(r"[A-Za-z0-9_./+-]+", name) or any(
            part in {"", ".", ".."} for part in name.split("/")
        ):
            raise ValueError(f"Unsupported resource name: {name}")
        files[name] = git(repo, "cat-file", "blob", oid)
    if (set(ROOT_FILES) - files.keys() or
            not {"rmc_studio/__init__.py", "rmc_studio/web/index.html"} <= files.keys()):
        raise ValueError("Incomplete Studio launcher root")
    return files


def package(repo, revision, output):
    commit = git(repo, "rev-parse", f"{revision}^{{commit}}").decode().strip()
    files = source_resources(repo, commit)
    version = files["VERSION"].decode("ascii").strip()
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError("Expected a stable Studio version")
    if not re.search(rb'__version__\s*=\s*"' + version.encode("ascii").replace(b".",rb"\.") + rb'"',
                     files["rmc_studio/__init__.py"]):
        raise ValueError("Runtime version and VERSION differ")
    manifest = {
        "schema": "emoraos.studio.release/1",
        "id": "rmc_studio",
        "repository": "emoraos/devkit-example-rmc-studio",
        "commit": commit,
        "version": version,
        "launcher": 1,
        "sdk_min": "0.4.3",
        "sdk_before": "0.4.4",
        "scope": "rmc-viewer",
        "platforms": {},
    }
    output.mkdir(parents=True, exist_ok=True)
    for target in DEMOS:
        name = f"rmc_studio-{version}-{target}.emoraos-demo.zip"
        path = output / name
        with ZipFile(path, "x", compression=ZIP_DEFLATED) as archive:
            for relpath, data in sorted(files.items()):
                item = ZipInfo(relpath, date_time=(2020, 1, 1, 0, 0, 0))
                item.create_system = 3
                item.external_attr = 0o100644 << 16
                archive.writestr(item, data, compress_type=ZIP_DEFLATED, compresslevel=9)
        manifest["platforms"][target] = {
            "file": name, "bytes": path.stat().st_size,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
    with (output / "demo-release.json").open("x", encoding="utf-8", newline="\n") as file:
        file.write(json.dumps(manifest, indent=2) + "\n")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--ref", default="HEAD")
    parser.add_argument("--repo", default=Path(__file__).resolve().parents[1], type=Path)
    args = parser.parse_args()
    manifest = package(args.repo, args.ref, args.output)
    print(f"Built RMC Studio {manifest['version']} from {manifest['commit']}")


if __name__ == "__main__":
    main()
