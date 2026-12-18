"""Verify standalone skill export against synthetic, schema-backed client rows."""

from collections.abc import Callable
from pathlib import Path

import pytest

from PyPoE.export.context import DataContext
from PyPoE.game.schemas import load_for_poe2_patch
from PyPoE.game.source.builds import DEFAULT_BUILD
from PyPoE.wiki.skill_fields import POE2_FIELDS
from tests.conftest import CliResult


def _level(owner, number: int, power, stat="echo_power"):
    return dict.fromkeys(POE2_FIELDS.stat_fields, 0) | {
        "StatSet": owner,
        "GemLevel": number,
        "FloatStats": [{"Id": stat}],
        "BaseResolvedValues": [power],
        "AdditionalStats": [],
        "AdditionalStatsValues": [],
    }


@pytest.fixture
def skill_tables(dat_tables, monkeypatch: pytest.MonkeyPatch):
    rr = dat_tables(load_for_poe2_patch(DEFAULT_BUILD))
    active = rr.add(
        "ActiveSkills.dat64",
        *(
            {"Id": name, "DisplayedName": name, "StatDescription": "echo.csd"}
            for name in ("Echo", "Broken", "Embedded", "Gap", "Orphan")
        ),
    )
    sets = rr.add(
        "GrantedEffectStatSets.dat64",
        *(
            {
                "Id": key,
                "ConstantStats": [],
                "ConstantStatsValues": [],
                "ImplicitStats": [],
                "IgnoredStats": [],
            }
            for key in ("EchoStats", "BrokenStats", "GapStats", "PulseStats")
        ),
    )
    effects = rr.add(
        "GrantedEffects.dat64",
        *(
            {
                "Id": key,
                "ActiveSkill": active[skill],
                "StatSet": sets[owner],
                "AdditionalStatSets": [],
                "IsSupport": False,
                "CastTime": 1000,
                "CostTypes": [],
            }
            for key, skill, owner in (
                ("EchoPlayer", 0, 0),
                ("BrokenPlayer", 1, 1),
                ("EmbeddedPlayer", 2, 0),
                ("GapPlayer", 3, 2),
                ("EchoGemPlayer", 0, 0),
            )
        ),
    )
    rr.add(
        "GemEffects.dat64",
        {"Id": "EmbeddedGem", "GrantedEffect": effects[2]},
        {"Id": "EchoGem", "GrantedEffect": effects[4]},
    )
    rr.add("GrantedEffectQualityStats.dat64")
    rr.add(
        "GrantedEffectsPerLevel.dat64",
        *(
            dict.fromkeys(POE2_FIELDS.effect_fields, 0)
            | {"GrantedEffect": effects[i], "Level": n, "CostAmounts": []}
            for i, levels in ((0, (2, 1)), (1, (2,)), (3, (3, 1)))
            for n in levels
        ),
    )
    rr.add(
        "GrantedEffectStatSetsPerLevel.dat64",
        *(
            _level(sets[i], n, 10 * n)
            for i, levels in ((0, (2, 1)), (1, (2,)), (2, (3, 1)))
            for n in levels
        ),
    )
    monkeypatch.setattr(DataContext, "relational_reader", lambda *_args, **_kwargs: rr)
    return rr


@pytest.fixture
def skill_client(tmp_path: Path, skill_tables):
    root = tmp_path / "client"
    descriptions = root / "Data" / "StatDescriptions"
    descriptions.mkdir(parents=True)
    _ = (descriptions / "echo.csd").write_text(
        'description\n 1 echo_power\n 1\n # "Echo power {0}"\n'
        'description\n 1 pulse_power\n 1\n # "Pulse power {0}"\n',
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
def test_exact_skill_failure_writes_nothing(
    exporter_cli: Callable[..., CliResult], skill_client, tmp_path: Path, selectors, reason: str
) -> None:
    out = tmp_path / "drafts"
    result = exporter_cli(*skill_client, *selectors, "--output-dir", out, "--quiet")
    assert result.returncode == 1
    assert not result.stdout
    assert reason in result.stderr
    assert "Traceback" not in result.stderr
    assert not out.exists()


def test_bulk_skills_keep_valid_drafts_and_separate_exclusions_from_failures(
    exporter_cli: Callable[..., CliResult], skill_client, tmp_path: Path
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


def test_missing_secondary_level_is_not_a_zero_even_with_identical_wikitext(
    exporter_cli: Callable[..., CliResult], skill_client, skill_tables
) -> None:
    effect = skill_tables["GrantedEffects.dat64"][0]
    child = skill_tables["GrantedEffectStatSets.dat64"][3]
    effect["AdditionalStatSets"].append(child)

    def export(*secondary):
        skill_tables.add(
            "GrantedEffectStatSetsPerLevel.dat64",
            _level(effect["StatSet"], 2, 20),
            _level(effect["StatSet"], 1, 10),
            *(_level(child, n, value, "pulse_power") for n, value in secondary),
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
