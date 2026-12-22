"""Verify standalone skill export against synthetic, schema-backed client rows."""

from typing import TYPE_CHECKING, Protocol, cast
lazy from pathlib import Path

import pytest

from pypoe.export.context import DataContext
from pypoe.game.schemas import load_for_poe2_patch
from pypoe.game.source.builds import DEFAULT_BUILD
from pypoe.wiki.skill_fields import POE2_FIELDS
lazy from pypoe.game.formats.dat import Table
lazy from pypoe.game.schemas.fields import Specification
lazy from tests._exchange import Command
lazy from tests.conftest import CliResult

from ._checks import expect_result
from ._io import write_text as _write_text

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from pypoe.game.formats.dat import DatCell


def _row(**fields: object) -> dict[str, object]:
    return fields


def _row_from(base: Mapping[str, object], **fields: object) -> dict[str, object]:
    return {**base, **fields}


def _list_cell(value: DatCell) -> list[DatCell]:
    assert isinstance(value, list)
    return cast("list[DatCell]", value)


class _Tables(Protocol):
    def add(self, name: str, *rows: Mapping[str, object]) -> Table: ...

    def __getitem__(self, name: str) -> Table: ...


def _level(
    owner: object, number: int, power: object, stat: str = "echo_power"
) -> dict[str, object]:
    result: dict[str, object] = dict.fromkeys(POE2_FIELDS.stat_fields, 0)
    result.update(
        {
            "StatSet": owner,
            "GemLevel": number,
            "FloatStats": [{"Id": stat}],
            "BaseResolvedValues": [power],
            "AdditionalStats": [],
            "AdditionalStatsValues": [],
        }
    )
    return result


@pytest.fixture
def skill_tables(
    dat_tables: Callable[[Specification], _Tables], monkeypatch: pytest.MonkeyPatch
) -> _Tables:
    rr = dat_tables(load_for_poe2_patch(DEFAULT_BUILD))
    active = rr.add(
        "ActiveSkills.dat64",
        *(
            _row(Id=name, DisplayedName=name, StatDescription="echo.csd")
            for name in ("Echo", "Broken", "Embedded", "Gap", "Orphan")
        ),
    )
    sets = rr.add(
        "GrantedEffectStatSets.dat64",
        *(
            _row(
                Id=key,
                ConstantStats=[],
                ConstantStatsValues=[],
                ImplicitStats=[],
                IgnoredStats=[],
            )
            for key in ("EchoStats", "BrokenStats", "GapStats", "PulseStats")
        ),
    )
    effects = rr.add(
        "GrantedEffects.dat64",
        *(
            _row(
                Id=key,
                ActiveSkill=active[skill],
                StatSet=sets[owner],
                AdditionalStatSets=[],
                IsSupport=False,
                CastTime=1000,
                CostTypes=[],
            )
            for key, skill, owner in (
                ("EchoPlayer", 0, 0),
                ("BrokenPlayer", 1, 1),
                ("EmbeddedPlayer", 2, 0),
                ("GapPlayer", 3, 2),
                ("EchoGemPlayer", 0, 0),
            )
        ),
    )
    expect_result(
        rr.add(
            "GemEffects.dat64",
            {"Id": "EmbeddedGem", "GrantedEffect": effects[2]},
            {"Id": "EchoGem", "GrantedEffect": effects[4]},
        )
    )
    expect_result(rr.add("GrantedEffectQualityStats.dat64"))
    expect_result(
        rr.add(
            "GrantedEffectsPerLevel.dat64",
            *(
                _row_from(
                    dict.fromkeys(POE2_FIELDS.effect_fields, 0),
                    GrantedEffect=effects[i],
                    Level=n,
                    CostAmounts=[],
                )
                for i, levels in ((0, (2, 1)), (1, (2,)), (3, (3, 1)))
                for n in levels
            ),
        )
    )
    expect_result(
        rr.add(
            "GrantedEffectStatSetsPerLevel.dat64",
            *(
                _level(sets[i], n, 10 * n)
                for i, levels in ((0, (2, 1)), (1, (2,)), (2, (3, 1)))
                for n in levels
            ),
        )
    )

    def reader(*_args: object, **_kwargs: object) -> _Tables:
        return rr

    monkeypatch.setattr(DataContext, "relational_reader", reader)
    return rr


@pytest.fixture
def skill_client(
    tmp_path: Path, skill_tables: _Tables, native_cli: Path | None, command_io: Command
) -> tuple[str | Path, ...]:
    root = tmp_path / "client"
    if native_cli is not None:
        from .._binary import write_client

        command_io.prepare = lambda: write_client(skill_tables, root)
    descriptions = root / "Data" / "StatDescriptions"
    descriptions.mkdir(parents=True)
    _write_text(
        descriptions / "echo.csd",
        'description\n 1 echo_power\n 1\n # "Echo power {0}"\ndescription\n 1 pulse_power\n 1\n # "Pulse power {0}"\n',
        encoding="utf-16",
    )
    return ("skill", "export", "--data-dir", root, "--patch", DEFAULT_BUILD.value)


