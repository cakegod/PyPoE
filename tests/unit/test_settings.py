"""Exercise saved profiles through the commands editors actually use."""

lazy from pathlib import Path

import pytest
from configobj import Section

from pypoe.support.settings import Settings
from pypoe.tui.session import Session
from tests.conftest import write_text
lazy from tests._native import Native
lazy from tests.integration._typing import ExporterCli


@pytest.mark.parametrize(
    ("key", "value", "expected"),
    [
        ("distributor", "2", "STEAM"),
        ("distributor", "DISTRIBUTOR.INTERNATIONAL", "INTERNATIONAL"),
        ("language", "french", "French"),
        ("language", "japanese", "Japanese"),
    ],
)
@pytest.mark.shared_cli
def test_read_existing_values(
    tmp_path: Path, exporter_cli: ExporterCli, key: str, value: str, expected: str
) -> None:
    profile = tmp_path / "profile.conf"
    write_text(profile, f"[Config]\n{key} = {value}\n", encoding="utf-8")
    settings = Settings()
    settings.load(profile)
    assert settings.get(key) == expected
    result = exporter_cli("--config", profile, "config", "get", key)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == expected


@pytest.mark.shared_cli
def test_save_preserves_comments_unknown_settings_and_other_sections(
    tmp_path: Path, exporter_cli: ExporterCli
) -> None:
    profile = tmp_path / "profile.conf"
    old = "# local profile\n[Config]\nother = keep me\n[Another]\nuser = editor\n"
    write_text(profile, old, encoding="utf-8")
    folder = tmp_path / "Path of Exile, 100% #2"
    folder.mkdir()
    command = ["--config", str(profile), "config"]
    assert exporter_cli(*command, "set", "poe2_data_dir", folder).returncode == 0
    settings = Settings()
    settings.load(profile)
    assert settings.get("poe2_data_dir") == str(folder)
    assert settings.option["other"] == "keep me"
    section = settings.document["Another"]
    assert isinstance(section, Section)
    assert section["user"] == "editor"
    assert "# local profile" in profile.read_text(encoding="utf-8")
    assert exporter_cli(*command, "unset", "poe2_data_dir").returncode == 0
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
@pytest.mark.shared_cli
def test_invalid_setting_suggests_a_fix_without_saving(
    tmp_path: Path, exporter_cli: ExporterCli, key: str, value: str, hint: str
) -> None:
    path = tmp_path / "profile.conf"
    result = exporter_cli("config", "set", key, value, "--config", path)
    assert result.returncode == 1
    assert hint in result.stderr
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
@pytest.mark.shared_cli
def test_invalid_tui_preference_is_rejected_by_shared_schema(
    tmp_path: Path, exporter_cli: ExporterCli, key: str, value: str, hint: str
) -> None:
    path = tmp_path / "profile.conf"
    result = exporter_cli("config", "set", key, value, "--config", path)
    assert result.returncode == 1
    assert hint in result.stderr
    assert not path.exists()


@pytest.mark.shared_native
def test_legacy_terminal_preferences_migrate_without_overwriting_canonical(
    native: Native | None, tmp_path: Path
) -> None:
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
    if native is not None:
        changes = []
        assert native("settings.read", str(profile), changes) == dict(settings.option)
    assert settings.get("language") == "German"
    assert settings.get("theme") == "contrast"
    assert settings.get("icons") == "unicode"
    assert settings.get("artwork_bundles") == "download"
    assert settings.get("game") == "1"
    assert settings.get("recent") == "gem unique"
    assert settings.get("ggpk_path") == str(folder)
    assert settings.get("build1") == "1.2.3.4"
    assert settings.document["Terminal"] == {"load_cards": "off"}


