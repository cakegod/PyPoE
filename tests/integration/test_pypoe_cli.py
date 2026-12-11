"""Exercise the unified command with no user config or game installation."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from PyPoE import __version__
from PyPoE.game.formats.dat import DAT_FILE_MAGIC_NUMBER
from PyPoE.game.storage.bundle import Index

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture
def pypoe(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    env = dict(os.environ, HOME=str(home), APPDATA=str(home), PYTHONPATH=str(REPO))
    env.pop("PYPOE2_DATA_DIR", None)

    def run(*args, **overrides):
        return subprocess.run(
            [sys.executable, "-m", "PyPoE", *map(str, args)],
            env=env | overrides,
            cwd=tmp_path,
            capture_output=True,
            text=True,
            timeout=45,
        )

    return run


def test_help_and_version_do_not_need_config(pypoe, tmp_path):
    assert pypoe("--version").stdout.strip() == f"PyPoE {__version__}"
    assert not list((tmp_path / "home").iterdir())
    corrupt = tmp_path / "bad.conf"
    corrupt.write_text("[Config\nbroken", encoding="utf-8")
    result = pypoe("--config", corrupt, "dat", "json", "--help")
    assert result.returncode == 0, result.stderr
    assert "pypoe dat json out/items.json --poe2" in result.stdout
    result = pypoe("--config", corrupt, "config", "show")
    assert result.returncode == 1
    assert "Could not read config" in result.stderr
    assert "--config PATH" in result.stderr
    assert corrupt.read_text() == "[Config\nbroken"


def test_read_only_config_set_get_and_unset(pypoe, tmp_path):
    path = tmp_path / "profiles" / "local.conf"
    result = pypoe("--config", path, "config")
    assert result.returncode == 0, result.stderr
    assert "English [default]" in result.stdout
    assert not path.parent.exists()
    result = pypoe("--config", path, "config", "set", "language", "French")
    assert result.returncode == 0, result.stderr
    before = path.read_bytes()
    result = pypoe("--config", path, "config", "get", "language", "--raw")
    assert result.returncode == 0, result.stderr
    assert result.stdout == "French\n"
    assert path.read_bytes() == before
    result = pypoe("--config", path, "config", "unset", "language")
    assert result.returncode == 0, result.stderr
    assert pypoe("--config", path, "config", "get", "language", "--raw").stdout == "English\n"
    assert not list((tmp_path / "home").iterdir())


def test_dat_discovery_and_explicit_source_overrides(pypoe, tmp_path):
    cfg = tmp_path / "stale.conf"
    cfg.write_text("[Config]\npoe2_data_dir = /path/that/is/not/present\n", encoding="utf-8")
    root = tmp_path / "game data"
    file = root / "Data" / "Balance" / "ItemClasses.datc64"
    file.parent.mkdir(parents=True)
    file.write_bytes(bytes(4) + DAT_FILE_MAGIC_NUMBER)
    result = pypoe("--config", cfg, "dat", "list", "--poe2", "itemclasses.dat")
    assert result.returncode == 0, result.stderr
    assert "ItemClasses.dat" in result.stdout.splitlines()
    target = tmp_path / "new" / "outputs" / "items.json"
    result = pypoe(
        "--config",
        cfg,
        "dat",
        "json",
        target,
        "--poe2",
        "--data-dir",
        root,
        "--files",
        "itemclasses",
        PYPOE2_DATA_DIR="/invalid/environment/override",
    )
    assert result.returncode == 0, result.stderr
    assert str(root) in result.stdout
    before = target.read_bytes()
    assert json.loads(before)[0]["filename"] == "ItemClasses.dat"
    result = pypoe("dat", "json", target, "--poe2", "--data-dir", root, "--files", "ItemClasess")
    assert result.returncode == 1 and "Did you mean ItemClasses.dat" in result.stderr
    assert target.read_bytes() == before
    result = pypoe("dat", "json", target, "--poe2", "--files")
    assert result.returncode == 2 and "expected at least one argument" in result.stderr


def test_quiet_print_keeps_the_requested_page(pypoe):
    result = pypoe("--quiet", "poe2wiki", "uniques", "--name", "Widowhail", "--print")
    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith("{{Item\n")
    assert "Widowhail" in result.stdout and "Rendered" not in result.stdout


def test_fetch_check_is_config_free_and_offline(pypoe, tmp_path):
    config = tmp_path / "broken.conf"
    config.write_text("invalid config file", encoding="utf-8")
    cache = tmp_path / "custom cache"
    result = pypoe("--config", config, "fetch", "--poe2", "--cache", cache, "--check")
    assert result.returncode == 1
    assert "cache incomplete" in result.stderr and "without --check" in result.stderr
    assert not cache.exists()


def test_wiki_pin_does_not_fall_back_to_saved_data(pypoe, tmp_path):
    root = tmp_path / "data"
    root.mkdir()
    index = tmp_path / ".cache/pypoe2/99.0.0" / Index.PATH
    index.parent.mkdir(parents=True)
    index.touch()
    result = pypoe("poe2wiki", "--patch", "99.0.1", "all", PYPOE2_DATA_DIR=str(root))
    assert result.returncode == 1
    assert "pypoe fetch --poe2 --patch 99.0.1" in result.stderr


def test_wiki_diff_requires_dry_run_before_loading_data(pypoe):
    result = pypoe("poe2wiki", "ascendancy", "name", "Deadeye", "--wiki", "--wiki-diff")
    assert result.returncode == 2
    assert "--wiki-diff requires --wiki --wiki-dry-run" in result.stderr


def test_gem_export_help_shows_positional_name(pypoe):
    result = pypoe("poe2wiki", "skill", "by_gem", "--help")
    assert result.returncode == 0, result.stderr
    assert "pypoe poe2wiki skill by_gem Fireball --print" in result.stdout
    assert "by_gem name Fireball" not in result.stdout


def test_quick_unique_is_offline_and_has_clean_output(pypoe, tmp_path):
    result = pypoe("unique", "Widowhail")
    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith("{{Item\n")
    assert "Widowhail" in result.stdout
    target = tmp_path / "export" / "widowhail.wiki"
    saved = pypoe("unique", "Widowhail", "-o", target)
    assert saved.returncode == 0, saved.stderr
    assert not saved.stdout
    assert target.read_text() == result.stdout
    missing = pypoe("unique", "No Such Unique", "-o", target, "--quiet")
    assert missing.returncode == 1 and "No export for 'No Such Unique'" in missing.stderr
    assert target.read_text() == result.stdout


def test_quick_table_prints_json_without_progress(pypoe, tmp_path):
    root = tmp_path / "game"
    table = root / "Data" / "Balance" / "ItemClasses.datc64"
    table.parent.mkdir(parents=True)
    table.write_bytes(bytes(4) + DAT_FILE_MAGIC_NUMBER)
    result = pypoe("table", "ItemClasses", "--data-dir", root)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)[0]["filename"] == "ItemClasses.dat"
    assert "Reading DAT tables" in result.stderr
