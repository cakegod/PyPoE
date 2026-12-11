"""Exercise the local Skill module with a Lua runtime, without a wiki server."""

import shutil
import subprocess
from pathlib import Path

import pytest


def test_skill_progression_stat_columns():
    lua = shutil.which("luajit") or shutil.which("lua")
    if lua is None:
        pytest.skip("Lua not installed")
    root = Path(__file__).resolve().parents[4]
    module = root / ".wiki" / "Module:Skill.lua"
    fixture = Path(__file__).with_name("fixtures") / "skill_progression.lua"
    subprocess.run([lua, str(fixture), str(module)], check=True, timeout=10)
