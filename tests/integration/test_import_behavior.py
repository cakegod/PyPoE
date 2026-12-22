import os
import sys
import textwrap
from pathlib import Path

import pytest

from tests._process import run_process
from tests.conftest import write_text

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("invalid_config", [False, True])
@pytest.mark.obsolete(
    "Python package imports and legacy Python module aliases remain covered by the Python distribution tests."
)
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

    result = run_process(
        [
            sys.executable,
            "-c",
            textwrap.dedent("""\
                import warnings

                filters = warnings.filters.copy()
                show, fmt = warnings.showwarning, warnings.formatwarning
                import pypoe
                assert warnings.filters == filters
                assert (warnings.showwarning, warnings.formatwarning) == (show, fmt)

                from pypoe.support import settings
                assert (warnings.showwarning, warnings.formatwarning) == (show, fmt)
                assert settings.config.filename is None
                assert not settings.config.option
                from pathlib import Path
                assert settings.default_path().parent == Path(pypoe.APP_DIR)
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


@pytest.mark.obsolete(
    "Python package imports and legacy Python module aliases remain covered by the Python distribution tests."
)
def test_game_and_gem_libraries_do_not_load_cli_or_publisher() -> None:
    result = run_process(
        [
            sys.executable,
            "-c",
            textwrap.dedent("""\
                import sys
                from pypoe.game.source import builds, discovery, fetch, manifest
                from pypoe.table_export import json, parquet, plan
                from pypoe.wiki.poe2 import gem_projection
                from pypoe.wiki.poe2.gems import checks, comparison, source

                assert 'pypoe.cli' not in sys.modules
                assert 'pypoe.wiki.poe2.publishing' not in sys.modules
                assert 'pyarrow' not in sys.modules
                """),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.obsolete(
    "Python package imports and legacy Python module aliases remain covered by the Python distribution tests."
)
def test_legacy_package_alias_maps_to_pypoe() -> None:
    result = run_process(
        [
            sys.executable,
            "-c",
            textwrap.dedent("""\
                import sys
                assert "pypoe" not in sys.modules
                assert "pypoe_legacy" not in sys.modules
                import PyPoE
                import pypoe
                assert PyPoE is pypoe
                from PyPoE.wiki import api
                import pypoe.wiki.api
                assert api is pypoe.wiki.api
                assert api.__name__ == "pypoe.wiki.api"
                assert api.__spec__.name == "pypoe.wiki.api"
                import PyPoE.game.formats.dat
                import pypoe.game.formats.dat
                assert PyPoE.game.formats.dat is pypoe.game.formats.dat
                assert PyPoE.game.formats.dat.__spec__.name == "pypoe.game.formats.dat"
                """),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.obsolete(
    "The python -m PyPoE launcher is a compatibility entry point in the Python distribution."
)
def test_legacy_package_module_entrypoint() -> None:
    result = run_process(
        [sys.executable, "-m", "PyPoE", "--version"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.startswith("PyPoE ")
    assert not result.stderr
