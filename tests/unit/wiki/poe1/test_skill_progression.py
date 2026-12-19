from __future__ import annotations

from collections import OrderedDict
from types import SimpleNamespace
from typing import TYPE_CHECKING, Protocol

from pypoe.export.options import BuilderOptions
from pypoe.game.constants.poe1 import ATTRIBUTES
from pypoe.game.formats.translations import TranslationFile
from pypoe.game.schemas import load
from pypoe.wiki.poe1 import parser as poe1_parser
from pypoe.wiki.poe1 import skills

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    import pytest

    from pypoe.game.formats.dat import DatRecord, Table
    from pypoe.game.schemas.fields import Specification


class _TestTables(Protocol):
    def add(self, name: str, *rows: Mapping[str, object]) -> Table: ...


class _TestSkillParser(skills.SkillParser):
    def gepl_columns(self) -> tuple[str, ...]:
        return self._GEPL_COPY

    def gesspl_columns(self) -> tuple[str, ...]:
        return self._GESSPL_COPY

    def skill(
        self,
        gra_eff: DatRecord,
        infobox: OrderedDict[str, object],
        parsed_args: BuilderOptions,
    ) -> None:
        self._skill(gra_eff, infobox, parsed_args)


_LEVEL_FOUR = 4
_FOUR_PLAYER_LEVEL = 4
_STAT_VALUE_TEN = 10


def _identity(text: str) -> str:
    return text


def test_sparse_effect_and_stat_rows_carry_forward_independently(
    monkeypatch: pytest.MonkeyPatch,
    dat_tables: Callable[[Specification], _TestTables],
) -> None:
    parser = object.__new__(_TestSkillParser)
    parser.lang = "English"
    tf = TranslationFile()
    tf.read('description\n 1 damage\n 1\n # "Damage {0}"\n'.encode("utf-16"))
    monkeypatch.setattr(parser, "tc", {"gem_stat_descriptions.csd": tf}, raising=False)
    monkeypatch.setattr(poe1_parser, "process_keywords", _identity)
    tables = dat_tables(load())
    effect = tables.add(
        "GrantedEffects.dat64",
        {
            "Id": "Sparse",
            "StatSet1": {
                "ConstantStats": [],
                "ConstantStatsValues": [],
                "ImplicitStats": [],
            },
            "ActiveSkill": None,
            "IsSupport": False,
            "CastTime": 500,
            "SupportGemLetter": "",
            "Attribute": ATTRIBUTES.NONE,
        },
    )[0]
    rows: dict[str, object] = {
        "GrantedEffect": [
            dict.fromkeys(parser.gepl_columns(), 0)
            | {"Level": level, "PlayerLevelReq": level, "CostAmounts": [level], "CostTypes": []}
            for level in (4, 1)
        ],
        "StatSet": [
            dict.fromkeys(parser.gesspl_columns(), 0)
            | {
                "GemLevel": level,
                "PlayerLevelReq": level + 1,
                "FloatStats": [{"Id": "damage"}],
                "BaseResolvedValues": [level * 5],
                "AdditionalStats": [],
                "AdditionalStatsValues": [],
            }
            for level in (1, 2)
        ],
    }

    def index_for(_table: str, key: str) -> SimpleNamespace:
        def get(*_: object) -> object:
            return rows.get(key, ())

        return SimpleNamespace(get=get)

    monkeypatch.setattr(parser, "_index_for", index_for)
    fields: OrderedDict[str, object] = OrderedDict()
    parser.skill(effect, fields, BuilderOptions(store_images=False))
    assert fields["stat_text"] == "Damage (5-10)"
    assert fields["level2_cost_amounts"] == "1"
    assert fields["level3"] == _LEVEL_FOUR
    assert fields["level3_level_requirement"] == _FOUR_PLAYER_LEVEL
    assert fields["level3_stat1_value"] == _STAT_VALUE_TEN
