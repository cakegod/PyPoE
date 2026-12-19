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

import http.client
import shlex
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace
from enum import Enum
from pathlib import Path
from typing import Protocol, Self, cast
from urllib.parse import quote

from PyPoE import __version__
from PyPoE.game.formats.table_paths import find_table, poe2_tables, table_candidates, table_is_64bit
from PyPoE.game.source.builds import (
    DEFAULT_CACHE_POE1,
    DEFAULT_CACHE_POE2,
    PatchVersion,
    Sequel,
)
from PyPoE.game.source.manifest import (
    CacheManifest,
    FileDigest,
    bundle_path,
    cache_is_valid,
    file_matches,
    load_manifest,
    save_manifest,
)
from PyPoE.game.storage.bundle import Bundle, FileRecord, Index
from PyPoE.support import diagnostics
from PyPoE.support.atomic import atomic_output
from PyPoE.support.diagnostics import Msg, console
from PyPoE.support.exit_codes import ExitCode
from PyPoE.support.progress import report_progress
from PyPoE.support.strict_json import loads as strict_loads

BASE_URL_POE1 = "https://patch.poecdn.com/{patch}/Bundles2"
BASE_URL_POE2 = "https://patch-poe2.poecdn.com/{patch}/Bundles2"
CURRENT_URL = "https://data.exiledata.dev/current.json"
_RATE_MIN_SECONDS = 0.1


class _Readable(Protocol):
    def __enter__(self) -> Self: ...

    def __exit__(self, *args: object) -> None: ...

    def read(self, size: int = ...) -> bytes: ...


class _Response(_Readable, Protocol):
    length: int | None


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
    """Return the live build for ``game``, or fail without substituting a different build.

    Returns:
        The computed value.

    Raises:
        RuntimeError: Raised when the operation cannot complete.
    """
    request = urllib.request.Request(CURRENT_URL, headers={"User-Agent": f"PyPoE/{__version__}"})
    try:
        raw_response = cast("_Readable", urllib.request.urlopen(request, timeout=10))  # ruff: ignore[suspicious-url-open-usage] - Fixed HTTPS version service.
        with raw_response as response:
            payload = strict_loads(response.read())
        return _latest_version(payload, game)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        msg = f"Could not check the live PoE {game.value} build ({exc}). Try again or specify --patch BUILD."
        raise RuntimeError(msg) from exc


def _latest_version(payload: dict[str, object], game: FetchGame) -> PatchVersion:
    games = payload.get("games")
    if not isinstance(games, dict):
        msg = "Version service returned no games map"
        raise TypeError(msg)
    game_entries = cast("Mapping[object, object]", games)
    version = game_entries["poe2" if game is FetchGame.POE2 else "poe1"]
    if not isinstance(version, str):
        msg = "Version service returned an invalid build"
        raise TypeError(msg)
    return PatchVersion(version)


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


def _download_failure(name: str, exc: BaseException) -> RuntimeError:
    if isinstance(exc, urllib.error.HTTPError):
        reason = f"HTTP {exc.code}"
    elif isinstance(exc, urllib.error.URLError):
        reason = str(exc.reason)
    else:
        reason = str(exc)
    return RuntimeError(f"Could not download {name} ({reason}).")


def _response_length(response: _Response) -> int | None:
    try:
        raw: object = response.length
    except AttributeError:
        return None
    return raw if type(raw) is int else None


def _stream_payload(response: _Response, destination: Path, name: str, url: str) -> None:
    expected = _response_length(response)
    size = expected or 0
    received = 0
    start = time.monotonic()
    with destination.open("wb") as handle:
        while block := response.read(256 * 1024):
            if handle.write(block) != len(block):
                msg = f"Short write for {name}"
                raise OSError(msg)
            received += len(block)
            elapsed = time.monotonic() - start
            report_progress(
                "Downloading",
                received,
                size,
                "bytes",
                detail=name,
                rate=received / elapsed if elapsed > _RATE_MIN_SECONDS else 0,
            )
    if expected is not None and received != expected:
        msg = f"Incomplete download: {name} (expected {expected} bytes, got {received})"
        raise RuntimeError(msg)
    if received == 0:
        msg = f"Empty download: {url}"
        raise RuntimeError(msg)


def _download_to(url: str, destination: Path) -> None:
    """Stream one complete response directly to a caller-owned staging path.

    Raises:
        _download_failure: Raised when the operation cannot complete.
    """
    name = url.rsplit("/", 1)[-1]
    try:
        raw_response = cast("_Response", urllib.request.urlopen(quote(url, safe=":/"), timeout=120))  # ruff: ignore[suspicious-url-open-usage] - Fixed HTTPS CDN roots.
        with raw_response as response:
            _stream_payload(response, destination, name, url)
    except (urllib.error.URLError, OSError, http.client.HTTPException) as exc:
        raise _download_failure(name, exc) from exc


