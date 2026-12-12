from PyPoE.cli import data_paths, fetch
from PyPoE.game.storage.bundle import Index


def test_latest_build_reads_current_json(monkeypatch):
    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self):
            return b'{"games": {"poe1": "3.30.0.9", "poe2": "1.0.0.2.5"}}'

    def read_version(request, **kwargs):
        assert request.full_url == fetch.CURRENT_URL
        assert request.get_header("User-agent").startswith("PyPoE/")
        return Response()

    monkeypatch.setattr(fetch.urllib.request, "urlopen", read_version)
    assert fetch.latest_build(fetch.FetchGame.POE2).value == "1.0.0.2.5"
    assert fetch.latest_build(fetch.FetchGame.POE1).value == "3.30.0.9"


def test_latest_build_falls_back_to_the_same_game(monkeypatch, capsys):
    def offline(*args, **kwargs):
        raise OSError("offline")

    monkeypatch.setattr(fetch.urllib.request, "urlopen", offline)
    assert fetch.latest_build(fetch.FetchGame.POE2) == data_paths.DEFAULT_BUILD
    assert fetch.latest_build(fetch.FetchGame.POE1) == data_paths.DEFAULT_BUILD_POE1
    warnings = capsys.readouterr().err
    assert "offline" in warnings
    assert data_paths.DEFAULT_BUILD.value in warnings
    assert data_paths.DEFAULT_BUILD_POE1.value in warnings


def test_poe2_cache_uses_default_build_not_highest_version(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("PYPOE2_DATA_DIR", raising=False)
    monkeypatch.setattr(data_paths, "DEFAULT_CACHE_POE2", tmp_path / "patches")
    pinned = data_paths.PatchVersion("1.0.1")
    monkeypatch.setattr(data_paths, "DEFAULT_BUILD", pinned)
    root = tmp_path / "patches"
    for name in ("0.9.9", "0.10.0", "here-be-dragons", "0.11.0", pinned.value, "2.0.0.1"):
        index = root / name / Index.PATH
        index.parent.mkdir(parents=True)
        if name != "0.11.0":
            index.touch()
    assert data_paths.resolve_data_root(poe2=True) == root / pinned.value
    assert next(data_paths._cached_roots(root, None)) == root / "2.0.0.1"
    assert (
        data_paths.resolve_data_root(poe2=True, patch=data_paths.PatchVersion("0.9.9"))
        == root / "0.9.9"
    )
