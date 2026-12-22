from collections import OrderedDict
from types import SimpleNamespace
from typing import TYPE_CHECKING, Protocol

import pytest

from pypoe.export.context import DataContext
from pypoe.export.options import BuilderOptions
from pypoe.game.constants.poe1 import ATTRIBUTES
from pypoe.game.formats.translations import TranslationFile
from pypoe.game.schemas import load
from pypoe.wiki.poe1 import parser as poe1_parser
from pypoe.wiki.poe1 import skills
from pypoe.wiki.poe2.article import ArticleTemplate
from tests.conftest import write_text

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping
    from pathlib import Path

    from pypoe.game.formats.dat import DatRecord, Table
    from pypoe.game.schemas.fields import Specification
    from tests.conftest import CliResult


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


@pytest.mark.shared_native("_TestSkillParser.skill")
@pytest.mark.usefixtures("compare_builders")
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


@pytest.mark.parametrize("duplicate", ["", "Level", "GemLevel"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("client_commands")
def test_skill_export_refuses_ambiguous_source_levels(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    exporter_cli: Callable[..., CliResult],
    dat_tables: Callable[[Specification], _TestTables],
    duplicate: str,
) -> None:
    data = tmp_path / "Data"
    data.mkdir()
    scripts = tmp_path / "Metadata" / "StatDescriptions"
    scripts.mkdir(parents=True)
    write_text(
        scripts / "gem_stat_descriptions.csd",
        'description\n 1 damage\n 1\n # "Damage {0}"\n',
        encoding="utf-16",
    )
    rr = dat_tables(load())
    owner = rr.add("GrantedEffectStatSets.dat64", {"Id": "SparseStats"})[0]
    effect = rr.add(
        "GrantedEffects.dat64",
        {
            "Id": "SparseSkill",
            "StatSet1": owner,
            "CastTime": 500,
            "Attribute": ATTRIBUTES.NONE,
        },
    )[0]
    parser = object.__new__(_TestSkillParser)
    timing = [
        dict.fromkeys(parser.gepl_columns(), 0)
        | {
            "GrantedEffect": effect,
            "Level": n,
            "PlayerLevelReq": n,
            "CostAmounts": [n],
            "CostTypes": [],
        }
        for n in (4, 1)
    ]
    progression = [
        dict.fromkeys(parser.gesspl_columns(), 0)
        | {
            "StatSet": owner,
            "GemLevel": n,
            "PlayerLevelReq": n + 1,
            "FloatStats": [{"Id": "damage"}],
            "BaseResolvedValues": [n * 5],
        }
        for n in (1, 2)
    ]
    if duplicate == "Level":
        timing.append(timing[-1] | {"CostAmounts": [99]})
    elif duplicate == "GemLevel":
        progression.append(progression[0] | {"BaseResolvedValues": [99]})
    _ = rr.add("GrantedEffectsPerLevel.dat64", *timing)
    _ = rr.add("GrantedEffectStatSetsPerLevel.dat64", *progression)
    _ = rr.add("GemEffects.dat64")
    _ = rr.add("GrantedEffectQualityStats.dat64")

    def relational_reader(*_args: object, **_kwargs: object) -> _TestTables:
        return rr

    monkeypatch.setattr(DataContext, "relational_reader", relational_reader)
    monkeypatch.setattr(DataContext, "quantifiers", {})
    result = exporter_cli(
        "skill", "export", "--game", 1, "--data-dir", tmp_path, "--id", "SparseSkill"
    )
    if duplicate:
        assert result.returncode == 1, result.stdout
        assert f"duplicate {duplicate} 1" in result.stderr
        assert not result.stdout
    else:
        assert result.returncode == 0, result.stderr
        fields = ArticleTemplate.read(result.stdout, "Skill").fields
        assert fields["stat_text"] == "Damage (5-10)"
        assert fields["level2_cost_amounts"] == "1"
        assert fields["level3"] == "4"
        assert fields["level3_stat1_value"] == "10"
