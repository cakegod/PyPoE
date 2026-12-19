"""The two native schemas produce the same base fields without sharing child tags."""

from __future__ import annotations

from collections import UserDict
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest
from typing_extensions import override

from pypoe.export.context import DataContext
from pypoe.export.options import BuilderOptions
from pypoe.game.formats.dat import DatRecord, IndexResult, Table
from pypoe.game.formats.identity import Language
from pypoe.wiki.columns import Column, positive, project
from pypoe.wiki.poe1.items import ItemsParser as Poe1
from pypoe.wiki.poe2.items import ItemsParser as Poe2
from tests.conftest import write_text

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping
    from pathlib import Path

    from pypoe.wiki.items import Component
    from pypoe.wiki.selection import Row


def _attr(obj: object, name: str) -> object:
    return cast("object", getattr(obj, name))


def _row(value: object) -> Row:
    return cast("Row", value)


_MIDDLE_LEVEL = 2
_READ_COUNT = 3


def definition(path: Path, tag: str) -> None:
    write_text(
        path, f'version 1\nextends "nothing"\nBase\n{{\n tag = "{tag}"\n}}\n', encoding="utf-16"
    )


@pytest.fixture(params=[Poe1, Poe2])
def parser(request: pytest.FixtureRequest, tmp_path: Path) -> Poe1 | Poe2:
    definition(tmp_path / "Base.it", "shared")
    definition(tmp_path / "Child.it", "specific")
    param: object = cast("object", request.param)
    cls: type[Poe1 | Poe2] = Poe1 if param is Poe1 else Poe2
    builder = object.__new__(cls)
    builder.data_context = DataContext(str(tmp_path), Language("English"), game=builder.game)
    builder.file_system = builder.data_context.file_system
    return builder


def test_base_cache_is_per_path_and_retries_missing_files(
    parser: Poe1 | Poe2, tmp_path: Path
) -> None:
    base = parser.definition("Base", inherited=True)
    with pytest.raises(FileNotFoundError):
        pytest.fail(str(parser.definition("Other", inherited=True)))
    definition(tmp_path / "Other.it", "another")
    other = parser.definition("Other", inherited=True)
    (tmp_path / "Base.it").unlink()
    (tmp_path / "Other.it").unlink()
    assert base is not other
    assert parser.definition("Base", inherited=True) is base
    assert parser.definition("Other", inherited=True) is other


def test_child_does_not_change_inherited_fields(parser: Poe1 | Poe2) -> None:
    item: dict[str, object] = {
        "Name": "Example",
        "Width": 2,
        "Height": 1,
        "DropLevel": 3,
        "InheritsFrom": "Base",
        "TagsKeys": [{"Id": "native"}],
    }
    mods = [{"Id": "First"}, {"Id": "Second"}]
    kind = {"Id": "Ring"}
    if isinstance(parser, Poe1):
        item.update(
            ItemClassesKey=kind, FlavourTextKey=None, Implicit_ModsKeys=mods, TalismanEnchants=[]
        )
    else:
        item.update(ItemClass=kind, FlavourText=None, Implicit_Mods=mods)
    for key, tags in [("Child", "native, specific, shared"), ("Sibling", "native, shared")]:
        fields: dict[str, object] = {}
        assert parser.process_base_item_type(_row(dict(item, Id=key)), fields) is not None
        assert fields == {
            "rarity_id": "normal",
            "name": "Example",
            "class_id": "Ring",
            "size_x": 2,
            "size_y": 1,
            "drop_level": 3,
            "tags": tags,
            "metadata_id": key,
            "implicit1": "First",
            "implicit2": "Second",
        }


def test_rejected_variant_does_not_discard_later_siblings(parser: Poe1 | Poe2) -> None:
    item = {"Name": "Example", parser.schema.item_class: {"Id": "ExampleClass"}}

    def expand(builder: object, fields: dict[str, object], row: object) -> list[dict[str, object]]:
        del builder, fields, row
        return [{"level": level} for level in (1, _MIDDLE_LEVEL, 3)]

    def keep(builder: object, fields: dict[str, object], row: object) -> bool:
        del builder, row
        return fields["level"] != _MIDDLE_LEVEL

    components = cast("list[Component]", cast("object", [expand, keep]))
    assert parser.item_variants({}, _row(item), components) == [{"level": 1}, {"level": 3}]


