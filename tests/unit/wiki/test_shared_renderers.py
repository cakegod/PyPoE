from typing import TYPE_CHECKING, Protocol, cast

import pytest
from mwparserfromhell import parse
from PIL import Image

from pypoe.wiki.poe1 import lua as poe1_lua
from pypoe.wiki.poe1 import parser as poe1
from pypoe.wiki.poe1.maps import MapsParser
from pypoe.wiki.poe2 import items as poe2_item
from pypoe.wiki.poe2 import lua as poe2_lua
from pypoe.wiki.poe2 import parser as poe2
from pypoe.wiki.render import render
from pypoe.wiki.wikitext import format_template
from tests._process import run_process
from tests.conftest import write_text
lazy from tests._native import Native

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping
    from pathlib import Path

    from mwparserfromhell.nodes import Template


def _attr(obj: object, name: str) -> object:
    return cast("object", getattr(obj, name))


class _TemplateFilter(Protocol):
    def filter_templates(self, *, recursive: bool = ...) -> list[Template]: ...


class _LuaFormatter(Protocol):
    @staticmethod
    def format_module(fields: Mapping[str, str]) -> str: ...


class _LuaModule(Protocol):
    LuaFormatter: type[_LuaFormatter]

    def markup_to_wiki(self, text: str) -> str: ...


@pytest.mark.parametrize("game", [1, 2])
@pytest.mark.shared_native
def test_template_formatting_preserves_field_order_and_escapes_plain_pipes(
    native: Native | None, game: int
) -> None:
    fields = {"name": "A|B", "skip": None, "wiki": "[[A|B]]", "count": 0}
    assert render(game, "area", fields, "template") == format_template(fields, "Area", 33)
    assert (
        format_template(fields, "Item", 6)
        == "{{Item\n|name  = A{{!}}B\n|wiki  = [[A|B]]\n|count = 0\n}}"
    )
    assert list(fields) == ["name", "skip", "wiki", "count"]
    if native is not None:
        assert native("render.template", game, "area", fields, 33) == format_template(
            fields, "Area", 33
        )
        assert native("render.template", game, "item", fields, 6) == format_template(
            fields, "Item", 6
        )


@pytest.mark.shared_native
def test_compact_item_keeps_every_parsed_value(native: Native | None) -> None:
    fields = {"name": "A|B", "skip": None, "quality": 0, "stat_text": "[[A|B]]<br>\n{{x|v=1}}"}
    aligned = format_template(fields, "Item", 32)
    compact = render(2, "item", fields, "template")
    assert len(compact) < len(aligned)
    assert "|name = A{{!}}B" in compact

    def parsed(text: str) -> list[tuple[str, str]]:
        (item,) = cast("_TemplateFilter", parse(text)).filter_templates(recursive=False)
        return [(str(p.name).strip(), str(p.value).strip()) for p in item.params]

    assert parsed(compact) == parsed(aligned)
    if native is not None:
        assert native("render.template", 2, "item", fields, 0) == compact


@pytest.mark.parametrize("game", [1, 2])
@pytest.mark.shared_native
def test_template_lua_escapes_values_without_adding_fields(
    native: Native | None, game: int
) -> None:
    fields = {"end": '"É\\\n\x001', "skip": None, "level1": False, "zero": 0, "empty": ""}
    assert render(game, "item", fields, "module") == (
        "return {\n"
        '    ["end"] = "\\034É\\092\\010\\0001",\n'
        '    ["level1"] = "False",\n'
        '    ["zero"] = "0",\n'
        '    ["empty"] = "",\n'
        "}"
    )
    assert list(fields) == ["end", "skip", "level1", "zero", "empty"]
    if native is not None:
        assert native("render.lua", game, "item", fields) == render(game, "item", fields, "module")


@pytest.mark.shared_native
def test_template_lua_executes_and_returns_literal_fields(
    native: Native | None, tmp_path: Path, lua: str
) -> None:
    fields = {"name": 'a"b\\c\né', "missing": None, "a-b": "x\x00y"}
    module = render(2, "item", fields, "module")
    write_text(tmp_path / "item.lua", module, encoding="utf-8")
    verify = r"""
        local data = dofile('item.lua')
        assert(data.name == 'a"b\\c\n' .. string.char(195, 169))
        assert(data['a-b'] == 'x' .. string.char(0) .. 'y')
        assert(data.missing == nil)
    """
    write_text(tmp_path / "check.lua", verify, encoding="utf-8")
    assert run_process([lua, "check.lua"], cwd=tmp_path, check=True, timeout=10).returncode == 0
    if native is not None:
        assert native("render.lua", 2, "item", fields) == module


