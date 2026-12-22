import asyncio
import hashlib
import io
import json
import os
import shlex
import struct
import sys
import urllib.request
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Protocol, Self, cast, override
from unittest.mock import Mock

import pytest

from pypoe.cli.frontend import main_cli
from pypoe.game import schemas
from pypoe.game.formats.dat import DAT_FILE_MAGIC_NUMBER
from pypoe.game.formats.table_paths import TableFile, poe2_tables
from pypoe.game.schemas.fields import Specification
from pypoe.game.source import fetch
from pypoe.game.source import manifest as cache_manifest
from pypoe.game.source.builds import DEFAULT_BUILD, PatchVersion
from pypoe.game.storage import bundle
from pypoe.game.storage.bundle import Index, fnv1a_64
from pypoe.game.storage.filesystem import FileSystem
from pypoe.support.atomic import atomic_output
from pypoe.support.settings import default_path
from pypoe.tui.runner import run_cli
from pypoe.wiki import workflow
from pypoe.wiki.contract import (
    build_verify,
    bulk_export,
    gem_export,
    gem_find,
    gem_inspect,
    item_export,
    item_find,
)
from tests.conftest import write_bytes, write_text
lazy from tests._exchange import Command
lazy from tests._native import Native

from . import bundle as _bundle
from ._typing import (
    ExporterCli,
    PoeTables,
    ProcessResult,
    TableValue,
    TableWriter,
    attr,
    decode_object,
    decode_objects,
    object_dict,
    object_list,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Generator, Iterator, Sequence

_USAGE_ERROR = 2
_DOWNLOAD_TIMEOUT = 120


class FetchRun(Protocol):
    def __call__(self, *extra: str, cache: Path = ..., verify: bool = False) -> int: ...


type FetchFixture = tuple[FetchRun, Path, list[str], dict[str, bytes]]

TABLE = "Data/ItemClasses.datc64"  # Fallback from Data/Balance for this PoE 2 cache.
BUNDLE = "test.bundle.bin"
STAT_BUNDLE = "stats.bundle.bin"
STAT_FILE = "data/statdescriptions/specific_skill_stat_descriptions/example/statset_0.csd"
RAW_DAT = struct.pack("<I", 0) + DAT_FILE_MAGIC_NUMBER


@pytest.mark.shared_native
def test_table_discovery_reconciles_new_tables_and_missing_schema_entries(
    native: Native | None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeDir:
        files: Sequence[str] = ["new.datc64", "known.datc64", "skip.txt"]

    index = Index()

    def get_dir_record(path: str) -> FakeDir:
        del path
        return FakeDir()

    def get_file_record(path: str) -> object:
        normalized = path.replace("Known", "known")
        if normalized not in {"Data/known.datc64", "Data/Balance/new.datc64"}:
            raise FileNotFoundError(path)
        return normalized

    def load_tables(patch: object) -> list[str]:
        del patch
        return ["Known.dat", "Old.dat"]

    monkeypatch.setattr(index, "get_dir_record", get_dir_record)
    monkeypatch.setattr(index, "get_file_record", get_file_record)
    assert list(poe2_tables(index, ["Known.dat", "Old.dat"])) == [
        TableFile("Known.dat", "Data/Known.datc64", known=True),
        TableFile("new.dat", "Data/Balance/new.datc64", known=False),
        TableFile("Old.dat", None, known=True),
    ]
    monkeypatch.setattr("pypoe.game.schemas.load_for_poe2_patch", load_tables)
    assert fetch.all_poe2_tables(index) == ["Data/Balance/new.datc64", "Data/Known.datc64"]
    if native is not None:
        assert native(
            "cache.discover",
            list(FakeDir.files),
            ["Known.dat", "Old.dat"],
            ["Data/known.datc64", "Data/Balance/new.datc64"],
        ) == [
            [
                ["Known.dat", "Data/Known.datc64", True],
                ["new.dat", "Data/Balance/new.datc64", False],
                ["Old.dat", None, True],
            ],
            ["Data/Balance/new.datc64", "Data/Known.datc64"],
        ]


def _single_table_index(table_hash: int) -> bytes:
    return _bundle(
        struct.pack("<II4sII", 1, 4, b"test", len(RAW_DAT), 1)
        + struct.pack("<QIII", table_hash, 0, 0, len(RAW_DAT))
        + struct.pack("<IQIII", 1, 0x07E47507B4A92E53, 0, 0, 0)
        + _bundle(b"\0")
    )


@pytest.fixture
def fetch_fixture(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> FetchFixture:
    index = _single_table_index(0xA6871C8FFA4A0449)  # FNV-1a of b"data/itemclasses.datc64++".
    downloads = {"_.index.bin": index, BUNDLE: _bundle(RAW_DAT)}
    calls: list[str] = []

    def download(url: str, destination: Path) -> None:
        name = url.rsplit("/", 1)[-1]
        calls.append(name)
        destination.parent.mkdir(parents=True, exist_ok=True)
        write_bytes(destination, downloads[name])

    monkeypatch.setattr(fetch, "_download_to", download)

    def run(*extra: str, cache: Path = tmp_path, verify: bool = False) -> int:
        return int(
            main_cli(
                [
                    "build",
                    "verify" if verify else "download",
                    "--patch",
                    "0.0.0",
                    "--cache-dir",
                    str(cache),
                    *extra,
                ]
            )
        )

    return run, tmp_path / "0.0.0", calls, downloads


@pytest.mark.parametrize(("answer", "draft"), [("\n-\n", "{{Item|Crude Bow}}\n"), ("q\n", "")])
@pytest.mark.shared_native
@pytest.mark.usefixtures("download_backend")
def test_guide_download_summary_never_prefixes_a_draft(
    fetch_fixture: FetchFixture,
    exporter_cli: ExporterCli,
    monkeypatch: pytest.MonkeyPatch,
    answer: str,
    draft: str,
) -> None:
    # Run a real nested download against the tiny in-memory bundle. Only the
    # name lookup and infobox renderer need more data than this bundle has.
    _, _, calls, _ = fetch_fixture

    def available(*_: object) -> set[str]:
        return {"Crude Bow"}

    def show_pages(_: object) -> None:
        written = sys.stdout.write("{{Item|Crude Bow}}\n")
        assert written is None or written == len("{{Item|Crude Bow}}\n")

    monkeypatch.setattr("pypoe.cli.commands.data.available_names", available)
    monkeypatch.setattr("pypoe.cli.commands.export._pages", show_pages)
    monkeypatch.setattr("sys.stdin", io.StringIO("2\nyes\n" + answer))
    result = exporter_cli("start", "--patch", "0.0.0")
    assert result.returncode == 0, result.stderr
    assert calls == ["_.index.bin", BUNDLE]
    assert "cache ready:" in result.stderr
    assert result.stdout == draft
    standalone = exporter_cli("build", "download", "--patch", "0.0.0", "--force")
    assert standalone.returncode == 0
    assert standalone.stdout.startswith("cache ready:")


@pytest.mark.shared_native
@pytest.mark.usefixtures("download_backend")
def test_fetch_cache_hit_and_refetch(
    fetch_fixture: FetchFixture, capsys: pytest.CaptureFixture[str]
) -> None:
    run, root, calls, downloads = fetch_fixture
    assert run("--table", "ItemClasses") == 0
    assert calls == ["_.index.bin", BUNDLE]
    path = root / Index.PATH
    assert path.is_file()
    assert FileSystem(str(root)).get_file(TABLE) == RAW_DAT
    manifest = root / "manifest.json"
    content = decode_object(manifest.read_text())
    assert content["tables"] == {"Data/Balance/ItemClasses.datc64": BUNDLE}
    assert content["files"] == {
        f"Bundles2/{name}": {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        for name, data in downloads.items()
    }

    calls.clear()
    assert isinstance(capsys.readouterr().out, str)
    for verify in (True, False):
        assert run("--table", "ItemClasses", verify=verify) == 0
        assert capsys.readouterr().out == f"selected tables verified: {root} ('ItemClasses')\n"
    assert calls == []

    assert run("--table", "ItemClasses", "--force") == 0
    assert calls == ["_.index.bin", BUNDLE]


@pytest.mark.parametrize("initial", [(), ("--table", "ItemClasses")], ids=["full", "named"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("download_backend")
def test_check_matches_export_for_cached_fallback_paths(
    fetch_fixture: FetchFixture, exporter_cli: ExporterCli, initial: tuple[str, ...]
) -> None:
    run, root, calls, _ = fetch_fixture
    assert run(*initial) == 0
    calls.clear()
    saved = (root / "manifest.json").read_bytes()
    for name in ("ItemClasses", "itemclasses", TABLE, TABLE.lower()):
        exported = exporter_cli("table", "export", name, "--data-dir", root)
        assert exported.returncode == 0, exported.stderr
        assert run("--table", name, verify=True) == 0, name
    # This fixture has no other tables or extra files, even for the full check.
    assert run(verify=True) == 0
    assert (root / "manifest.json").read_bytes() == saved
    assert not calls


@pytest.mark.parametrize("verify", [True, False], ids=["offline", "reuse"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("download_backend")
def test_fallback_hit_does_not_certify_an_absent_exact_path(
    fetch_fixture: FetchFixture,
    *,
    verify: bool,
    capsys: pytest.CaptureFixture[str],
) -> None:
    run, root, calls, _ = fetch_fixture
    assert run("--table", "ItemClasses") == 0
    calls.clear()
    assert isinstance(capsys.readouterr().out, str)
    saved = (root / "manifest.json").read_bytes()
    missing = "Data/Balance/ItemClasses.datc64"
    for extra in ((), ("--table", "ItemClasses")):
        assert run("--table", missing, *extra, verify=verify) == 1
        output = capsys.readouterr()
        assert missing in output.err
        assert "not found" in output.err
        assert "cache complete" not in output.out
    assert (root / "manifest.json").read_bytes() == saved
    assert not calls


@pytest.mark.shared_native
@pytest.mark.usefixtures("download_backend")
def test_a_32_bit_fallback_cannot_satisfy_an_explicit_64_bit_request(
    fetch_fixture: FetchFixture,
) -> None:
    run, _, calls, downloads = fetch_fixture
    downloads["_.index.bin"] = _single_table_index(fnv1a_64(b"data/itemclasses.dat++"))
    assert run("--table", "ItemClasses") == 0
    calls.clear()
    assert run("--table", "ItemClasses", verify=True) == 0
    assert run("--table", "ItemClasses.dat64", verify=True) == 1
    assert not calls


@pytest.mark.parametrize(
    ("name", "damage"),
    [
        pytest.param(BUNDLE, "missing", id="missing-bundle"),
        pytest.param(BUNDLE, "short", id="truncated-bundle"),
        pytest.param(BUNDLE, "flip", id="same-size-bundle"),
        pytest.param("_.index.bin", "flip", id="same-size-index"),
    ],
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("download_backend")
def test_check_is_read_only_and_repair_replaces_only_the_bad_file(
    fetch_fixture: FetchFixture, name: str, damage: str
) -> None:
    run, root, calls, downloads = fetch_fixture
    args = ("--table", "ItemClasses")
    assert run(*args) == 0
    calls.clear()
    path = root / "Bundles2" / name
    data = downloads[name]
    if damage == "missing":
        path.unlink()
    elif damage == "short":
        write_bytes(path, data[:-1])
    else:
        write_bytes(path, data[:-1] + bytes([data[-1] ^ 1]))

    def cache_files() -> dict[Path, bytes]:
        return {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}

    damaged = cache_files()
    assert run(*args, verify=True) == 1
    assert calls == []
    assert cache_files() == damaged
    assert run(*args) == 0
    assert calls == [name]
    assert path.read_bytes() == data
    assert FileSystem(str(root)).get_file(TABLE) == RAW_DAT


@pytest.mark.shared_native
@pytest.mark.usefixtures("download_backend")
def test_failed_verification_never_marks_cache_complete(
    fetch_fixture: FetchFixture, capsys: pytest.CaptureFixture[str]
) -> None:
    run, root, calls, downloads = fetch_fixture
    downloads[BUNDLE] = _bundle(b"too short")
    assert run("--table", TABLE) == 1
    assert "is short" in capsys.readouterr().err
    assert not (root / "manifest.json").exists()
    calls.clear()
    assert run("--table", TABLE, verify=True) == 1
    assert calls == []


@pytest.mark.shared_native
@pytest.mark.usefixtures("download_backend")
def test_full_request_reuses_partial_download_then_clears_the_marker(
    fetch_fixture: FetchFixture,
) -> None:
    run, root, calls, _ = fetch_fixture
    assert run("--table", "ItemClasses") == 0
    assert cache_manifest.download_needed(root)
    calls.clear()
    assert run() == 0
    assert not cache_manifest.download_needed(root)
    assert not calls
    assert run("--table", "ItemClasses", "--force") == 0
    assert not cache_manifest.download_needed(root)


@pytest.mark.shared_native
@pytest.mark.usefixtures("download_backend")
def test_single_table_fetch_does_not_sort_the_entire_index(
    fetch_fixture: FetchFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    run, _, calls, _ = fetch_fixture
    lookup = cast("type[object]", attr(bundle, "_FileLookup"))
    descriptor = cast("classmethod[object, ..., object]", attr(lookup, "build"))
    original_build = cast("Callable[[object, object], object]", descriptor.__func__)

    def build_target(hashes: object) -> object:
        return original_build(lookup, hashes)

    build = Mock(wraps=build_target)
    monkeypatch.setattr(lookup, "build", build)
    assert run("--table", "ItemClasses") == 0
    assert calls == ["_.index.bin", BUNDLE]
    calls.clear()
    # An alternate spelling misses the manifest key and must consult the index.
    assert run("--table", "itemclasses", verify=True) == 0
    assert run("--table", "NoSuchTable", verify=True) == 1
    build.assert_not_called()
    assert run(verify=True) == 0
    build.assert_called_once()
    assert calls == []


@pytest.mark.shared_native
@pytest.mark.usefixtures("download_backend")
def test_discover_tables_then_check_without_downloading(
    fetch_fixture: FetchFixture,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    run, root, calls, _ = fetch_fixture
    assert run(verify=True) == 1
    assert "cache incomplete:" in capsys.readouterr().err
    assert calls == []

    assert run() == 0
    assert calls == ["_.index.bin", BUNDLE]
    content = decode_object((root / "manifest.json").read_text())
    assert content["tables"] == {TABLE: BUNDLE}
    assert isinstance(capsys.readouterr().out, str)

    index_reads: list[Path] = []
    read_index = fetch.read_index

    def track_index(path: Path, *, sparse_lookup: bool = False) -> Index:
        index_reads.append(path)
        return read_index(path, sparse_lookup=sparse_lookup)

    monkeypatch.setattr(fetch, "read_index", track_index)
    calls.clear()
    assert run("--table", TABLE, verify=True) == 0
    assert index_reads == []  # Explicit requests can use the manifest alone.
    assert capsys.readouterr().out == f"selected tables verified: {root} ({TABLE!r})\n"
    assert run(verify=True) == 0
    assert index_reads == [root / Index.PATH]
    assert "cache complete:" in capsys.readouterr().out
    assert calls == []


@pytest.mark.shared_native
@pytest.mark.usefixtures("download_backend")
def test_discovery_check_can_see_a_bundle_completed_during_validation(
    fetch_fixture: FetchFixture,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    run, root, calls, downloads = fetch_fixture
    assert run() == 0
    assert isinstance(capsys.readouterr().out, str)
    bundle = root / "Bundles2" / BUNDLE
    bundle.unlink()
    attempts: list[bool] = []

    matches = cache_manifest.file_matches

    def finish_bundle_after_check(path: Path, expected: cache_manifest.FileDigest | None) -> bool:
        valid = matches(path, expected)
        if path == bundle:
            attempts.append(valid)
            if not valid:
                write_bytes(bundle, downloads[BUNDLE])
        return valid

    monkeypatch.setattr(cache_manifest, "file_matches", finish_bundle_after_check)
    calls.clear()
    assert run(verify=True) == 0
    assert attempts == [False, True]
    assert calls == []
    assert capsys.readouterr().out == f"cache complete: {root} (2 files)\n"


@pytest.mark.shared_native
def test_manifest_keeps_valid_entries_when_others_are_malformed(
    native: Native | None, tmp_path: Path
) -> None:
    path = tmp_path / "manifest.json"
    entry = {"size": 20, "sha256": "a" * 64}
    write_text(
        path,
        json.dumps(
            {
                "patch": "0.0.0",
                "files": {
                    "valid": entry,
                    "empty": entry | {"size": 0},
                    "negative": entry | {"size": -1},
                    "boolean": entry | {"size": True},
                    "fractional": entry | {"size": 1.5},
                    "short": entry | {"sha256": "abcd"},
                    "not_text": entry | {"sha256": 1},
                },
                "tables": {"valid": "test.bundle.bin", "bad_bundle": 5},
            }
        ),
    )
    assert cache_manifest.load_manifest(path) == cache_manifest.CacheManifest(
        PatchVersion("0.0.0"),
        {
            "valid": cache_manifest.FileDigest(20, "a" * 64),
            "empty": cache_manifest.FileDigest(0, "a" * 64),
        },
        {"valid": "test.bundle.bin"},
    )
    if native is not None:
        assert native("cache.manifest", str(path)) == [
            "0.0.0",
            {"valid": entry, "empty": entry | {"size": 0}},
            {"valid": "test.bundle.bin"},
        ]


@pytest.mark.shared_native
@pytest.mark.usefixtures("download_backend")
def test_invalid_patch_is_rejected_before_fetching(
    fetch_fixture: FetchFixture, capsys: pytest.CaptureFixture[str]
) -> None:
    _, _, calls, _ = fetch_fixture
    with pytest.raises(SystemExit) as exc:
        pytest.fail(str(main_cli(["build", "download", "--patch", "../invalid", "--table", TABLE])))
    assert exc.value.code == _USAGE_ERROR
    assert calls == []
    assert "Invalid patch version" in capsys.readouterr().err


@pytest.mark.shared_native
@pytest.mark.usefixtures("download_backend")
def test_fetch_then_export_from_default_cache(
    fetch_fixture: FetchFixture, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, _, calls, _ = fetch_fixture
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.delenv("PYPOE2_DATA_DIR", raising=False)
    assert main_cli(["build", "download", "--patch", "0.0.0", "--table", "ItemClasses"]) == 0
    assert calls == ["_.index.bin", BUNDLE]
    output = tmp_path / "out" / "itemclasses.json"
    assert main_cli(["table", "export", "ItemClasses", "--patch", "0.0.0", "-o", str(output)]) == 0
    assert decode_objects(output.read_text())[0]["filename"] == "ItemClasses.dat"
    assert main_cli(["build", "verify", "--patch", "0.0.0", "--table", "ItemClasses"]) == 0
    assert calls == ["_.index.bin", BUNDLE]
    assert not (tmp_path / ".PyPoE").exists()


@pytest.fixture
def retry_cache(fetch_fixture: FetchFixture, monkeypatch: pytest.MonkeyPatch) -> FetchFixture:
    # Keep one present and one absent schema name on repeated retries.
    # Discovery and release tests still probe the complete schema.
    def sample(index: Index, schema: Sequence[str]) -> Iterator[TableFile]:
        return poe2_tables(index, (n for n in schema if n in {"ItemClasses.dat", "Stats.dat"}))

    monkeypatch.setattr(fetch, "poe2_tables", sample)
    return fetch_fixture


@pytest.fixture
def partial_table_cache(
    fetch_fixture: FetchFixture, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, list[str]]:
    """The index lists two tables, but only the first bundle was requested.

    Returns:
        The fixture value.
    """
    run, root, calls, downloads = fetch_fixture
    # Keep one schema table absent from the index, without probing the whole game.
    schema = schemas.load_for_poe2_patch(root.name)
    sample = Specification(2, {k: schema[k] for k in ("ItemClasses.dat", "Stats.dat", "Words.dat")})

    def load_sample(patch: object) -> Specification:
        del patch
        return sample

    monkeypatch.setattr(schemas, "load_for_poe2_patch", load_sample)
    downloads[STAT_BUNDLE] = _bundle(RAW_DAT)
    downloads["_.index.bin"] = _bundle(
        struct.pack("<II4sI", 2, 4, b"test", len(RAW_DAT))
        + struct.pack("<I5sI", 5, b"stats", len(RAW_DAT))
        + struct.pack("<IQIII", 2, 0xA6871C8FFA4A0449, 0, 0, len(RAW_DAT))
        + struct.pack("<QIII", fnv1a_64(b"data/stats.datc64++"), 1, 0, len(RAW_DAT))
        + struct.pack("<IQIII", 1, 0x07E47507B4A92E53, 0, 0, 0)
        + _bundle(b"\0")
    )
    cache = root.parent / "custom cache"
    assert run("--table", "ItemClasses", cache=cache) == 0
    calls.clear()
    return cache / root.name, calls


@pytest.mark.shared_native
@pytest.mark.usefixtures("download_backend")
def test_selected_verification_does_not_certify_an_incomplete_build(
    partial_table_cache: tuple[Path, list[str]],
    exporter_cli: ExporterCli,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root, calls = partial_table_cache

    def unexpected(*args: object, **kwargs: object) -> None:
        del args, kwargs
        pytest.fail("A read-only check tried to fetch or change files")

    for name in ("download", "latest_build", "save_manifest", "atomic_output"):
        monkeypatch.setattr(fetch, name, unexpected)

    def verify(*tables: str) -> ProcessResult:
        check = build_verify(game=2, patch=root.name, cache_dir=root.parent, tables=tables)
        return exporter_cli(*check.argv)

    def snapshot() -> dict[Path, tuple[bytes, int]]:
        return {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in root.rglob("*") if p.is_file()}

    before = snapshot()
    # Exercise both the manifest shortcut and a case-insensitive index lookup.
    for name in ("ItemClasses", "itemclasses"):
        result = verify(name)
        assert result.returncode == 0
        assert not result.stderr
        assert result.stdout == f"selected tables verified: {root} ({name!r})\n"
    for failure in (verify(), verify("ItemClasses", "Stats")):
        assert failure.returncode == 1
        assert not failure.stdout
        assert "cache incomplete" in failure.stderr
    assert snapshot() == before
    assert not calls

    bundle = root / "Bundles2" / BUNDLE
    data = bundle.read_bytes()
    write_bytes(bundle, data[:-1] + bytes([data[-1] ^ 1]))
    damaged = snapshot()
    result = verify("ItemClasses")
    assert result.returncode == 1
    assert not result.stdout
    assert snapshot() == damaged
    assert not calls


@pytest.mark.shared_cli
def test_full_verification_counts_only_the_files_checked(
    fetch_fixture: FetchFixture, exporter_cli: ExporterCli
) -> None:
    run, root, calls, _ = fetch_fixture
    assert run() == 0
    calls.clear()
    path = root / "manifest.json"
    manifest = decode_object(path.read_text())
    files = object_dict(manifest["files"])
    files["Bundles2/unused.bundle.bin"] = files["Bundles2/" + BUNDLE]
    write_text(path, json.dumps(manifest), encoding="utf-8")
    check = build_verify(game=2, patch=root.name, cache_dir=root.parent)
    result = exporter_cli(*check.argv)
    assert result.returncode == 0
    assert not calls
    assert result.stdout == f"cache complete: {root} (2 files)\n"


@pytest.mark.parametrize("action", ["download", "verify"])
@pytest.mark.shared_cli
def test_blank_table_scope_rejected_before_fetch(
    action: str, exporter_cli: ExporterCli, monkeypatch: pytest.MonkeyPatch
) -> None:
    stop = Mock(side_effect=AssertionError("unexpected dispatch"))
    monkeypatch.setattr(fetch, "fetch", stop)
    result = exporter_cli("build", action, "--table", " ")
    stop.assert_not_called()
    assert result.returncode == _USAGE_ERROR
    assert "--table" in result.stderr
    assert not result.stdout


@pytest.mark.shared_cli
def test_repair_hint_preserves_literal_flag_like_table_names(
    exporter_cli: ExporterCli, tmp_path: Path
) -> None:
    check = build_verify(game=2, patch="0.0.0", cache_dir=tmp_path, tables=("--force",))
    result = exporter_cli(*check.argv)
    assert result.returncode == 1
    assert not result.stdout
    assert shlex.split(result.stderr.splitlines()[-1])[-1] == "--table=--force"


def _local_names(
    table: TableWriter, folder: str, item: str, gem: str, *, extra: str | None = None
) -> None:
    null = 0xFEFEFEFEFEFEFEFE
    rows: list[tuple[TableValue, ...]] = [
        ("Metadata/Items/Test/Urn", 0, 1, 2, item, "Metadata/Test", 1, null),
        ("Metadata/Items/Test/Gem", 1, 1, 1, gem, "Metadata/Test", 1, null),
    ]
    if extra is not None:
        rows.extend(
            (
                ("Metadata/Items/Test/Urn2", 0, 1, 2, extra, "Metadata/Test", 8, null),
                ("Metadata/Items/Test/Gem2", 1, 1, 1, extra, "Metadata/Test", 1, null),
            )
        )
    table(folder + "BaseItemTypes", "QQ8xiiQQiQ8x297x", *rows)


@pytest.fixture
def local_discovery_source(poe2_tables: PoeTables) -> Path:
    """Synthetic DAT rows in two languages and a minimal index; no game client or CDN.

    Returns:
        The fixture value.
    """
    root, table = poe2_tables
    table(
        "ItemClasses", "QQ134x", ("Relic", "Relics"), ("UncutSkillGemStackable", "Uncut Skill Gems")
    )
    table("SkillGems", "")  # Uncut gems have no skill row.
    (root / "Data" / "Balance" / "French").mkdir()
    _local_names(table, "", "Urn Relic", "Uncut Skill Gem")
    _local_names(table, "French/", "Relique d'urne", "Gemme brute")
    for folder, description, help_text in (
        ("", "Grants a level {0} gem.", "Choose a skill."),
        ("French/", "Confère une gemme de niveau {0}.", "Choisissez une compétence."),
    ):
        table(
            folder + "ClientStrings",
            "QQ36x",
            ("SkillGemBlueText", description),
            ("ItemDescriptionUncutSkillGem", help_text),
        )
    (root / "Metadata").mkdir()
    write_text(root / "Metadata" / "Test.it", 'version 1\nextends "nothing"\n', encoding="utf-16")
    index = root / Index.PATH
    index.parent.mkdir()
    write_bytes(index, _single_table_index(0))  # Other tables resolve from the loose files.
    return root


@pytest.mark.shared_cli
@pytest.mark.parametrize(
    "case",
    [
        pytest.param(
            ("English", "Uncut Skill Gem", "Grants a level # gem.", "Choose a skill."), id="English"
        ),
        pytest.param(
            (
                "French",
                "Gemme brute",
                "Confère une gemme de niveau #.",
                "Choisissez une compétence.",
            ),
            id="French",
        ),
    ],
)
def test_uncut_gem_without_skill_effect_tables(
    local_discovery_source: Path, exporter_cli: ExporterCli, case: tuple[str, str, str, str]
) -> None:
    language, name, description, help_text = case
    options = (
        "--offline",
        "--quiet",
        "gem",
        "export",
        "--language",
        language,
        "--data-dir",
        local_discovery_source,
    )
    result = exporter_cli(*options, name)
    assert result.returncode == 0, result.stderr
    assert not result.stderr
    assert f"|name = {name}\n" in result.stdout
    assert f"|description = {description}\n|help_text = {help_text}\n" in result.stdout
    assert "|gem_level_count" not in result.stdout
    assert exporter_cli(*options, "--id", "Metadata/Items/Test/Gem") == result


@pytest.mark.shared_cli
def test_gem_export_all_requires_a_named_skill(
    local_discovery_source: Path, tmp_path: Path, exporter_cli: ExporterCli
) -> None:
    target = tmp_path / "uncut-only"
    result = exporter_cli(
        "--offline",
        "gem",
        "export",
        "--data-dir",
        local_discovery_source,
        "--all",
        "--output-dir",
        target,
    )
    assert result.returncode == 1
    assert "No named skill gems in this build" in result.stderr
    assert not target.exists()


@pytest.mark.shared_cli
@pytest.mark.parametrize(
    ("kind", "language", "expected"),
    [
        ("item", "English", "Urn Relic"),
        ("gem", "English", "Uncut Skill Gem"),
        ("item", "French", "Relique d'urne"),
        ("gem", "French", "Gemme brute"),
    ],
)
def test_local_catalogue_names(
    local_discovery_source: Path, exporter_cli: ExporterCli, kind: str, language: str, expected: str
) -> None:
    result = exporter_cli(
        "--offline", kind, "find", "--language", language, "--data-dir", local_discovery_source
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == expected + "\n"


@pytest.mark.parametrize("space", ["\u00a0", "\u202f"])
@pytest.mark.shared_cli
async def test_french_labels_and_paths_round_trip_exactly(
    local_discovery_source: Path,
    poe2_tables: PoeTables,
    exporter_cli: ExporterCli,
    tmp_path: Path,
    space: str,
) -> None:
    _, table = poe2_tables
    item, gem = f"Éclat{space}d'urne", f"E\u0301clat{space}brut"
    _local_names(table, "French/", item, gem)
    folder = tmp_path / f"Jeu{space}local"
    folder.mkdir()
    root = await asyncio.to_thread(
        local_discovery_source.rename, folder / local_discovery_source.name
    )
    for kind, name, find, draft in (
        ("item", item, item_find, item_export),
        ("gem", gem, gem_find, gem_export),
    ):
        query = find(name, data_dir=root, language="French")
        assert query.argv[-1] == name
        assert str(root) in query.argv
        assert exporter_cli(*query.argv) == (0, name + "\n", "")
        raw = exporter_cli(kind, "export", name, "--language", "French", "--data-dir", root)
        assert raw.returncode == 0
        assert name in raw.stdout
        assert exporter_cli(*draft(name, data_dir=root, language="French").argv) == raw
    inspected = await run_cli(gem_inspect(gem, data_dir=root, language="French").argv)
    assert inspected.returncode == 0
    assert not inspected.stderr
    inspected_data = decode_object(inspected.stdout)
    source = object_dict(inspected_data["source"])
    tables = object_dict(source["tables"])
    base_rows = object_list(tables["BaseItemTypes.dat64"])
    first = object_dict(base_rows[0])
    fields = object_dict(first["fields"])
    assert fields["Name"] == gem


@pytest.mark.parametrize(
    "control", ["\nnext", "\r\nnext", "\r", "\n", "\r\n", "\x1b", "\u202e", "\u200b"]
)
@pytest.mark.shared_cli
def test_malformed_local_label_never_becomes_a_result_line(
    local_discovery_source: Path,
    poe2_tables: PoeTables,
    exporter_cli: ExporterCli,
    control: str,
) -> None:
    del local_discovery_source
    root, table = poe2_tables
    bad = f"Hidden{control}"
    _local_names(table, "French/", "Relique", "Gemme", extra=bad)
    for find, visible in ((item_find, "Relique"), (gem_find, "Gemme")):
        for query in ("", visible):
            result = exporter_cli(*find(query, data_dir=root, language="French").argv)
            assert result.returncode == 1
            assert not result.stdout
            assert "Check the selected game files" in result.stderr
            assert "Hidden" not in result.stderr


@pytest.mark.parametrize("blank", [" ", "\u00a0", "\u202f", "\u034f", "\u0301\u202f\u034f"])
@pytest.mark.shared_cli
def test_disambiguating_suffixes_cannot_hide_blank_local_names(
    local_discovery_source: Path,
    poe2_tables: PoeTables,
    exporter_cli: ExporterCli,
    blank: str,
) -> None:
    del local_discovery_source
    root, table = poe2_tables
    _local_names(table, "French/", blank, blank, extra=blank)
    for find in (item_find, gem_find):
        result = exporter_cli(*find("", data_dir=root, language="French").argv)
        assert result.returncode == 1
        assert not result.stdout
        assert "blank" in result.stderr
        assert "drop level" not in result.stderr


@pytest.mark.shared_cli
def test_local_lookups_and_inspection_ignore_only_the_ambient_profile(
    local_discovery_source: Path,
    exporter_cli: ExporterCli,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    root = local_discovery_source
    profile = default_path()
    profile.parent.mkdir()
    write_bytes(profile, b"[Config\nbroken")
    monkeypatch.setenv("PYPOE2_DATA_DIR", str(tmp_path / "missing"))
    item = item_find("urne", data_dir=root, language="French")
    gem = gem_find("", data_dir=root, language="french")
    inspect = gem_inspect("Gemme brute", data_dir=root, language="French")
    by_id = gem_inspect(gem_id="Metadata/Items/Test/Gem", data_dir=root, language="French")
    assert exporter_cli(*item.argv) == (0, "Relique d'urne\n", "")
    assert exporter_cli(*gem.argv) == (0, "Gemme brute\n", "")
    report = exporter_cli(*inspect.argv)
    assert report.returncode == 0
    assert not report.stderr
    assert exporter_cli(*by_id.argv) == report
    data = decode_object(report.stdout)
    assert data["language"] == "French"
    assert data["patch"] == root.name
    source = object_dict(data["source"])
    tables = object_dict(source["tables"])
    base_rows = object_list(tables["BaseItemTypes.dat64"])
    first = object_dict(base_rows[0])
    fields = object_dict(first["fields"])
    assert fields["Name"] == "Gemme brute"
    assert (
        data["bundle_index_sha256"] == hashlib.sha256((root / Index.PATH).read_bytes()).hexdigest()
    )

    for request in (item, gem, inspect):
        rejected = exporter_cli("--config", profile, *request.argv)
        assert rejected.returncode == 1
        assert not rejected.stdout
        assert "Could not read config" in rejected.stderr
    missing_language = exporter_cli("gem", "find", "--data-dir", root)
    assert missing_language.returncode == 1
    assert "Could not read config" in missing_language.stderr
    assert profile.read_bytes() == b"[Config\nbroken"


@pytest.mark.parametrize(
    "case",
    [
        pytest.param(("English", "Urn Relic", "Uncut Skill Gem", "Grants a level # gem.")),
        pytest.param(("French", "Relique d'urne", "Gemme brute", "Confère une gemme de niveau #.")),
    ],
)
@pytest.mark.shared_cli
async def test_explicit_drafts_match_the_profile_without_cache_or_workspace(
    local_discovery_source: Path,
    exporter_cli: ExporterCli,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    case: tuple[str, str, str, str],
) -> None:
    language, item, gem, description = case
    root = local_discovery_source
    profile = default_path()
    profile.parent.mkdir()
    write_bytes(profile, b"[Config\nbroken")
    selected = tmp_path / "chosen.conf"
    write_text(selected, f"[Config]\nlanguage = {language}\n", encoding="utf-8")
    monkeypatch.setenv("PYPOE2_DATA_DIR", str(tmp_path / "wrong"))

    def snapshot() -> dict[Path, tuple[bytes, int] | None]:
        return {
            p: (p.read_bytes(), p.stat().st_mtime_ns) if p.is_file() else None
            for p in tmp_path.rglob("*")
        }

    def unexpected(*args: object, **kwargs: object) -> None:
        del args, kwargs
        pytest.fail("A local preview requested settings, network, a cache or a workspace")

    before = snapshot()
    for name, named, by_id in (
        (
            item,
            item_export(item, data_dir=root, language=language),
            item_export(item_id="Metadata/Items/Test/Urn", data_dir=root, language=language),
        ),
        (
            gem,
            gem_export(gem, data_dir=root, language=language),
            gem_export(gem_id="Metadata/Items/Test/Gem", data_dir=root, language=language),
        ),
    ):
        baseline = exporter_cli(
            *named.argv[:2], name, "--offline", "--config", selected, "--data-dir", root
        )
        assert baseline.returncode == 0, baseline.stderr
        assert name in baseline.stdout
        if name == gem:
            assert description in baseline.stdout
        with monkeypatch.context() as guard:
            for symbol in (
                "pypoe.support.settings.config.load",
                "pypoe.support.settings.config.get",
                "pypoe.cli.commands.export.TemporaryDirectory",
                "pypoe.cli.commands.gem_package.TemporaryDirectory",
                "pypoe.cli.commands.gem_package.CdnFileSystem",
                "pypoe.wiki.poe2.gems.cache.fingerprint",
                "pypoe.wiki.poe2.gems.cache.read",
                "pypoe.wiki.poe2.gems.cache.store",
            ):
                guard.setattr(symbol, unexpected)
            assert exporter_cli(*named.argv) == baseline
            assert exporter_cli(*by_id.argv) == baseline
        child = await run_cli(named.argv)
        assert child.returncode == 0, child.stderr
        assert child.stdout == baseline.stdout.replace("\n", os.linesep).encode()
        rejected = exporter_cli("--config", profile, *named.argv)
        assert rejected.returncode == 1
        assert not rejected.stdout
        assert "Could not read config" in rejected.stderr
    assert snapshot() == before


@pytest.mark.shared_cli
def test_language_override_does_not_replace_a_selected_profile(
    local_discovery_source: Path, exporter_cli: ExporterCli, tmp_path: Path
) -> None:
    root = local_discovery_source
    profile = tmp_path / "user.conf"
    saved = f'[Config]\npoe2_data_dir = "{root}"\nlanguage = French\n'
    write_text(profile, saved, encoding="utf-8")
    args = ("gem", "find", "--config", profile)
    assert exporter_cli(*args, "--language", "English") == (0, "Uncut Skill Gem\n", "")
    assert exporter_cli(*args, "--data-dir", root) == (0, "Gemme brute\n", "")
    assert profile.read_text(encoding="utf-8") == saved


@pytest.mark.shared_cli
def test_unversioned_names_are_searchable_but_inspection_needs_a_build_and_index(
    local_discovery_source: Path, exporter_cli: ExporterCli, tmp_path: Path
) -> None:
    build = local_discovery_source.name
    root = local_discovery_source.rename(tmp_path / "loose")
    assert (
        exporter_cli(*gem_find("", data_dir=root, language="English").argv).stdout
        == "Uncut Skill Gem\n"
    )
    inspect = gem_inspect("Uncut Skill Gem", data_dir=root, language="English")
    unknown = exporter_cli(*inspect.argv)
    assert unknown.returncode == 1
    assert not unknown.stdout
    assert "--patch" in unknown.stderr
    pinned = gem_inspect("Uncut Skill Gem", data_dir=root, language="English", patch=build)
    assert decode_object(exporter_cli(*pinned.argv).stdout)["patch"] == build
    (root / Index.PATH).unlink()
    missing = exporter_cli(*pinned.argv)
    assert missing.returncode == 1
    assert not missing.stdout
    assert "_.index.bin" in missing.stderr


@pytest.mark.shared_cli
def test_missing_item_component_bundle_cannot_replace_a_complete_draft(
    poe2_tables: PoeTables, exporter_cli: ExporterCli, tmp_path: Path
) -> None:
    root, table = poe2_tables
    # The loose base rows are readable, but the shield needs an indexed table.
    table("ItemClasses", "QQ134x", ("Relic", "Relics"), ("TowerShield", "Tower Shields"))
    null = 0xFEFEFEFEFEFEFEFE
    table(
        "BaseItemTypes",
        "QQ8xiiQQiQ8x297x",
        ("Metadata/Items/Test/Urn", 0, 1, 2, "Urn Relic", "Metadata/Test", 1, null),
        ("Metadata/Items/Test/Shield", 1, 2, 3, "Painted Tower Shield", "Metadata/Test", 5, null),
    )
    index = root / Index.PATH
    index.parent.mkdir()
    write_bytes(index, _single_table_index(fnv1a_64(b"data/balance/iteminherentskills.datc64++")))

    args = ("item", "export", "--data-dir", root, "--quiet")
    good = exporter_cli(*args, "Urn Relic")
    assert good.returncode == 0, good.stderr
    assert "Metadata/Items/Test/Urn" in good.stdout

    output = tmp_path / "items.wiki"
    write_bytes(output, b"reviewed draft")
    result = exporter_cli(*args, "Urn Relic", "Painted Tower Shield", "-o", output)
    assert result.returncode == 1
    assert not result.stdout
    assert BUNDLE in result.stderr
    assert "ItemInherentSkills.datc64" in result.stderr
    assert "Painted Tower Shield" in result.stderr
    assert output.read_bytes() == b"reviewed draft"


@pytest.mark.parametrize("destination", ["stdout", "json", "parquet"])
@pytest.mark.shared_cli
def test_bulk_export_stops_before_publishing_a_partial_table_set(
    partial_table_cache: tuple[Path, list[str]],
    exporter_cli: ExporterCli,
    tmp_path: Path,
    destination: str,
) -> None:
    root, calls = partial_table_cache
    output = tmp_path / "output"
    candidate = tmp_path / "candidate"
    options = ()
    if destination == "parquet":
        pytest.importorskip("pyarrow.parquet")
        output.mkdir()
        write_bytes(output / "ItemClasses.parquet", b"previous export")
        options = ("--format", "parquet", "--output-dir", candidate)
    elif destination == "json":
        write_bytes(output, b"previous export")
        options = ("-o", candidate)

    partial = exporter_cli("table", "export", "--data-dir", root, "--quiet", "--all", *options)
    assert partial.returncode == 1
    assert not partial.stdout
    assert not candidate.exists()
    assert STAT_BUNDLE in partial.stderr
    assert "Stats.datc64" in partial.stderr
    assert "--all" in partial.stderr
    assert "by name" in partial.stderr
    assert not calls
    if destination == "parquet":
        assert {file.name: file.read_bytes() for file in output.iterdir()} == {
            "ItemClasses.parquet": b"previous export"
        }
    elif destination == "json":
        assert output.read_bytes() == b"previous export"


@pytest.mark.parametrize("case", ["relocated", "localized"])
@pytest.mark.shared_cli
def test_bulk_export_does_not_suggest_an_unrelated_cache_check(
    partial_table_cache: tuple[Path, list[str]], exporter_cli: ExporterCli, case: str
) -> None:
    root, calls = partial_table_cache
    options = ()
    if case == "relocated":
        root = root.rename(root.with_name("relocated"))
    else:
        options = ("--language", "French")
    result = exporter_cli("table", "export", "--all", "--data-dir", root, *options)
    assert result.returncode == 1
    assert not result.stdout
    assert "by name" in result.stderr
    assert "pypoe build download --patch" not in result.stderr
    assert not calls


@pytest.mark.shared_native
@pytest.mark.usefixtures("download_backend")
def test_bulk_export_recovers_after_checking_and_explicitly_repairing_the_cache(
    partial_table_cache: tuple[Path, list[str]], exporter_cli: ExporterCli
) -> None:
    root, calls = partial_table_cache
    args = ("table", "export", "--data-dir", root, "--quiet")
    named = exporter_cli(*args, "ItemClasses")
    assert named.returncode == 0
    assert not calls
    assert [row["filename"] for row in decode_objects(named.stdout)] == ["ItemClasses.dat"]

    partial = exporter_cli(*args, "--all")
    assert partial.returncode == 1
    assert not calls
    command = shlex.split(partial.stderr.splitlines()[-1])
    assert command == [
        "pypoe",
        "build",
        "verify",
        "--patch",
        root.name,
        "--cache-dir",
        str(root.parent),
    ]
    check = exporter_cli(*command[1:])
    assert check.returncode == 1
    assert not calls
    repair = shlex.split(check.stderr.splitlines()[-1])
    assert repair == [*command[:2], "download", *command[3:]]
    assert exporter_cli(*repair[1:]).returncode == 0
    assert calls == [STAT_BUNDLE]
    complete = exporter_cli(*args, "--all")
    assert complete.returncode == 0, complete.stderr
    assert [row["filename"] for row in decode_objects(complete.stdout)] == [
        "ItemClasses.dat",
        "Stats.dat",
    ]
    assert calls == [STAT_BUNDLE]


@pytest.fixture
def nested_cache(retry_cache: FetchFixture) -> FetchFixture:
    """Two real file records, including a prefix-compressed nested stat path.

    Returns:
        The fixture value.
    """
    _, _, _, downloads = retry_cache
    # Pinned MurmurHash64A vectors (non-default seed 0x5C0FFEE0C1), independent of the reader.
    root, folder = 0xBAC99EF162780CC6, 0xD925FA9F0FD82B23
    table_hash, stat_hash = 0x1E5DE36343C08D09, 0xE3AE185AA65F70F1
    # Enter the prefix dictionary, store prefix 1, then reference it for the file.
    paths = (
        struct.pack("<II", 0, 1)
        + b"data/statdescriptions/specific_skill_stat_descriptions/example/\0"
        + struct.pack("<II", 0, 1)
        + b"statset_0.csd\0"
    )
    text = b"translation"
    downloads[STAT_BUNDLE] = _bundle(text)
    downloads["_.index.bin"] = _bundle(
        struct.pack("<II4sI", 2, 4, b"test", len(RAW_DAT))
        + struct.pack("<I5sI", 5, b"stats", len(text))
        + struct.pack("<IQIII", 2, table_hash, 0, 0, len(RAW_DAT))
        + struct.pack("<QIII", stat_hash, 1, 0, len(text))
        + struct.pack("<IQIII", 2, root, 0, 0, 0)
        + struct.pack("<QIII", folder, 0, len(paths), 0)
        + _bundle(paths)
    )
    return retry_cache


@pytest.mark.shared_native
@pytest.mark.usefixtures("download_backend")
def test_full_cache_verifies_nested_stat_descriptions(nested_cache: FetchFixture) -> None:
    run, root, calls, _ = nested_cache
    assert run() == 0
    assert calls == ["_.index.bin", STAT_BUNDLE, BUNDLE]
    # A loose copy must not mask a missing or outdated indexed file.
    loose = root / STAT_FILE
    loose.parent.mkdir(parents=True)
    write_bytes(loose, b"stale")
    fs = FileSystem(str(root))
    assert fs.get_file(TABLE) == RAW_DAT
    assert fs.get_file(STAT_FILE) == b"translation"
    calls.clear()
    assert run(verify=True) == 0
    (root / "Bundles2" / STAT_BUNDLE).unlink()
    with pytest.raises(OSError, match=r"Bundle .*stats\.bundle\.bin.* is missing"):
        pytest.fail(str(FileSystem(str(root)).get_file(STAT_FILE)))
    assert cache_manifest.download_needed(root)
    assert run(verify=True) == 1
    assert calls == []
    assert run() == 0
    assert calls == [STAT_BUNDLE]
    assert not cache_manifest.download_needed(root)


@pytest.mark.shared_native
def test_pinned_index_rejects_mislabeled_build_and_changed_index(
    native: Native | None,
    fetch_fixture: FetchFixture,
) -> None:
    run, root, _, _ = fetch_fixture
    assert run() == 0
    patch = PatchVersion("0.0.0")
    assert cache_manifest.pinned_index_sha256(root, patch) == cache_manifest.sha256(
        root / Index.PATH
    )
    with pytest.raises(ValueError, match="Requested build"):
        pytest.fail(str(cache_manifest.pinned_index_sha256(root, PatchVersion("0.0.1"))))
    if native is not None:
        assert native("cache.pin", str(root), "0.0.0") == cache_manifest.sha256(root / Index.PATH)
        assert "Requested build" in native.reject("cache.pin", str(root), "0.0.1")
    write_bytes(root / Index.PATH, b"not the pinned index")
    with pytest.raises(ValueError, match="does not match"):
        pytest.fail(str(cache_manifest.pinned_index_sha256(root, patch)))
    if native is not None:
        assert "does not match" in native.reject("cache.pin", str(root), "0.0.0")


@pytest.mark.parametrize("with_manifest", [True, False])
@pytest.mark.shared_native
@pytest.mark.usefixtures("download_backend")
def test_pinned_export_rejects_mixed_archive_and_loose_index(
    fetch_fixture: FetchFixture,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    *,
    with_manifest: bool,
) -> None:
    run, root, calls, _ = fetch_fixture
    assert run() == 0
    calls.clear()
    if not with_manifest:
        (root / "manifest.json").unlink()
    write_bytes(root / "Content.ggpk", b"not the verified loose cache")
    folder = tmp_path / "catalog"
    draft = bulk_export(
        "data",
        game=2,
        patch="0.0.0",
        language="French",
        data_dir=root,
        output_dir=folder,
        format="lua",
    )
    assert main_cli(draft.argv) == 1
    error = capsys.readouterr().err
    assert "Content.ggpk" in error
    assert Index.PATH in error
    assert not calls
    assert not folder.exists()


@pytest.mark.shared_native
def test_explicit_schema_cannot_override_a_versioned_loose_folder(
    native: Native | None, tmp_path: Path
) -> None:
    root = tmp_path / "1.2.3"
    assert cache_manifest.poe2_build(root) == PatchVersion("1.2.3")
    with pytest.raises(ValueError, match=r"Requested build 1.2.4, folder identifies 1.2.3"):
        pytest.fail(str(cache_manifest.poe2_build(root, PatchVersion("1.2.4"))))
    if native is not None:
        assert native("cache.patch", str(root), None) == "1.2.3"
        assert "Requested build 1.2.4, folder identifies 1.2.3" in native.reject(
            "cache.patch", str(root), "1.2.4"
        )


def _catalog_report_paths(output: Path) -> tuple[Path, Path]:
    [report] = output.glob("0.0.0/*/report.json")
    tables = decode_object((report.parent / "tables.json").read_text())
    classes = object_dict(tables["ItemClasses"])
    assert classes["count"] == 0
    assert classes["status"] == "ready"
    bases = object_dict(tables["BaseItemTypes"])
    assert bases["status"] == "absent"
    [path] = (report.parent / "data").glob("*.lua")
    plan = [decode_object(row) for row in (report.parent / "plan.jsonl").read_text().splitlines()]
    assert [r["title"] for r in plan][-2:] == [
        "Module:PyPoE/data/" + path.stem,
        "Module:PyPoE/catalog",
    ]
    report_data = decode_object(report.read_text())
    report_sources = object_dict(report_data["sources"])
    report_data_source = object_dict(report_sources["data"])
    assert report_data_source["tables"] == 1
    return report, path


@pytest.mark.shared_native
@pytest.mark.usefixtures("download_backend")
def test_release_catalog_from_a_real_cache_and_saved_wiki(
    fetch_fixture: FetchFixture, tmp_path: Path
) -> None:
    run, root, calls, _ = fetch_fixture
    assert run() == 0
    calls.clear()
    import gzip

    from pypoe.wiki.sites import POE2

    saved = tmp_path / "pages.jsonl.gz"
    write_bytes(
        saved,
        gzip.compress(
            json.dumps(
                {
                    "title": "Other",
                    "page_id": 1,
                    "revision": 1,
                    "text": "Text",
                    "server_time": "now",
                }
            ).encode()
        ),
    )
    write_text(
        tmp_path / "report.json",
        json.dumps(
            {
                "wiki": POE2.api,
                "source": "live",
                "pages": 1,
                "snapshot_sha256": hashlib.sha256(saved.read_bytes()).hexdigest(),
                "complete_namespaces": [0, 828],
            }
        ),
    )
    output = tmp_path / "release"
    assert (
        main_cli(
            [
                "wiki",
                "compare",
                "--patch",
                "0.0.0",
                "--data-dir",
                str(root),
                "--wiki-snapshot",
                str(saved),
                "--topic",
                "data",
                "--create",
                "--state-dir",
                str(output),
            ]
        )
        == 0
    )
    report, path = _catalog_report_paths(output)
    assert calls == []
    draft = bulk_export(
        "data",
        game=2,
        patch="0.0.0",
        language="French",
        data_dir=root,
        output_dir=tmp_path / "catalog",
        format="lua",
    )
    assert main_cli(draft.argv) == 0
    for name in ("catalog.lua", "tables.json", f"data/{path.name}"):
        assert (draft.directory / name).read_bytes() == (report.parent / name).read_bytes()
    assert main_cli(draft.argv) != 0
    (root / "Bundles2" / BUNDLE).unlink()
    args = (*draft.argv[:-1], str(tmp_path / "incomplete"))
    assert main_cli(args) == 1
    incomplete = decode_object((tmp_path / "incomplete" / "tables.json").read_bytes())
    incomplete_classes = object_dict(incomplete["ItemClasses"])
    assert incomplete_classes["status"] == "error"
    assert "missing" in str(incomplete_classes["reason"])
    assert calls == []


@pytest.mark.parametrize("interrupt", [False, True])
@pytest.mark.shared_native
@pytest.mark.usefixtures("download_backend")
def test_interrupted_download_resumes_only_verified_files(
    nested_cache: FetchFixture,
    monkeypatch: pytest.MonkeyPatch,
    *,
    interrupt: bool,
) -> None:
    run, root, calls, _ = nested_cache
    download = cast(
        "Callable[[str, Path], None]",
        attr(fetch, "_download_to"),
    )

    def stop_after_first(url: str, destination: Path) -> None:
        if url.endswith("/" + BUNDLE):
            if interrupt:
                raise KeyboardInterrupt
            write_bytes(destination, _bundle(b"short"))
        else:
            download(url, destination)

    monkeypatch.setattr(fetch, "_download_to", stop_after_first)
    assert run() == (130 if interrupt else 1)
    manifest = decode_object((root / "manifest.json").read_text())
    files = object_dict(manifest["files"])
    assert set(files) == {Index.PATH, "Bundles2/" + STAT_BUNDLE}
    assert cache_manifest.download_needed(root)
    assert not manifest["tables"]
    assert not (root / "Bundles2" / BUNDLE).exists()
    assert not list(root.rglob("*.part"))
    assert run(verify=True) == 1

    monkeypatch.setattr(fetch, "_download_to", download)
    calls.clear()
    assert run() == 0
    assert calls == [BUNDLE]
    assert run(verify=True) == 0
    assert not cache_manifest.download_needed(root)


@pytest.mark.parametrize("damaged", ["_.index.bin", BUNDLE])
@pytest.mark.shared_native
@pytest.mark.usefixtures("download_backend")
def test_failed_force_keeps_the_last_verified_file(retry_cache: FetchFixture, damaged: str) -> None:
    run, root, _, downloads = retry_cache
    assert run() == 0
    manifest = (root / "manifest.json").read_bytes()
    downloads[damaged] = _bundle(b"short")
    assert run("--force") == 1
    assert (root / "manifest.json").read_bytes() == manifest
    assert not list(root.rglob("*.part"))
    assert run(verify=True) == 0
    assert FileSystem(str(root)).get_file(TABLE) == RAW_DAT


@pytest.mark.shared_native
def test_manifest_drops_stale_tables_for_a_replaced_index(
    native: Native | None, tmp_path: Path
) -> None:
    path = tmp_path / "manifest.json"
    build = PatchVersion("1.2.3")
    first = cache_manifest.FileDigest(12, "0" * 64)
    second = cache_manifest.FileDigest(14, "1" * 64)
    assert (
        cache_manifest.save_manifest(
            path, cache_manifest.CacheManifest(build, {Index.PATH: first}, {"a": BUNDLE})
        )
        is not None
    )
    new = cache_manifest.CacheManifest(build, {Index.PATH: second}, {"b": BUNDLE})
    assert cache_manifest.save_manifest(path, new) == new
    assert cache_manifest.load_manifest(path) == new
    if native is not None:
        assert native(
            "cache.replace", "1.2.3", Index.PATH, first, second, {"a": BUNDLE}, {"b": BUNDLE}
        ) == ["1.2.3", {Index.PATH: {"size": 14, "sha256": "1" * 64}}, {"b": BUNDLE}]


@pytest.mark.parametrize(
    "name",
    [
        "../bad.bundle.bin",
        "data//name.bundle.bin",
        "/root.bundle.bin",
        "not-a-bundle",
        "D:/bad.bundle.bin",
    ],
)
@pytest.mark.shared_native
def test_bundle_filenames_must_stay_inside_the_cache(native: Native | None, name: str) -> None:
    with pytest.raises(ValueError, match="Invalid bundle path"):
        pytest.fail(str(cache_manifest.bundle_path(name)))
    if native is not None:
        assert "Invalid bundle path" in native.reject("cache.bundle", name)


@pytest.mark.shared_native
@pytest.mark.usefixtures("download_backend")
def test_fetch_uses_one_atomic_layer_for_each_cache_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    index = _single_table_index(0xA6871C8FFA4A0449)
    downloads = {"_.index.bin": index, BUNDLE: _bundle(RAW_DAT)}

    def urlopen(url: str, timeout: int) -> io.BytesIO:
        assert timeout == _DOWNLOAD_TIMEOUT
        return io.BytesIO(downloads[url.rsplit("/", 1)[-1]])

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    original = atomic_output
    targets: list[Path] = []

    @contextmanager
    def counted(target: Path) -> Generator[Path]:
        targets.append(target)
        with original(target) as temporary:
            yield temporary

    monkeypatch.setattr(fetch, "atomic_output", counted)
    result = main_cli(
        [
            "build",
            "download",
            "--patch",
            "0.0.0",
            "--cache-dir",
            str(tmp_path),
            "--table",
            "ItemClasses",
        ]
    )
    assert result == 0
    assert [path.name for path in targets] == ["_.index.bin", BUNDLE]
    assert not list(tmp_path.rglob("*.part"))


@pytest.mark.shared_native
def test_download_failure_leaves_no_partial_file_and_wraps_errors(
    native: Native | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class ShortResponse:
        length: int | None = 10
        sent: bool

        def __init__(self) -> None:
            self.sent = False

        def __enter__(self) -> Self:
            return self

        def __exit__(self, *exc: object) -> bool:
            del exc
            return False

        def read(self, size: int) -> bytes:
            del size
            if self.sent:
                return b""
            self.sent = True
            return b"short"

    def short_urlopen(*args: object, **kwargs: object) -> ShortResponse:
        del args, kwargs
        return ShortResponse()

    monkeypatch.setattr(urllib.request, "urlopen", short_urlopen)
    destination = tmp_path / "short.bundle.bin"
    with pytest.raises(RuntimeError, match="Incomplete download"):
        fetch.download("https://example.org/Bundles2/short.bundle.bin", destination)
    assert not destination.exists()
    assert not list(tmp_path.glob("*.part"))

    class ResetResponse(ShortResponse):
        length: int | None = None

        @override
        def read(self, size: int) -> bytes:
            del size
            raise ConnectionResetError("connection reset")

    def reset_urlopen(*args: object, **kwargs: object) -> ResetResponse:
        del args, kwargs
        return ResetResponse()

    monkeypatch.setattr(urllib.request, "urlopen", reset_urlopen)
    write_bytes(destination, b"old complete file")
    with pytest.raises(RuntimeError, match=r"Could not download .*connection reset"):
        fetch.download("https://example.org/Bundles2/short.bundle.bin", destination)
    assert destination.read_bytes() == b"old complete file"
    assert not list(tmp_path.glob("*.part"))
    if native is not None:
        for size, reply, failure, reason in (
            (10, b"short", "", "Incomplete download"),
            (None, b"", "connection reset", "connection reset"),
        ):
            target = tmp_path / "broken.bundle.bin"
            if failure:
                write_bytes(target, b"old complete file")
            assert reason in native.reject("cache.download", str(target), size, reply, failure)
            assert target.read_bytes() == b"old complete file" if failure else not target.exists()
            assert not list(tmp_path.glob("*.part"))


@pytest.mark.shared_native
def test_download_needed_checks_table_bundles_and_rejects_malformed_manifest_entries(
    native: Native | None,
    tmp_path: Path,
) -> None:
    cache = tmp_path / "0.0.0"
    index = cache / Index.PATH
    index.parent.mkdir(parents=True)
    write_bytes(index, b"index")
    other = cache / "Bundles2" / "other.bundle.bin"
    write_bytes(other, b"other")
    files = {
        Index.PATH: cache_manifest.FileDigest.from_file(index),
        "Bundles2/other.bundle.bin": cache_manifest.FileDigest.from_file(other),
    }
    manifest_path = cache / "manifest.json"

    assert (
        cache_manifest.save_manifest(
            manifest_path,
            cache_manifest.CacheManifest(
                PatchVersion("0.0.0"), files, {"Data/ItemClasses.datc64": "missing.bundle.bin"}
            ),
        )
        is not None
    )
    assert cache_manifest.download_needed(cache)
    if native is not None:
        assert native("cache.needed", str(cache)) is True

    save = cache_manifest.save_manifest(
        manifest_path,
        cache_manifest.CacheManifest(
            PatchVersion("0.0.0"), files, {"Data/ItemClasses.datc64": "other.bundle.bin"}
        ),
    )
    assert not cache_manifest.download_needed(cache)
    if native is not None:
        assert native("cache.needed", str(cache)) is False
    write_bytes(index, b"idx")
    assert cache_manifest.download_needed(cache)
    if native is not None:
        assert native("cache.needed", str(cache)) is True
    write_bytes(index, b"index")
    complete = manifest_path.read_bytes()
    write_bytes(manifest_path, b'{"partial": true,' + complete[1:])
    assert cache_manifest.download_needed(cache)
    if native is not None:
        assert native("cache.needed", str(cache)) is True
    write_bytes(manifest_path, complete)

    malformed = cache_manifest.CacheManifest(
        PatchVersion("0.0.0"), files, {"Data/ItemClasses.datc64": "../bad.bundle.bin"}
    )
    assert not cache_manifest.cache_is_valid(malformed, cache, ["Data/ItemClasses.datc64"])
    assert (
        cache_manifest.save_manifest(
            manifest_path,
            cache_manifest.CacheManifest(
                PatchVersion("0.0.0"),
                {**save.files, "../escape": files[Index.PATH]},
                save.tables,
            ),
        )
        is not None
    )
    assert cache_manifest.download_needed(cache)
    if native is not None:
        assert native("cache.needed", str(cache)) is True


@pytest.mark.shared_native
def test_download_supports_indexed_names_with_spaces(
    native: Native | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from io import BytesIO

    def read(url: str, timeout: int) -> BytesIO:
        del timeout
        assert url == "https://example.org/Bundles2/folders/traditional%20chinese.bundle.bin"
        return BytesIO(b"payload")

    monkeypatch.setattr(urllib.request, "urlopen", read)
    name = cache_manifest.bundle_path("folders/traditional chinese.bundle.bin")
    fetch.download(f"https://example.org/Bundles2/{name}", tmp_path / name)
    assert (tmp_path / name).read_bytes() == b"payload"
    if native is not None:
        assert (
            native("cache.url", "https://example.org/Bundles2/" + name)
            == "https://example.org/Bundles2/folders/traditional%20chinese.bundle.bin"
        )


@pytest.mark.shared_native
@pytest.mark.usefixtures("download_backend")
def test_latest_failure_does_not_fetch_a_pinned_build(
    exporter_cli: ExporterCli, monkeypatch: pytest.MonkeyPatch
) -> None:
    def offline(*args: object, **kwargs: object) -> None:
        del args, kwargs
        raise OSError("offline")

    def fail_fetch(*_: object) -> None:
        pytest.fail("fallback download")

    monkeypatch.setattr(urllib.request, "urlopen", offline)
    monkeypatch.setattr(fetch, "fetch", fail_fetch)
    result = exporter_cli("build", "download", "--latest")
    assert result.returncode == 1
    assert "offline" in result.stderr
    assert "--patch" in result.stderr


@pytest.mark.shared_native
def test_preview_only_verifies_local_game_files(
    native: Native | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)

    def fail_download(*_: object) -> None:
        pytest.fail("unexpected download")

    monkeypatch.setattr(fetch, "_download_to", fail_download)
    cached_patch = cast(
        "Callable[[PatchVersion], Path]",
        attr(workflow, "_cached_patch"),
    )
    with pytest.raises(ValueError, match="could not be verified"):
        pytest.fail(str(cached_patch(DEFAULT_BUILD)))
    assert not list(tmp_path.iterdir())
    if native is not None:
        assert "could not be verified" in native.reject(
            "cache.verify", str(tmp_path), DEFAULT_BUILD.value
        )


@pytest.mark.shared_cli
def test_catalogue_exclusions_are_class_specific(
    poe2_tables: PoeTables, exporter_cli: ExporterCli
) -> None:
    root, table = poe2_tables
    table("ItemClasses", "QQ134x", ("StackableCurrency", "Currency"), ("MapFragment", "Fragments"))
    rows = [
        (f"Metadata/Items/Test/{key}", kind, 1, 2, name, "Metadata/Test", 1, 0xFEFEFEFEFEFEFEFE)
        for key, kind, name in [
            ("CurrencyBreachShard", 0, "Shard"),
            ("CurrencyBreachStone", 0, "Stone"),
            ("CurrencyBreachFragment", 0, "Hidden"),
            ("ScarabsA", 1, "Hidden Fragment"),
            ("ScarabsB", 0, "Currency Scarab"),
            ("CurrencyBreachRing", 0, "Hidden Ring"),
        ]
    ]
    table("BaseItemTypes", "QQ8xiiQQiQ8x297x", *rows)
    result = exporter_cli("--offline", "item", "find", "--data-dir", root)
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == ["Currency Scarab", "Shard", "Stone"]


@pytest.mark.shared_cli
@pytest.mark.parametrize(
    "selection", [("ItemClasses",), ("itemclasses",), (TABLE,), ("ItemClasses", "ItemClasses")]
)
def test_verify_selected_indexed_tables_without_certifying_the_whole_cache(
    partial_table_cache: tuple[Path, list[str]],
    exporter_cli: ExporterCli,
    selection: tuple[str, ...],
) -> None:
    root, calls = partial_table_cache

    def verify(*names: str) -> ProcessResult:
        return exporter_cli(
            *build_verify(game=2, patch=root.name, cache_dir=root.parent, tables=names).argv
        )

    before = (root / "manifest.json").read_bytes()
    result = verify(*selection)
    assert result.returncode == 0, result.stderr
    assert result.stdout == f"selected tables verified: {root} ({selection[0]!r})\n"
    assert not result.stderr
    assert verify().returncode == 1
    assert verify("ItemClasses", "Stats").returncode == 1
    bundle = root / "Bundles2" / BUNDLE
    original = bundle.read_bytes()
    write_bytes(bundle, original[:-1] + bytes([original[-1] ^ 1]))
    assert verify(*selection).returncode == 1
    assert (root / "manifest.json").read_bytes() == before
    assert not calls


@pytest.mark.shared_cli
def test_verify_nested_descriptions_rejects_corruption_even_with_loose_files(
    nested_cache: FetchFixture, exporter_cli: ExporterCli
) -> None:
    prepare, root, calls, _ = nested_cache
    assert prepare() == 0
    calls.clear()
    check = build_verify(game=2, patch=root.name, cache_dir=root.parent)
    result = exporter_cli(*check.argv)
    assert result.returncode == 0, result.stderr
    assert result.stdout == f"cache complete: {root} (3 files)\n"
    loose = root / STAT_FILE
    loose.parent.mkdir(parents=True)
    write_bytes(loose, b"translation")
    write_bytes(root / "Bundles2" / STAT_BUNDLE, b"broken")
    failure = exporter_cli(*check.argv)
    assert failure.returncode == 1
    assert not failure.stdout
    assert "cache incomplete" in failure.stderr
    assert not calls


@pytest.fixture
def download_backend(
    request: pytest.FixtureRequest,
    monkeypatch: pytest.MonkeyPatch,
    native: Native | None,
    command_io: Command,
) -> Iterator[None]:
    """Keep actual index selection, digest checking and staging in the child."""
    if native is None:
        yield
        return
    calls: list[str] = []
    driver = native

    def serve(name: str, args: list[object], kwargs: dict[str, object]) -> object:
        del kwargs
        command_io.events.append((name, args))
        if name == "download":
            download = cast("Callable[[str,Path],None]", vars(fetch)["_download_to"])
            download(str(args[0]), Path(str(args[1])))
            return None
        if name == "latest":
            raise OSError("offline")
        if name == "names":
            return ["Crude Bow"]
        if name == "render":
            return "{{Item|Crude Bow}}\n"
        assert name in {"index", "lookup", "checked", "stage"}
        return None

    def main(args: Sequence[str]) -> int:
        calls.append(args[0])
        code, out, err = command_io.run(driver, list(args))
        _ = sys.stdout.write(out)
        _ = sys.stderr.write(err)
        if code == _USAGE_ERROR:
            raise SystemExit(code)
        return code

    command_io.options["download"] = True
    command_io.intercept = {"build", "start"}
    command_io.service = serve
    monkeypatch.setattr(request.module, "main_cli", main)
    yield
    assert calls or command_io.events, "No download or verification request"
