"""The two native schemas produce the same base fields without sharing child tags."""

import pytest

from PyPoE.wiki.poe1.items import ItemsParser as Poe1
from PyPoE.wiki.poe2.items import ItemsParser as Poe2


class Definitions(dict):
    def get_file(self, name):
        if name not in self:
            raise FileNotFoundError(name)
        return f'version 1\nextends "nothing"\nBase\n{{\n tag = "{self[name]}"\n}}\n'.encode(
            "utf-16"
        )


@pytest.fixture(params=[Poe1, Poe2])
def parser(request):
    builder = object.__new__(request.param)
    builder.file_system = Definitions({"Base.it": "shared", "Child.it": "specific"})
    return builder


def test_base_cache_is_per_path_and_retries_missing_files(parser):
    base = parser._load_base_it("Base")
    with pytest.raises(FileNotFoundError):
        parser._load_base_it("Other")
    parser.file_system["Other.it"] = "another"
    other = parser._load_base_it("Other")
    parser.file_system.clear()
    assert base is not other
    assert parser._load_base_it("Base") is base
    assert parser._load_base_it("Other") is other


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
