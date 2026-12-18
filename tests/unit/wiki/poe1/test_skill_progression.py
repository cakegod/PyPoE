from __future__ import annotations

from collections import OrderedDict
from types import SimpleNamespace

import pytest

from PyPoE.game.constants.poe1 import ATTRIBUTES
from PyPoE.game.formats.translations import TranslationFile
from PyPoE.wiki.poe1 import skills

_LEVEL_FOUR = 4
_FOUR_PLAYER_LEVEL = 4
_STAT_VALUE_TEN = 10


def _identity(text: str) -> str:
    return text


def test_sparse_effect_and_stat_rows_carry_forward_independently(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    parser = object.__new__(skills.SkillParser)
    parser.lang = "English"
    tf = TranslationFile()
    tf.read('description\n 1 damage\n 1\n # "Damage {0}"\n'.encode("utf-16"))
    monkeypatch.setattr(parser, "tc", {"gem_stat_descriptions.csd": tf}, raising=False)
    monkeypatch.setattr(skills.parser, "process_keywords", _identity)
    effect: dict[str, object] = {
        "Id": "Sparse",
        "StatSet": {"ConstantStats": [], "ConstantStatsValues": [], "ImplicitStats": []},
        "ActiveSkill": None,
        "IsSupport": False,
        "CastTime": 500,
        "SupportGemLetter": "",
        "Attribute": ATTRIBUTES.NONE,
    }
    rows: dict[str, object] = {
        "GrantedEffect": [
            dict.fromkeys(parser._GEPL_COPY, 0)
            | {"Level": level, "PlayerLevelReq": level, "CostAmounts": [level], "CostTypes": []}
            for level in (4, 1)
        ],
        "StatSet": [
            dict.fromkeys(parser._GESSPL_COPY, 0)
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
    parser._skill(effect, fields, SimpleNamespace(store_images=False))
    assert fields["stat_text"] == "Damage (5-10)"
    assert fields["level2_cost_amounts"] == "1"
    assert fields["level3"] == _LEVEL_FOUR
    assert fields["level3_level_requirement"] == _FOUR_PLAYER_LEVEL
    assert fields["level3_stat1_value"] == _STAT_VALUE_TEN
