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
import re
import sys
import time
import traceback
import urllib.request
from argparse import ArgumentParser, Namespace
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from PyPoE import __version__
from PyPoE.cli.console import console
from PyPoE.cli.data_paths import (
    DEFAULT_CACHE_POE1,
    DEFAULT_CACHE_POE2,
    PatchVersion,
    Sequel,
)
from PyPoE.game.formats.table_paths import find_table, table_candidates
from PyPoE.game.storage.bundle import Bundle, FileRecord, Index
from PyPoE.support.exit_codes import ExitCode

DEFAULT_PATCH_POE1 = PatchVersion("3.30.0.6")
DEFAULT_PATCH_POE2 = PatchVersion("0.5.5.10")
DEFAULT_TABLES_POE1 = (
    "BaseItemTypes.dat",
    "ItemClasses.dat",
    "SkillGems.dat",
    "Stats.dat",
)
BASE_URL_POE1 = "https://patch.poecdn.com/{patch}/Bundles2"
BASE_URL_POE2 = "https://patch-poe2.poecdn.com/{patch}/Bundles2"


class FetchGame(Enum):
    POE1 = 1
    POE2 = 2

    @property
    def cache_root(self) -> Path:
        return DEFAULT_CACHE_POE2 if self is FetchGame.POE2 else DEFAULT_CACHE_POE1

    @property
    def default_patch(self) -> PatchVersion:
        return DEFAULT_PATCH_POE2 if self is FetchGame.POE2 else DEFAULT_PATCH_POE1

    @property
    def sequel(self) -> Sequel:
        return Sequel.POE2 if self is FetchGame.POE2 else Sequel.POE1

    def cdn_url(self, patch: PatchVersion) -> str:
        base_url = BASE_URL_POE2 if self is FetchGame.POE2 else BASE_URL_POE1
        return base_url.format(patch=patch.value)


class FetchMode(Enum):
    REUSE = "reuse"
    FORCE = "force"
    CHECK = "check"


@dataclass(frozen=True, slots=True)
class FetchRequest:
    game: FetchGame
    patch: PatchVersion
    cache_root: Path
    tables: tuple[str, ...] | None
    mode: FetchMode

    @property
    def cache(self) -> Path:
        return self.cache_root / self.patch.value


@dataclass(frozen=True, slots=True)
class FileDigest:
    size: int
    sha256: str

    def __post_init__(self) -> None:
        if self.size < 0 or not re.fullmatch(r"[0-9a-f]{64}", self.sha256):
            raise ValueError("Invalid file size or SHA-256 digest")

    @classmethod
    def from_file(cls, path: Path) -> "FileDigest":
        return cls(path.stat().st_size, sha256(path))

    @classmethod
    def from_json(cls, entry: object) -> "FileDigest | None":
        if not isinstance(entry, dict):
            return None
        size = entry.get("size")
        digest = entry.get("sha256")
        if not isinstance(size, int) or isinstance(size, bool) or not isinstance(digest, str):
            return None
        try:
            return cls(size, digest)
        except ValueError:
            return None


@dataclass(frozen=True, slots=True)
class CacheManifest:
    patch: PatchVersion
    files: dict[str, FileDigest]
    tables: dict[str, str]

    @property
    def size(self) -> int:
        return sum(entry.size for entry in self.files.values())


def sha256(path: str | Path) -> str:
    with open(path, "rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def download(url: str, destination: str | Path) -> None:
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".part")
    console(f"Downloading {url}")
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
    payload = bundle.decompress()
    for record in file_records:
        end = record.span.end
        if end > len(payload):
            raise RuntimeError("%s is short: need %d bytes, have %d" % (path, end, len(payload)))
    return len(payload)


def load_manifest(path: Path) -> CacheManifest | None:
    try:
        with open(path, encoding="utf-8") as handle:
            manifest: object = json.load(handle)
    except (FileNotFoundError, ValueError):
        return None
    if not isinstance(manifest, dict):
        return None
    patch = manifest.get("patch")
    files = manifest.get("files")
    tables = manifest.get("tables")
    if not isinstance(patch, str) or not isinstance(files, dict) or not isinstance(tables, dict):
        return None

    try:
        version = PatchVersion(patch)
    except ValueError:
        return None
    valid_files: dict[str, FileDigest] = {}
    for key, entry in files.items():
        if isinstance(key, str):
            digest = FileDigest.from_json(entry)
            if digest is not None:
                valid_files[key] = digest
    valid_tables = {
        key: value
        for key, value in tables.items()
        if isinstance(key, str) and isinstance(value, str)
    }
    return CacheManifest(version, valid_files, valid_tables)


def save_manifest(path: Path, manifest: CacheManifest) -> CacheManifest:
    previous = load_manifest(path)
    if previous is not None and previous.patch == manifest.patch:
        manifest = CacheManifest(
            manifest.patch, previous.files | manifest.files, previous.tables | manifest.tables
        )
    data = {
        "patch": manifest.patch.value,
        "files": {
            name: {"size": entry.size, "sha256": entry.sha256}
            for name, entry in manifest.files.items()
        },
        "tables": manifest.tables,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".json.part")
    try:
        with open(temporary, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, sort_keys=True)
            handle.write("\n")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    return manifest


