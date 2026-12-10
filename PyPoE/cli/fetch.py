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
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import TypedDict

from PyPoE.game.formats.table_paths import find_table, table_candidates
from PyPoE.game.storage.bundle import Bundle, FileRecord, Index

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


class FileDigest(TypedDict):
    size: int
    sha256: str


class CacheManifest(TypedDict):
    patch: str
    files: dict[str, FileDigest]
    tables: dict[str, str]


def sha256(path: str | Path) -> str:
    with open(path, "rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def download(url: str, destination: str | Path) -> None:
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".part")
    print("download", url)
    try:
        with urllib.request.urlopen(url, timeout=120) as response:  # noqa: S310 - Fixed HTTPS CDN roots.
            with open(temporary, "wb") as handle:
                while chunk := response.read(1024 * 1024):
                    handle.write(chunk)
        if temporary.stat().st_size == 0:
            raise RuntimeError(f"empty download: {url}")
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)


def verify_bundle(path: Path, file_records: Iterable[FileRecord]) -> int:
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


def load_manifest(path: Path) -> CacheManifest | None:
    try:
        with open(path, encoding="utf-8") as handle:
            manifest = json.load(handle)
    except (FileNotFoundError, ValueError):
        return None
    if not isinstance(manifest, dict):
        return None
    patch = manifest.get("patch")
    files = manifest.get("files")
    tables = manifest.get("tables")
    if not isinstance(patch, str) or not isinstance(files, dict) or not isinstance(tables, dict):
        return None

    valid_files: dict[str, FileDigest] = {}
    for key, entry in files.items():
        if isinstance(entry, dict):
            size = entry.get("size")
            digest = entry.get("sha256")
            if isinstance(size, int) and not isinstance(size, bool) and isinstance(digest, str):
                valid_files[key] = {"size": size, "sha256": digest}
    valid_tables = {key: value for key, value in tables.items() if isinstance(value, str)}
    return {"patch": patch, "files": valid_files, "tables": valid_tables}


def save_manifest(
    path: Path, patch: str, files: dict[str, FileDigest], tables: dict[str, str]
) -> CacheManifest:
    previous = load_manifest(path)
    if previous is not None and previous["patch"] == patch:
        files = previous["files"] | files
        tables = previous["tables"] | tables
    data: CacheManifest = {"patch": patch, "files": files, "tables": tables}
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".json.part")
    try:
        with open(temporary, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, sort_keys=True)
            handle.write("\n")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    return data


def _file_matches(path: Path, expected: FileDigest | None) -> bool:
    return (
        expected is not None
        and path.is_file()
        and path.stat().st_size == expected["size"]
        and sha256(path) == expected["sha256"]
    )


def cache_is_valid(manifest: CacheManifest | None, cache: Path, tables: Iterable[str]) -> bool:
    if manifest is None or manifest["patch"] != cache.name:
        return False
    entries = manifest["tables"]
    files = {Index.PATH}
    for table in tables:
        bundle = entries.get(table)
        if not bundle:
            return False
        files.add(f"Bundles2/{bundle}")
    return all(_file_matches(cache / path, manifest["files"].get(path)) for path in files)


def all_poe2_tables(index: Index) -> list[str]:
    from PyPoE.game import constants
    from PyPoE.game.schemas import load

    specification = load(version=constants.VERSION.POE2)
    found = []
    for name in specification:
        if not name.endswith(".dat"):
            continue
        try:
            path, _ = find_table(name, index.get_file_record, sequel=2)
        except FileNotFoundError:
            continue
        found.append(path)
    return sorted(set(found))


def read_index(path: Path) -> Index:
    index = Index()
    index.read(str(path))
    return index


DEBUG = False


def main(args: Sequence[str] | None = None) -> int:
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


def _main(args: Sequence[str] | None = None) -> int:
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
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--force", action="store_true", help="download again")
    mode.add_argument(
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
    if manifest and manifest.get("patch") != options.patch:
        manifest = None
    tables = options.tables
    if tables is None and not options.poe2:
        tables = DEFAULT_TABLES_POE1
    sequel = 2 if options.poe2 else 1
    if tables is not None:
        # Keep the primary candidate as a stable manifest key, even when the
        # table is found at a fallback path inside the index.
        tables = {table_candidates(name, sequel=sequel)[0]: name for name in tables}

    if (
        manifest is not None
        and tables is not None
        and not options.force
        and cache_is_valid(manifest, cache, tables)
    ):
        print("cache complete: %s (%d files)" % (cache, len(manifest["files"])))
        return 0
    index_path = cache / Index.PATH
    if options.check and tables is None and not index_path.is_file():
        print("cache incomplete: %s" % cache)
        return 1

    base_url = (BASE_URL_POE2 if options.poe2 else BASE_URL_POE1).format(patch=options.patch)
    files: dict[str, FileDigest] = {}
    table_bundles: dict[str, str] = {}
    manifest_files = manifest["files"] if manifest is not None else {}

    index_manifest = manifest_files.get(Index.PATH)
    index_ok = not options.force and _file_matches(index_path, index_manifest)
    if not index_ok:
        if options.check:
            print("cache incomplete: %s" % cache)
            return 1
        download(base_url + "/" + index_path.name, index_path)
    files[Index.PATH] = {
        "size": index_path.stat().st_size,
        "sha256": sha256(index_path),
    }

    index = read_index(index_path)
    if tables is None:
        tables = {path: path for path in all_poe2_tables(index)}
        if not tables:
            print("no PoE 2 data tables found in the index", file=sys.stderr)
            return 1
        if manifest is not None and not options.force and cache_is_valid(manifest, cache, tables):
            print("cache complete: %s (%d files)" % (cache, len(manifest["files"])))
            return 0

    if options.check and manifest is not None and cache_is_valid(manifest, cache, tables):
        print("cache complete: %s (%d files)" % (cache, len(manifest["files"])))
        return 0
    if options.check:
        print("cache incomplete: %s" % cache)
        return 1

    bundle_records = {}
    for table, requested in tables.items():
        try:
            _, record = find_table(requested, index.get_file_record, sequel=sequel)
        except FileNotFoundError as exc:
            print(f"Table not found in index: {exc}", file=sys.stderr)
            return 1
        table_bundles[table] = record.bundle.file_name
        bundle_records.setdefault(record.bundle.file_name, []).append(record)

    for bundle_name, records in sorted(bundle_records.items()):
        relative = "Bundles2/" + bundle_name
        path = cache / relative
        expected = manifest_files.get(relative)
        if options.force or not _file_matches(path, expected):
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
