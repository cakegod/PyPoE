"""The two native schemas produce the same base fields without sharing child tags."""

from types import SimpleNamespace

import pytest

from PyPoE.export.context import DataContext
from PyPoE.export.options import BuilderOptions
from PyPoE.game.formats.dat import DatRecord, IndexResult, Table
from PyPoE.game.formats.identity import Language
from PyPoE.wiki.columns import Column, positive, project
from PyPoE.wiki.poe1.items import ItemsParser as Poe1
from PyPoE.wiki.poe2.items import ItemsParser as Poe2


def definition(path, tag):
    path.write_text(
        f'version 1\nextends "nothing"\nBase\n{{\n tag = "{tag}"\n}}\n', encoding="utf-16"
    )


@pytest.fixture(params=[Poe1, Poe2])
def parser(request, tmp_path):
    definition(tmp_path / "Base.it", "shared")
    definition(tmp_path / "Child.it", "specific")
    builder = object.__new__(request.param)
    builder.data_context = DataContext(str(tmp_path), Language("English"), game=builder.game)
    builder.file_system = builder.data_context.file_system
    return builder


def test_base_cache_is_per_path_and_retries_missing_files(parser, tmp_path):
    base = parser._definition("Base", inherited=True)
    with pytest.raises(FileNotFoundError):
        parser._definition("Other", inherited=True)
    definition(tmp_path / "Other.it", "another")
    other = parser._definition("Other", inherited=True)
    (tmp_path / "Base.it").unlink()
    (tmp_path / "Other.it").unlink()
    assert base is not other
    assert parser._definition("Base", inherited=True) is base
    assert parser._definition("Other", inherited=True) is other


def test_child_does_not_change_inherited_fields(parser):
    item = {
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
        fields = {}
        parser._process_base_item_type(dict(item, Id=key), fields)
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


def test_rejected_variant_does_not_discard_later_siblings(parser):
    item = {"Name": "Example", parser.schema.item_class: {"Id": "ExampleClass"}}

    def expand(builder, fields, row):
        return [{"level": level} for level in (1, 2, 3)]

    def keep(builder, fields, row):
        return fields["level"] != 2

    assert parser._item_variants({}, item, [expand, keep]) == [{"level": 1}, {"level": 3}]


def test_plant_booster_joins_from_harvest_object_not_seed(monkeypatch):
    builder = object.__new__(Poe1)
    item = SimpleNamespace(rowid=2)
    table = object.__new__(Table)
    objects = IndexResult(table, "BaseItemTypesKey")
    objects.append(DatRecord(table, 17))
    indexes = {
        ("HarvestObjects.dat64", "BaseItemTypesKey"): {2: objects},
        ("HarvestPlantBoosters.dat64", "HarvestObjectsKey"): {17: [{"Radius": 3, "Lifeforce": 0}]},
    }
    monkeypatch.setattr(builder, "_index_for", lambda table, key: indexes[table, key])
    fields = {}
    assert builder._type_harvest_plant_booster(fields, item)
    assert fields == {"plant_booster_radius": 3}


def test_only_read_zero_can_remove_a_suppressed_field(parser):
    class Source(dict):
        reads = 0

        def __getitem__(self, key):
            self.reads += 1
            return super().__getitem__(key)

    parser._begin_item()
    row = Source(ReqStr=0, ReqDex=False)
    fields = project(
        row,
        (
            Column("ReqStr", "required_strength", when=positive),
            Column("ReqDex", "required_dexterity", when=positive),
            Column("SpiritGranted", "spirit", when=positive),
        ),
        accept=parser._accept_item_value,
    )
    assert row.reads == 3
    assert not fields
    assert parser._cleared(fields) == {"required_strength"}
    assert parser.page_issues == [
        "Missing client value for required_dexterity",
        "Missing client value for spirit",
    ]


def test_localized_gem_variant_uses_its_english_effect_for_art(parser, monkeypatch):
    class Effect(dict):
        rowid = 1

    parser.lang = Language("French")
    parser.parsed_args = BuilderOptions(english_file_link=True)
    parser.english_reader = {"GemEffects.dat64": [{"Name": "Other"}, {"Name": "Variant"}]}
    gem = {
        "IsVaalVariant": False,
        "VaalVariant_" + parser.schema.base_item: None,
        "GemEffects": [Effect(Name="Variante", GrantedEffect={"Id": "Skill"})],
    }
    item = SimpleNamespace(rowid=0)
    monkeypatch.setattr(parser, "_index_for", lambda *_: {0: [gem]})
    monkeypatch.setattr(parser, "_gem_effect", lambda *_: True)
    monkeypatch.setattr(parser, "_process_name_conflicts", lambda fields, *_: fields["name"])
    [variant] = parser._type_gem({"name": "Variante", "base_item_id": "Gem"}, item)
    assert (
        parser._inventory_icon_name(
            variant, item, "Active Skill Gem", "Variante", parser.parsed_args
        )
        == "Variant"
    )
    assert variant["name"] == "Variante"


@pytest.mark.parametrize("value", [False, 0.0, float("nan"), -1, "0", None])
def test_invalid_client_zero_does_not_authorize_an_edit(parser, value):
    parser._begin_item()
    assert not parser._accept_item_value("required_strength", value)
    assert parser.page_issues
    assert "required_strength" in parser.page_issues[0]
    assert not parser._cleared({})