def _file_matches(path: Path, expected: FileDigest | None) -> bool:
    return (
        expected is not None
        and path.is_file()
        and path.stat().st_size == expected.size
        and sha256(path) == expected.sha256
    )


def cache_is_valid(
    manifest: CacheManifest | None,
    cache: Path,
    tables: Iterable[str],
    extra_files: Iterable[str] = (),
) -> bool:
    if manifest is None or manifest.patch.value != cache.name:
        return False
    entries = manifest.tables
    files = {Index.PATH, *extra_files}
    for table in tables:
        bundle = entries.get(table)
        if not bundle:
            return False
        files.add(f"Bundles2/{bundle}")
    return all(_file_matches(cache / path, manifest.files.get(path)) for path in files)


def directory_records(index: Index, path: str) -> list[FileRecord]:
    """Return file records for every file in a data directory."""
    directory = index.get_dir_record(path)
    return [index.get_file_record(f"{path}/{name}") for name in sorted(directory.files)]


def files_under(index: Index, path: str, suffix: str) -> list[FileRecord]:
    """Return file records under ``path``, including subdirectories."""
    prefix = path.lower().rstrip("/") + "/"
    records: list[FileRecord] = []
    for directory in index.directories.values():
        if directory.path != path.lower() and not directory.path.startswith(prefix):
            continue
        for name in sorted(directory.files):
            if not name.lower().endswith(suffix):
                continue
            records.append(index.get_file_record(f"{directory.path}/{name}"))
    return records


def all_poe2_tables(index: Index) -> list[str]:
    from PyPoE.game import constants
    from PyPoE.game.schemas import load

    specification = load(version=constants.VERSION.POE2)
    found = []
    for name in specification:
        if not name.endswith(".dat"):
            continue
        try:
            path, _ = find_table(name, index.get_file_record, sequel=Sequel.POE2)
        except FileNotFoundError:
            continue
        found.append(path)
    return sorted(set(found))


def read_index(path: Path) -> Index:
    index = Index()
    index.read(str(path))
    return index


def main(args: Sequence[str] | None = None) -> ExitCode:
    """Run the standalone fetch command."""
    parser = ArgumentParser(
        prog="pypoe_fetch", description="Download and verify a local game data cache."
    )
    parser.add_argument("--version", action="version", version=f"PyPoE {__version__}")
    add_arguments(parser)
    options = parser.parse_args(args)
    try:
        return handle(options)
    except KeyboardInterrupt:
        print("Interrupted.", file=sys.stderr)
        return ExitCode.INTERRUPTED
    except Exception as exc:
        if getattr(options, "debug", False):
            traceback.print_exc()
        else:
            print(f"pypoe_fetch: {type(exc).__name__}: {exc}", file=sys.stderr)
        return ExitCode.FAILURE


