"""Exercise offline commands with real table layouts and tiny client records."""

import json
import sys
from collections.abc import Callable, Iterator, Mapping
from dataclasses import asdict, dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Protocol, cast

import pytest

from pypoe.export import context as export_context
from pypoe.game.formats.dat import Table
from pypoe.game.formats.identity import Language
from pypoe.game.source import manifest
from pypoe.game.source.builds import PatchVersion
from pypoe.wiki.api import Snapshot
from pypoe.wiki.contract import bulk_export, release_preview
from pypoe.wiki.poe2.article import ArticleTemplate
from tests.conftest import CliResult

from ._access import set_attribute
from ._checks import expect_result
from ._io import write_text as _write_text

BUILD = "1.0.0.2.8"


def _draft_files(result: dict[str, str] | str) -> dict[str, str]:
    assert isinstance(result, dict), result
    return result


class _TableReader(Protocol):
    read_options: dict[str, object]

    def add(self, name: str, *rows: Mapping[str, object]) -> Table: ...
    def __getitem__(self, name: str) -> Table: ...
    def __setitem__(self, name: str, value: object) -> None: ...
    def __delitem__(self, name: str) -> None: ...


def _digest(_root: object, _patch: object) -> str:
    return "1" * 64


@pytest.fixture
def tables(
    tmp_path: Path,
    dat_tables: Callable[[object], _TableReader],
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[_TableReader]:
    original_context = export_context.DataContext
    original_digest = manifest.pinned_index_sha256
    client = export_context.DataContext(str(tmp_path), Language("English"), BUILD)
    client.quantifiers = {}
    tables_reader = dat_tables(client.specification)
    tables_reader.read_options = {}
    set_attribute(client, "rr", tables_reader)

    def context(
        root: str, language: str, patch: PatchVersion, *, game: int = 2
    ) -> export_context.DataContext:
        del game
        assert Path(root) == tmp_path
        assert language == "English"
        assert patch.value == BUILD
        return client

    monkeypatch.setattr(export_context, "DataContext", context)
    monkeypatch.setattr(manifest, "pinned_index_sha256", _digest)
    yield tables_reader
    # Parser modules bind DataContext on first import while this patch is active.
    for module in tuple(sys.modules.values()):
        if getattr(module, "DataContext", None) is context:
            vars(module)["DataContext"] = original_context
        if getattr(module, "pinned_index_sha256", None) is _digest:
            vars(module)["pinned_index_sha256"] = original_digest


@pytest.fixture
def drafts(
    tmp_path: Path, exporter_cli: Callable[..., CliResult]
) -> Callable[..., dict[str, str] | str]:
    def run(topic: str, *, success: bool = True) -> dict[str, str] | str:
        job = bulk_export(
            topic,
            game=2,
            data_dir=tmp_path,
            language="English",
            patch=BUILD,
            output_dir=tmp_path / ("drafts" if success else "incomplete"),
        )
        result = exporter_cli(*job.argv)
        if success:
            assert result.returncode == 0, result.stderr
            return {p.name: p.read_text(encoding="utf-8") for p in job.directory.iterdir()}
        assert result.returncode
        assert not job.directory.exists()
        return result.stderr

    return run


@pytest.fixture
def preview(tmp_path: Path, exporter_cli: Callable[..., CliResult]) -> Callable[..., Path]:
    def run(topic: str, *pages: Snapshot, modules: tuple[str, ...] = ()) -> Path:
        snapshot = tmp_path / "saved pages.jsonl"
        _write_text(snapshot, "".join(json.dumps(asdict(p)) + "\n" for p in pages))
        job = release_preview(
            topic,
            patch=BUILD,
            data_dir=tmp_path,
            state_dir=tmp_path,
            snapshot=snapshot,
            modules=modules,
        )
        result = exporter_cli(*job.argv)
        assert result.returncode == 0, result.stderr
        assert json.loads(job.report.read_bytes())["completed"]
        return job.directory

    return run


def test_module_export_matches_offline_preview(
    tables: _TableReader,
    preview: Callable[..., Path],
    exporter_cli: Callable[..., CliResult],
    tmp_path: Path,
) -> None:
    from pypoe.wiki.release.review import Review

    tables["GemTags.dat64"] = tables.add("GemTags.datc64", {"Id": "ice", "Name": "Cold"})
    target = tmp_path / "modules"
    command = bulk_export(
        "module",
        game=2,
        patch=BUILD,
        language="English",
        data_dir=tmp_path,
        output_dir=target,
        format="lua",
        module="gemtags",
    )
    assert exporter_cli(*command.argv).returncode == 0
    [draft] = target.glob("*.lua")
    text = draft.read_text().strip()
    assert "ice = {" in text
    assert "tag = 'Cold'" in text
    page = Snapshot("Module:Game/gem tags", 3, 10, text, "now", 828, "Scribunto")
    for model, before, state in (
        ("Scribunto", text, "current"),
        ("Scribunto", text.replace("Cold", "Ice"), "review"),
        ("wikitext", text, "review"),
    ):
        directory = preview(
            "module",
            Snapshot(page.title, 3, 10, before, "now", page.namespace, model),
            modules=("gemtags",),
        )
        report = Review.read(directory)
        assert report.report["modules"] == ["gemtags"]
        assert cast("dict[str, object]", report.report["counts"])["modules"] == {state: 1}
        assert not report.changes
        if before != text:
            [saved] = (directory / "modules").glob("*.lua")
            assert saved.read_text() == text
            [decision] = report.problems
            assert "-\t\ttag = 'Ice'," in decision.detail()
            assert "+\t\ttag = 'Cold'," in decision.detail()
        else:
            assert not (directory / "modules").exists()
    bad = (*command.argv[:-2], str(tmp_path / "missing drafts"), "minimap")
    missing = exporter_cli(*bad)
    assert missing.returncode != 0
    assert "MinimapIcons" in missing.stderr


@dataclass(frozen=True, slots=True)
class PassiveExportData:
    tables: _TableReader
    drafts: Callable[..., dict[str, str] | str]
    preview: Callable[..., Path]
    tmp_path: Path


@pytest.fixture
def passive_export_data(
    tables: _TableReader,
    drafts: Callable[..., dict[str, str] | str],
    preview: Callable[..., Path],
    tmp_path: Path,
) -> PassiveExportData:
    return PassiveExportData(tables, drafts, preview, tmp_path)


def test_passive_export_and_preview_cover_regular_and_alternate_trees(
    passive_export_data: PassiveExportData,
    exporter_cli: Callable[..., CliResult],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from pypoe.wiki.poe2.passives import PassiveSkillParser

    tables = passive_export_data.tables
    drafts = passive_export_data.drafts
    preview = passive_export_data.preview
    tmp_path = passive_export_data.tmp_path
    monkeypatch.setattr(
        PassiveSkillParser, "_skill_trees", {"Atlas": {1: SimpleNamespace(connections=[])}}
    )
    folder = tmp_path / "Data" / "StatDescriptions"
    folder.mkdir(parents=True)
    for name, stat in (
        ("atlas", "maps"),
        ("atlas_variant", "water"),
        ("passive_skill", "resistance"),
    ):
        _write_text(
            folder / f"{name}_stat_descriptions.csd",
            f'description\n 1 {stat}\n 1\n # "{{0}} {stat}"\n',
            encoding="utf-16",
        )
    tables["PassiveSkillTrees.dat64"] = []
    tables["PassiveSkills.dat"] = tables.add(
        "PassiveSkills.datc64",
        {
            "Id": "Red",
            "Name": "Water",
            "Icon_DDSFile": "Water.dds",
            "Stats": [{"Id": "water"}],
            "Stat1Value": 8,
            "SkillPointsGranted": 0,
            "WeaponPointsGranted": 0,
            "SkillType": 1,
            "PassiveSkillGraphId": 1,
            "PassiveSkillBuffs": [],
        },
    )
    tables["AlternatePassiveSkills.dat"] = tables.add(
        "AlternatePassiveSkills.datc64",
        {
            "Id": "abyss",
            "Name": "Resilient",
            "DDSIcon": "A.dds",
            "Stats": [{"Id": "resistance"}],
            "Stat1Min": 2,
            "RandomMin": 0,
            "RandomMax": 1,
            "Stat1Max": 2,
            "PassiveType": [],
        },
    )
    files = _draft_files(drafts("passive"))
    regular = files["passive_skill_Red.txt"]
    alternate = files["passive_skill_abyss.txt"]
    assert "8 water" in regular
    assert "2 resistance" in alternate
    stats = ArticleTemplate.read(alternate, "Passive skill").fields
    assert (stats["random_stats_min"], stats["random_stats_max"]) == ("0", "1")
    args = ("passive", "export", "--data-dir", tmp_path, "--patch", BUILD, "--language", "English")
    assert exporter_cli(*args, "--alternate", "--id", "abyss").stdout.strip() == alternate.strip()
    expected = regular.rstrip() + "\nHistory."
    folder = preview(
        "passive",
        Snapshot("Passive Skill:Red", 1, 21, expected.replace("8 water", "5 water"), "now", 10002),
        Snapshot("Passive Skill:abyss", 2, 22, alternate, "now", 10002),
    )
    assert json.loads((folder / "plan.jsonl").read_bytes())["after"] == expected
    assert json.loads((folder / "report.json").read_bytes())["counts"]["passives"] == {
        "update": 1,
        "current": 1,
    }
    del tables["AlternatePassiveSkills.datc64"]
    assert "AlternatePassiveSkills" in drafts("passive", success=False)


def test_area_exports_keep_the_area_pin_and_ignore_quest_text(
    tables: _TableReader,
    drafts: Callable[..., dict[str, str] | str],
    preview: Callable[..., Path],
    exporter_cli: Callable[..., CliResult],
    tmp_path: Path,
) -> None:
    boss: dict[str, object] = {"Id": "Boss"}
    common: dict[str, object] = {
        "Name": "Gates",
        "Act": 2,
        "AreaLevel": 20,
        "MaxLevel": 100,
        "Connections": [],
    }
    tables["WorldAreas.dat"] = tables.add(
        "WorldAreas.datc64",
        common | {"Id": "East", "Bosses_MonsterVarietiesKeys": [boss, boss]},
        common | {"Id": "West"},
        common | {"Id": "Old", "RequiredFlags": [{"Id": "NEVER_SET"}]},
    )
    east, west, _ = tables["WorldAreas.dat"].table_data
    tables["MapPins.datc64"] = [
        {"WorldAreasKeys": [], "WorldArea": east, "FlavourText": "A quest"},
        {"WorldAreasKeys": [east, west], "FlavourText": "An area"},
    ]
    tables["EndgameMaps.datc64"] = [{"WorldArea": west, "FlavourText": "Contradiction"}]
    result = exporter_cli(
        "area",
        "export",
        "--id",
        "East",
        "--id",
        "Old",
        "--data-dir",
        tmp_path,
        "--patch",
        BUILD,
        "--quiet",
    )
    assert result.returncode == 1
    assert not result.stdout
    assert "Old" in result.stderr
    files = _draft_files(drafts("area"))
    assert set(files) == {"area_East.txt", "area_West - review.txt"}
    text = files["area_East.txt"]
    assert text.count("Boss") == 1
    assert "An area" in text
    assert "A quest" not in text
    expected = text.rstrip() + "\nHistory."
    folder = preview(
        "area", Snapshot("Area:East", 1, 21, expected.replace("= 20", "= 19"), "now", 10012)
    )
    assert json.loads((folder / "plan.jsonl").read_bytes())["after"] == expected
    problems = (folder / "todos.jsonl").read_text()
    assert "Conflicting" in problems
    assert "disabled area" in problems
    del tables["MapPins.datc64"]
    assert "MapPins" in drafts("area", success=False)


@pytest.mark.parametrize("failure", ["build", "render"])
def test_exact_area_error_names_the_failed_operand_and_writes_nothing(
    tables: _TableReader,
    tmp_path: Path,
    exporter_cli: Callable[..., CliResult],
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
) -> None:
    from pypoe.wiki import render

    common: dict[str, object] = {"Act": 2, "MaxLevel": 100, "Connections": [], "AreaLevel": 20}
    expect_result(
        tables.add(
            "WorldAreas.datc64",
            common | {"Id": "East", "Name": "East Gate"},
            common
            | {
                "Id": "West",
                "Name": "West Gate",
                "AreaLevel": None if failure == "build" else 20,
            },
        )
    )
    tables["MapPins.datc64"] = tables["EndgameMaps.datc64"] = []
    if failure == "render":
        original = render.render

        def fail(game: int, kind: str, fields: dict[str, object], fmt: str) -> str:
            if fields["id"] == "West":
                raise IndexError("Missing rendering data")
            return original(game, kind, fields, fmt)

        monkeypatch.setattr(render, "render", fail)

    target = tmp_path / "drafts"
    result = exporter_cli(
        "area",
        "export",
        "East Gate",
        "West Gate",
        "--quiet",
        "--data-dir",
        tmp_path,
        "--patch",
        BUILD,
        "--output-dir",
        target,
    )
    assert result.returncode == 1
    assert not result.stdout
    assert not target.exists()
    assert "Cannot export 'West Gate'" in result.stderr
    assert "East Gate" not in result.stderr
    assert "Traceback" not in result.stderr


def test_ascendancy_cli_matches_old_class_id_and_keeps_editor_prose(
    tables: _TableReader,
    drafts: Callable[..., dict[str, str] | str],
    preview: Callable[..., Path],
) -> None:
    expect_result(
        tables.add(
            "Ascendancy.dat",
            {"Id": "Ranger1", "Name": "Deadeye", "FlavourText": "Aim \r\ntrue."},
            {"Id": "Ranger2", "Name": "Unused", "Disabled": True},
            {"Id": "Ranger3", "Name": "Pathfinder", "FlavourText": "[DNT]"},
        )
    )
    files = _draft_files(drafts("ascendancy"))
    assert set(files) == {"ascendancy_Ranger1.txt"}
    text = files["ascendancy_Ranger1.txt"]
    assert "|name = Deadeye" in text
    assert "''Aim<br>true.''" in text
    expected = "Introduction.\n" + text.rstrip() + "\nHistory."
    page = Snapshot("Deadeye", 1, 2, expected.replace("Deadeye", "Ranger1"), "now")
    folder = preview("ascendancy", page)
    assert json.loads((folder / "plan.jsonl").read_bytes())["after"] == expected
    assert "Pathfinder" in (folder / "todos.jsonl").read_text()
    del tables["Ascendancy.dat"]
    assert "Ascendancy" in drafts("ascendancy", success=False)


def test_large_snapshot_prepares_only_exact_item_text_and_preserves_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from contextlib import ExitStack

    from pypoe.wiki.poe2.article import comparison_fields, prepared_items
    from pypoe.wiki.release.prepare import start_snapshot
    from pypoe.wiki.sites import POE2

    monkeypatch.setattr("os.cpu_count", lambda: 2)
    path = tmp_path / "pages.jsonl"
    item = "{{Item\n|name = Ring\n}}"
    invalid = "{{Item|x=1|x=2}}"
    pages = [
        Snapshot("Ring", 1, 2, item, "now"),
        Snapshot("Other", 2, 3, invalid, "now"),
        Snapshot("File:Ring.png", 3, 4, "a" * 1_000_000, "now", namespace=6),
    ]
    _write_text(path, "".join(json.dumps(asdict(page)) + "\n" for page in pages))
    with ExitStack() as stack:
        ready = start_snapshot(stack, path, POE2)
        assert ready is not None
        wiki = ready()
        assert list(wiki.pages.values()) == pages
        assert wiki.complete == frozenset()
        assert prepared_items.get() == {item: {"name": "Ring"}}
        assert comparison_fields(item)["name"] == "Ring"
        with pytest.raises(ValueError, match="Ambiguous"):
            expect_result(comparison_fields(invalid))
        assert comparison_fields(item.replace("Ring", "Other"))["name"] == "Other"
    assert prepared_items.get() is None
