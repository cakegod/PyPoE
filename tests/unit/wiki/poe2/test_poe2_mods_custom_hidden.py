"""Regression test for the mod page that used a custom-hidden marker."""

import json
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Protocol, cast

import msgspec
import pytest

from pypoe.export import context as export_context
from pypoe.export.catalog import BuilderCommand
from pypoe.export.options import BuilderOptions
from pypoe.game.constants import poe2 as constants
from pypoe.game.formats import translations
from pypoe.game.formats.dat import DatCell, DatRecord, DatRecordParent, Table
from pypoe.game.formats.identity import Language
from pypoe.game.schemas.fields import TableSpec
from pypoe.game.source import manifest
from pypoe.wiki.api import Snapshot
from pypoe.wiki.contract import bulk_export, release_preview
from pypoe.wiki.inventory import build_inventory
from pypoe.wiki.poe2.article import ArticleTemplate
from pypoe.wiki.poe2.mods import ModParser
from pypoe.wiki.release.contracts import merge
lazy from pypoe.export.context import DataContext
lazy from pypoe.game.source.builds import PatchVersion
lazy from tests._native import Native
lazy from tests.conftest import CliResult

from ._access import set_attribute
from ._checks import expect_result
from ._io import write_text as _write_text

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

FIXTURE = Path(__file__).parent / "fixtures" / "mods_custom_hidden.json"


TWO = 2


class _ModTables(Protocol):
    read_options: dict[str, object]

    def add(self, name: str, *rows: Mapping[str, object]) -> Table: ...
    def update(self, mapping: Mapping[str, Table]) -> None: ...


def _load_json(data: str | bytes) -> dict[str, object]:
    parsed = msgspec.json.decode(data, type=object)
    assert isinstance(parsed, dict)
    return cast("dict[str, object]", cast("dict[object, object]", parsed))


def _record(fixture: dict[str, object]) -> DatRecord:
    columns_data = cast("list[str]", fixture["columns"])
    row_data = cast("dict[str, object]", fixture["row"])
    columns = {name: index for index, name in enumerate(columns_data)}
    parent = cast(
        "DatRecordParent",
        cast(
            "object",
            SimpleNamespace(
                file_name="Mods.datc64",
                table_columns=columns,
                specification=TableSpec(),
            ),
        ),
    )
    row = DatRecord(parent, 0)
    values = {
        **row_data,
        "Domain": getattr(constants.ModDomain, cast("str", row_data["Domain"])),
        "GenerationType": getattr(
            constants.ModGenerationType, cast("str", row_data["GenerationType"])
        ),
    }
    row.extend(cast("DatCell", values[name]) for name in columns_data)
    return row


@pytest.mark.shared_native
def test_mod_with_custom_hidden_stat_renders_hidden_text(
    native: Native | None, tmp_path: Path
) -> None:
    fixture = _load_json(FIXTURE.read_text())
    # A previous PoE 1 export must not hide the bundled PoE 2 description.
    expect_result(translations.get_custom_translation_file(sequel=1))
    descriptions = tmp_path / "Data" / "StatDescriptions"
    descriptions.mkdir(parents=True)
    _write_text(descriptions / "stat_descriptions.csd", "", encoding="utf-16")

    context = export_context.DataContext(str(tmp_path), Language("English"))
    command = BuilderCommand(ModParser, ModParser.export)
    args = BuilderOptions(format="template")
    source = command.open(str(tmp_path), args, context)
    result = command.build(source, args, [_record(fixture)])

    assert len(result) == 1
    assert result[0].title == "Modifier:SwordImplicitFireDamage1"
    fields = ArticleTemplate.read(result[0].text, "Mod").fields
    assert fields["stat1_id"] == "local_weapon_implicit_hidden_%_base_damage_is_fire"
    assert fields["stat1_min"] == fields["stat1_max"] == "100"
    assert fields["stat_text"] == (
        "100% of this Weapon's base Physical Damage Converted to Fire Damage (Hidden)"
    )
    if native is not None:
        assert native("client.mod", str(tmp_path), fixture) == result.data


