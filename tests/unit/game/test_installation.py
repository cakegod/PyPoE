"""Installation discovery without requiring an installed game or a Windows host."""

from PyPoE.game import installation
from PyPoE.game.constants import DISTRIBUTOR
from PyPoE.game.storage.bundle import Index


def test_standalone_client_is_found_with_default_schema(tmp_path, monkeypatch):
    (tmp_path / "Content.ggpk").touch()
    monkeypatch.setattr(installation, "_registry", lambda key, name, **kwargs: tmp_path)
    assert installation.poe1_installation() == tmp_path
    assert installation.poe1_installation(DISTRIBUTOR.GARENA) == tmp_path


def test_steam_uses_extra_libraries_and_skips_empty_installs(tmp_path, monkeypatch):
    steam = tmp_path / "Steam"
    library = tmp_path / "My Games"
    client = "steamapps/common/Path of Exile"
    (steam / client).mkdir(parents=True)
    (steam / "steamapps/libraryfolders.vdf").write_text(
        f'"1"\n{{\n\t"path"\t"{library.as_posix()}"\n}}\n', encoding="utf-8"
    )
    index = library / client / Index.PATH
    index.parent.mkdir(parents=True)
    index.touch()
    monkeypatch.setattr(installation, "_registry", lambda *args, **kwargs: tmp_path / "missing")
    monkeypatch.setattr(installation, "_steam_roots", lambda: iter([steam]))
    assert installation.poe1_installation() == library / client
    assert installation.poe1_installation(DISTRIBUTOR.GGG) is None


def test_malformed_steam_configuration_is_ignored(tmp_path):
    folders = tmp_path / "steamapps/libraryfolders.vdf"
    folders.parent.mkdir()
    folders.write_bytes(b"\xff")
    assert list(installation._steam_libraries(tmp_path)) == [tmp_path]
