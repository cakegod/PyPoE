#!/usr/bin/env python3
"""Download a small Path of Exile data cache for PyPoE.

The cache has the layout that FileSystem and the exporter already use:

    <cache>/<patch>/Bundles2/_.index.bin
    <cache>/<patch>/Bundles2/Folders/.../data.datc64.bundle.bin

Only the index and the bundles for the requested tables are downloaded. A
manifest records the SHA-256 of every file, so a second run checks the cache
and skips the network.
"""

import argparse
import hashlib
import json
import sys
import time
import urllib.request
from pathlib import Path

from PyPoE.poe.file.bundle import Bundle, Index

DEFAULT_PATCH = "3.30.0.6"
DEFAULT_CACHE = Path(".cache/pypoe")
DEFAULT_TABLES = (
    "BaseItemTypes.dat",
    "ItemClasses.dat",
    "SkillGems.dat",
    "Stats.dat",
)
BASE_URL = "https://patch.poecdn.com/{patch}/Bundles2"


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(url, destination):
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".part")
    print("download", url)
    with urllib.request.urlopen(url, timeout=120) as response:
        with open(temporary, "wb") as handle:
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                handle.write(chunk)
    if temporary.stat().st_size == 0:
        temporary.unlink()
        raise RuntimeError("empty download: %s" % url)
    temporary.replace(destination)


def verify_bundle(path, file_records):
    bundle = Bundle()
    bundle.read(str(path))
    bundle.decompress()
    for record in file_records:
        end = record.file_offset + record.file_size
        if end > len(bundle.data):
            raise RuntimeError(
                "%s is short: need %d bytes, have %d" % (path, end, len(bundle.data))
            )
    return len(bundle.data)


def load_manifest(path):
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (FileNotFoundError, ValueError):
        return None


def save_manifest(path, patch, files, tables):
    data = {"patch": patch, "files": files, "tables": tables}
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
        handle.write("\n")


def cache_is_valid(manifest, cache, tables):
    if not manifest or manifest.get("patch") is None:
        return False
    if set(tables) - set(manifest.get("tables", {})):
        return False
    for relative, expected in manifest.get("files", {}).items():
        path = cache / relative
        if not path.is_file() or path.stat().st_size != expected["size"]:
            return False
        if sha256(path) != expected["sha256"]:
            return False
    return True


def table_stem(name):
    if name.endswith(".datc64"):
        return name[: -len(".datc64")]
    if name.endswith(".dat64"):
        return name[: -len(".dat64")]
    if name.endswith(".dat"):
        return name[: -len(".dat")]
    return name


def main(args=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--patch", default=DEFAULT_PATCH)
    parser.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    parser.add_argument("--tables", nargs="+", default=list(DEFAULT_TABLES))
    parser.add_argument("--force", action="store_true", help="download again")
    parser.add_argument(
        "--check",
        action="store_true",
        help="verify the cache and exit; do not download",
    )
    options = parser.parse_args(args)

    started = time.perf_counter()
    cache = options.cache / options.patch
    manifest_path = cache / "manifest.json"
    manifest = load_manifest(manifest_path)
    tables = [table if table.endswith(".dat") else table + ".dat" for table in options.tables]

    if cache_is_valid(manifest, cache, tables):
        print("cache complete: %s (%d files)" % (cache, len(manifest["files"])))
        return 0
    if options.check:
        print("cache incomplete: %s" % cache)
        return 1

    base_url = BASE_URL.format(patch=options.patch)
    files = {}
    table_bundles = {}

    index_path = cache / "Bundles2" / "_.index.bin"
    index_manifest = (manifest or {}).get("files", {}).get("Bundles2/_.index.bin")
    if (
        options.force
        or not index_path.is_file()
        or index_manifest is None
        or index_path.stat().st_size != index_manifest["size"]
        or sha256(index_path) != index_manifest["sha256"]
    ):
        download(base_url + "/_.index.bin", index_path)
    files["Bundles2/_.index.bin"] = {
        "size": index_path.stat().st_size,
        "sha256": sha256(index_path),
    }

    index = Index()
    index.read(str(index_path))

    bundle_records = {}
    for table in tables:
        file_name = "Data/%s.datc64" % table_stem(table)
        try:
            record = index.get_file_record(file_name)
        except FileNotFoundError:
            print("table not found in index: %s" % file_name, file=sys.stderr)
            return 1
        table_bundles[table] = record.bundle.file_name
        bundle_records.setdefault(record.bundle.file_name, []).append(record)

    for bundle_name, records in sorted(bundle_records.items()):
        relative = "Bundles2/" + bundle_name
        path = cache / relative
        expected = (manifest or {}).get("files", {}).get(relative)
        if (
            options.force
            or not path.is_file()
            or expected is None
            or path.stat().st_size != expected["size"]
            or sha256(path) != expected["sha256"]
        ):
            download(base_url + "/" + bundle_name, path)
        size = verify_bundle(path, records)
        files[relative] = {"size": path.stat().st_size, "sha256": sha256(path)}
        print("verified %s (%d bytes unpacked)" % (relative, size))

    save_manifest(manifest_path, options.patch, files, table_bundles)
    total = sum(item["size"] for item in files.values())
    print(
        "cache ready: %s, %d files, %.1f MB, %.1f s"
        % (cache, len(files), total / 1024 / 1024, time.perf_counter() - started)
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
