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
import json
import shlex
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from enum import Enum
from pathlib import Path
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
    """Return the live build for ``game``, or fail without substituting a different build.

    Returns:
        The computed value.

    Raises:
        RuntimeError: Raised when the operation cannot complete.
    """
    request = urllib.request.Request(CURRENT_URL, headers={"User-Agent": f"PyPoE/{__version__}"})
    try:
        with urllib.request.urlopen(request, timeout=10) as response:  # ruff: ignore[suspicious-url-open-usage] - Fixed HTTPS version service.
            games = json.load(response)["games"]
        return PatchVersion(games["poe2" if game is FetchGame.POE2 else "poe1"])
    except (OSError, ValueError, KeyError, TypeError) as exc:
        msg = f"Could not check the live PoE {game.value} build ({exc}). Try again or specify --patch BUILD."
        raise RuntimeError(msg) from exc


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


def _download_to(url: str, destination: Path) -> None:
    """Stream one complete response directly to a caller-owned staging path.

    Raises:
        OSError: Raised when the operation cannot complete.
        RuntimeError: Raised when the operation cannot complete.
        _download_failure: Raised when the operation cannot complete.
    """
    name = url.rsplit("/", 1)[-1]
    try:
        with urllib.request.urlopen(quote(url, safe=":/"), timeout=120) as response:  # ruff: ignore[suspicious-url-open-usage] - Fixed HTTPS CDN roots.
            expected = getattr(response, "length", None)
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
                        rate=received / elapsed if elapsed > 0.1 else 0,
                    )
        if expected is not None and received != expected:
            msg = f"Incomplete download: {name} (expected {expected} bytes, got {received})"
            raise RuntimeError(msg)
        if received == 0:
            msg = f"Empty download: {url}"
            raise RuntimeError(msg)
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


def _incomplete(request: FetchRequest) -> ExitCode:
    command = _download_command(
        request.game, request.patch, request.cache_root, request.tables or ()
    )
    print(
        f"cache incomplete: {request.cache}\nRepair this build:\n  {command}",
        file=sys.stderr,
    )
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
    keys = []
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