@pytest.fixture
def modifier_client(
    tmp_path: Path, dat_tables: Callable[..., _ModTables]
) -> Callable[..., DataContext]:
    source = export_context.DataContext(str(tmp_path), Language("English"), "1.0.0.2.8")
    set_attribute(source, "quantifiers", {})
    folder = tmp_path / "Data" / "StatDescriptions"
    folder.mkdir(parents=True)
    for name, body in {
        "stat": 'description\n 1 local_power\n 1\n # "{0} Power"\n',
        "map_stat": 'description\n 1 map_gain\n 1\n # "{0} extra Waystones"\n',
        "endgame_map_stat": 'description\n 1 endgame_gain\n 1\n # "{0} bonus maps"\n',
    }.items():
        _write_text(folder / f"{name}_descriptions.csd", body, encoding="utf-16")

    def build(*rows: dict[str, object]) -> DataContext:
        records: list[DatRecord] = []
        for n, changes in enumerate(rows):
            fixture = _load_json(FIXTURE.read_text())
            fixture_row = cast("dict[str, object]", fixture["row"])
            fixture_columns = cast("list[str]", fixture["columns"])
            fixture_row.update(Id=f"Mod{n}", Stat1={"Id": "local_power"})
            fixture_columns.extend(key for key in changes if key not in fixture_columns)
            fixture_row.update(changes)
            fixture_row["StatsKey1"] = fixture_row["Stat1"]
            records.append(_record(fixture))
        reader = dat_tables(source.specification)
        table = reader.add("Mods.dat")
        table.table_data.extend(records)
        table.table_rows = len(records)
        reader.read_options = {}
        reader.update({"Mods.dat": table, "Mods.datc64": table})
        set_attribute(source, "rr", reader)
        return source

    return build


@pytest.mark.parametrize(
    ("table", "key"),
    [("CharacterSkillDisplayMods", "SkillGem"), ("ModGrantedSkills", "Skill")],
)
@pytest.mark.shared_native("client.build_inventory")
@pytest.mark.usefixtures("check_native_calls")
def test_granted_skills_follow_the_linked_modifier(
    modifier_client: Callable[..., DataContext], tmp_path: Path, table: str, key: str
) -> None:
    context = modifier_client({"Stat1": None, "Stat1Min": 0, "Stat1Max": 0})
    mod = context.rr["Mods.dat"].table_data[0]
    skill = {"GemEffects": [{"GrantedEffect": {"Id": "ParryPlayer"}}]}
    reader = cast("_ModTables", cast("object", context.rr))
    added = reader.add(f"{table}.dat64", {"Mod": mod, key: skill})
    assert added.table_rows == 1
    [page] = build_inventory(context, {"mods"}, tmp_path, "digest").pages["mods"]
    assert not page.hold
    fields = ArticleTemplate.read(page.text, "Mod").fields
    assert fields["granted_skill"] == "ParryPlayer"
    assert not fields.get("stat_text")
    assert "stat1_id" not in fields


@pytest.mark.shared_native("client.build_inventory")
@pytest.mark.usefixtures("check_native_calls")
def test_bad_stat_link_leaves_the_other_modifiers_reviewable(
    modifier_client: Callable[..., DataContext], tmp_path: Path
) -> None:
    context = modifier_client(
        {"Name": "<<ExpedRuneFire>><rgb(1,2,3)>{Fire Rune}\r\n<font:'fontin'>{<italic>{Effect}}"},
        {"Stat1": 999_999},
        {"Stat1": {"Id": "untranslated"}},
    )
    inventory = build_inventory(context, {"mods"}, tmp_path, "digest")
    [(_, label, problem)] = inventory.failures
    assert "1..1" in label
    assert "unavailable Stats row 999999" in problem
    first, last = inventory.pages["mods"]
    fields = ArticleTemplate.read(first.text, "Mod").fields
    assert fields["name"] == "Fire Rune"
    assert fields["stat_text"] == "100 Power"
    assert not first.hold
    assert "untranslated" in last.hold


