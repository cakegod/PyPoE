"""Regression test for the mod page that used a custom-hidden marker."""

import json
from argparse import Namespace
from pathlib import Path
from types import SimpleNamespace

import pytest

from PyPoE.cli.release_inventory import build_inventory
from PyPoE.game.constants import poe2 as constants
from PyPoE.game.formats import translations
from PyPoE.game.formats.dat import DatRecord
from PyPoE.game.formats.identity import Language
from PyPoE.game.schemas.fields import TableSpec
from PyPoE.wiki.poe2 import parser
from PyPoE.wiki.poe2.article import ArticleTemplate
from PyPoE.wiki.poe2.batch_jobs import BuilderCommand
from PyPoE.wiki.poe2.mods import ModParser

FIXTURE = Path(__file__).parent / "fixtures" / "mods_custom_hidden.json"


def _record(fixture):
    columns = {name: {"index": index} for index, name in enumerate(fixture["columns"])}
    parent = SimpleNamespace(
        file_name="Mods.datc64",
        table_columns=columns,
        specification=TableSpec(),
    )
    row = DatRecord(parent, 0)
    values = {
        **fixture["row"],
        "Domain": getattr(constants.MOD_DOMAIN, fixture["row"]["Domain"]),
        "GenerationType": getattr(constants.MOD_GENERATION_TYPE, fixture["row"]["GenerationType"]),
    }
    row.extend(values[name] for name in fixture["columns"])
    return row


def test_mod_with_custom_hidden_stat_renders_hidden_text(tmp_path):
    fixture = json.loads(FIXTURE.read_text())
    # A previous PoE 1 export must not hide the bundled PoE 2 description.
    translations.get_custom_translation_file(sequel=1)
    descriptions = tmp_path / "Data" / "StatDescriptions"
    descriptions.mkdir(parents=True)
    (descriptions / "stat_descriptions.csd").write_text("", encoding="utf-16")

    context = parser.DataContext(str(tmp_path), Language("English"))
    command = BuilderCommand(ModParser, ModParser.export)
    args = Namespace(format="template")
    source = command.open(str(tmp_path), args, context)
    result = command.build(source, args, [_record(fixture)])

    assert len(result) == 1
    assert result[0].candidates[0].title == "Modifier:SwordImplicitFireDamage1"
    fields = ArticleTemplate.read(result[0].render(), "Mod").fields
    assert fields["stat1_id"] == "local_weapon_implicit_hidden_%_base_damage_is_fire"
    assert fields["stat1_min"] == fields["stat1_max"] == "100"
    assert fields["stat_text"] == (
        "100% of this Weapon's base Physical Damage Converted to Fire Damage (Hidden)"
    )


@pytest.fixture
def modifier_client(tmp_path):
    source = parser.DataContext(str(tmp_path), Language("English"), "1.0.0.2.8")
    source.quantifiers = {}
    folder = tmp_path / "Data" / "StatDescriptions"
    folder.mkdir(parents=True)
    for name, body in {
        "stat": 'description\n 1 local_power\n 1\n # "{0} Power"\n',
        "map_stat": 'description\n 1 map_gain\n 1\n # "{0} extra Waystones"\n',
        "endgame_map_stat": 'description\n 1 endgame_gain\n 1\n # "{0} bonus maps"\n',
    }.items():
        (folder / f"{name}_descriptions.csd").write_text(body, encoding="utf-16")

    def build(*rows):
        records = []
        for n, changes in enumerate(rows):
            fixture = json.loads(FIXTURE.read_text())
            fixture["row"].update(Id=f"Mod{n}", Stat1={"Id": "local_power"})
            fixture["row"].update(changes)
            fixture["row"]["StatsKey1"] = fixture["row"]["Stat1"]
            records.append(_record(fixture))
        table = SimpleNamespace(table_data=records)
        source.rr = {"Mods.dat": table, "Mods.datc64": table}
        return source

    return build


def test_bad_stat_link_leaves_the_other_modifiers_reviewable(modifier_client, tmp_path):
    context = modifier_client(
        {"Name": "<<ExpedRuneFire>><rgb(1,2,3)>{Fire Rune}\r\n<font:'fontin'>{<italic>{Effect}}"},
        {"Stat1": 999_999},
        {"Stat1": {"Id": "untranslated"}},
    )
    inventory = build_inventory(context, {"mods"}, tmp_path, "digest")
    [(_, label, problem)] = inventory.failures
    assert "1..1" in label and "unavailable Stats row 999999" in problem
    first, last = inventory.pages["mods"]
    fields = ArticleTemplate.read(first.text, "Mod").fields
    assert fields["name"] == "Fire Rune" and fields["stat_text"] == "100 Power"
    assert not first.hold and "untranslated" in last.hold


def test_map_descriptions_follow_the_domain_and_spawn_tags(modifier_client, tmp_path):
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
    assert "map_gain" in item_mod.hold and "100 bonus maps" in corruption.text
