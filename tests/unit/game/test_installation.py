"""Installation discovery without requiring an installed game or a Windows host."""

import hashlib
lazy from pathlib import Path

lazy import pytest

from pypoe.game import installation
from pypoe.game.constants import DISTRIBUTOR
from pypoe.game.source import steam as steam_source
from pypoe.game.storage.bundle import Index


@pytest.mark.ported("installation.goose")
def test_standalone_client_is_found_with_default_schema(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "Content.ggpk").touch()

    def registry(key: str, name: str, **kwargs: object) -> Path:
        del key, name, kwargs
        return tmp_path

    monkeypatch.setattr(installation, "_registry", registry)
    assert installation.poe1_installation() == tmp_path
    assert installation.poe1_installation(DISTRIBUTOR.GARENA) == tmp_path


@pytest.mark.ported("installation.goose")
def test_steam_uses_extra_libraries_and_skips_empty_installs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    steam = tmp_path / "Steam"
    library = tmp_path / "My Games"
    client = "steamapps/common/Path of Exile"
    (steam / client).mkdir(parents=True)
    assert (steam / "steamapps/libraryfolders.vdf").write_text(
        f'"1"\n{{\n\t"path"\t"{library.as_posix()}"\n}}\n', encoding="utf-8"
    ) is not None
    index = library / client / Index.PATH
    index.parent.mkdir(parents=True)
    index.touch()

    def missing_registry(*args: object, **kwargs: object) -> Path:
        del args, kwargs
        return tmp_path / "missing"

    monkeypatch.setattr(installation, "_registry", missing_registry)
    monkeypatch.setattr(installation, "_steam_roots", lambda: iter([steam]))
    assert installation.poe1_installation() == library / client
    assert installation.poe1_installation(DISTRIBUTOR.GGG) is None


@pytest.mark.ported("installation.goose")
def test_malformed_steam_configuration_is_ignored(tmp_path: Path) -> None:
    folders = tmp_path / "steamapps/libraryfolders.vdf"
    folders.parent.mkdir()
    assert folders.write_bytes(b"\xff") is not None
    assert list(installation.steam_libraries(tmp_path)) == [tmp_path]


@pytest.mark.ported("installation.goose")
def test_texture_fallback_requires_the_same_game_and_exact_bundle_index(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "build"
    steam = tmp_path / "Steam"
    game = steam / "steamapps/common/Path of Exile 2"
    monkeypatch.setattr(installation, "_steam_roots", lambda: iter([steam]))
    for folder in (root, game):
        index = folder / Index.PATH
        index.parent.mkdir(parents=True)
        assert index.write_bytes(b"selected build") is not None
    digest = hashlib.sha256(b"selected build").hexdigest()
    assert steam_source.matching_steam_client(root, 2, digest) == game
    assert steam_source.matching_steam_client(root, 1, digest) is None
    assert steam_source.matching_steam_client(game, 2, digest) is None
    assert (game / Index.PATH).write_bytes(b"another build!") is not None
    assert steam_source.matching_steam_client(root, 2, digest) is None
