"""Focused test for inherent skill level ranges on weapons."""

from collections import OrderedDict
from unittest.mock import MagicMock

from PyPoE.wiki.poe2.items import ItemsParser


class _Table:
    def __init__(self, index):
        self.index = index
        self.built = []

    def build_index(self, column):
        self.built.append(column)
        self.index[column] = {}

    def ensure_index(self, column):
        if column not in self.index:
            self.build_index(column)


class _Record(dict):
    def __init__(self, rowid, **values):
        super().__init__(**values)
        self.rowid = rowid


def _parser(**tables):
    parser = object.__new__(ItemsParser)
    parser.rr = MagicMock()
    parser.rr.__getitem__.side_effect = tables.__getitem__
    return parser


def _base_item(cls_id="Wand", rowid=1):
    return _Record(
        rowid,
        Id="Metadata/Items/Test",
        Name="Test Item",
        ItemClass={"Id": cls_id},
    )


def test_inherent_skill_on_weapon_gets_level_range():
    effect = {"Id": "TestPlayer"}
    gems = [{"GemEffects": [{"GrantedEffect": effect}]}]
    inherent = _Table({"BaseItemType": {1: [{"SkillsGranted": gems}]}})
    levels = [{"GrantedEffect": effect, "Level": level} for level in range(1, 41)]
    parser = _parser(
        **{
            "ItemInherentSkills.dat64": inherent,
            "GrantedEffectsPerLevel.dat64": levels,
        }
    )

    infobox = OrderedDict()
    assert ItemsParser._type_inherent_skill(parser, infobox, _base_item()) is True
    assert infobox["inherent_skill1_id"] == "TestPlayer"
    assert "inherent_skill1_min_level" not in infobox
    assert infobox["inherent_skill1_max_level"] == 20
