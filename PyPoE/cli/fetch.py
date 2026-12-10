#!/usr/bin/env python3
"""Download a Path of Exile data cache for PyPoE.

The cache has the layout that FileSystem and the exporter already use:

    <cache>/<patch>/Bundles2/_.index.bin
    <cache>/<patch>/Bundles2/Folders/.../data.datc64.bundle.bin

For PoE 2 the default is every data table in the specification, so one
command is enough for a full catalogue run. For PoE 1 the default is the four
tables the exporter needs most. A manifest records the SHA-256 of every file,
so a second run checks the cache and skips the network.
"""

import argparse
import hashlib
import json
import sys
import time
import traceback
import urllib.request
from pathlib import Path

from PyPoE.poe.file.bundle import Bundle, Index

DEFAULT_PATCH_POE1 = "3.30.0.6"
DEFAULT_PATCH_POE2 = "0.5.5.10"
DEFAULT_CACHE_POE1 = Path(".cache/pypoe")
DEFAULT_CACHE_POE2 = Path(".cache/pypoe2")
DEFAULT_TABLES_POE1 = (
    "BaseItemTypes.dat",
    "ItemClasses.dat",
    "SkillGems.dat",
    "Stats.dat",
)
BASE_URL_POE1 = "https://patch.poecdn.com/{patch}/Bundles2"
BASE_URL_POE2 = "https://patch-poe2.poecdn.com/{patch}/Bundles2"
TABLE_PREFIX_POE1 = "Data"
TABLE_PREFIX_POE2 = "Data/Balance"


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
    previous = load_manifest(path) or {}
    merged_files = dict(previous.get("files", {}))
    merged_files.update(files)
    merged_tables = dict(previous.get("tables", {}))
    merged_tables.update(tables)
    data = {
        "patch": patch,
        "files": merged_files,
        "tables": merged_tables,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
        handle.write("\n")
    return data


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
    for suffix in (".datc64", ".dat64", ".dat"):
        if name.endswith(suffix):
            return name[: -len(suffix)]
    return name


def table_path(name, poe2=False):
    suffix = ".datc64" if poe2 else ".dat"
    prefix = TABLE_PREFIX_POE2 if poe2 else TABLE_PREFIX_POE1
    return "%s/%s%s" % (prefix, table_stem(name), suffix)


def table_file(name, poe2=False):
    if name.startswith("Data/"):
        return name
    return table_path(name, poe2=poe2)


def all_poe2_tables(index):
    from PyPoE.poe import constants
    from PyPoE.poe.file.specification import load

    specification = load(version=constants.VERSION.POE2)
    found = []
    for name in specification:
        if not name.endswith(".dat"):
            continue
        stem = name[:-4]
        for prefix in (TABLE_PREFIX_POE2, TABLE_PREFIX_POE1):
            path = "%s/%s.datc64" % (prefix, stem)
            try:
                index.get_file_record(path)
            except FileNotFoundError:
                continue
            found.append(path)
            break
    return sorted(set(found))


def read_index(path):
    index = Index()
    index.read(str(path))
    return index


DEBUG = False


def main(args=None):
    """Run the fetch and turn failures into one short error line."""
    try:
        return _main(args)
    except SystemExit:
        raise
    except Exception as exc:
        if DEBUG or "--debug" in sys.argv or (args and "--debug" in args):
            traceback.print_exc()
        else:
            print("pypoe_fetch: %s: %s" % (type(exc).__name__, exc), file=sys.stderr)
        return 1


def _main(args=None):
    global DEBUG
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--poe2",
        action="store_true",
        help="fetch PoE 2 data from patch-poe2.poecdn.com and Data/Balance",
    )
    parser.add_argument(
        "--patch",
        default=None,
        help="patch version; defaults to %s (PoE 1) or %s (PoE 2)"
        % (DEFAULT_PATCH_POE1, DEFAULT_PATCH_POE2),
    )
    parser.add_argument(
        "--cache",
        type=Path,
        default=None,
        help="cache root; defaults to .cache/pypoe or .cache/pypoe2",
    )
    parser.add_argument(
        "--tables",
        nargs="+",
        default=None,
        help="tables to fetch; PoE 2 defaults to every data table",
    )
    parser.add_argument("--force", action="store_true", help="download again")
    parser.add_argument(
        "--check",
        action="store_true",
        help="verify the cache and exit; do not download",
    )
    parser.add_argument(
        "--debug", action="store_true", help="show a traceback when the fetch fails"
    )
    options = parser.parse_args(args)
    DEBUG = options.debug

    options.patch = options.patch or (DEFAULT_PATCH_POE2 if options.poe2 else DEFAULT_PATCH_POE1)
    options.cache = options.cache or (DEFAULT_CACHE_POE2 if options.poe2 else DEFAULT_CACHE_POE1)

    started = time.perf_counter()
    cache = options.cache / options.patch
    manifest_path = cache / "manifest.json"
    manifest = load_manifest(manifest_path)
    tables = options.tables
    if tables is None and not options.poe2:
        tables = DEFAULT_TABLES_POE1
    if tables is not None:
        tables = [table_file(table, poe2=options.poe2) for table in tables]

    if tables is not None and cache_is_valid(manifest, cache, tables):
        print("cache complete: %s (%d files)" % (cache, len(manifest["files"])))
        return 0
    if options.check and tables is None and not (cache / "Bundles2/_.index.bin").is_file():
        print("cache incomplete: %s" % cache)
        return 1

    base_url = (BASE_URL_POE2 if options.poe2 else BASE_URL_POE1).format(patch=options.patch)
    files = {}
    table_bundles = {}

    index_path = cache / "Bundles2" / "_.index.bin"
    index_manifest = (manifest or {}).get("files", {}).get("Bundles2/_.index.bin")
    index_ok = (
        not options.force
        and index_path.is_file()
        and index_manifest is not None
        and index_path.stat().st_size == index_manifest["size"]
        and sha256(index_path) == index_manifest["sha256"]
    )
    if not index_ok:
        if options.check:
            print("cache incomplete: %s" % cache)
            return 1
        download(base_url + "/_.index.bin", index_path)
    files["Bundles2/_.index.bin"] = {
        "size": index_path.stat().st_size,
        "sha256": sha256(index_path),
    }

    index = read_index(index_path)
    if tables is None:
        tables = all_poe2_tables(index)
        if not tables:
            print("no PoE 2 data tables found in the index", file=sys.stderr)
            return 1
        if cache_is_valid(manifest, cache, tables):
            print("cache complete: %s (%d files)" % (cache, len(manifest["files"])))
            return 0
        if options.check:
            print("cache incomplete: %s" % cache)
            return 1

    if options.check:
        if cache_is_valid(manifest, cache, tables):
            print("cache complete: %s (%d files)" % (cache, len(manifest["files"])))
            return 0
        print("cache incomplete: %s" % cache)
        return 1

    bundle_records = {}
    for table in tables:
        file_name = table_file(table, poe2=options.poe2)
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

    manifest = save_manifest(manifest_path, options.patch, files, table_bundles)
    total = sum(item["size"] for item in manifest["files"].values())
    print(
        "cache ready: %s, %d files, %.1f MB, %.1f s"
        % (cache, len(manifest["files"]), total / 1024 / 1024, time.perf_counter() - started)
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
