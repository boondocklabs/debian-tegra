#!/usr/bin/env python3
"""Read the live signed APT index, optionally retaining selected releases."""
import argparse
import gzip
import hashlib
from pathlib import Path, PurePosixPath
import re
import subprocess
import tempfile
from urllib.request import urlopen

ORIGIN = "https://boondocklabs.github.io/debian-tegra/"
PINNED_KEY = "0F248B4E00261A42AC3ECC19C0787BB2FD9D04B6"
INDEX = "main/binary-arm64/Packages.gz"
PREFIX = "dists/trixie/"
BOARD_PACKAGES = {
    "debian-tegra-tx1-device-tree", "debian-tegra-nano-device-tree",
    "debian-tegra-nvmap-tx1", "debian-tegra-nvgpu-tx1",
}


def fetch(path):
    with urlopen(ORIGIN + path, timeout=60) as response:
        if response.url != ORIGIN + path:
            raise ValueError(f"Unexpected Pages redirect for {path}")
        return response.read()


def checked(data, sha, size):
    if len(data) != int(size) or hashlib.sha256(data).hexdigest() != sha:
        raise ValueError("Pages file did not match signed size and SHA-256")
    return data


def read_index():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "key.gpg").write_bytes(fetch("archive-keyring.gpg"))
        (root / "InRelease").write_bytes(fetch(PREFIX + "InRelease"))
        result = subprocess.run(
            ["gpgv", "--status-fd", "1", "--keyring", str(root / "key.gpg"),
             "--output", str(root / "Release"), str(root / "InRelease")],
            check=True, text=True, stdout=subprocess.PIPE,
        )
        if not any(line.startswith("[GNUPG:] VALIDSIG ") and line.split()[-1] == PINNED_KEY
                   for line in result.stdout.splitlines()):
            raise ValueError("Pages archive signature did not match the pinned key")
        release = (root / "Release").read_text()
    table = release.split("\nSHA256:\n", 1)[1]
    matches = []
    for line in table.splitlines():
        if not line.startswith(" "):
            break
        sha, size, path = line.split()
        if path == INDEX:
            matches.append((sha, size))
    if len(matches) != 1:
        raise ValueError("Missing or ambiguous signed Packages.gz record")
    data = checked(fetch(PREFIX + INDEX), *matches[0])
    return [dict(line.split(": ", 1) for line in stanza.splitlines()
                 if line and not line[0].isspace())
            for stanza in gzip.decompress(data).decode().strip().split("\n\n")]


def latest_version(records):
    versions = {p["Version"] for p in records
                if p["Package"] == "debian-tegra-tx1-device-tree"}
    if not versions:
        raise ValueError("No published TX1 device-tree package")
    latest = "0"
    for version in versions:
        if not re.fullmatch(r"6\.12\.[0-9]+-[0-9]+[A-Za-z0-9.+~]*\+tegra[0-9]+", version):
            raise ValueError(f"Unexpected published version: {version}")
        if subprocess.run(["dpkg", "--compare-versions", version, "gt", latest]).returncode == 0:
            latest = version
    return latest


def retain(records, version, output):
    abi = version.split("-")[0] + "-tegra-tx1"
    expected = BOARD_PACKAGES | {f"linux-image-{abi}", f"linux-headers-{abi}"}
    entries = [p for p in records if p["Version"] == version and p["Package"] in expected]
    if len(entries) != 6 or {p["Package"] for p in entries} != expected:
        raise ValueError(f"Incomplete retained Tegra package set at {version}")
    output.mkdir(parents=True, exist_ok=True)
    for entry in entries:
        name = f"{entry['Package']}_{version}_arm64.deb"
        path = PurePosixPath("pool/main", name)
        if entry["Filename"] != str(path) or entry["Architecture"] != "arm64":
            raise ValueError(f"Unexpected filename or architecture for {name}")
        (output / name).write_bytes(checked(fetch(str(path)), entry["SHA256"], entry["Size"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--retain", action="append", default=[])
    parser.add_argument("--retain-if-present")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if (args.retain or args.retain_if_present) and args.output is None:
        parser.error("--retain requires --output")
    records = read_index()
    versions = set(args.retain)
    if any(p["Version"] == args.retain_if_present for p in records):
        versions.add(args.retain_if_present)
    for version in sorted(versions):
        retain(records, version, args.output)
    print(latest_version(records))


if __name__ == "__main__":
    main()
