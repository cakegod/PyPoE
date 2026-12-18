import urllib.request
from pathlib import Path
from typing import NoReturn, Self

import pytest

from PyPoE.game.source import builds, discovery, fetch
from PyPoE.game.storage.bundle import Index
from PyPoE.support.settings import Settings


def test_latest_build_reads_current_json(monkeypatch: pytest.MonkeyPatch) -> None:
    class Response:
        def __enter__(self) -> Self:
            return self

        def __exit__(self, *_exc: object) -> bool:
            return False

        def read(self) -> bytes:
            return b'{"games": {"poe1": "3.30.0.9", "poe2": "1.0.0.2.5"}}'

    def read_version(request: urllib.request.Request, **_kwargs: object) -> Response:
        assert request.full_url == fetch.CURRENT_URL
        agent = request.get_header("User-agent")
        assert isinstance(agent, str)
        assert agent.startswith("PyPoE/")
        return Response()

    _ = monkeypatch.setattr(urllib.request, "urlopen", read_version)
    assert fetch.latest_build(fetch.FetchGame.POE2).value == "1.0.0.2.5"
    assert fetch.latest_build(fetch.FetchGame.POE1).value == "3.30.0.9"


def test_explicit_latest_does_not_substitute_a_different_build(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def offline(*_args: object, **_kwargs: object) -> NoReturn:
        raise OSError("offline")

    _ = monkeypatch.setattr(urllib.request, "urlopen", offline)
    for game in fetch.FetchGame:
        with pytest.raises(RuntimeError, match=r"offline.*--patch BUILD"):
            _ = fetch.latest_build(game)


def test_poe2_cache_uses_default_build_not_highest_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ = monkeypatch.chdir(tmp_path)
    _ = monkeypatch.delenv("PYPOE2_DATA_DIR", raising=False)
    _ = monkeypatch.setattr(discovery, "DEFAULT_CACHE_POE2", tmp_path / "patches")
    pinned = builds.PatchVersion("1.0.1")
    _ = monkeypatch.setattr(discovery, "DEFAULT_BUILD", pinned)
    root = tmp_path / "patches"
    for name in ("0.9.9", "0.10.0", "here-be-dragons", "0.11.0", pinned.value, "2.0.0.1"):
        index = root / name / Index.PATH
        _ = index.parent.mkdir(parents=True)
        if name != "0.11.0":
            _ = index.touch()
    assert discovery.resolve_data_root(poe2=True) == root / pinned.value
    assert next(discovery._cached_roots(root, None)) == root / "2.0.0.1"
    assert (
        discovery.resolve_data_root(poe2=True, patch=builds.PatchVersion("0.9.9")) == root / "0.9.9"
    )


def test_checkout_cache_is_found_outside_the_checkout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    checkout = tmp_path / "checkout"
    _ = monkeypatch.setattr(discovery, "DIR", str(checkout / "PyPoE"))
    _ = monkeypatch.chdir(tmp_path)
    patch = builds.PatchVersion("1.2.3")
    index = checkout / builds.DEFAULT_CACHE_POE2 / patch.value / Index.PATH
    _ = index.parent.mkdir(parents=True)
    _ = index.touch()
    assert discovery.resolve_data_root(poe2=True, patch=patch) == index.parents[1]


@pytest.mark.parametrize("poe2", [False, True])
def test_explicit_build_ignores_local_overrides_and_never_uses_another_patch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, poe2: bool
) -> None:
    _ = monkeypatch.chdir(tmp_path)
    _ = monkeypatch.setattr(discovery, "DIR", str(tmp_path / "PyPoE"))
    _ = monkeypatch.setenv("PYPOE2_DATA_DIR", str(tmp_path / "not-the-build"))
    config = Settings()
    config.option["poe2_data_dir"] = config.option["ggpk_path"] = "missing"
    cache = tmp_path / (builds.DEFAULT_CACHE_POE2 if poe2 else builds.DEFAULT_CACHE_POE1)
    patch = builds.PatchVersion("1.2.3")
    root = cache / patch.value
    _ = (root / ("Data/Balance" if poe2 else "Data")).mkdir(parents=True)
    assert discovery.resolve_data_root(poe2=poe2, patch=patch, settings=config) == root
    with pytest.raises(FileNotFoundError, match=r"Patch 1\.2\.4 not found"):
        _ = discovery.resolve_data_root(
            poe2=poe2, patch=builds.PatchVersion("1.2.4"), settings=config
        )


def test_poe1_discovery_rejects_a_poe2_ggpk_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ = monkeypatch.chdir(tmp_path)
    _ = monkeypatch.setattr(discovery, "DIR", str(tmp_path / "PyPoE"))
    settings = Settings()
    poe2 = tmp_path / "poe2"
    _ = (poe2 / "Data" / "Balance").mkdir(parents=True)
    settings.option["ggpk_path"] = str(poe2)

    def no_poe1(*_: object) -> None:
        return None

    _ = monkeypatch.setattr(discovery, "poe1_installation", no_poe1)
    with pytest.raises(FileNotFoundError, match="No local PoE 1 data found"):
        _ = discovery.resolve_data_root(poe2=False, settings=settings)

    poe1 = tmp_path / "poe1"
    _ = poe1.mkdir()
    settings.option["ggpk_path"] = str(poe1)
    assert discovery.resolve_data_root(poe2=False, settings=settings) == poe1


def test_poe1_only_checks_the_manifest_for_an_explicit_patch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ = monkeypatch.chdir(tmp_path)
    _ = monkeypatch.setattr(discovery, "DIR", str(tmp_path / "PyPoE"))
    patch = builds.PatchVersion("3.4.5")
    root = tmp_path / builds.DEFAULT_CACHE_POE1 / patch.value
    _ = (root / "Data").mkdir(parents=True)
    _ = (root / "manifest.json").write_text("{}", encoding="utf-8")
    assert discovery.resolve_data_root(poe2=False, settings=Settings()) == root
    with pytest.raises(ValueError, match="Invalid patch manifest"):
        _ = discovery.resolve_data_root(poe2=False, patch=patch)
