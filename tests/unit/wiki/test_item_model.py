"""The two native schemas produce the same base fields without sharing child tags."""

import pytest

from PyPoE.export.context import DataContext
from PyPoE.game.formats.identity import Language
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
