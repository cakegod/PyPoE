import asyncio
import hashlib
import json
import os
import shlex
import struct
from typing import TYPE_CHECKING
lazy from pathlib import Path

import pytest

from pypoe.cli.frontend import main_cli
from pypoe.game import schemas
from pypoe.game.formats.dat import DAT_FILE_MAGIC_NUMBER
from pypoe.game.formats.table_paths import TableFile, poe2_tables
from pypoe.game.schemas.fields import Specification
from pypoe.game.source import manifest as cache_manifest
from pypoe.game.source.builds import PatchVersion
from pypoe.game.storage.bundle import Index, fnv1a_64
from pypoe.support.settings import default_path
from pypoe.tui.runner import run_cli
from pypoe.wiki.contract import (
    bulk_export,
    gem_export,
    gem_find,
    gem_inspect,
    item_export,
    item_find,
)
from tests.conftest import write_bytes, write_text

from . import bundle as _bundle
from ._typing import (
    ExporterCli,
    PoeTables,
    TableValue,
    TableWriter,
    decode_object,
    decode_objects,
    object_dict,
    object_list,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

TABLE = "Data/ItemClasses.datc64"  # Fallback from Data/Balance for this PoE 2 cache.
BUNDLE = "test.bundle.bin"
STAT_BUNDLE = "stats.bundle.bin"
RAW_DAT = struct.pack("<I", 0) + DAT_FILE_MAGIC_NUMBER


def test_table_discovery_reconciles_new_tables_and_missing_schema_entries(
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

    monkeypatch.setattr(index, "get_dir_record", get_dir_record)
    monkeypatch.setattr(index, "get_file_record", get_file_record)
    assert list(poe2_tables(index, ["Known.dat", "Old.dat"])) == [
        TableFile("Known.dat", "Data/Known.datc64", known=True),
        TableFile("new.dat", "Data/Balance/new.datc64", known=False),
        TableFile("Old.dat", None, known=True),
    ]


def _single_table_index(table_hash: int) -> bytes:
    return _bundle(
        struct.pack("<II4sII", 1, 4, b"test", len(RAW_DAT), 1)
        + struct.pack("<QIII", table_hash, 0, 0, len(RAW_DAT))
        + struct.pack("<IQIII", 1, 0x07E47507B4A92E53, 0, 0, 0)
        + _bundle(b"\0")
    )


def _cached_table(root: Path, index: bytes) -> Path:
    files = {Index.PATH: index, f"Bundles2/{BUNDLE}": _bundle(RAW_DAT)}
    (root / "Bundles2").mkdir(parents=True)
    for key, data in files.items():
        write_bytes(root / key, data)
    write_text(
        root / "manifest.json",
        json.dumps(
            {
                "patch": root.name,
                "files": {
                    key: {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
                    for key, data in files.items()
                },
                "tables": {TABLE: BUNDLE},
            }
        ),
    )
    return root


@pytest.fixture
def cached_build(tmp_path: Path) -> Path:
    return _cached_table(tmp_path / "0.0.0", _single_table_index(0xA6871C8FFA4A0449))


@pytest.mark.ported("source.goose")
def test_manifest_keeps_valid_entries_when_others_are_malformed(tmp_path: Path) -> None:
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


@pytest.fixture
def partial_table_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "custom cache" / "0.0.0"
    # Keep one schema table absent from the index, without probing the whole game.
    schema = schemas.load_for_poe2_patch(root.name)
    sample = Specification(2, {k: schema[k] for k in ("ItemClasses.dat", "Stats.dat", "Words.dat")})

    def load_sample(patch: object) -> Specification:
        del patch
        return sample

    monkeypatch.setattr(schemas, "load_for_poe2_patch", load_sample)
    index = _bundle(
        struct.pack("<II4sI", 2, 4, b"test", len(RAW_DAT))
        + struct.pack("<I5sI", 5, b"stats", len(RAW_DAT))
        + struct.pack("<IQIII", 2, 0xA6871C8FFA4A0449, 0, 0, len(RAW_DAT))
        + struct.pack("<QIII", fnv1a_64(b"data/stats.datc64++"), 1, 0, len(RAW_DAT))
        + struct.pack("<IQIII", 1, 0x07E47507B4A92E53, 0, 0, 0)
        + _bundle(b"\0")
    )
    return _cached_table(root, index)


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


@pytest.mark.ported("local_client.goose")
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
    assert f"|{'name':<40}= {name}\n" in result.stdout
    assert (
        f"|{'description':<40}= {description}\n|{'help_text':<40}= {help_text}\n" in result.stdout
    )
    assert "|gem_level_count" not in result.stdout
    assert exporter_cli(*options, "--id", "Metadata/Items/Test/Gem") == result


@pytest.mark.ported("local_client.goose")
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


@pytest.mark.ported("local_client.goose")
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
@pytest.mark.ported("local_client.goose")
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
@pytest.mark.ported("local_client.goose")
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
@pytest.mark.ported("local_client.goose")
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


@pytest.mark.ported("local_client.goose")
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


@pytest.mark.ported("local_client.goose")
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


@pytest.mark.ported("replay.goose")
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
    partial_table_cache: Path,
    exporter_cli: ExporterCli,
    tmp_path: Path,
    destination: str,
) -> None:
    root = partial_table_cache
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
    if destination == "parquet":
        assert {file.name: file.read_bytes() for file in output.iterdir()} == {
            "ItemClasses.parquet": b"previous export"
        }
    elif destination == "json":
        assert output.read_bytes() == b"previous export"


@pytest.mark.parametrize("case", ["relocated", "localized"])
@pytest.mark.ported("replay.goose")
def test_bulk_export_does_not_suggest_an_unrelated_cache_check(
    partial_table_cache: Path, exporter_cli: ExporterCli, case: str
) -> None:
    root = partial_table_cache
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


def test_bulk_export_suggests_checking_the_right_cache(
    partial_table_cache: Path, exporter_cli: ExporterCli
) -> None:
    root = partial_table_cache
    args = ("table", "export", "--data-dir", root, "--quiet")
    named = exporter_cli(*args, "ItemClasses")
    assert named.returncode == 0
    assert [row["filename"] for row in decode_objects(named.stdout)] == ["ItemClasses.dat"]

    partial = exporter_cli(*args, "--all")
    assert partial.returncode == 1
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


@pytest.mark.ported("source.goose")
def test_pinned_index_rejects_mislabeled_build_and_changed_index(
    cached_build: Path,
) -> None:
    root = cached_build
    patch = PatchVersion("0.0.0")
    assert cache_manifest.pinned_index_sha256(root, patch) == cache_manifest.sha256(
        root / Index.PATH
    )
    with pytest.raises(ValueError, match="Requested build"):
        pytest.fail(str(cache_manifest.pinned_index_sha256(root, PatchVersion("0.0.1"))))
    write_bytes(root / Index.PATH, b"not the pinned index")
    with pytest.raises(ValueError, match="does not match"):
        pytest.fail(str(cache_manifest.pinned_index_sha256(root, patch)))


@pytest.mark.parametrize("with_manifest", [True, False])
@pytest.mark.ported("source.goose")
def test_pinned_export_rejects_mixed_archive_and_loose_index(
    cached_build: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    *,
    with_manifest: bool,
) -> None:
    root = cached_build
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
    assert not folder.exists()


@pytest.mark.ported("source.goose")
def test_explicit_schema_cannot_override_a_versioned_loose_folder(tmp_path: Path) -> None:
    root = tmp_path / "1.2.3"
    assert cache_manifest.poe2_build(root) == PatchVersion("1.2.3")
    with pytest.raises(ValueError, match=r"Requested build 1.2.4, folder identifies 1.2.3"):
        pytest.fail(str(cache_manifest.poe2_build(root, PatchVersion("1.2.4"))))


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


def test_release_catalog_from_a_real_cache_and_saved_wiki(
    cached_build: Path, tmp_path: Path
) -> None:
    root = cached_build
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
def test_bundle_filenames_must_stay_inside_the_cache(name: str) -> None:
    with pytest.raises(ValueError, match="Invalid bundle path"):
        pytest.fail(str(cache_manifest.bundle_path(name)))


def test_download_needed_checks_table_bundles_and_rejects_malformed_manifest_entries(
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

    def save(name: str) -> None:
        write_text(
            manifest_path,
            json.dumps(
                {
                    "patch": cache.name,
                    "files": {k: {"size": v.size, "sha256": v.sha256} for k, v in files.items()},
                    "tables": {TABLE: name},
                }
            ),
        )

    save("missing.bundle.bin")
    assert cache_manifest.download_needed(cache)
    save("other.bundle.bin")
    assert not cache_manifest.download_needed(cache)
    write_bytes(index, b"idx")
    assert cache_manifest.download_needed(cache)
    write_bytes(index, b"index")
    complete = manifest_path.read_bytes()
    write_bytes(manifest_path, b'{"partial": true,' + complete[1:])
    assert cache_manifest.download_needed(cache)
    write_bytes(manifest_path, complete)

    save("../bad.bundle.bin")
    assert cache_manifest.download_needed(cache)
    files["../escape"] = files[Index.PATH]
    save("other.bundle.bin")
    assert cache_manifest.download_needed(cache)


@pytest.mark.ported("local_client.goose")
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
