#!/usr/bin/env python3
"""Download a Path of Exile data cache for PyPoE.

The cache has the layout that FileSystem and the exporter already use:

    <cache>/<patch>/Bundles2/_.index.bin
    <cache>/<patch>/Bundles2/Folders/.../data.datc64.bundle.bin

For PoE 2 the default is every data table in the specification, so one
command is enough for a full catalogue run. For PoE 1 the default is every
DAT table plus the translation, item and passive-graph files the builders read.
A manifest records the SHA-256 of every file, so a second run checks the cache
and skips the network.
"""

import hashlib
import json
import re
import shlex
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from enum import Enum
from pathlib import Path, PurePosixPath
from shutil import copyfileobj
from urllib.parse import quote

from PyPoE import __version__
from PyPoE.cli import console as core
from PyPoE.cli.console import Msg, console
from PyPoE.cli.data_paths import (
    DEFAULT_BUILD,
    DEFAULT_BUILD_POE1,
    DEFAULT_CACHE_POE1,
    DEFAULT_CACHE_POE2,
    PatchVersion,
    Sequel,
)
from PyPoE.game.formats.table_paths import find_table, poe2_tables, table_candidates
from PyPoE.game.storage.bundle import Bundle, FileRecord, Index
from PyPoE.support.atomic import atomic_output
from PyPoE.support.exit_codes import ExitCode

BASE_URL_POE1 = "https://patch.poecdn.com/{patch}/Bundles2"
BASE_URL_POE2 = "https://patch-poe2.poecdn.com/{patch}/Bundles2"
CURRENT_URL = "https://data.exiledata.dev/current.json"


class FetchGame(Enum):
    POE1 = 1
    POE2 = 2

    @property
    def cache_root(self) -> Path:
        return DEFAULT_CACHE_POE2 if self is FetchGame.POE2 else DEFAULT_CACHE_POE1

    @property
    def sequel(self) -> Sequel:
        return Sequel.POE2 if self is FetchGame.POE2 else Sequel.POE1

    def cdn_url(self, patch: PatchVersion) -> str:
        base_url = BASE_URL_POE2 if self is FetchGame.POE2 else BASE_URL_POE1
        return base_url.format(patch=patch.value)


def latest_build(game: FetchGame) -> PatchVersion:
    """Return the live build for ``game``, or the pinned default when offline."""
    request = urllib.request.Request(CURRENT_URL, headers={"User-Agent": f"PyPoE/{__version__}"})
    try:
        with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310 - Fixed HTTPS version service.
            games = json.load(response)["games"]
        return PatchVersion(games["poe2" if game is FetchGame.POE2 else "poe1"])
    except (OSError, ValueError, KeyError, TypeError) as exc:
        fallback = DEFAULT_BUILD if game is FetchGame.POE2 else DEFAULT_BUILD_POE1
        console(
            f"Could not check the live PoE {game.value} build ({exc}). Using {fallback.value}.",
            msg=Msg.warning,
        )
        return fallback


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
    partial: bool = False

    @property
    def size(self) -> int:
        return sum(entry.size for entry in self.files.values())