@pytest.mark.parametrize(
    ("selectors", "reason"),
    [
        (("Echo", "Broken"), "BrokenPlayer"),
        (("Echo", "Orphan"), "Orphan"),
        (("Echo", "Embedded"), "pypoe gem export"),
        (("--id", "EchoPlayer", "--id", "BrokenPlayer"), "BrokenPlayer"),
        (("--id", "EchoPlayer", "--id", "EmbeddedPlayer"), "pypoe gem export"),
    ],
)
@pytest.mark.shared_cli
def test_exact_skill_failure_writes_nothing(
    exporter_cli: Callable[..., CliResult],
    skill_client: tuple[str | Path, ...],
    tmp_path: Path,
    selectors: tuple[str, ...],
    reason: str,
) -> None:
    out = tmp_path / "drafts"
    result = exporter_cli(*skill_client, *selectors, "--output-dir", out, "--quiet")
    assert result.returncode == 1
    assert not result.stdout
    assert reason in result.stderr
    assert "Traceback" not in result.stderr
    assert not out.exists()


@pytest.mark.shared_cli
def test_bulk_skills_keep_valid_drafts_and_separate_exclusions_from_failures(
    exporter_cli: Callable[..., CliResult], skill_client: tuple[str | Path, ...], tmp_path: Path
) -> None:
    out = tmp_path / "drafts"
    result = exporter_cli(*skill_client, "--all", "--output-dir", out)
    assert result.returncode == 1
    assert not result.stdout
    assert "Failed to render 1" in result.stderr
    assert "BrokenPlayer" in result.stderr
    assert "Skipped 2" in result.stderr
    assert "EmbeddedPlayer" in result.stderr
    assert "EchoGemPlayer" in result.stderr
    assert "Traceback" not in result.stderr
    assert sorted(p.name for p in out.iterdir()) == [
        "skill_EchoPlayer.txt",
        "skill_GapPlayer - review.txt",
    ]
    # One active name has both a gem and a standalone effect.
    echo = exporter_cli(*skill_client, "Echo", "--quiet")
    assert echo.returncode == 0
    assert not echo.stderr
    assert (
        echo.stdout.rstrip() == (out / "skill_EchoPlayer.txt").read_text(encoding="utf-8").rstrip()
    )
    assert "EchoPlayer" in echo.stdout
    assert "EchoGemPlayer" not in echo.stdout
    gap = exporter_cli(*skill_client, "--id", "GapPlayer", "--quiet")
    assert gap.returncode == 0
    assert "Missing primary level 2" in gap.stderr
    assert "level1" in gap.stdout
    assert "level2" not in gap.stdout
    assert "Review " not in gap.stdout
    window = exporter_cli(*skill_client, "--rows", "0", "3", "--quiet")
    assert window.returncode == 1
    assert window.stdout == echo.stdout
    assert "BrokenPlayer" in window.stderr
    assert "GapPlayer" not in window.stderr


@pytest.mark.shared_cli
def test_missing_secondary_level_is_not_a_zero_even_with_identical_wikitext(
    exporter_cli: Callable[..., CliResult],
    skill_client: tuple[str | Path, ...],
    skill_tables: _Tables,
) -> None:
    effect = skill_tables["GrantedEffects.dat64"][0]
    child = skill_tables["GrantedEffectStatSets.dat64"][3]
    _list_cell(effect["AdditionalStatSets"]).append(child)

    def export(*secondary: tuple[int, int]) -> CliResult:
        expect_result(
            skill_tables.add(
                "GrantedEffectStatSetsPerLevel.dat64",
                _level(effect["StatSet"], 2, 20),
                _level(effect["StatSet"], 1, 10),
                *(_level(child, n, value, "pulse_power") for n, value in secondary),
            )
        )
        result = exporter_cli(*skill_client, "Echo", "--quiet")
        assert result.returncode == 0, result.stderr
        return result

    zero = export((2, 0), (1, 30))
    missing = export((1, 30))
    assert missing.stdout == zero.stdout
    assert "Pulse power (30-0)" in missing.stdout
    assert not zero.stderr
    assert "Review skill_EchoPlayer.txt" in missing.stderr
    assert "Missing secondary levels (PulseStats): 2" in missing.stderr


