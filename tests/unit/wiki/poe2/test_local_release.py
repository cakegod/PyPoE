"""Exercise offline commands with real table layouts and tiny client records."""

import json
from dataclasses import asdict
from pathlib import Path

import pytest

from PyPoE.cli.contract import bulk_export, release_preview
from PyPoE.game.formats.identity import Language
from PyPoE.game.source import manifest
from PyPoE.wiki.poe2 import parser
from PyPoE.wiki.poe2.publishing.update_api import Snapshot

BUILD = "1.0.0.2.8"


@pytest.fixture
def tables(tmp_path, dat_tables, monkeypatch):
    client = parser.DataContext(str(tmp_path), Language("English"), BUILD)
    client.quantifiers = {}
    client.rr = dat_tables(client.specification)
    client.rr.read_options = {}

    def context(root, language, patch):
        assert Path(root) == tmp_path and language == "English" and patch.value == BUILD
        return client

    monkeypatch.setattr(parser, "DataContext", context)
    monkeypatch.setattr(manifest, "pinned_index_sha256", lambda *_: "1" * 64)
    return client.rr


@pytest.fixture
def drafts(tmp_path, exporter_cli):
    def run(topic, *, success=True):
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
        assert result.returncode and not job.directory.exists()
        return result.stderr

    return run


@pytest.fixture
def preview(tmp_path, exporter_cli):
    def run(topic, *pages):
        snapshot = tmp_path / "saved pages.jsonl"
        snapshot.write_text("".join(json.dumps(asdict(p)) + "\n" for p in pages))
        job = release_preview(
            topic, patch=BUILD, data_dir=tmp_path, state_dir=tmp_path, snapshot=snapshot
        )
        result = exporter_cli(*job.argv)
        assert result.returncode == 0, result.stderr
        assert json.loads(job.report.read_bytes())["completed"]
        return job.directory

    return run


def test_passive_export_and_preview_cover_regular_and_alternate_trees(
    tables, drafts, preview, tmp_path, exporter_cli
):
    folder = tmp_path / "Data" / "StatDescriptions"
    folder.mkdir(parents=True)
    for name, stat in (
        ("atlas", "maps"),
        ("atlas_variant", "water"),
        ("passive_skill", "resistance"),
    ):
        (folder / f"{name}_stat_descriptions.csd").write_text(
            f'description\n 1 {stat}\n 1\n # "{{0}} {stat}"\n', encoding="utf-16"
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
            "RandomMax": 0,
            "Stat1Max": 2,
            "PassiveType": [],
        },
    )
    files = drafts("passive")
    regular = files["passive_skill_Red.txt"]
    alternate = files["passive_skill_abyss.txt"]
    assert "8 water" in regular and "2 resistance" in alternate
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


def test_area_exports_keep_the_area_pin_and_ignore_quest_text(tables, drafts, preview):
    boss = {"Id": "Boss"}
    common = {"Name": "Gates", "Act": 2, "AreaLevel": 20, "MaxLevel": 100, "Connections": []}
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
    files = drafts("area")
    assert set(files) == {"area_East.txt", "area_West - review.txt"}
    text = files["area_East.txt"]
    assert text.count("Boss") == 1 and "An area" in text and "A quest" not in text
    expected = text.rstrip() + "\nHistory."
    folder = preview(
        "area", Snapshot("Area:East", 1, 21, expected.replace("= 20", "= 19"), "now", 10012)
    )
    assert json.loads((folder / "plan.jsonl").read_bytes())["after"] == expected
    problems = (folder / "todos.jsonl").read_text()
    assert "Conflicting" in problems and "disabled area" in problems
    del tables["MapPins.datc64"]
    assert "MapPins" in drafts("area", success=False)


def test_ascendancy_cli_matches_old_class_id_and_keeps_editor_prose(tables, drafts, preview):
    tables.add(
        "Ascendancy.dat",
        {"Id": "Ranger1", "Name": "Deadeye", "FlavourText": "Aim \r\ntrue."},
        {"Id": "Ranger2", "Name": "Unused", "Disabled": True},
        {"Id": "Ranger3", "Name": "Pathfinder", "FlavourText": "[DNT]"},
    )
    files = drafts("ascendancy")
    assert set(files) == {"ascendancy_Ranger1.txt"}
    text = files["ascendancy_Ranger1.txt"]
    assert "|name = Deadeye" in text and "''Aim<br>true.''" in text
    expected = "Introduction.\n" + text.rstrip() + "\nHistory."
    page = Snapshot("Deadeye", 1, 2, expected.replace("Deadeye", "Ranger1"), "now")
    folder = preview("ascendancy", page)
    assert json.loads((folder / "plan.jsonl").read_bytes())["after"] == expected
    assert "Pathfinder" in (folder / "todos.jsonl").read_text()
    del tables["Ascendancy.dat"]
    assert "Ascendancy" in drafts("ascendancy", success=False)