@pytest.mark.shared_native("client.build_inventory")
@pytest.mark.usefixtures("check_native_calls")
def test_missing_effect_and_orphan_amounts_require_review(
    modifier_client: Callable[..., DataContext], tmp_path: Path
) -> None:
    context = modifier_client(
        {"Stat1": None},
        {"Stat1Min": 0, "Stat1Max": 0},
        {},
    )
    inventory = build_inventory(context, {"mods"}, tmp_path, "digest")
    orphan, blank, complete = inventory.pages["mods"]
    assert "nonzero range but no stat ID" in orphan.hold
    fields = ArticleTemplate.read(blank.text, "Mod").fields
    assert fields["stat1_id"] == "local_power"
    assert fields["stat1_min"] == fields["stat1_max"] == "0"
    assert "No modifier description" in blank.hold
    assert not complete.hold


@pytest.mark.shared_native("client.build_inventory")
@pytest.mark.usefixtures("check_native_calls")
def test_only_retained_private_mod_inputs_can_lack_a_translation(
    modifier_client: Callable[..., DataContext], tmp_path: Path
) -> None:
    private = {"Id": "internal_flag", "IsPublic": False}
    context = modifier_client(
        {"Stat2": private, "Stat2Min": 1, "Stat2Max": 2},
        {"Stat1": private},
        {"Stat2": {"Id": "unknown"}, "Stat2Min": 0, "Stat2Max": 1},
        {"Stat2": {"Id": "visible", "IsPublic": True}, "Stat2Min": 0, "Stat2Max": 1},
    )
    inventory = build_inventory(context, {"mods"}, tmp_path, "digest")
    mixed, empty, unknown, public = inventory.pages["mods"]
    assert not mixed.hold
    fields = ArticleTemplate.read(mixed.text, "Mod").fields
    assert fields["stat_text"] == "100 Power"
    assert fields["stat2_id"] == "internal_flag"
    assert fields["stat2_max"] == "2"
    assert "No modifier description" in empty.hold
    assert "Missing translation for unknown" in unknown.hold
    assert "Missing translation for visible" in public.hold


@pytest.mark.shared_native("client.build_inventory")
@pytest.mark.usefixtures("check_native_calls")
def test_conflicting_ranges_keep_slots_without_choosing_an_input(
    modifier_client: Callable[..., DataContext], tmp_path: Path
) -> None:
    second = {"Stat2": {"Id": "local_power"}, "Stat2Min": 5, "Stat2Max": 10}
    context = modifier_client(
        {**second, "Stat3": {"Id": "local_power"}, "Stat3Min": 7, "Stat3Max": 7},
        {**second, "Stat2Min": 100, "Stat2Max": 100},
    )
    inventory = build_inventory(context, {"mods"}, tmp_path, "digest")
    conflict, identical = inventory.pages["mods"]
    fields = ArticleTemplate.read(conflict.text, "Mod").fields
    assert [fields[f"stat{i}_min"] for i in range(1, 4)] == ["100", "5", "7"]
    assert fields["stat2_max"] == "10"
    assert not fields.get("stat_text")
    assert conflict.hold.count("Conflicting ranges for local_power") == 1
    assert not identical.hold
    assert ArticleTemplate.read(identical.text, "Mod").fields["stat_text"] == "100 Power"