def add_arguments(parser: ArgumentParser) -> None:
    parser.formatter_class = argparse.RawDescriptionHelpFormatter
    parser.epilog = (
        "Examples:\n"
        f"  {parser.prog} --poe2 --tables ItemClasses\n"
        f"  {parser.prog} --poe2 --tables ItemClasses --check\n"
        f"  {parser.prog} --poe2 --patch {DEFAULT_PATCH_POE2.value}"
    )
    parser.add_argument(
        "--poe2",
        action="store_true",
        help="Fetch Path of Exile 2 data (default: Path of Exile 1)",
    )
    parser.add_argument(
        "--patch",
        type=PatchVersion.parse,
        metavar="VERSION",
        help="patch version; defaults to %s (PoE 1) or %s (PoE 2)"
        % (DEFAULT_PATCH_POE1.value, DEFAULT_PATCH_POE2.value),
    )
    parser.add_argument(
        "--cache",
        type=Path,
        default=None,
        metavar="DIR",
        help="Cache parent directory (default: .cache/pypoe or .cache/pypoe2)",
    )
    parser.add_argument(
        "--tables",
        nargs="+",
        default=None,
        metavar="TABLE",
        help="Fetch only these tables (PoE 2: all schema tables; PoE 1: four core tables)",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--force", action="store_true", help="download again")
    mode.add_argument(
        "--check",
        action="store_true",
        help="verify the cache and exit; do not download",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        default=argparse.SUPPRESS,
        help="Show a traceback when the fetch fails",
    )


def handle(options: Namespace) -> ExitCode:
    game = FetchGame.POE2 if options.poe2 else FetchGame.POE1
    mode = (
        FetchMode.CHECK if options.check else FetchMode.FORCE if options.force else FetchMode.REUSE
    )
    request = FetchRequest(
        game,
        options.patch or game.default_patch,
        (options.cache or game.cache_root).expanduser().absolute(),
        tuple(options.tables) if options.tables is not None else None,
        mode,
    )
    return _fetch(request)


def _incomplete(cache: Path) -> ExitCode:
    print(
        f"cache incomplete: {cache}\nRun the same fetch command without --check to repair it.",
        file=sys.stderr,
    )
    return ExitCode.FAILURE


def _fetch(request: FetchRequest) -> ExitCode:
    started = time.perf_counter()
    cache = request.cache
    manifest_path = cache / "manifest.json"
    manifest = load_manifest(manifest_path)
    if manifest is not None and manifest.patch != request.patch:
        manifest = None
    names = request.tables
    if names is None and request.game is FetchGame.POE1:
        names = DEFAULT_TABLES_POE1
    sequel = request.game.sequel
    tables: dict[str, str] | None = None
    if names is not None:
        # Keep the primary candidate as a stable manifest key, even when the
        # table is found at a fallback path inside the index.
        tables = {table_candidates(name, sequel=sequel)[0]: name for name in names}

    if (
        manifest is not None
        and tables is not None
        and request.mode is not FetchMode.FORCE
        and cache_is_valid(manifest, cache, tables)
    ):
        print("cache complete: %s (%d files)" % (cache, len(manifest.files)))
        return ExitCode.SUCCESS
    index_path = cache / Index.PATH
    if request.mode is FetchMode.CHECK and tables is None and not index_path.is_file():
        return _incomplete(cache)

    base_url = request.game.cdn_url(request.patch)
    files: dict[str, FileDigest] = {}
    table_bundles: dict[str, str] = {}
    manifest_files = manifest.files if manifest is not None else {}

    index_manifest = manifest_files.get(Index.PATH)
    index_ok = request.mode is not FetchMode.FORCE and _file_matches(index_path, index_manifest)
    if not index_ok:
        if request.mode is FetchMode.CHECK:
            return _incomplete(cache)
        download(base_url + "/" + index_path.name, index_path)
    files[Index.PATH] = FileDigest.from_file(index_path)

    index = read_index(index_path)
    if tables is None:
        tables = {path: path for path in all_poe2_tables(index)}
        if not tables:
            print("no PoE 2 data tables found in the index", file=sys.stderr)
            return ExitCode.FAILURE

    extra_paths = (
        "Metadata/PassiveSkillGraph.psg",
        "Metadata/AtlasSkillGraphs/AtlasSkillGraph.psg",
        "Metadata/LeagueSkillGraphs/ChayulaTreePassiveSkillGraph.psg",
        "Metadata/Characters/Character.ot",
        "Metadata/Monsters/Monster.ot",
        "Metadata/Items/Currency/StackableCurrency.it",
        "Data/Balance/ConquerorsCurrencyTypes.datc64",
    )
    extra_records: list[FileRecord] = []
    if request.game is FetchGame.POE2 and request.tables is None:
        try:
            extra_records.extend(directory_records(index, "Data/StatDescriptions"))
        except (FileNotFoundError, KeyError):
            pass
        extra_records.extend(files_under(index, "Metadata/Items", ".it"))
        for path in extra_paths:
            try:
                extra_records.append(index.get_file_record(path))
            except (FileNotFoundError, KeyError):
                continue
    extra_files = {f"Bundles2/{record.bundle.file_name}" for record in extra_records}

    if (
        manifest is not None
        and request.mode is not FetchMode.FORCE
        and cache_is_valid(manifest, cache, tables, extra_files)
    ):
        print("cache complete: %s (%d files)" % (cache, len(manifest.files)))
        return ExitCode.SUCCESS

    if request.mode is FetchMode.CHECK:
        # A bundle can finish downloading between the first validity check and
        # here. Check once more before reporting an incomplete cache.
        if manifest is not None and cache_is_valid(manifest, cache, tables, extra_files):
            print("cache complete: %s (%d files)" % (cache, len(manifest.files)))
            return ExitCode.SUCCESS
        return _incomplete(cache)

    bundle_records: dict[str, list[FileRecord]] = {}
    for record in extra_records:
        bundle_records.setdefault(record.bundle.file_name, []).append(record)
    for table, requested in tables.items():
        try:
            _, record = find_table(requested, index.get_file_record, sequel=sequel)
        except FileNotFoundError as exc:
            game_flag = " --poe2" if request.game is FetchGame.POE2 else ""
            print(
                f"{exc} Check the patch and game, or run 'pypoe dat list{game_flag}' for schema names.",
                file=sys.stderr,
            )
            return ExitCode.FAILURE
        table_bundles[table] = record.bundle.file_name
        bundle_records.setdefault(record.bundle.file_name, []).append(record)

    for bundle_name, records in sorted(bundle_records.items()):
        relative = "Bundles2/" + bundle_name
        path = cache / relative
        expected = manifest_files.get(relative)
        if request.mode is FetchMode.FORCE or not _file_matches(path, expected):
            download(base_url + "/" + bundle_name, path)
        size = verify_bundle(path, records)
        files[relative] = FileDigest.from_file(path)
        console("Verified %s (%d bytes unpacked)" % (relative, size))

    manifest = save_manifest(manifest_path, CacheManifest(request.patch, files, table_bundles))
    total = manifest.size
    print(
        "cache ready: %s, %d files, %.1f MB, %.1f s"
        % (cache, len(manifest.files), total / 1024 / 1024, time.perf_counter() - started)
    )
    return ExitCode.SUCCESS


if __name__ == "__main__":
    sys.exit(main())
