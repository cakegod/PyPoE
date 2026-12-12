import shutil

import pytest


@pytest.fixture(scope="session")
def lua() -> str:
    """Prefer Scribunto's Lua version, with fallbacks for local development."""
    for name in ("lua5.1", "luajit", "lua", "texlua"):
        if executable := shutil.which(name):
            return executable
    pytest.skip("Install Lua 5.1 to test the wiki modules")
