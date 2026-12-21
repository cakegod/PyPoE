"""Exercise saved profiles through the commands editors actually use."""

lazy from pathlib import Path

import pytest
from configobj import Section

from pypoe.cli.frontend import main_cli
from pypoe.support.settings import Settings
from pypoe.tui.session import Session
from tests.conftest import write_text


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
    write_text(profile, f"[Config]\n{key} = {value}\n", encoding="utf-8")
    settings = Settings()
    settings.load(profile)
    assert settings.get(key) == expected


def test_save_preserves_comments_unknown_settings_and_other_sections(tmp_path: Path) -> None:
    profile = tmp_path / "profile.conf"
    old = "# local profile\n[Config]\nother = keep me\n[Another]\nuser = editor\n"
    write_text(profile, old, encoding="utf-8")
    folder = tmp_path / "Path of Exile, 100% #2"
    folder.mkdir()
    command = ["--config", str(profile), "config"]
    assert main_cli([*command, "set", "poe2_data_dir", str(folder)]) == 0
    settings = Settings()
    settings.load(profile)
    assert settings.get("poe2_data_dir") == str(folder)
    assert settings.option["other"] == "keep me"
    section = settings.document["Another"]
    assert isinstance(section, Section)
    assert section["user"] == "editor"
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
    folder.mkdir()
    profile = tmp_path / "profile.conf"
    write_text(
        profile,
        "\n".join(
            [
                "[Config]",
                "language = German",
                "[Terminal]",
                "language = French",
                "theme = contrast",
                "icons = unicode",
                "artwork_bundles = download",
                "game = 1",
                "recent = gem unique",
                f"folder1 = {folder}",
                "build1 = 1.2.3.4",
                "load_cards = off",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    settings = Settings()
    settings.load(profile)
    assert settings.get("language") == "German"
    assert settings.get("theme") == "contrast"
    assert settings.get("icons") == "unicode"
    assert settings.get("artwork_bundles") == "download"
    assert settings.get("game") == "1"
    assert settings.get("recent") == "gem unique"
    assert settings.get("ggpk_path") == str(folder)
    assert settings.get("build1") == "1.2.3.4"
    assert settings.document["Terminal"] == {"load_cards": "off"}


def test_cli_and_tui_share_migrated_language_and_unset_clears_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    profile = tmp_path / "profile.conf"
    write_text(profile, "[Terminal]\nlanguage = French\n", encoding="utf-8")
    session = Session(profile, offline=True)
    session.discover()
    assert session.source.language == "French"
    assert main_cli(["--config", str(profile), "config", "get", "language"]) == 0
    assert capsys.readouterr().out.strip() == "French"
    assert main_cli(["--config", str(profile), "config", "unset", "language"]) == 0
    assert "Restored language to English." in capsys.readouterr().out
    session.discover()
    assert session.source.language == "English"
    assert main_cli(["--config", str(profile), "config", "get", "language"]) == 0
    assert capsys.readouterr().out.strip() == "English"
    assert "language = French" not in profile.read_text(encoding="utf-8")


def test_folder_settings_clear_only_their_own_saved_build(tmp_path: Path) -> None:
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    profile = tmp_path / "profile.conf"
    write_text(
        profile,
        f"[Config]\npoe2_data_dir = {first}\nbuild2 = 2.0.0\nggpk_path = {first}\nbuild1 = 1.0.0\n",
        encoding="utf-8",
    )
    settings = Settings()
    settings.load(profile)
    assert settings.set("poe2_data_dir", str(second)) == str(second)
    assert "build2" not in settings.option
    assert settings.get("build1") == "1.0.0"
    assert settings.set("ggpk_path", str(second)) == str(second)
    assert "build1" not in settings.option


def test_legacy_build_requires_the_same_canonical_folder(tmp_path: Path) -> None:
    canonical = tmp_path / "canonical"
    legacy = tmp_path / "legacy"
    canonical.mkdir()
    legacy.mkdir()
    profile = tmp_path / "profile.conf"

    write_text(
        profile,
        f"[Config]\npoe2_data_dir = {canonical}\n[Terminal]\nfolder2 = {legacy}\nbuild2 = 2.0.0\n",
        encoding="utf-8",
    )
    settings = Settings()
    settings.load(profile)
    assert settings.get("poe2_data_dir") == str(canonical)
    assert "build2" not in settings.option

    write_text(
        profile,
        f"[Config]\npoe2_data_dir = {canonical}\n[Terminal]\nbuild2 = 2.0.0\n",
        encoding="utf-8",
    )
    settings.load(profile)
    assert "build2" not in settings.option

    write_text(
        profile,
        "\n".join(
            [
                "[Config]",
                f"poe2_data_dir = {canonical}",
                "[Terminal]",
                f"folder2 = {canonical}",
                "build2 = 2.0.0",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    settings.load(profile)
    assert settings.get("build2") == "2.0.0"


def test_setting_the_same_folder_keeps_the_saved_build(tmp_path: Path) -> None:
    folder = tmp_path / "data"
    other = tmp_path / "other"
    folder.mkdir()
    other.mkdir()
    profile = tmp_path / "profile.conf"
    write_text(
        profile,
        "\n".join(
            [
                "[Config]",
                f"poe2_data_dir = {folder}",
                "build2 = 2.0.0",
                f"ggpk_path = {folder}",
                "build1 = 1.0.0",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    settings = Settings()
    settings.load(profile)
    assert settings.set("poe2_data_dir", str(folder) + "/") == str(folder)
    assert settings.get("build2") == "2.0.0"
    assert settings.set("ggpk_path", str(folder)) == str(folder)
    assert settings.get("build1") == "1.0.0"
    assert settings.set("poe2_data_dir", str(other)) == str(other)
    assert "build2" not in settings.option
    assert not bool(settings.set("ggpk_path", ""))
    assert "build1" not in settings.option


def test_persist_saves_a_supported_custom_language(tmp_path: Path) -> None:
    folder = tmp_path / "data"
    (folder / "Data" / "Balance" / "CustomLang").mkdir(parents=True)
    profile = tmp_path / "profile.conf"
    session = Session(profile, offline=True)
    session.discover(2, folder=str(folder), language="CustomLang")
    assert session.source.language == "CustomLang"

    session.persist(only={"language"})
    saved = Settings()
    saved.load(profile)
    assert saved.option["language"] == "CustomLang"
    with pytest.raises(ValueError, match="Invalid language"):
        pytest.fail(saved.set("language", "CustomLang"))

    session.persist()
    saved.load(profile)
    assert saved.option["language"] == "CustomLang"
    assert saved.get("poe2_data_dir") == str(folder)

    restored = Session(profile, offline=True)
    restored.discover()
    assert restored.source.language == "CustomLang"
    assert "language" not in restored.setting_warnings