def sha256(path: str | Path) -> str:
    with open(path, "rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def bundle_path(name: str) -> PurePosixPath:
    path = PurePosixPath(name)
    if (
        path.is_absolute()
        or ".." in path.parts
        or path.as_posix() != name
        or not re.fullmatch(r"[A-Za-z0-9_./ -]+\.bundle\.bin", name)
    ):
        raise ValueError(f"Invalid bundle path in index: {name!r}")
    return path


def download(url: str, destination: Path) -> None:
    """Stream into a temporary file. The caller validates it before installation."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        with urllib.request.urlopen(quote(url, safe=":/"), timeout=120) as response:  # noqa: S310 - Fixed HTTPS CDN roots.
            with destination.open("wb") as handle:
                copyfileobj(response, handle, length=1024 * 1024)
    except urllib.error.URLError as exc:
        reason = f"HTTP {exc.code}" if isinstance(exc, urllib.error.HTTPError) else str(exc.reason)
        raise RuntimeError(f"Could not download {url.rsplit('/', 1)[-1]} ({reason}).") from exc
    if destination.stat().st_size == 0:
        raise RuntimeError(f"Empty download: {url}")


def verify_bundle(path: Path, file_records: Iterable[FileRecord]) -> int:
    size = Bundle().verify_file(str(path))
    for record in file_records:
        if record.span.end > size:
            raise RuntimeError(f"{path} is short: need {record.span.end} bytes, have {size}")
    return size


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
    return CacheManifest(version, valid_files, valid_tables, manifest.get("partial") is True)


def _local_manifest(root: Path, requested: PatchVersion | None) -> CacheManifest | None:
    path = root / "manifest.json"
    if not path.is_file():
        return None
    manifest = load_manifest(path)
    if manifest is None:
        raise ValueError(f"Invalid patch manifest: {path}")
    if requested is not None and manifest.patch != requested:
        raise ValueError(
            f"Requested build {requested.value}, cache contains {manifest.patch.value}"
        )
    return manifest


def poe2_build(root: Path, requested: PatchVersion | None = None) -> PatchVersion | None:
    """Choose a layout from the cache manifest, explicit build or versioned folder."""
    if manifest := _local_manifest(root, requested):
        return manifest.patch
    if requested is not None:
        return requested
    try:
        return PatchVersion(root.name)
    except ValueError:
        # Unversioned loose files historically use the base layout.
        return None


def pinned_index_sha256(root: Path, patch: PatchVersion) -> str:
    """Reject a mislabeled or replaced cache before selecting schemas or CDN data."""
    manifest = _local_manifest(root, patch)
    digest = sha256(root / Index.PATH)
    if manifest is not None:
        index = manifest.files.get(Index.PATH)
        if index is None or index.sha256 != digest:
            raise ValueError(f"Bundle index does not match the manifest for {patch.value}")
    return digest


def save_manifest(path: Path, manifest: CacheManifest) -> CacheManifest:
    previous = load_manifest(path)
    if (
        previous
        and previous.patch == manifest.patch
        and previous.files.get(Index.PATH) == manifest.files[Index.PATH]
    ):
        manifest = CacheManifest(
            manifest.patch,
            previous.files | manifest.files,
            previous.tables | manifest.tables,
            previous.partial and manifest.partial,
        )
    data = {
        "patch": manifest.patch.value,
        "files": {
            name: {"size": entry.size, "sha256": entry.sha256}
            for name, entry in manifest.files.items()
        },
        "tables": manifest.tables,
    }
    if manifest.partial:
        data["partial"] = True
    path.parent.mkdir(parents=True, exist_ok=True)
    with atomic_output(path) as temporary:
        temporary.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return manifest


def _file_matches(path: Path, expected: FileDigest | None) -> bool:
    return (
        expected is not None
        and path.is_file()
        and path.stat().st_size == expected.size
        and sha256(path) == expected.sha256
    )


def download_needed(cache: Path) -> bool:
    """Spot partial downloads before a guided draft. Full hashes belong to --check."""
    manifest = load_manifest(cache / "manifest.json")
    if not manifest or manifest.partial or Index.PATH not in manifest.files or not manifest.tables:
        return True
    for name, entry in manifest.files.items():
        if name != Index.PATH:
            bundle_path(name.removeprefix("Bundles2/"))
        path = cache / name
        if not path.is_file() or path.stat().st_size != entry.size:
            return True
    return False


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
        files.add(f"Bundles2/{bundle_path(bundle)}")
    return all(_file_matches(cache / path, manifest.files.get(path)) for path in files)


def files_under(index: Index, path: str, suffix: str = "") -> list[FileRecord]:
    """Return file records under ``path``, including subdirectories."""
    path = path.lower().rstrip("/")
    prefix = path + "/"
    records: list[FileRecord] = []
    for directory in index.directories.values():
        if directory.path != path and not directory.path.startswith(prefix):
            continue
        for name in sorted(directory.files):
            if not name.lower().endswith(suffix):
                continue
            records.append(index.get_file_record(f"{directory.path}/{name}"))
    return records


def all_poe1_tables(index: Index) -> list[str]:
    """Every top-level DAT table in the PoE 1 client."""
    try:
        files = index.get_dir_record("Data").files
    except FileNotFoundError:
        return []
    return sorted(f"Data/{name}" for name in files if name.endswith((".dat", ".dat64", ".datc64")))


def all_poe2_tables(index: Index, patch: PatchVersion | None = None) -> list[str]:
    from PyPoE.game.schemas import load_for_poe2_patch

    return sorted(
        entry.path
        for entry in poe2_tables(index, load_for_poe2_patch(patch))
        if entry.known and entry.path
    )


def read_index(path: Path) -> Index:
    index = Index()
    index.read(str(path))
    return index


def _incomplete(request: FetchRequest) -> ExitCode:
    command = ["pypoe", "data", "download", request.patch.value]
    if request.game is FetchGame.POE1:
        command.extend(["--game", "1"])
    if request.cache_root.absolute() != request.game.cache_root.absolute():
        command.extend(["--cache", str(request.cache_root)])
    for name in request.tables or ():
        command.extend(["--table", name])
    print(
        f"cache incomplete: {request.cache}\nRepair this build without --check:\n  {shlex.join(command)}",
        file=sys.stderr,
    )
    return ExitCode.FAILURE


def fetch(request: FetchRequest, *, report: Callable[[str], object] = print) -> ExitCode:
    started = time.perf_counter()
    cache = request.cache
    manifest_path = cache / "manifest.json"
    manifest = load_manifest(manifest_path)
    if manifest is not None and manifest.patch != request.patch:
        manifest = None
    names = request.tables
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
        report("cache complete: %s (%d files)" % (cache, len(manifest.files)))
        return ExitCode.SUCCESS
    index_path = cache / Index.PATH
    if request.mode is FetchMode.CHECK and tables is None and not index_path.is_file():
        return _incomplete(request)

    base_url = request.game.cdn_url(request.patch)
    files: dict[str, FileDigest] = {}
    table_bundles: dict[str, str] = {}
    manifest_files = manifest.files if manifest is not None else {}

    index_digest = manifest_files.get(Index.PATH)
    if (
        index_digest
        and request.mode is not FetchMode.FORCE
        and _file_matches(index_path, index_digest)
    ):
        index = read_index(index_path)
        files[Index.PATH] = index_digest
    elif request.mode is FetchMode.CHECK:
        return _incomplete(request)
    else:
        console(f"Getting the PoE {request.game.value} file list for build {request.patch.value}…")
        index_path.parent.mkdir(parents=True, exist_ok=True)
        with atomic_output(index_path) as temporary:
            download(base_url + "/" + index_path.name, temporary)
            index = read_index(temporary)
            files[Index.PATH] = FileDigest.from_file(temporary)
        if files[Index.PATH] != index_digest:
            manifest = None
            manifest_files = {}

    if tables is None:
        if request.game is FetchGame.POE2:
            tables = {path: path for path in all_poe2_tables(index, request.patch)}
        else:
            tables = {path: path for path in all_poe1_tables(index)}
        if not tables:
            print(f"no PoE {request.game.value} data tables found in the index", file=sys.stderr)
            return ExitCode.FAILURE

    extra_paths = (
        "Metadata/PassiveSkillGraph.psg",
        "Metadata/AtlasSkillGraphs/AtlasSkillGraph.psg",
        "Metadata/LeagueSkillGraphs/ChayulaTreePassiveSkillGraph.psg",
        "Metadata/Characters/Character.ot",
        "Metadata/Monsters/Monster.ot",
        "Metadata/Items/Currency/StackableCurrency.it",
    )
    extra_records: list[FileRecord] = []
    if request.tables is None:
        # Individual skill and stat-set translations live several directories deep.
        descriptions = (
            "Data/StatDescriptions"
            if request.game is FetchGame.POE2
            else "Metadata/StatDescriptions"
        )
        extra_records.extend(files_under(index, descriptions))
        extra_records.extend(files_under(index, "Metadata/Items", ".it"))
        if request.game is FetchGame.POE1:
            extra_records.extend(files_under(index, "Metadata", ".psg"))
        for path in extra_paths:
            try:
                extra_records.append(index.get_file_record(path))
            except (FileNotFoundError, KeyError):
                continue
    extra_files = {f"Bundles2/{bundle_path(record.bundle.file_name)}" for record in extra_records}

    if (
        manifest is not None
        and request.mode is not FetchMode.FORCE
        and cache_is_valid(manifest, cache, tables, extra_files)
    ):
        if manifest.partial and request.tables is None and request.mode is FetchMode.REUSE:
            save_manifest(manifest_path, replace(manifest, partial=False))
        report("cache complete: %s (%d files)" % (cache, len(manifest.files)))
        return ExitCode.SUCCESS

    if request.mode is FetchMode.CHECK:
        # A bundle can finish downloading between the first validity check and
        # here. Check once more before reporting an incomplete cache.
        if manifest is not None and cache_is_valid(manifest, cache, tables, extra_files):
            report("cache complete: %s (%d files)" % (cache, len(manifest.files)))
            return ExitCode.SUCCESS
        return _incomplete(request)

    bundle_records: dict[str, list[FileRecord]] = {}
    for record in extra_records:
        bundle_records.setdefault(record.bundle.file_name, []).append(record)
    for table, requested in tables.items():
        try:
            _, record = find_table(requested, index.get_file_record, sequel=sequel)
        except FileNotFoundError as exc:
            game_flag = " --game 1" if request.game is FetchGame.POE1 else ""
            print(
                f"{exc} Check the patch and game, or run 'pypoe data tables{game_flag}' for schema names.",
                file=sys.stderr,
            )
            return ExitCode.FAILURE
        table_bundles[table] = record.bundle.file_name
        bundle_records.setdefault(record.bundle.file_name, []).append(record)

    from tqdm import tqdm

    console(f"Checking {len(bundle_records)} game files for build {request.patch.value}…")
    try:
        for name in tqdm(
            sorted(bundle_records), desc="Game data", unit="file", disable=core.quiet or None
        ):
            relative = f"Bundles2/{bundle_path(name)}"
            path = cache / relative
            expected = manifest_files.get(relative)
            if expected and request.mode is not FetchMode.FORCE and _file_matches(path, expected):
                files[relative] = expected
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            with atomic_output(path) as temporary:
                download(base_url + "/" + name, temporary)
                verify_bundle(temporary, bundle_records[name])
                digest = FileDigest.from_file(temporary)
            files[relative] = digest
    except (Exception, KeyboardInterrupt):
        if len(files) > 1:
            completed = {
                table: name for table, name in table_bundles.items() if f"Bundles2/{name}" in files
            }
            save_manifest(
                manifest_path, CacheManifest(request.patch, files, completed, partial=True)
            )
            console(
                f"Kept {len(files) - 1} verified game files. Run the same command again to resume.",
                msg=Msg.warning,
            )
        raise

    manifest = save_manifest(
        manifest_path, CacheManifest(request.patch, files, table_bundles, partial=names is not None)
    )
    total = manifest.size
    report(
        "cache ready: %s, %d files, %.1f MB, %.1f s"
        % (cache, len(manifest.files), total / 1024 / 1024, time.perf_counter() - started)
    )
    return ExitCode.SUCCESS
