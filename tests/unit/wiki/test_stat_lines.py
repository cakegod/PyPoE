"""Offline examples for stat rendering shared between both games."""

from argparse import Namespace
from types import SimpleNamespace

import pytest

from PyPoE.game.formats.dat import RelationalReader
from PyPoE.game.formats.translations import TranslationFile
from PyPoE.game.text import parse_description_tags
from PyPoE.wiki.poe1 import parser as poe1
from PyPoE.wiki.poe1.lua import HarvestTagHandler
from PyPoE.wiki.poe1.masteries import MasteryParser
from PyPoE.wiki.poe2 import parser as poe2


def _translations(**entries):
    file = TranslationFile()
    source = "".join(f'description\n 1 {name}\n 1\n # "{line}"\n' for name, line in entries.items())
    file.read(source.encode("utf-16"))
    return file


@pytest.mark.parametrize("module", [poe1, poe2])
def test_monster_comparison_keeps_default_order_and_extra_hidden_lines(module):
    parser = object.__new__(module.BaseParser)
    parser.lang = "English"
    parser.tc = {
        "stat_descriptions.csd": _translations(x="Original {0}", y="Equal {0}", z="Extra {0}"),
        "mods.csd": _translations(x="Different {0}", y="Equal {0}"),
    }
    mod = {
        "Id": "Test",
        "Domain": module.constants.MOD_DOMAIN.MONSTER,
        "GrantedEffectsPerLevelKeys": [],
    }

    assert parser._get_stats(["x", "y", "z"], [(1, 1), 2, 3], mod, "mods.csd") == [
        '<span class="tooltip" title="Original 1">Different 1</span>',
        "Equal 2 (Hidden)",
        "Extra 3 (Hidden)",
    ]
    assert parser._get_stats(["x"], [(1, 2)], translation_file="mods.csd") == ["Different (1-2)"]


def test_harvest_tags_are_bound_and_regular_tags_still_work(monkeypatch, tmp_path):
    table = SimpleNamespace(ensure_index=lambda column: None)
    monkeypatch.setattr(RelationalReader, "__getitem__", lambda reader, name: table)
    tags = HarvestTagHandler(RelationalReader(path_or_file_system=str(tmp_path)))
    text = parse_description_tags("<size:30>{<craftingfire>{Fire}}")
    assert text.handle_tags(tags.tag_handlers) == "{{c|craftingfire|Fire}}"


def test_mastery_id_filter_runs_before_loading_related_tables():
    parser = object.__new__(MasteryParser)
    assert parser.export(Namespace(re_id="^Other"), [{"Id": "Test"}]) == []
