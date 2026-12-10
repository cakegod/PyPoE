from PyPoE.cli import data_paths
from PyPoE.game.storage.bundle import Index


def test_cache_versions_sort_numerically_and_ignore_other_folders(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("PYPOE2_DATA_DIR", raising=False)
    monkeypatch.setattr(data_paths, "DEFAULT_CACHE_POE2", tmp_path / "patches")
    root = tmp_path / "patches"
    for name in ("0.9.9", "0.10.0", "here-be-dragons", "0.11.0"):
        index = root / name / Index.PATH
        index.parent.mkdir(parents=True)
        if name != "0.11.0":
            index.touch()
    assert data_paths.resolve_data_root(poe2=True) == root / "0.10.0"
    assert (
        data_paths.resolve_data_root(poe2=True, patch=data_paths.PatchVersion("0.9.9"))
        == root / "0.9.9"
    )