@pytest.mark.shared_native("client.build_inventory")
@pytest.mark.usefixtures("check_native_calls")
def test_inactive_storage_requires_two_agreeing_sources(
    modifier_client: Callable[..., DataContext], tmp_path: Path
) -> None:
    power = {"Id": "local_power"}
    kind = {"Name": "Power", "Stat": [power]}
    gap = {"Stat2": None, "Stat2Min": 1, "Stat2Max": 5}
    context = modifier_client(
        {"ModType": kind, **gap},
        gap,
        {"ModType": kind, "Stat1": None, "Stat3": power, "Stat3Min": 1, "Stat3Max": 2, **gap},
    )
    inventory = build_inventory(context, {"mods"}, tmp_path, "digest")
    valid, incomplete, sparse = inventory.pages["mods"]
    assert not valid.hold
    assert inventory.sources["mods"]["inactive_ranges"] == {"Mod0": {"Stat2": (1, 5)}}
    assert "stat2_min" not in valid.text
    assert "no stat ID" in incomplete.hold
    assert "no stat ID" in sparse.hold


@pytest.mark.shared_native("client.build_inventory")
@pytest.mark.usefixtures("check_native_calls")
def test_placeholder_is_not_an_editor_name_and_unused_mods_have_no_target(
    modifier_client: Callable[..., DataContext], tmp_path: Path
) -> None:
    kind = {"Name": "Power", "Stat": [{"Id": "local_power"}]}
    context = modifier_client(
        {"ModType": kind, "Name": "TBD"},
        {"ModType": kind, "Name": "[DNT-UNUSED]"},
        {"ModType": kind, "Name": "[DNT]"},
        {"Name": "TBD"},
    )
    inventory = build_inventory(context, {"mods"}, tmp_path, "digest")
    valid, unused, unfinished, incomplete = inventory.pages["mods"]
    assert not valid.hold
    assert "TBD" not in valid.text
    assert inventory.sources["mods"]["placeholder_names"] == ["Mod0"]
    old = valid.text.replace("}}", "|name = Editor name\n}}").replace("100 Power", "90 Power")
    base = Snapshot(valid.title, 1, 21, old, "now", 10004)
    assert merge(valid, base) == old.replace("90 Power", "100 Power")
    assert unused.local_only
    assert not unused.hold
    with pytest.raises(ValueError, match="DNT-UNUSED"):
        expect_result(merge(unused, base))
    assert unfinished.hold
    assert incomplete.hold


@pytest.mark.shared_native("client.build_inventory")
@pytest.mark.usefixtures("check_native_calls")
def test_mod_bounds_and_buff_capacity(
    modifier_client: Callable[..., DataContext], tmp_path: Path
) -> None:
    buff: dict[str, object] = {
        "BuffDefinition": {"Id": "Aura"},
        "AuraRadius": 40,
        "StatsKey": [],
    }
    context = modifier_client(
        {"MaxLevel": 68, "BuffTemplate2": [buff]},
        {"MaxLevel": 100, "BuffTemplate": buff, "BuffTemplate2": [buff]},
        {"Level": 5, "MaxLevel": 3},
    )
    one, two, inverted = build_inventory(context, {"mods"}, tmp_path, "digest").pages["mods"]
    fields = ArticleTemplate.read(one.text, "Mod").fields
    assert not one.hold
    assert fields["max_level"] == "68"
    assert fields["granted_buff_id"] == "Aura"
    assert fields["granted_buff_value"] == "40"
    assert "Multiple granted buffs" in two.hold
    assert "max_level" not in two.text
    assert "Invalid modifier level range" in inverted.hold


