"""Exercise saved profiles through the commands editors actually use."""

from pathlib import Path

import pytest

from PyPoE.cli.frontend import main_cli
from PyPoE.support.settings import Settings
from PyPoE.tui.session import Session


@pytest.mark.parametrize(
    ("key", "value", "expected"),
    [
        ("distributor", "2", "STEAM"),
        ("distributor", "DISTRIBUTOR.INTERNATIONAL", "INTERNATIONAL"),
        ("language", "french", "French"),
        ("language", "japanese", "Japanese"),
    ],
)
def test_read_existing_values(tmp_path: Path, key: str, value: str, expected: str) -> None:
    profile = tmp_path / "profile.conf"
    _ = profile.write_text(f"[Config]\n{key} = {value}\n", encoding="utf-8")
    settings = Settings()
    _ = settings.load(profile)
    assert settings.get(key) == expected


def test_save_preserves_comments_unknown_settings_and_other_sections(tmp_path: Path) -> None:
    profile = tmp_path / "profile.conf"
    old = "# local profile\n[Config]\nother = keep me\n[Another]\nuser = editor\n"
    _ = profile.write_text(old, encoding="utf-8")
    folder = tmp_path / "Path of Exile, 100% #2"
    _ = folder.mkdir()
    command = ["--config", str(profile), "config"]
    assert main_cli([*command, "set", "poe2_data_dir", str(folder)]) == 0
    settings = Settings()
    _ = settings.load(profile)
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
        ("distributor", "__class__", "STEAM"),
        ("distributor", "123", "STEAM"),
        ("ggpk_path", "missing", "Folder not found"),
        ("poe2_data_dir", "https://example.org", "Folder not found"),
    ],
)
def test_invalid_setting_suggests_a_fix_without_saving(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], key: str, value: str, hint: str
) -> None:
    path = tmp_path / "profile.conf"
    assert main_cli(["config", "set", key, value, "--config", str(path)]) == 1
    assert hint in capsys.readouterr().err
    assert not path.exists()


@pytest.mark.parametrize(
    ("key", "value", "hint"),
    [
        ("theme", "broken", "wraeclast"),
        ("icons", "broken", "nerd"),
        ("artwork_bundles", "broken", "local"),
        ("game", "3", "1, 2"),
    ],
)
def test_invalid_tui_preference_is_rejected_by_shared_schema(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], key: str, value: str, hint: str
) -> None:
    path = tmp_path / "profile.conf"
    assert main_cli(["config", "set", key, value, "--config", str(path)]) == 1
    assert hint in capsys.readouterr().err
    assert not path.exists()


def test_legacy_terminal_preferences_migrate_without_overwriting_canonical(tmp_path: Path) -> None:
    folder = tmp_path / "data"
    _ = folder.mkdir()
    profile = tmp_path / "profile.conf"
    _ = profile.write_text(
        "[Config]\nlanguage = German\n[Terminal]\n"
        "language = French\ntheme = contrast\nicons = unicode\n"
        "artwork_bundles = download\ngame = 1\nrecent = gem unique\n"
        f"folder1 = {folder}\nbuild1 = 1.2.3.4\nload_cards = off\n",
        encoding="utf-8",
    )
    settings = Settings()
    _ = settings.load(profile)
    assert settings.get("language") == "German"
    assert settings.get("theme") == "contrast"
    assert settings.get("icons") == "unicode"
    assert settings.get("artwork_bundles") == "download"
    assert settings.get("game") == "1"
    assert settings.get("recent") == "gem unique"
    assert settings.get("ggpk_path") == str(folder)
    assert settings.get("build1") == "1.2.3.4"
    assert settings.document["Terminal"] == {"load_cards": "off"}
    assert "language" not in settings.document["Terminal"]


def test_cli_and_tui_share_migrated_language_and_unset_clears_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    profile = tmp_path / "profile.conf"
    _ = profile.write_text("[Terminal]\nlanguage = French\n", encoding="utf-8")
    session = Session(profile, offline=True)
    _ = session.discover()
    assert session.source.language == "French"
    assert main_cli(["--config", str(profile), "config", "get", "language"]) == 0
    assert capsys.readouterr().out.strip() == "French"
    assert main_cli(["--config", str(profile), "config", "unset", "language"]) == 0
    assert "Restored language to English." in capsys.readouterr().out
    _ = session.discover()
    assert session.source.language == "English"
    assert main_cli(["--config", str(profile), "config", "get", "language"]) == 0
    assert capsys.readouterr().out.strip() == "English"
    assert "language = French" not in profile.read_text(encoding="utf-8")