@pytest.mark.parametrize("module", [poe1_lua, poe2_lua])
@pytest.mark.shared_native
def test_lua_data_module_round_trips_lookup_keys_and_values(
    native: Native | None, module: _LuaModule, tmp_path: Path, lua: str
) -> None:
    labels = ("end", "Dextérité", "l'arc", 'a"b', r"Path\new\tag")
    fields: dict[str, str] = {key: key for key in labels}
    text = module.LuaFormatter.format_module(fields)
    write_text(tmp_path / "lookup.lua", text, encoding="utf-8")
    # Lua long strings don't interpret the escapes we're testing.
    checks = ["local rows = dofile('lookup.lua')"]
    for key in labels:
        literal = f"[=[{key}]=]"
        checks.append(f"assert(rows[ {literal} ] == {literal})")
    write_text(tmp_path / "check.lua", "\n".join(checks), encoding="utf-8")
    assert run_process([lua, "check.lua"], cwd=tmp_path, check=True, timeout=10).returncode == 0
    if native is not None:
        assert native("render.lua", 1 if module is poe1_lua else 2, "data", fields) == text


@pytest.fixture
def texture() -> Image.Image:
    image = Image.new("RGBA", (2, 1))
    image.putdata([(48, 128, 255, 42), (230, 20, 110, 255)])
    return image


def _shade_sigil(parser_class: type[object]) -> Callable[..., Image.Image]:
    return cast("Callable[..., Image.Image]", _attr(parser_class, "_shade_sigil"))


@pytest.mark.parametrize("shade", [_shade_sigil(MapsParser), _shade_sigil(poe2_item.ItemsParser)])
@pytest.mark.shared_native
def test_sigil_shader_preserves_channels_and_input(
    native: Native | None, shade: Callable[..., Image.Image], texture: Image.Image
) -> None:
    original = texture.tobytes()
    result = shade(None, texture, (32, 96, 208))
    assert result.mode == "RGBA"
    assert result.size == (2, 1)
    assert result.tobytes() == bytes((12, 80, 233, 42, 88, 8, 99, 255))
    assert texture.tobytes() == original
    if native is not None:
        assert native("image.sigil", original, [32, 96, 208]) == result.tobytes().hex()


@pytest.mark.parametrize("module", [poe1_lua, poe2_lua])
@pytest.mark.shared_native
def test_shared_lua_tokens_leave_independent_module_formatters_intact(
    native: Native | None, module: _LuaModule
) -> None:
    assert module.markup_to_wiki("x<RED>{A\nB}y") == "x{{c|red|A}}\n{{c|red|B}}y"
    if native is not None:
        assert (
            native("render.markup", 1 if module is poe1_lua else 2, "x<RED>{A\nB}y")
            == "x{{c|red|A}}\n{{c|red|B}}y"
        )


@pytest.mark.parametrize("game", [1, 2])
@pytest.mark.ported("links.goose")
def test_strip_only_client_keywords(game: int) -> None:
    parser = poe1 if game == 1 else poe2
    assert parser.strip_keywords("[Fire|Burn] [[Page|Label]] [Cold]") == "Burn [[Page|Label]] Cold"


@pytest.mark.ported("links.goose")
def test_keyword_separator_preserves_empty_labels_and_wiki_links() -> None:
    text = "[Attack|Attack] [Attack|] [Total|first|second] [[Page|Text]] []"
    assert poe1.process_keywords(text) == (
        "{{keyword|Attack}} {{keyword|Attack|}} {{keyword|Total|first|second}} [[Page|Text]] []"
    )
    assert poe2.process_keywords(text) == "[[Attack]] [[Attack|]] first|second [[Page|Text]] []"
    assert poe2.strip_keywords(text) == "Attack  first|second [[Page|Text]] []"