@pytest.mark.shared_cli
def test_cli_and_tui_share_migrated_language_and_unset_clears_it(
    tmp_path: Path, exporter_cli: ExporterCli
) -> None:
    profile = tmp_path / "profile.conf"
    write_text(profile, "[Terminal]\nlanguage = French\n", encoding="utf-8")
    session = Session(profile, offline=True)
    session.discover()
    assert session.source.language == "French"
    read = exporter_cli("--config", profile, "config", "get", "language")
    assert read.returncode == 0
    assert read.stdout.strip() == "French"
    unset = exporter_cli("--config", profile, "config", "unset", "language")
    assert unset.returncode == 0
    assert "Restored language to English." in unset.stdout
    session.discover()
    assert session.source.language == "English"
    read = exporter_cli("--config", profile, "config", "get", "language")
    assert read.returncode == 0
    assert read.stdout.strip() == "English"
    assert "language = French" not in profile.read_text(encoding="utf-8")


@pytest.mark.shared_native
def test_folder_settings_clear_only_their_own_saved_build(
    native: Native | None, tmp_path: Path
) -> None:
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
    if native is not None:
        changes = []
        assert native("settings.read", str(profile), changes) == dict(settings.option)
    assert settings.set("poe2_data_dir", str(second)) == str(second)
    if native is not None:
        changes.append(["poe2_data_dir", str(second)])
        assert native("settings.read", str(profile), changes) == dict(settings.option)
    assert "build2" not in settings.option
    assert settings.get("build1") == "1.0.0"
    assert settings.set("ggpk_path", str(second)) == str(second)
    if native is not None:
        changes.append(["ggpk_path", str(second)])
        assert native("settings.read", str(profile), changes) == dict(settings.option)
    assert "build1" not in settings.option


@pytest.mark.shared_native
def test_legacy_build_requires_the_same_canonical_folder(
    native: Native | None, tmp_path: Path
) -> None:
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
    if native is not None:
        changes = []
        assert native("settings.read", str(profile), changes) == dict(settings.option)
    assert settings.get("poe2_data_dir") == str(canonical)
    assert "build2" not in settings.option

    write_text(
        profile,
        f"[Config]\npoe2_data_dir = {canonical}\n[Terminal]\nbuild2 = 2.0.0\n",
        encoding="utf-8",
    )
    settings.load(profile)
    if native is not None:
        changes = []
        assert native("settings.read", str(profile), changes) == dict(settings.option)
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
    if native is not None:
        changes = []
        assert native("settings.read", str(profile), changes) == dict(settings.option)
    assert settings.get("build2") == "2.0.0"


@pytest.mark.shared_native
def test_setting_the_same_folder_keeps_the_saved_build(
    native: Native | None, tmp_path: Path
) -> None:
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
    if native is not None:
        changes = []
        assert native("settings.read", str(profile), changes) == dict(settings.option)
    assert settings.set("poe2_data_dir", str(folder) + "/") == str(folder)
    if native is not None:
        changes.append(["poe2_data_dir", str(folder) + "/"])
        assert native("settings.read", str(profile), changes) == dict(settings.option)
    assert settings.get("build2") == "2.0.0"
    assert settings.set("ggpk_path", str(folder)) == str(folder)
    if native is not None:
        changes.append(["ggpk_path", str(folder)])
        assert native("settings.read", str(profile), changes) == dict(settings.option)
    assert settings.get("build1") == "1.0.0"
    assert settings.set("poe2_data_dir", str(other)) == str(other)
    if native is not None:
        changes.append(["poe2_data_dir", str(other)])
        assert native("settings.read", str(profile), changes) == dict(settings.option)
    assert "build2" not in settings.option
    assert not settings.set("ggpk_path", "")
    if native is not None:
        changes.append(["ggpk_path", ""])
        assert native("settings.read", str(profile), changes) == dict(settings.option)
    assert "build1" not in settings.option


@pytest.mark.shared_native
def test_persist_saves_a_supported_custom_language(native: Native | None, tmp_path: Path) -> None:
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
        pytest.fail(str(saved.set("language", "CustomLang")))

    session.persist()
    saved.load(profile)
    assert saved.option["language"] == "CustomLang"
    assert saved.get("poe2_data_dir") == str(folder)

    restored = Session(profile, offline=True)
    restored.discover()
    assert restored.source.language == "CustomLang"
    assert "language" not in restored.setting_warnings
    if native is not None:
        assert native("settings.custom", str(folder), "CustomLang") == [
            "CustomLang",
            False,
            "CustomLang",
            str(folder),
            [],
        ]