def test_plant_booster_joins_from_harvest_object_not_seed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    builder = object.__new__(Poe1)
    parser_item: object = SimpleNamespace(rowid=2)
    item = parser_item
    table = object.__new__(Table)
    objects = IndexResult(table, "BaseItemTypesKey")
    objects.append(DatRecord(table, 17))
    indexes: dict[tuple[str, str], object] = {
        ("HarvestObjects.dat64", "BaseItemTypesKey"): {2: objects},
        ("HarvestPlantBoosters.dat64", "HarvestObjectsKey"): {17: [{"Radius": 3, "Lifeforce": 0}]},
    }

    def index_for(table_name: str, key: str) -> object:
        return indexes[table_name, key]

    monkeypatch.setattr(builder, "_index_for", index_for)
    fields: dict[str, object] = {}
    component = cast(
        "Callable[[dict[str, object], object], bool]",
        _attr(builder, "_type_harvest_plant_booster"),
    )
    assert component(fields, item)
    assert fields == {"plant_booster_radius": 3}


def test_only_read_zero_can_remove_a_suppressed_field(parser: Poe1 | Poe2) -> None:
    class Source(UserDict[str, object]):
        reads: int = 0

        @override
        def __getitem__(self, key: str) -> object:
            self.reads += 1
            return super().__getitem__(key)

    parser.begin_item()
    row = Source(ReqStr=0, ReqDex=False)
    fields = project(
        row,
        (
            Column("ReqStr", "required_strength", when=positive),
            Column("ReqDex", "required_dexterity", when=positive),
            Column("SpiritGranted", "spirit", when=positive),
        ),
        accept=parser.accept_item_value,
    )
    assert row.reads == _READ_COUNT
    assert not fields
    assert parser.cleared(fields) == {"required_strength"}
    assert parser.page_issues == [
        "Missing client value for required_dexterity",
        "Missing client value for spirit",
    ]


def test_localized_gem_variant_uses_its_english_effect_for_art(
    parser: Poe1 | Poe2, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Effect(UserDict[str, object]):
        rowid: int = 1

    parser.lang = Language("French")
    parser.parsed_args = BuilderOptions(english_file_link=True)
    parser.__dict__["english_reader"] = {
        "GemEffects.dat64": [{"Name": "Other"}, {"Name": "Variant"}]
    }
    gem: dict[str, object] = {
        "IsVaalVariant": False,
        "VaalVariant_" + parser.schema.base_item: None,
        "GemEffects": [Effect(Name="Variante", GrantedEffect={"Id": "Skill"})],
    }
    item = SimpleNamespace(rowid=0)

    def index_for(*args: object) -> dict[int, list[dict[str, object]]]:
        del args
        return {0: [gem]}

    def gem_effect(*args: object) -> bool:
        del args
        return True

    def name_conflicts(fields: Mapping[str, object], *args: object) -> object:
        del args
        return fields["name"]

    monkeypatch.setattr(parser, "_index_for", index_for)
    monkeypatch.setattr(parser, "_gem_effect", gem_effect)
    monkeypatch.setattr(parser, "_process_name_conflicts", name_conflicts)
    result = parser.type_gem({"name": "Variante", "base_item_id": "Gem"}, _row(item))
    assert isinstance(result, list)
    variant = result[0]
    assert (
        parser.inventory_icon_name(
            variant, _row(item), "Active Skill Gem", "Variante", parser.parsed_args
        )
        == "Variant"
    )
    assert variant["name"] == "Variante"


@pytest.mark.parametrize("value", [False, 0.0, float("nan"), -1, "0", None])
def test_invalid_client_zero_does_not_authorize_an_edit(parser: Poe1 | Poe2, value: object) -> None:
    parser.begin_item()
    assert not parser.accept_item_value("required_strength", value)
    assert parser.page_issues
    assert "required_strength" in parser.page_issues[0]
    assert not parser.cleared({})
