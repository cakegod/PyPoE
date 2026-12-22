"""Focused test for inherent skill level ranges on weapons."""

from collections import UserDict
from typing import TYPE_CHECKING, cast, final, override

import pytest

from pypoe.wiki.poe2.items import ItemsParser

if TYPE_CHECKING:
    from collections.abc import Callable

    from pypoe.game.formats.dat import RelationalReader
    from pypoe.wiki.selection import Row


MAX_INHERENT_LEVEL = 20


@final
class _Table:
    def __init__(self, index: dict[str, object]) -> None:
        self.index = index

    def ensure_index(self, column: str) -> None:
        assert column in self.index


class _Record(UserDict[str, object]):
    rowid: int

    def __init__(self, rowid: int, **values: object) -> None:
        super().__init__(**values)
        self.rowid = rowid

    @override
    def __hash__(self) -> int:
        return hash(self["Id"])


def _parser(**tables: object) -> ItemsParser:
    parser = object.__new__(ItemsParser)
    parser.rr = cast("RelationalReader", cast("object", tables))
    return parser


def _inherent_skill(parser: ItemsParser, infobox: dict[str, object], item: _Record) -> bool:
    handler = cast(
        "Callable[[ItemsParser, dict[str, object], Row], bool]",
        vars(ItemsParser)["_type_inherent_skill"],
    )
    return handler(parser, infobox, cast("Row", cast("object", item)))


def _base_item(cls_id: str = "Wand", rowid: int = 1) -> _Record:
    return _Record(
        rowid,
        Id="Metadata/Items/Test",
        Name="Test Item",
        ItemClass={"Id": cls_id},
    )


@pytest.mark.parametrize("kind", ["Bow", "Sceptre", "Staff", "Wand"])
@pytest.mark.shared_native("ItemsParser._type_inherent_skill")
@pytest.mark.usefixtures("compare_builders")
def test_inherent_skill_on_weapon_gets_level_range(kind: str) -> None:
    effect = _Record(3, Id="TestPlayer")
    gems = [{"GemEffects": [{"GrantedEffect": effect}]}]
    inherent = _Table({"BaseItemType": {1: [{"SkillsGranted": gems}]}})
    levels = [{"GrantedEffect": effect, "Level": level} for level in range(1, 41)]
    parser = _parser(
        **{
            "ItemInherentSkills.dat64": inherent,
            "GrantedEffectsPerLevel.dat64": _Table({"GrantedEffect": {effect: levels}}),
        }
    )

    infobox: dict[str, object] = {}
    assert _inherent_skill(parser, infobox, _base_item(kind)) is True
    assert infobox["inherent_skill1_id"] == "TestPlayer"
    assert "inherent_skill1_min_level" not in infobox
    assert infobox["inherent_skill1_max_level"] == MAX_INHERENT_LEVEL


@pytest.mark.shared_native("ItemsParser._type_inherent_skill")
@pytest.mark.usefixtures("compare_builders")
def test_inherent_skill_keeps_level_caps_separate() -> None:
    effects = [_Record(i, Id=f"Skill{i}") for i in range(3)]
    skills = [{"GemEffects": [{"GrantedEffect": effect}]} for effect in effects]
    parser = _parser(
        **{
            "ItemInherentSkills.dat64": _Table({"BaseItemType": {1: [{"SkillsGranted": skills}]}}),
            "GrantedEffectsPerLevel.dat64": _Table(
                {
                    "GrantedEffect": {
                        effects[0]: [{"Level": 12}, {"Level": 5}],
                        effects[1]: [{"Level": 1}],
                    }
                }
            ),
        }
    )
    infobox: dict[str, object] = {}
    assert _inherent_skill(parser, infobox, _base_item()) is True
    assert infobox == {
        "inherent_skill1_id": "Skill0",
        "inherent_skill1_max_level": 12,
        "inherent_skill2_id": "Skill1",
        "inherent_skill3_id": "Skill2",
    }


@pytest.mark.shared_native("ItemsParser._type_inherent_skill")
@pytest.mark.usefixtures("compare_builders")
def test_spear_throw_needs_no_level_lookup() -> None:
    parser = _parser(**{"ItemInherentSkills.dat64": _Table({"BaseItemType": {}})})
    infobox: dict[str, object] = {}
    assert _inherent_skill(parser, infobox, _base_item("Spear")) is True
    assert infobox == {
        "inherent_skill1_id": "SpearThrowPlayer",
        "inherent_skill1_min_level": 0,
        "inherent_skill1_max_level": 0,
    }
