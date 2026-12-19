"""Exercise the local Skill module with a Lua runtime, without a wiki server."""

import subprocess
from pathlib import Path

from ._checks import expect_result


def test_skill_progression_stat_columns(lua: str) -> None:
    root = Path(__file__).resolve().parents[4]
    module = root / "pypoe/wiki/poe2/site/Skill.lua"
    fixture = Path(__file__).with_name("fixtures") / "skill_progression.lua"
    expect_result(
        subprocess.run(
            [lua, str(fixture), str(module), str(module.with_name("Item.lua"))],
            check=True,
            timeout=10,
        )
    )