def fetch(request: FetchRequest, *, report: Callable[[str], None] = print) -> ExitCode:
    started = time.perf_counter()
    game, patch, mode = request.game, request.patch, request.mode
    cache = request.cache
    manifest_path = cache / "manifest.json"
    report_progress("Reading manifest")
    manifest = load_manifest(manifest_path)
    if manifest is not None and manifest.patch != patch:
        manifest = None
    names = request.tables
    force = mode is FetchMode.FORCE
    check = mode is FetchMode.CHECK
    sequel = game.sequel
    if manifest and names is not None and not force:
        keys = _manifest_keys(names, sequel)
        if keys is not None and cache_is_valid(manifest, cache, keys):
            return _report_selected(cache, names, report)
    index_path = cache / Index.PATH
    if check and names is None and not index_path.is_file():
        return _incomplete(request)

    base_url = game.cdn_url(patch)
    files: dict[str, FileDigest] = {}
    table_bundles: dict[str, str] = {}
    index_digest = manifest.files.get(Index.PATH) if manifest else None
    # One table probes only a handful of paths. Still decode the entire index
    # for validation, but don't sort millions of hashes for those few lookups.
    single_table = names is not None and len(names) == 1
    if not force and index_digest and file_matches(index_path, index_digest):
        report_progress("Reading cached index")
        index = read_index(index_path, sparse_lookup=single_table)
        files[Index.PATH] = index_digest
    elif check:
        return _incomplete(request)
    else:
        console(f"Getting the PoE {game.value} file list for build {patch.value}…")
        index_path.parent.mkdir(parents=True, exist_ok=True)
        with atomic_output(index_path) as temporary:
            report_progress("Requesting game index")
            _download_to(base_url + "/" + index_path.name, temporary)
            report_progress("Validating index")
            index = read_index(temporary, sparse_lookup=single_table)
            files[Index.PATH] = FileDigest.from_file(temporary)
        if files[Index.PATH] != index_digest:
            manifest = None

    report_progress("Resolving required files")
    if names is None:
        tables = all_poe2_tables(index, patch) if game is FetchGame.POE2 else all_poe1_tables(index)
        if not tables:
            print(f"no PoE {game.value} data tables found in the index", file=sys.stderr)
            return ExitCode.FAILURE
    else:
        # Do not coalesce an exact request with a logical name sharing its cache key.
        tables = list(dict.fromkeys(names))

    extra_paths = (
        "Metadata/PassiveSkillGraph.psg",
        "Metadata/AtlasSkillGraphs/AtlasSkillGraph.psg",
        "Metadata/LeagueSkillGraphs/ChayulaTreePassiveSkillGraph.psg",
        "Metadata/Characters/Character.ot",
        "Metadata/Monsters/Monster.ot",
        "Metadata/Items/Currency/StackableCurrency.it",
    )
    extra_records: list[FileRecord] = []
    if names is None:
        # Individual skill and stat-set translations live several directories deep.
        descriptions = (
            "Data/StatDescriptions" if game is FetchGame.POE2 else "Metadata/StatDescriptions"
        )
        extra_records.extend(files_under(index, descriptions))
        extra_records.extend(files_under(index, "Metadata/Items", ".it"))
        if game is FetchGame.POE1:
            extra_records.extend(files_under(index, "Metadata", ".psg"))
        for path in extra_paths:
            try:
                extra_records.append(index.get_file_record(path))
            except (FileNotFoundError, KeyError):
                continue
    bundle_records: dict[str, list[FileRecord]] = {}
    for record in extra_records:
        bundle_records.setdefault(record.bundle.file_name, []).append(record)
    for requested in tables:
        try:
            _, record = find_table(requested, index.get_file_record, sequel=sequel)
        except FileNotFoundError as exc:
            game_flag = " --game 1" if game is FetchGame.POE1 else ""
            print(
                f"{exc} Check the patch and game, or run 'pypoe table find{game_flag}' for schema names.",
                file=sys.stderr,
            )
            return ExitCode.FAILURE
        key = table_candidates(requested, sequel=sequel)[0]
        table_bundles[key] = record.bundle.file_name
        bundle_records.setdefault(record.bundle.file_name, []).append(record)

    if manifest is not None and not force:
        # Once the index is known, check its actual files, not a previous request's spelling.
        required = {f"Bundles2/{bundle_path(name)}" for name in bundle_records}
        complete = cache_is_valid(manifest, cache, (), required)
        if not complete and check:
            # A bundle can finish downloading during validation. Check once more.
            complete = cache_is_valid(manifest, cache, (), required)
        if complete:
            if names is not None:
                return _report_selected(cache, names, report)
            if manifest.partial and mode is FetchMode.REUSE:
                manifest = save_manifest(
                    manifest_path, replace(manifest, tables=table_bundles, partial=False)
                )
            # The manifest can include older, unrelated files not checked by this request.
            report(f"cache complete: {cache} ({len(required | {Index.PATH})} files)")
            return ExitCode.SUCCESS
    if check:
        return _incomplete(request)

    from tqdm import tqdm

    manifest_files = manifest.files if manifest and not force else {}
    console(f"Checking {len(bundle_records)} game files for build {patch.value}…")
    try:
        for name in tqdm(
            sorted(bundle_records), desc="Game data", unit="file", disable=diagnostics.quiet or None
        ):
            relative = f"Bundles2/{bundle_path(name)}"
            report_progress(
                "Checking bundles", len(files) - 1, len(bundle_records), "files", detail=name
            )
            path = cache / relative
            expected = manifest_files.get(relative)
            if expected and file_matches(path, expected):
                files[relative] = expected
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            with atomic_output(path) as temporary:
                report_progress(
                    "Requesting bundle", len(files) - 1, len(bundle_records), "files", detail=name
                )
                _download_to(base_url + "/" + name, temporary)
                report_progress(
                    "Verifying bundle", len(files) - 1, len(bundle_records), "files", detail=name
                )
                if verify_bundle(temporary, bundle_records[name]) <= 0:
                    msg = f"Invalid bundle size for {name}"
                    raise RuntimeError(msg)
                digest = FileDigest.from_file(temporary)
            files[relative] = digest
    except (Exception, KeyboardInterrupt):
        if len(files) > 1:
            completed = {
                table: name for table, name in table_bundles.items() if f"Bundles2/{name}" in files
            }
            manifest = save_manifest(
                manifest_path, CacheManifest(patch, files, completed, partial=True)
            )
            console(
                f"Kept {len(files) - 1} verified game files. Run the same command again to resume.",
                msg=Msg.warning,
            )
        raise

    report_progress("Saving manifest", len(bundle_records), len(bundle_records), "files")
    manifest = save_manifest(
        manifest_path, CacheManifest(patch, files, table_bundles, partial=names is not None)
    )
    total = manifest.size
    report(
        f"cache ready: {cache}, {len(manifest.files)} files, "
        f"{total / 1024 / 1024:.1f} MB, {time.perf_counter() - started:.1f} s"
    )
    return ExitCode.SUCCESS
