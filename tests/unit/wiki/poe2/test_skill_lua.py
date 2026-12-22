"""Exercise the local Skill module with a Lua runtime, without a wiki server."""

from pathlib import Path

from tests._process import run_process

from ._checks import expect_result


def test_skill_progression_stat_columns(lua: str) -> None:
    root = Path(__file__).resolve().parents[4]
    module = root / "pypoe/wiki/poe2/site/Skill.lua"
    fixture = Path(__file__).with_name("fixtures") / "skill_progression.lua"
    expect_result(
        run_process(
            [lua, str(fixture), str(module), str(module.with_name("Item.lua"))],
            check=True,
            timeout=10,
        )
    )