def download(url: str, destination: Path) -> None:
    """Atomically publish a complete response, leaving no partial file on failure.

    Raises:
        _download_failure: Raised when the operation cannot complete.
    """
    name = url.rsplit("/", 1)[-1]
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        with atomic_output(destination) as temporary:
            _download_to(url, temporary)
    except OSError as exc:
        raise _download_failure(name, exc) from exc


def verify_bundle(path: Path, file_records: Iterable[FileRecord]) -> int:
    size = Bundle().verify_file(str(path))
    for record in file_records:
        if record.span.end > size:
            msg = f"{path} is short: need {record.span.end} bytes, have {size}"
            raise RuntimeError(msg)
    return size


def files_under(index: Index, path: str, suffix: str = "") -> list[FileRecord]:
    """Return file records under ``path``, including subdirectories.

    Returns:
        The computed value.
    """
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
    """Every top-level DAT table in the PoE 1 client.

    Returns:
        The computed value.
    """
    try:
        files = index.get_dir_record("Data").files
    except FileNotFoundError:
        return []
    return sorted(f"Data/{name}" for name in files if name.endswith((".dat", ".dat64", ".datc64")))


def all_poe2_tables(index: Index, patch: PatchVersion | None = None) -> list[str]:
    from PyPoE.game.schemas import load_for_poe2_patch

    # The catalog also reads inline layouts and confirms empty, unknown tables.
    # A complete download must cover the same physical files as a catalog build.
    return sorted(
        entry.path for entry in poe2_tables(index, load_for_poe2_patch(patch)) if entry.path
    )


def read_index(path: Path, *, sparse_lookup: bool = False) -> Index:
    index = Index(sparse_lookup=sparse_lookup)
    index.read(str(path))
    return index


def _download_command(
    game: FetchGame,
    patch: PatchVersion,
    cache_root: Path,
    tables: Iterable[str] = (),
    *,
    verify: bool = False,
) -> str:
    command = ["pypoe", "build", "verify" if verify else "download", "--patch", patch.value]
    if game is FetchGame.POE1:
        command.extend(["--game", "1"])
    if cache_root.absolute() != game.cache_root.absolute():
        command.extend(["--cache-dir", str(cache_root)])
    for name in tables:
        if name.startswith("-"):
            command.append(f"--table={name}")
        else:
            command.extend(["--table", name])
    return shlex.join(command)


def cache_check_command(game: FetchGame, cache: Path) -> str | None:
    """Only suggest a check if it will target this exact PyPoE cache.

    Returns:
        The computed value.
    """
    try:
        manifest = load_manifest(cache / "manifest.json")
    except OSError:
        return None
    if not manifest or manifest.patch.value != cache.name or Index.PATH not in manifest.files:
        return None
    return _download_command(game, manifest.patch, cache.parent, verify=True)


def _write_error(message: str) -> None:
    written = sys.stderr.write(message)
    if written is not None and written != len(message):
        msg = "Short write to standard error"
        raise OSError(msg)


def _incomplete(request: FetchRequest) -> ExitCode:
    command = _download_command(
        request.game, request.patch, request.cache_root, request.tables or ()
    )
    _write_error(f"cache incomplete: {request.cache}\nRepair this build:\n  {command}\n")
    return ExitCode.FAILURE


def _report_selected(
    cache: Path, names: tuple[str, ...], report: Callable[[str], None]
) -> ExitCode:
    labels = ", ".join(map(repr, dict.fromkeys(names)))
    report(f"selected tables verified: {cache} ({labels})")
    return ExitCode.SUCCESS


def _manifest_keys(names: tuple[str, ...], sequel: Sequel) -> list[str] | None:
    """A bare request records its first candidate, not necessarily its actual path.

    Returns:
        The computed value.
    """
    keys: list[str] = []
    for name in names:
        if "/" in name:
            # An exact path can coincide with a logical name's fallback key.
            if name == table_candidates(name.rsplit("/", 1)[-1], sequel=sequel)[0]:
                return None
        elif table_is_64bit(name):
            # A bare name with the same key may have resolved to a 32-bit file.
            return None
        keys.append(table_candidates(name, sequel=sequel)[0])
    return keys


_EXTRA_PATHS = (
    "Metadata/PassiveSkillGraph.psg",
    "Metadata/AtlasSkillGraphs/AtlasSkillGraph.psg",
    "Metadata/LeagueSkillGraphs/ChayulaTreePassiveSkillGraph.psg",
    "Metadata/Characters/Character.ot",
    "Metadata/Monsters/Monster.ot",
    "Metadata/Items/Currency/StackableCurrency.it",
)


