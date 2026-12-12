import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("invalid_config", [False, True])
def test_library_and_config_import_do_not_touch_config_or_warning_policy(tmp_path, invalid_config):
    home = tmp_path / "home"
    home.mkdir()
    env = dict(os.environ, HOME=str(home), APPDATA=str(home))
    existing = []
    if invalid_config:
        # Importing CLI modules should neither parse this nor rewrite it.
        app_dir = home / ("PyPoE" if os.name == "nt" else ".PyPoE")
        app_dir.mkdir()
        config = app_dir / "exporter.conf"
        config.write_text("this is not valid INI\n", encoding="utf-8")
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

                from PyPoE.cli import export_config
                assert (warnings.showwarning, warnings.formatwarning) == (show, fmt)
                assert export_config.config.filename is None
                assert not export_config.config.option
                from pathlib import Path
                assert Path(export_config.CONFIG_PATH).parent == Path(PyPoE.APP_DIR)
                """),
        ],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    files = list(home.rglob("*"))
    assert [path.read_bytes() for path in files if path.is_file()] == existing
    if not invalid_config:
        assert files == []
