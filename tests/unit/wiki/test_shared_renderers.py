import subprocess

import pytest
from mwparserfromhell import parse
from PIL import Image

from PyPoE.export.options import BuilderOptions
from PyPoE.wiki.poe1 import lua as poe1_lua
from PyPoE.wiki.poe1 import parser as poe1_parser
from PyPoE.wiki.poe1.maps import MapsParser
from PyPoE.wiki.poe2 import items as poe2_item
from PyPoE.wiki.poe2 import lua as poe2_lua
from PyPoE.wiki.poe2 import parser as poe2_parser


@pytest.mark.parametrize("module", [poe1_parser, poe2_parser])
def test_template_formatting_preserves_field_order_and_escapes_plain_pipes(module):
    fields = {"name": "A|B", "skip": None, "wiki": "[[A|B]]", "count": 0}
    assert module.format_result_rows(
        BuilderOptions(format="template"), fields, "Item", indent=6
    ) == ("{{Item\n|name  = A{{!}}B\n|wiki  = [[A|B]]\n|count = 0\n}}")
    assert list(fields) == ["name", "skip", "wiki", "count"]


def test_compact_item_keeps_every_parsed_value():
    fields = {"name": "A|B", "skip": None, "quality": 0, "stat_text": "[[A|B]]<br>\n{{x|v=1}}"}
    aligned = poe2_parser.format_result_rows(BuilderOptions(format="template"), fields, "Item")
    compact = poe2_item.ItemWikiCondition(fields, BuilderOptions(format="template")).render()
    assert len(compact) < len(aligned)
    assert "|name = A{{!}}B" in compact

    def parsed(text):
        (item,) = parse(text).filter_templates(recursive=False)
        return [(str(p.name).strip(), str(p.value).strip()) for p in item.params]

    assert parsed(compact) == parsed(aligned)


@pytest.mark.parametrize("module", [poe1_parser, poe2_parser])
def test_template_lua_escapes_values_without_adding_fields(module):
    fields = {"end": '"É\\\n\x001', "skip": None, "level1": False, "zero": 0, "empty": ""}
    assert module.format_result_rows(BuilderOptions(format="module"), fields, "Item") == (
        "return {\n"
        '    ["end"] = "\\034É\\092\\010\\0001",\n'
        '    ["level1"] = "False",\n'
        '    ["zero"] = "0",\n'
        '    ["empty"] = "",\n'
        "}"
    )
    assert list(fields) == ["end", "skip", "level1", "zero", "empty"]


def test_template_lua_executes_and_returns_literal_fields(tmp_path, lua):
    fields = {"name": 'a"b\\c\né', "missing": None, "a-b": "x\x00y"}
    module = poe2_parser.format_result_rows(BuilderOptions(format="module"), fields, "Item")
    (tmp_path / "item.lua").write_text(module, encoding="utf-8")
    verify = r"""
        local data = dofile('item.lua')
        assert(data.name == 'a"b\\c\n' .. string.char(195, 169))
        assert(data['a-b'] == 'x' .. string.char(0) .. 'y')
        assert(data.missing == nil)
    """
    (tmp_path / "check.lua").write_text(verify, encoding="utf-8")
    subprocess.run([lua, "check.lua"], cwd=tmp_path, check=True, timeout=10)


@pytest.mark.parametrize("module", [poe1_lua, poe2_lua])
def test_lua_data_module_round_trips_lookup_keys_and_values(module, tmp_path, lua):
    labels = ("end", "Dextérité", "l'arc", 'a"b', r"Path\new\tag")
    text = module.LuaFormatter.format_module({key: key for key in labels})
    (tmp_path / "lookup.lua").write_text(text, encoding="utf-8")
    # Lua long strings don't interpret the escapes we're testing.
    checks = ["local rows = dofile('lookup.lua')"]
    for key in labels:
        literal = f"[=[{key}]=]"
        checks.append(f"assert(rows[ {literal} ] == {literal})")
    (tmp_path / "check.lua").write_text("\n".join(checks), encoding="utf-8")
    subprocess.run([lua, "check.lua"], cwd=tmp_path, check=True, timeout=10)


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


@pytest.mark.parametrize("module", [poe1_lua, poe2_lua])
def test_shared_lua_tokens_leave_independent_module_formatters_intact(module):
    assert module.markup_to_wiki("x<RED>{A\nB}y") == "x{{c|red|A}}\n{{c|red|B}}y"
