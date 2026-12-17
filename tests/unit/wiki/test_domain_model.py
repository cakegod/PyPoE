"""The catalog must select one implementation per domain, not per game."""

from importlib import import_module

import pytest

from PyPoE.export.catalog import BOTH, MODULES, RESOURCES
from PyPoE.export.options import BuilderOptions
from PyPoE.wiki.model import POE1, POE2


class AreaRow(dict):
    __hash__ = object.__hash__


@pytest.mark.parametrize(
    "resource", [name for name, spec in RESOURCES.items() if spec.builder and spec.games == BOTH]
)
def test_shared_export(resource):
    spec = RESOURCES[resource]
    first, second = (spec.command(game, "export") for game in BOTH)
    assert first.action is second.action
    assert first.parser_class.schema is POE1
    assert second.parser_class.schema is POE2


@pytest.mark.parametrize("name", sorted(MODULES[1].keys() & MODULES[2].keys()))
def test_shared_module(name):
    first, second = (
        getattr(import_module(f"PyPoE.wiki.poe{game}.lua"), MODULES[game][name]) for game in BOTH
    )
    assert first.main is second.main


@pytest.mark.parametrize("game", BOTH)
def test_native_area_columns_produce_the_same_domain_fields(game, monkeypatch):
    command = RESOURCES["area"].command(game, "export")
    source = object.__new__(command.parser_class)
    monkeypatch.setattr(source, "_index_for", lambda *args: {})
    source.rr = {"MapPins.datc64": [], "EndgameMaps.datc64": []}
    tags = [{"Id": "coast"}]
    native = (
        {"TagsKeys": tags, "SpawnWeight_TagsKeys": [], "SpawnWeight_Values": []}
        if game == 1
        else {"Tags": tags, "RequiredFlags": [], "Connections": []}
    )
    row = AreaRow(Id="The_Beach", Name="Beach", **native)
    (page,) = command.build(source, BuilderOptions(game=game), [row])
    assert (page.game, page.title, page.out_file) == (game, "Area:The~Beach", "area_The_Beach.txt")
    assert page.identity == ("areas", "The_Beach")
    assert "coast" in page.text