@pytest.mark.parametrize(
    "case",
    [
        (7, 7, "Echo power 10", {"static_stat1_value": 10}),
        (-3, -3, "", {}),
        (None, 7, "Echo power (3-10)", {"level1_stat1_value": 3, "level2_stat1_value": 10}),
    ],
)
@pytest.mark.shared_cli
def test_overlapping_constant_and_level_stats_use_the_combined_value(
    exporter_cli: Callable[..., CliResult],
    skill_client: tuple[str | Path, ...],
    skill_tables: _Tables,
    case: tuple[int | None, int, str, dict[str, int]],
) -> None:
    first, second, line, expected = case
    owner = skill_tables["GrantedEffectStatSets.dat64"][0]
    stats = _list_cell(owner["ConstantStats"])
    values = _list_cell(owner["ConstantStatsValues"])
    stats.append(skill_tables.add("Stats.dat64", {"Id": "echo_power"})[0])
    values.append(3)
    level_one = _level(owner, 1, first)
    if first is None:
        level_one.update(FloatStats=[], BaseResolvedValues=[])
    expect_result(
        skill_tables.add("GrantedEffectStatSetsPerLevel.dat64", level_one, _level(owner, 2, second))
    )
    result = exporter_cli(*skill_client, "--id", "EchoPlayer", "--quiet")
    assert result.returncode == 0, result.stderr
    if line:
        assert f"|stat_text = {line}\n" in result.stdout
        for key, amount in expected.items():
            assert f"|{key} = {amount}\n" in result.stdout
    else:
        assert "Echo power" not in result.stdout
        assert "echo_power" not in result.stdout


@pytest.mark.parametrize(
    "case",
    [
        ((7, 7), "10"),
        ((-3, -3), "0"),
        ((-3, 7), "(0-10)"),
        ((7, -3), "(10-0)"),
        ((None, None), "3"),
    ],
)
@pytest.mark.shared_cli
def test_compound_description_keeps_its_companion_at_every_level(
    exporter_cli: Callable[..., CliResult],
    skill_client: tuple[str | Path, ...],
    skill_tables: _Tables,
    tmp_path: Path,
    case: tuple[tuple[int | None, int | None], str],
) -> None:
    deltas, lower = case
    owner = skill_tables["GrantedEffectStatSets.dat64"][0]
    stats = _list_cell(owner["ConstantStats"])
    values = _list_cell(owner["ConstantStatsValues"])
    stats.extend(skill_tables.add("Stats.dat64", {"Id": "low"}, {"Id": "high"}))
    values.extend([3, 19])
    _write_text(
        tmp_path / "client/Data/StatDescriptions/echo.csd",
        'description\n 2 low high\n 1\n # # "Damage {0} to {1}"\n',
        encoding="utf-16",
    )
    levels: list[Mapping[str, object]] = []
    for n, delta in enumerate(deltas, 1):
        row = _level(owner, n, delta, "low")
        if delta is None:
            row.update(FloatStats=[], BaseResolvedValues=[])
        levels.append(row)
    expect_result(skill_tables.add("GrantedEffectStatSetsPerLevel.dat64", *levels))
    result = exporter_cli(*skill_client, "--id", "EchoPlayer", "--quiet")
    assert result.returncode == 0, result.stderr
    assert f"|stat_text = Damage {lower} to 19\n" in result.stdout
    assert not result.stderr


@pytest.mark.parametrize(
    "case",
    [(1000, {"static_duration": 1}), (2000, {"level1_duration": 1, "level2_duration": 2})],
)
@pytest.mark.shared_cli
def test_duration_field_is_independent_of_translation_group(
    exporter_cli: Callable[..., CliResult],
    skill_client: tuple[str | Path, ...],
    skill_tables: _Tables,
    tmp_path: Path,
    case: tuple[int, dict[str, int]],
) -> None:
    second, expected = case
    owner = skill_tables["GrantedEffectStatSets.dat64"][0]
    stats = _list_cell(owner["ConstantStats"])
    values = _list_cell(owner["ConstantStatsValues"])
    stats.append(skill_tables.add("Stats.dat64", {"Id": "extra"})[0])
    values.append(0)
    _write_text(
        tmp_path / "client/Data/StatDescriptions/echo.csd",
        'description\n 2 base_skill_effect_duration extra\n 1\n # # "Duration {0}, extra {1}"\n',
        encoding="utf-16",
    )
    expect_result(
        skill_tables.add(
            "GrantedEffectStatSetsPerLevel.dat64",
            _level(owner, 1, 1000, "base_skill_effect_duration"),
            _level(owner, 2, second, "base_skill_effect_duration"),
        )
    )
    result = exporter_cli(*skill_client, "--id", "EchoPlayer", "--quiet")
    assert result.returncode == 0, result.stderr
    for key, amount in expected.items():
        assert f"|{key} = {amount}\n" in result.stdout
    assert not result.stderr
