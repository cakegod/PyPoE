import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from tests.conftest import write_text

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("invalid_config", [False, True])
def test_library_and_config_import_do_not_touch_config_or_warning_policy(
    tmp_path: Path, *, invalid_config: bool
) -> None:
    home = tmp_path / "home"
    home.mkdir()
    env = dict(os.environ, HOME=str(home), APPDATA=str(home))
    existing = []
    if invalid_config:
        # Importing CLI modules should neither parse this nor rewrite it.
        app_dir = home / ("PyPoE" if os.name == "nt" else ".PyPoE")
        app_dir.mkdir()
        config = app_dir / "exporter.conf"
        write_text(config, "this is not valid INI\n", encoding="utf-8")
        existing = [config.read_bytes()]

    result = subprocess.run(
        [
            sys.executable,
            "-c",
            textwrap.dedent("""\
                import warnings

                filters = warnings.filters.copy()
                show, fmt = warnings.showwarning, warnings.formatwarning
                import PyPoE
                assert warnings.filters == filters
                assert (warnings.showwarning, warnings.formatwarning) == (show, fmt)

                from PyPoE.support import settings
                assert (warnings.showwarning, warnings.formatwarning) == (show, fmt)
                assert settings.config.filename is None
                assert not settings.config.option
                from pathlib import Path
                assert settings.default_path().parent == Path(PyPoE.APP_DIR)
                """),
        ],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    files = list(home.rglob("*"))
    assert [path.read_bytes() for path in files if path.is_file()] == existing
    if not invalid_config:
        assert files == []


def test_game_and_gem_libraries_do_not_load_cli_or_publisher() -> None:
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            textwrap.dedent("""\
                import sys
                from PyPoE.game.source import builds, discovery, fetch, manifest
                from PyPoE.table_export import json, parquet, plan
                from PyPoE.wiki.poe2 import gem_projection
                from PyPoE.wiki.poe2.gems import checks, comparison, source

                assert 'PyPoE.cli' not in sys.modules
                assert 'PyPoE.wiki.poe2.publishing' not in sys.modules
                assert 'pyarrow' not in sys.modules
                """),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
