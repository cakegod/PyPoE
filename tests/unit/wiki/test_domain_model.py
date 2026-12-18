"""The catalog must select one implementation per domain, not per game."""

import pytest

from PyPoE.export.catalog import BOTH, MODULES, RESOURCES, module_command
from PyPoE.export.options import BuilderOptions
from PyPoE.wiki.model import POE1, POE2


class ClientRow(dict):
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


@pytest.mark.parametrize("name", sorted(set(MODULES[1]) & set(MODULES[2])))
def test_shared_module(name):
    first, second = (module_command(game, name) for game in BOTH)
    assert first.action is second.action
    assert first.parser_class.schema is POE1
    assert second.parser_class.schema is POE2


@pytest.mark.parametrize("game", BOTH)
def test_one_lua_session_type_for_every_module(game):
    commands = [module_command(game, name) for name in MODULES[game]]
    assert len({cmd.parser_class for cmd in commands}) == 1
    assert len({cmd.action for cmd in commands}) == len(commands)
    with pytest.raises(KeyError):
        module_command(game, "_write_dds")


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
    row = ClientRow(Id="The_Beach", Name="Beach", **native)
    (page,) = command.build(source, BuilderOptions(game=game), [row])
    assert (page.game, page.title, page.out_file) == (game, "Area:The~Beach", "area_The_Beach.txt")
    assert page.identity == ("areas", "The_Beach")
    assert "coast" in page.text


@pytest.mark.parametrize("game", BOTH)
def test_exact_skill_render_failure_rejects_the_whole_selection(game, monkeypatch):
    from PyPoE.export import render

    command = RESOURCES["skill"].command(game, "export")
    source = object.__new__(command.parser_class)
    monkeypatch.setattr(source, "_index_for", lambda *args: {})
    monkeypatch.setattr(
        source,
        "_project_skill",
        lambda row, record, options: record.fields.update(skill_id=row["Id"]),
    )
    original = render.render

    def fail_second(game, kind, fields, format):
        if fields["skill_id"] == "B":
            msg = "broken field"
            raise ValueError(msg)
        return original(game, kind, fields, format)

    monkeypatch.setattr(render, "render", fail_second)
    rows = [ClientRow(Id=key) for key in ("A", "B")]
    with pytest.raises(ValueError, match=r"B.*broken field"):
        command.build(source, BuilderOptions(game=game, id=("A", "B")), rows)
    pages = command.build(source, BuilderOptions(game=game), rows)
    assert [page.title for page in pages] == ["Skill:A"]
    assert pages.failures == [("Skill:B", "ValueError: broken field")]
