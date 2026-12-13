"""Regression test for the mod page that used a custom-hidden marker."""

import json
from argparse import Namespace
from pathlib import Path
from types import SimpleNamespace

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
