"""Regression test for the mod page that used a custom-hidden marker."""

import json
from argparse import Namespace
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest

from PyPoE.game.constants import poe2 as constants
from PyPoE.game.formats import translations
from PyPoE.game.formats.dat import DatRecord
from PyPoE.game.schemas.fields import TableSpec
from PyPoE.wiki.poe2 import parser
from PyPoE.wiki.poe2.article import ArticleTemplate
from PyPoE.wiki.poe2.mods import ModParser

FIXTURE = Path(__file__).parent / "fixtures" / "mods_custom_hidden.json"


@pytest.fixture
def custom_file():
    previous = translations._custom_translation_file
    translations.set_custom_translation_file(sequel=2)
    try:
        yield translations.get_custom_translation_file(sequel=2)
    finally:
        translations._custom_translation_file = previous


class _KeywordTable:
    index = {"Id": {}}


class _TranslationCache:
    def __init__(self, file):
        self.file = file

    def __getitem__(self, name):
        assert name == "stat_descriptions.csd"
        return self.file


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


def test_mod_with_custom_hidden_stat_renders_hidden_text(monkeypatch, custom_file):
    fixture = json.loads(FIXTURE.read_text())
    mod_parser = object.__new__(ModParser)
    mod_parser.tc = cast(translations.TranslationFileCache, _TranslationCache(custom_file))
    mod_parser.lang = "English"
    monkeypatch.setattr(parser, "get_language", lambda: "English")

    context = SimpleNamespace(quantifiers={}, keywords=_KeywordTable())
    with parser.use_data_context(context):
        result = mod_parser.export(Namespace(format="template"), [_record(fixture)])

    assert len(result) == 1
    assert result[0].candidates[0].title == "Modifier:SwordImplicitFireDamage1"
    fields = ArticleTemplate.read(result[0].render(), "Mod").fields
    assert fields["stat1_id"] == "local_weapon_implicit_hidden_%_base_damage_is_fire"
    assert fields["stat1_min"] == fields["stat1_max"] == "100"
    assert fields["stat_text"] == (
        "100% of this Weapon's base Physical Damage Converted to Fire Damage (Hidden)"
    )