def test_folder_settings_clear_only_their_own_saved_build(tmp_path: Path) -> None:
    first = tmp_path / "first"
    second = tmp_path / "second"
    _ = first.mkdir()
    _ = second.mkdir()
    profile = tmp_path / "profile.conf"
    _ = profile.write_text(
        f"[Config]\npoe2_data_dir = {first}\nbuild2 = 2.0.0\nggpk_path = {first}\nbuild1 = 1.0.0\n",
        encoding="utf-8",
    )
    settings = Settings()
    _ = settings.load(profile)
    _ = settings.set("poe2_data_dir", str(second))
    assert "build2" not in settings.option
    assert settings.get("build1") == "1.0.0"
    _ = settings.set("ggpk_path", str(second))
    assert "build1" not in settings.option


def test_legacy_build_requires_the_same_canonical_folder(tmp_path: Path) -> None:
    canonical = tmp_path / "canonical"
    legacy = tmp_path / "legacy"
    _ = canonical.mkdir()
    _ = legacy.mkdir()
    profile = tmp_path / "profile.conf"

    _ = profile.write_text(
        f"[Config]\npoe2_data_dir = {canonical}\n[Terminal]\nfolder2 = {legacy}\nbuild2 = 2.0.0\n",
        encoding="utf-8",
    )
    settings = Settings()
    _ = settings.load(profile)
    assert settings.get("poe2_data_dir") == str(canonical)
    assert "build2" not in settings.option

    _ = profile.write_text(
        f"[Config]\npoe2_data_dir = {canonical}\n[Terminal]\nbuild2 = 2.0.0\n",
        encoding="utf-8",
    )
    _ = settings.load(profile)
    assert "build2" not in settings.option

    _ = profile.write_text(
        f"[Config]\npoe2_data_dir = {canonical}\n"
        f"[Terminal]\nfolder2 = {canonical}\nbuild2 = 2.0.0\n",
        encoding="utf-8",
    )
    _ = settings.load(profile)
    assert settings.get("build2") == "2.0.0"


def test_setting_the_same_folder_keeps_the_saved_build(tmp_path: Path) -> None:
    folder = tmp_path / "data"
    other = tmp_path / "other"
    _ = folder.mkdir()
    _ = other.mkdir()
    profile = tmp_path / "profile.conf"
    _ = profile.write_text(
        f"[Config]\npoe2_data_dir = {folder}\nbuild2 = 2.0.0\n"
        f"ggpk_path = {folder}\nbuild1 = 1.0.0\n",
        encoding="utf-8",
    )
    settings = Settings()
    _ = settings.load(profile)
    assert settings.set("poe2_data_dir", str(folder) + "/") == str(folder)
    assert settings.get("build2") == "2.0.0"
    assert settings.set("ggpk_path", str(folder)) == str(folder)
    assert settings.get("build1") == "1.0.0"
    _ = settings.set("poe2_data_dir", str(other))
    assert "build2" not in settings.option
    _ = settings.set("ggpk_path", "")
    assert "build1" not in settings.option


def test_persist_saves_a_supported_custom_language(tmp_path: Path) -> None:
    folder = tmp_path / "data"
    _ = (folder / "Data" / "Balance" / "CustomLang").mkdir(parents=True)
    profile = tmp_path / "profile.conf"
    session = Session(profile, offline=True)
    _ = session.discover(2, folder=str(folder), language="CustomLang")
    assert session.source.language == "CustomLang"

    _ = session.persist(only={"language"})
    saved = Settings()
    _ = saved.load(profile)
    assert saved.option["language"] == "CustomLang"
    with pytest.raises(ValueError, match="Invalid language"):
        _ = saved.set("language", "CustomLang")

    _ = session.persist()
    _ = saved.load(profile)
    assert saved.option["language"] == "CustomLang"
    assert saved.get("poe2_data_dir") == str(folder)

    restored = Session(profile, offline=True)
    _ = restored.discover()
    assert restored.source.language == "CustomLang"
    assert "language" not in restored.setting_warnings