@pytest.mark.shared_native("client.build_inventory")
@pytest.mark.usefixtures("check_native_calls")
def test_confirmed_stats_can_be_stored_without_a_tooltip(
    modifier_client: Callable[..., DataContext], tmp_path: Path
) -> None:
    hidden = {"Id": "radius", "IsPublic": True}
    kind = {"Name": "Radius", "Stat": [hidden]}
    context = modifier_client(
        {"Stat1": hidden, "ModType": kind},
        {"Stat1": hidden, "Stat1Min": 0, "Stat1Max": 0, "ModType": kind},
        {"ModType": kind},
    )
    raw, zero, mismatch = build_inventory(context, {"mods"}, tmp_path, "digest").pages["mods"]
    for page, amount in ((raw, "100"), (zero, "0")):
        fields = ArticleTemplate.read(page.text, "Mod").fields
        assert not page.hold
        assert fields["stat1_id"] == "radius"
        assert fields["stat1_min"] == fields["stat1_max"] == amount
        assert not fields.get("stat_text")
    assert "disagree with ModType" in mismatch.hold


@pytest.mark.shared_native("client.build_inventory")
@pytest.mark.usefixtures("check_native_calls")
def test_standalone_modifier_can_select_a_branch_but_cannot_invent_amounts(
    modifier_client: Callable[..., DataContext], tmp_path: Path
) -> None:
    kind = {"Name": "Power", "Stat": [{"Id": "local_power"}]}
    context = modifier_client({"ModType": kind})
    path = tmp_path / "Data" / "StatDescriptions" / "stat_descriptions.csd"
    _write_text(
        path,
        'description\n 2 local_power override\n 2\n # 0 "{0} Power"\n # 1 "No Power"\ndescription\n 2 local_power unknown_max\n 1\n # # "{0} to {1} Power"\n',
        encoding="utf-16",
    )
    with pytest.warns(translations.DuplicateIdentifierWarning):
        [page] = build_inventory(context, {"mods"}, tmp_path, "digest").pages["mods"]
    assert not page.hold
    fields = ArticleTemplate.read(page.text, "Mod").fields
    assert fields["stat_text"] == "100 Power"
    assert fields["stat1_id"] == "local_power"
    assert "stat2_id" not in fields


@pytest.mark.shared_native("client.build_inventory")
@pytest.mark.usefixtures("check_native_calls")
def test_partial_description_requires_review_even_when_a_line_renders(
    modifier_client: Callable[..., DataContext], tmp_path: Path
) -> None:
    context = modifier_client({}, {})
    path = tmp_path / "Data" / "StatDescriptions" / "stat_descriptions.csd"
    _write_text(
        path, 'description\n 2 local_power companion\n 1\n # # "{0} Power"\n', encoding="utf-16"
    )
    with pytest.warns(translations.PartialTagMatchWarning):
        inventory = build_inventory(context, {"mods"}, tmp_path, "digest")
    assert not inventory.failures
    assert len(inventory.pages["mods"]) == TWO
    for page in inventory.pages["mods"]:
        assert "100 Power" in page.text
        assert "assumed zero for missing inputs: companion" in page.hold


@pytest.mark.shared_native("client.build_inventory")
@pytest.mark.usefixtures("check_native_calls")
def test_map_descriptions_follow_the_domain_and_spawn_tags(
    modifier_client: Callable[..., DataContext], tmp_path: Path
) -> None:
    mapped = {"Stat1": {"Id": "map_gain"}}
    tagged = {"SpawnWeight_Tags": [{"Id": "map"}], "SpawnWeight_Values": [1]}
    context = modifier_client(
        {**mapped, "Domain": "SYNTHESIS_A"},
        {**mapped, **tagged, "Domain": "DESECRATED"},
        {**mapped, "Domain": "DESECRATED"},
        {"Stat1": {"Id": "endgame_gain"}, "Domain": "AREA"},
    )
    inventory = build_inventory(context, {"mods"}, tmp_path, "digest")
    assert not inventory.failures
    synthesis, map_mod, item_mod, corruption = inventory.pages["mods"]
    assert all("100 extra Waystones" in page.text for page in [synthesis, map_mod])
    assert "map_gain" in item_mod.hold
    assert "100 bonus maps" in corruption.text