def _request_manifest(request: FetchRequest) -> CacheManifest | None:
    report_progress("Reading manifest")
    manifest = load_manifest(request.cache / "manifest.json")
    if manifest is not None and manifest.patch != request.patch:
        return None
    return manifest


def _cached_selection(
    request: FetchRequest, manifest: CacheManifest | None, report: Callable[[str], None]
) -> ExitCode | None:
    if manifest is None or request.tables is None or request.mode is FetchMode.FORCE:
        return None
    keys = _manifest_keys(request.tables, request.game.sequel)
    if keys is not None and cache_is_valid(manifest, request.cache, keys):
        return _report_selected(request.cache, request.tables, report)
    return None


def _single_table(request: FetchRequest) -> bool:
    return request.tables is not None and len(request.tables) == 1


def _download_index(index_path: Path, request: FetchRequest) -> tuple[Index, FileDigest]:
    index_path.parent.mkdir(parents=True, exist_ok=True)
    with atomic_output(index_path) as temporary:
        report_progress("Requesting game index")
        _download_to(
            request.game.cdn_url(request.patch) + "/" + index_path.name,
            temporary,
        )
        report_progress("Validating index")
        index = read_index(temporary, sparse_lookup=_single_table(request))
        digest = FileDigest.from_file(temporary)
    return index, digest


def _prepare_index(
    request: FetchRequest, manifest: CacheManifest | None
) -> tuple[Index, dict[str, FileDigest], CacheManifest | None] | None:
    index_path = request.cache / Index.PATH
    if request.mode is FetchMode.CHECK and request.tables is None and not index_path.is_file():
        return None
    files: dict[str, FileDigest] = {}
    index_digest = manifest.files.get(Index.PATH) if manifest else None
    if (
        request.mode is not FetchMode.FORCE
        and index_digest
        and file_matches(index_path, index_digest)
    ):
        report_progress("Reading cached index")
        index = read_index(index_path, sparse_lookup=_single_table(request))
        files[Index.PATH] = index_digest
    elif request.mode is FetchMode.CHECK:
        return None
    else:
        console(f"Getting the PoE {request.game.value} file list for build {request.patch.value}…")
        index, digest = _download_index(index_path, request)
        files[Index.PATH] = digest
        if digest != index_digest:
            manifest = None
    return index, files, manifest


def _extra_records(index: Index, game: FetchGame) -> list[FileRecord]:
    descriptions = (
        "Data/StatDescriptions" if game is FetchGame.POE2 else "Metadata/StatDescriptions"
    )
    records = files_under(index, descriptions)
    records.extend(files_under(index, "Metadata/Items", ".it"))
    if game is FetchGame.POE1:
        records.extend(files_under(index, "Metadata", ".psg"))
    for path in _EXTRA_PATHS:
        try:
            records.append(index.get_file_record(path))
        except (FileNotFoundError, KeyError):
            continue
    return records


def _add_bundle_record(bundle_records: dict[str, list[FileRecord]], record: FileRecord) -> None:
    bundle_records.setdefault(record.bundle.file_name, []).append(record)


def _resolve_bundles(
    index: Index, request: FetchRequest
) -> tuple[dict[str, str], dict[str, list[FileRecord]]] | None:
    game, names, sequel = request.game, request.tables, request.game.sequel
    if names is None:
        tables = (
            all_poe2_tables(index, request.patch)
            if game is FetchGame.POE2
            else all_poe1_tables(index)
        )
        if not tables:
            _write_error(f"no PoE {game.value} data tables found in the index\n")
            return None
    else:
        tables = list(dict.fromkeys(names))
    bundle_records: dict[str, list[FileRecord]] = {}
    extra_records = _extra_records(index, game) if names is None else []
    for record in extra_records:
        _add_bundle_record(bundle_records, record)
    table_bundles: dict[str, str] = {}
    for requested in tables:
        try:
            _, record = find_table(requested, index.get_file_record, sequel=sequel)
        except FileNotFoundError as exc:
            game_flag = " --game 1" if game is FetchGame.POE1 else ""
            _write_error(
                f"{exc} Check the patch and game, or run 'pypoe table find{game_flag}' for schema names.\n"
            )
            return None
        key = table_candidates(requested, sequel=sequel)[0]
        table_bundles[key] = record.bundle.file_name
        _add_bundle_record(bundle_records, record)
    return table_bundles, bundle_records


