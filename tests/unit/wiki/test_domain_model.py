"""The catalog must select one implementation per domain, not per game."""

from collections import UserDict
from typing import Literal, cast

import pytest

from pypoe.export.catalog import (
    BOTH,
    MODULES,
    RESOURCES,
    BuilderCommand,
    BuilderParser,
    module_command,
)
from pypoe.export.options import BuilderOptions
from pypoe.wiki.model import POE1, POE2, Record
lazy from pypoe.game.formats.dat import IndexKey, IndexMap, IndexResult
lazy from tests._native import Native


def _attr(obj: object, name: str) -> object:
    return cast("object", getattr(obj, name))


def _set_attr(obj: object, name: str, value: object) -> None:
    setattr(obj, name, value)


class ClientRow(UserDict[str, object]):
    pass


def _parser_type(command: BuilderCommand) -> type[object]:
    return cast("type[object]", cast("object", command.parser_class))


def _schema(command: BuilderCommand) -> object:
    return _attr(_parser_type(command), "schema")


@pytest.mark.parametrize(
    "resource", [name for name, spec in RESOURCES.items() if spec.builder and spec.games == BOTH]
)
@pytest.mark.obsolete(
    "Asserts Python class and bound method object identity across per-game parser factories. Native selection is exercised by the export routing tests"
)
def test_shared_export(resource: str) -> None:
    spec = RESOURCES[resource]
    first, second = (spec.command(game, "export") for game in BOTH)
    assert first.action is second.action
    assert _schema(first) is POE1
    assert _schema(second) is POE2


@pytest.mark.parametrize("name", sorted(set(MODULES[1]) & set(MODULES[2])))
@pytest.mark.obsolete(
    "Asserts Python class and bound method object identity across per-game parser factories. Native selection is exercised by the export routing tests"
)
def test_shared_module(name: str) -> None:
    first, second = (module_command(game, name) for game in BOTH)
    assert first.action is second.action
    assert _schema(first) is POE1
    assert _schema(second) is POE2


@pytest.mark.parametrize("game", BOTH)
@pytest.mark.shared_native
def test_one_lua_session_type_for_every_module(native: Native | None, game: int) -> None:
    commands = [module_command(game, name) for name in MODULES[game]]
    assert len({cmd.parser_class for cmd in commands}) == 1
    assert len({cmd.action for cmd in commands}) == len(commands)
    with pytest.raises(KeyError):
        pytest.fail(str(module_command(game, "_write_dds")))
    if native is not None:
        assert native("route.modules", game) == sorted(MODULES[game])
        assert "module" in native.reject("route.module", game, "_write_dds")


@pytest.mark.parametrize("game", BOTH)
@pytest.mark.shared_native
def test_native_area_columns_produce_the_same_domain_fields(
    native: Native | None, game: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    command = RESOURCES["area"].command(game, "export")
    source = object.__new__(_parser_type(command))

    def index_for(*args: object) -> IndexMap:
        del args
        return dict[IndexKey, IndexResult]()

    monkeypatch.setattr(source, "_index_for", index_for)
    _set_attr(source, "rr", {"MapPins.datc64": [], "EndgameMaps.datc64": []})
    tags = [{"Id": "coast"}]
    columns = (
        {"TagsKeys": tags, "SpawnWeight_TagsKeys": [], "SpawnWeight_Values": []}
        if game == 1
        else {"Tags": tags, "RequiredFlags": [], "Connections": []}
    )
    row = ClientRow(Id="The_Beach", Name="Beach", **columns)
    [page] = command.build(cast("BuilderParser", source), BuilderOptions(game=game), [row])
    assert (page.game, page.title, page.out_file) == (game, "Area:The~Beach", "area_The_Beach.txt")
    assert page.identity == ("areas", "The_Beach")
    assert "coast" in page.text
    if native is not None:
        assert native("client.area", game, dict(row)) == [
            page.game,
            page.title,
            page.out_file,
            list(page.identity),
            page.text,
        ]


@pytest.mark.parametrize("game", BOTH)
@pytest.mark.shared_native
def test_exact_skill_render_failure_rejects_the_whole_selection(
    native: Native | None, game: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pypoe.wiki import render

    command = RESOURCES["skill"].command(game, "export")
    source = object.__new__(_parser_type(command))

    def index_for(*args: object) -> IndexMap:
        del args
        return dict[IndexKey, IndexResult]()

    monkeypatch.setattr(source, "_index_for", index_for)

    def project_skill(row: dict[str, object], record: Record, options: BuilderOptions) -> None:
        del options
        record.fields.update(skill_id=row["Id"])

    monkeypatch.setattr(source, "_project_skill", project_skill)
    original = render.render

    def fail_second(
        game: int,
        kind: str,
        fields: dict[str, object],
        output_format: Literal["template", "module"],
    ) -> str:
        if fields["skill_id"] == "B":
            raise ValueError("broken field")
        return original(game, kind, fields, output_format)

    monkeypatch.setattr(render, "render", fail_second)
    rows = [ClientRow(Id=key) for key in ("A", "B")]
    with pytest.raises(ValueError, match=r"B.*broken field"):
        pytest.fail(
            str(
                command.build(
                    cast("BuilderParser", source), BuilderOptions(game=game, id=("A", "B")), rows
                )
            )
        )
    pages = command.build(cast("BuilderParser", source), BuilderOptions(game=game), rows)
    assert [page.title for page in pages] == ["Skill:A"]
    assert pages.failures == [("Skill:B", "ValueError: broken field")]
    if native is not None:
        assert "broken field" in native.reject(
            "route.batch", game, "skill", ["A", "B"], {"B": "broken field"}, True
        )
        assert native("route.batch", game, "skill", ["A", "B"], {"B": "broken field"}, False) == [
            ["Skill:A"],
            [["Skill:B", "ValueError: broken field"]],
        ]
