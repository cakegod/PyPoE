"""Exercise saved profiles through the commands editors actually use."""

import pytest

from PyPoE.cli.frontend import main_cli
from PyPoE.cli.settings import Settings


@pytest.mark.parametrize(
    ("key", "value", "expected"),
    [
        ("version", "1", "STABLE"),
        ("version", "VERSION.GENERATED", "GENERATED"),
        ("version", "16", "POE2"),
        ("distributor", "2", "STEAM"),
        ("distributor", "DISTRIBUTOR.INTERNATIONAL", "INTERNATIONAL"),
        ("language", "french", "French"),
    ],
)
def test_read_existing_values(tmp_path, key, value, expected):
    profile = tmp_path / "profile.conf"
    profile.write_text(f"[Config]\n{key} = {value}\n", encoding="utf-8")
    settings = Settings()
    settings.load(profile)
    assert settings.get(key) == expected


def test_save_preserves_comments_unknown_settings_and_other_sections(tmp_path):
    profile = tmp_path / "profile.conf"
    old = "# local profile\n[Config]\nother = keep me\n[Another]\nuser = editor\n"
    profile.write_text(old, encoding="utf-8")
    folder = tmp_path / "Path of Exile, 100% #2"
    folder.mkdir()
    command = ["--config", str(profile), "settings"]
    assert main_cli([*command, "set", "poe2_data_dir", str(folder)]) == 0
    settings = Settings()
    settings.load(profile)
    assert settings.get("poe2_data_dir") == str(folder)
    assert settings.option["other"] == "keep me"
    assert settings.document["Another"]["user"] == "editor"
    assert "# local profile" in profile.read_text(encoding="utf-8")
    assert main_cli([*command, "unset", "poe2_data_dir"]) == 0
    assert profile.read_text(encoding="utf-8") == old


@pytest.mark.parametrize(
    ("key", "value", "hint"),
    [
        ("language", "france", "French"),
        ("language", "bad, input", "Choose from"),
        ("version", "POE3", "STABLE"),
        ("version", "__class__", "STABLE"),
        ("distributor", "123", "STEAM"),
        ("ggpk_path", "missing", "Folder not found"),
        ("poe2_data_dir", "https://example.org", "Folder not found"),
    ],
)
def test_invalid_setting_suggests_a_fix_without_saving(tmp_path, capsys, key, value, hint):
    path = tmp_path / "profile.conf"
    assert main_cli(["settings", "set", key, value, "--config", str(path)]) == 1
    assert hint in capsys.readouterr().err
    assert not path.exists()