def _existing_cache(
    request: FetchRequest,
    manifest: CacheManifest | None,
    table_bundles: dict[str, str],
    bundle_records: dict[str, list[FileRecord]],
    report: Callable[[str], None],
) -> ExitCode | None:
    if manifest is None or request.mode is FetchMode.FORCE:
        return None
    required = {f"Bundles2/{bundle_path(name)}" for name in bundle_records}
    complete = cache_is_valid(manifest, request.cache, (), required)
    if not complete and request.mode is FetchMode.CHECK:
        complete = cache_is_valid(manifest, request.cache, (), required)
    if not complete:
        return None
    if request.tables is not None:
        return _report_selected(request.cache, request.tables, report)
    if manifest.partial and request.mode is FetchMode.REUSE:
        manifest = save_manifest(
            request.cache / "manifest.json",
            replace(manifest, tables=table_bundles, partial=False),
        )
    report(f"cache complete: {request.cache} ({len(required | {Index.PATH})} files)")
    return ExitCode.SUCCESS


def _download_bundle(
    name: str,
    *,
    request: FetchRequest,
    files: dict[str, FileDigest],
    records: dict[str, list[FileRecord]],
    manifest_files: dict[str, FileDigest],
) -> None:
    total = len(records)
    relative = f"Bundles2/{bundle_path(name)}"
    report_progress("Checking bundles", len(files) - 1, total, "files", detail=name)
    path = request.cache / relative
    expected = manifest_files.get(relative)
    if expected and file_matches(path, expected):
        files[relative] = expected
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with atomic_output(path) as temporary:
        report_progress("Requesting bundle", len(files) - 1, total, "files", detail=name)
        _download_to(request.game.cdn_url(request.patch) + "/" + name, temporary)
        report_progress("Verifying bundle", len(files) - 1, total, "files", detail=name)
        if verify_bundle(temporary, records[name]) <= 0:
            msg = f"Invalid bundle size for {name}"
            raise RuntimeError(msg)
        digest = FileDigest.from_file(temporary)
    files[relative] = digest


def _download_bundles(
    request: FetchRequest,
    manifest: CacheManifest | None,
    files: dict[str, FileDigest],
    bundle_records: dict[str, list[FileRecord]],
) -> None:
    from tqdm import tqdm

    manifest_files = manifest.files if manifest and request.mode is not FetchMode.FORCE else {}
    console(f"Checking {len(bundle_records)} game files for build {request.patch.value}…")
    for name in tqdm(
        sorted(bundle_records), desc="Game data", unit="file", disable=diagnostics.quiet or None
    ):
        _download_bundle(
            name,
            request=request,
            files=files,
            records=bundle_records,
            manifest_files=manifest_files,
        )


def _save_partial(
    request: FetchRequest,
    manifest_path: Path,
    files: dict[str, FileDigest],
    table_bundles: dict[str, str],
) -> None:
    if len(files) <= 1:
        return
    completed = {
        table: name for table, name in table_bundles.items() if f"Bundles2/{name}" in files
    }
    saved = save_manifest(
        manifest_path, CacheManifest(request.patch, files, completed, partial=True)
    )
    console(
        f"Kept {len(saved.files) - 1} verified game files. Run the same command again to resume.",
        msg=Msg.warning,
    )


def _finish_manifest(
    request: FetchRequest,
    manifest_path: Path,
    files: dict[str, FileDigest],
    table_bundles: dict[str, str],
    bundle_count: int,
) -> CacheManifest:
    report_progress("Saving manifest", bundle_count, bundle_count, "files")
    return save_manifest(
        manifest_path,
        CacheManifest(request.patch, files, table_bundles, partial=request.tables is not None),
    )


def fetch(request: FetchRequest, *, report: Callable[[str], None] = print) -> ExitCode:
    started = time.perf_counter()
    manifest_path = request.cache / "manifest.json"
    manifest = _request_manifest(request)
    cached = _cached_selection(request, manifest, report)
    if cached is not None:
        return cached
    prepared = _prepare_index(request, manifest)
    if prepared is None:
        return _incomplete(request)
    index, files, manifest = prepared
    resolved = _resolve_bundles(index, request)
    if resolved is None:
        return ExitCode.FAILURE
    table_bundles, bundle_records = resolved
    existing = _existing_cache(request, manifest, table_bundles, bundle_records, report)
    if existing is not None:
        return existing
    if request.mode is FetchMode.CHECK:
        return _incomplete(request)
    try:
        _download_bundles(request, manifest, files, bundle_records)
    except (Exception, KeyboardInterrupt):
        _save_partial(request, manifest_path, files, table_bundles)
        raise
    manifest = _finish_manifest(request, manifest_path, files, table_bundles, len(bundle_records))
    report(
        f"cache ready: {request.cache}, {len(manifest.files)} files, {manifest.size / 1024 / 1024:.1f} MB, {time.perf_counter() - started:.1f} s"
    )
    return ExitCode.SUCCESS