@pytest.mark.shared_native
@pytest.mark.usefixtures("client_commands")
def test_offline_modifier_cli_keeps_tier_notes_and_reports_incomplete_rows(
    tmp_path: Path,
    modifier_client: Callable[..., DataContext],
    exporter_cli: Callable[..., CliResult],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = modifier_client(
        {}, {}, {}, {"Stat1": {"Id": "untranslated"}}, {"Name": "[DNT-UNUSED]"}
    )
    patch = "1.0.0.2.8"

    def context(root: object, language: str, build: PatchVersion, *, game: int = 2) -> DataContext:
        del game
        assert Path(cast("str | Path", root)) == tmp_path
        assert language == "English"
        assert build.value == patch
        return source

    def fake_pin(*_args: object) -> str:
        return "b" * 64

    monkeypatch.setattr(export_context, "DataContext", context)
    monkeypatch.setattr(manifest, "pinned_index_sha256", fake_pin)
    job = bulk_export(
        "mod",
        game=2,
        data_dir=tmp_path,
        language="English",
        patch=patch,
        output_dir=tmp_path / "drafts",
    )
    result = exporter_cli(*job.argv)
    assert result.returncode == 0, result.stderr
    assert (job.directory / "mod_Mod3 - review.txt").is_file()
    assert (job.directory / "mod_Mod4 - unused.txt").is_file()
    first, second = [(job.directory / f"mod_Mod{i}.txt").read_text() for i in range(2)]
    expected = first.replace("}}", "|tier_text = Leave this note\n}}")
    old = expected.replace("100 Power", "90 Power")
    pages = [
        Snapshot(f"Modifier:Mod{i}", i + 1, 21, text, "now", 10004)
        for i, text in enumerate([old, second, first])
    ]
    snapshot = tmp_path / "wiki.jsonl"
    _write_text(snapshot, "".join(json.dumps(asdict(p)) + "\n" for p in pages))
    preview = release_preview(
        "mod", patch=patch, data_dir=tmp_path, state_dir=tmp_path, snapshot=snapshot
    )
    result = exporter_cli(*preview.argv)
    assert result.returncode == 0, result.stderr
    assert json.loads(preview.report.read_bytes())["counts"]["mods"] == {
        "review": 2,
        "internal": 1,
        "update": 1,
        "current": 1,
    }
    change = _load_json((preview.directory / "plan.jsonl").read_bytes())
    assert change["title"] == "Modifier:Mod0"
    assert change["after"] == expected
    problems = (preview.directory / "todos.jsonl").read_text()
    assert "untranslated" in problems
    assert "game ID mismatch" in problems

    expect_result(modifier_client({}, {"Stat1": 999_999}))
    failed = release_preview(
        "mod", patch=patch, data_dir=tmp_path, state_dir=tmp_path, snapshot=snapshot
    )
    assert exporter_cli(*failed.argv).returncode == 1
    assert json.loads(failed.report.read_bytes())["counts"]["mods"] == {"error": 1, "update": 1}
    assert (failed.directory / "plan.jsonl").read_bytes() == (
        preview.directory / "plan.jsonl"
    ).read_bytes()


@pytest.mark.shared_native("client.build_inventory")
@pytest.mark.usefixtures("check_native_calls")
def test_heist_contract_supplements_but_does_not_replace_map_text(
    modifier_client: Callable[..., DataContext], tmp_path: Path
) -> None:
    key = "heist_contract_lockdown_timer_+%"
    context = modifier_client({"Domain": "HEIST_AREA", "Stat1": {"Id": key}})
    folder = tmp_path / "Data" / "StatDescriptions"
    _write_text(
        folder / "heist_equipment_stat_descriptions.csd",
        f'description\n 1 {key}\n 1\n # "Lockdown {{0}}"\n',
        encoding="utf-16",
    )
    inventory = build_inventory(context, {"mods"}, tmp_path, "digest")
    assert not inventory.failures
    [page] = inventory.pages["mods"]
    assert "Lockdown 100" in page.text
    assert not page.hold
