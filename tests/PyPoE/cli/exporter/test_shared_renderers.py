from argparse import Namespace

import pytest
from PIL import Image

from PyPoE.cli.exporter.poe2wiki import parser as poe2_parser
from PyPoE.cli.exporter.poe2wiki.parsers import item as poe2_item
from PyPoE.cli.exporter.poe2wiki.parsers import lua as poe2_lua
from PyPoE.cli.exporter.wiki import parser as poe1_parser
from PyPoE.cli.exporter.wiki.parsers import item as poe1_item
from PyPoE.cli.exporter.wiki.parsers import lua as poe1_lua
from PyPoE.cli.exporter.wiki.parsers.maps import MapsParser


@pytest.mark.parametrize("module", [poe1_parser, poe2_parser])
def test_template_formatting_preserves_field_order_and_escapes_plain_pipes(module):
    fields = {"name": "A|B", "skip": None, "wiki": "[[A|B]]", "count": 0}
    assert module.format_result_rows(Namespace(format="template"), fields, "Item", indent=6) == (
        "{{Item\n|name  = A{{!}}B\n|wiki  = [[A|B]]\n|count = 0\n}}"
    )
    assert list(fields) == ["name", "skip", "wiki", "count"]


@pytest.mark.parametrize("module, mutates", [(poe1_parser, True), (poe2_parser, False)])
def test_module_formatting_retains_each_games_mutation_contract(module, mutates):
    fields = {"name": "Item", "skip": None}
    assert module.format_result_rows(Namespace(format="module"), fields, "unused") == (
        '{name = "Item", debug_id = "1"}'
    )
    assert ("debug_id" in fields) is mutates


@pytest.fixture
def texture():
    image = Image.new("RGBA", (2, 1))
    image.putdata([(48, 128, 255, 42), (230, 20, 110, 255)])
    return image


@pytest.mark.parametrize("shade", [MapsParser._shade_sigil, poe2_item.ItemsParser._shade_sigil])
def test_sigil_shader_preserves_channels_and_input(shade, texture):
    original = texture.tobytes()
    result = shade(None, texture, (32, 96, 208))
    assert result.mode == "RGBA" and result.size == (2, 1)
    assert result.tobytes() == bytes((12, 80, 233, 42, 88, 8, 99, 255))
    assert texture.tobytes() == original


@pytest.mark.parametrize("module", [poe1_item, poe2_item])
def test_item_colorize_retains_alpha(module, texture):
    result = module._colorize_rgba(texture, "#001122", "#336699")
    assert result.tobytes() == bytes((23, 56, 89, 42, 18, 48, 77, 255))


@pytest.mark.parametrize("module", [poe1_lua, poe2_lua])
def test_shared_lua_tokens_leave_independent_module_formatters_intact(module):
    assert module.markup_to_wiki("x<RED>{A\nB}y") == "x{{c|red|A}}\n{{c|red|B}}y"
    assert module.lua_format_value("n", 0) == "\t\tn=0,\n"
    assert module.lua_format_value("n", "0") == '\t\tn="0",\n'
