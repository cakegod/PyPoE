import urllib.request
from pathlib import Path
from typing import NoReturn, Self

import pytest

from PyPoE.game.source import discovery, fetch
from PyPoE.game.storage.bundle import Index


def test_latest_build_reads_current_json(monkeypatch: pytest.MonkeyPatch) -> None:
    class Response:
        def __enter__(self) -> Self:
            return self

        def __exit__(self, *exc: object) -> bool:
            return False

        def read(self) -> bytes:
            return b'{"games": {"poe1": "3.30.0.9", "poe2": "1.0.0.2.5"}}'

    def read_version(request: urllib.request.Request, **kwargs: object) -> Response:
        assert request.full_url == fetch.CURRENT_URL
        assert request.get_header("User-agent").startswith("PyPoE/")
        return Response()

    monkeypatch.setattr(urllib.request, "urlopen", read_version)
    assert fetch.latest_build(fetch.FetchGame.POE2).value == "1.0.0.2.5"
    assert fetch.latest_build(fetch.FetchGame.POE1).value == "3.30.0.9"


def test_explicit_latest_does_not_substitute_a_different_build(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def offline(*args: object, **kwargs: object) -> NoReturn:
        raise OSError("offline")

    monkeypatch.setattr(urllib.request, "urlopen", offline)
    for game in fetch.FetchGame:
        with pytest.raises(RuntimeError, match=r"offline.*--patch BUILD"):
            fetch.latest_build(game)


def test_poe2_cache_uses_default_build_not_highest_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("PYPOE2_DATA_DIR", raising=False)
    monkeypatch.setattr(discovery, "DEFAULT_CACHE_POE2", tmp_path / "patches")
    pinned = discovery.PatchVersion("1.0.1")
    monkeypatch.setattr(discovery, "DEFAULT_BUILD", pinned)
    root = tmp_path / "patches"
    for name in ("0.9.9", "0.10.0", "here-be-dragons", "0.11.0", pinned.value, "2.0.0.1"):
        index = root / name / Index.PATH
        index.parent.mkdir(parents=True)
        if name != "0.11.0":
            index.touch()
    assert discovery.resolve_data_root(poe2=True) == root / pinned.value
    assert next(discovery._cached_roots(root, None)) == root / "2.0.0.1"
    assert (
        discovery.resolve_data_root(poe2=True, patch=discovery.PatchVersion("0.9.9"))
        == root / "0.9.9"
    )


def test_checkout_cache_is_found_outside_the_checkout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    checkout = tmp_path / "checkout"
    monkeypatch.setattr(discovery, "DIR", str(checkout / "PyPoE"))
    monkeypatch.chdir(tmp_path)
    patch = discovery.PatchVersion("1.2.3")
    index = checkout / discovery.DEFAULT_CACHE_POE2 / patch.value / Index.PATH
    index.parent.mkdir(parents=True)
    index.touch()
    assert discovery.resolve_data_root(poe2=True, patch=patch) == index.parents[1]


@pytest.mark.parametrize("poe2", [False, True])
def test_explicit_build_ignores_local_overrides_and_never_uses_another_patch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, poe2: bool
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(discovery, "DIR", str(tmp_path / "PyPoE"))
    monkeypatch.setenv("PYPOE2_DATA_DIR", str(tmp_path / "not-the-build"))
    config = discovery.Settings()
    config.option["poe2_data_dir"] = config.option["ggpk_path"] = "missing"
    cache = tmp_path / (discovery.DEFAULT_CACHE_POE2 if poe2 else discovery.DEFAULT_CACHE_POE1)
    patch = discovery.PatchVersion("1.2.3")
    root = cache / patch.value
    (root / ("Data/Balance" if poe2 else "Data")).mkdir(parents=True)
    assert discovery.resolve_data_root(poe2=poe2, patch=patch, settings=config) == root
    with pytest.raises(FileNotFoundError, match=r"Patch 1\.2\.4 not found"):
        discovery.resolve_data_root(
            poe2=poe2, patch=discovery.PatchVersion("1.2.4"), settings=config
        )


def test_poe1_discovery_rejects_a_poe2_ggpk_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(discovery, "DIR", str(tmp_path / "PyPoE"))
    settings = discovery.Settings()
    poe2 = tmp_path / "poe2"
    (poe2 / "Data" / "Balance").mkdir(parents=True)
    settings.option["ggpk_path"] = str(poe2)
    monkeypatch.setattr(discovery, "poe1_installation", lambda *_: None)
    with pytest.raises(FileNotFoundError, match="No local PoE 1 data found"):
        discovery.resolve_data_root(poe2=False, settings=settings)

    poe1 = tmp_path / "poe1"
    poe1.mkdir()
    settings.option["ggpk_path"] = str(poe1)
    assert discovery.resolve_data_root(poe2=False, settings=settings) == poe1


def test_poe1_only_checks_the_manifest_for_an_explicit_patch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(discovery, "DIR", str(tmp_path / "PyPoE"))
    patch = discovery.PatchVersion("3.4.5")
    root = tmp_path / discovery.DEFAULT_CACHE_POE1 / patch.value
    (root / "Data").mkdir(parents=True)
    (root / "manifest.json").write_text("{}", encoding="utf-8")
    assert discovery.resolve_data_root(poe2=False, settings=discovery.Settings()) == root
    with pytest.raises(ValueError, match="Invalid patch manifest"):
        discovery.resolve_data_root(poe2=False, patch=patch)
