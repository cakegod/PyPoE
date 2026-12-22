import urllib.request
from typing import NoReturn, Self
lazy from pathlib import Path

import pytest

from pypoe.game.source import builds, discovery, fetch
from pypoe.game.storage.bundle import Index
from pypoe.support.settings import Settings
from tests.conftest import write_text
lazy from tests._native import Native


@pytest.mark.shared_native
def test_latest_build_reads_current_json(
    native: Native | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Response:
        def __enter__(self) -> Self:
            return self

        def __exit__(self, *_exc: object) -> bool:
            return False

        @staticmethod
        def read() -> bytes:
            return b'{"games": {"poe1": "3.30.0.9", "poe2": "1.0.0.2.5"}}'

    def read_version(request: urllib.request.Request, **_kwargs: object) -> Response:
        assert request.full_url == fetch.CURRENT_URL
        agent = request.get_header("User-agent")
        assert isinstance(agent, str)
        assert agent.startswith("PyPoE/")
        return Response()

    monkeypatch.setattr(urllib.request, "urlopen", read_version)
    assert fetch.latest_build(fetch.FetchGame.POE2).value == "1.0.0.2.5"
    assert fetch.latest_build(fetch.FetchGame.POE1).value == "3.30.0.9"
    if native is not None:
        for game, version in ((1, "3.30.0.9"), (2, "1.0.0.2.5")):
            result = native("cache.latest", game, Response.read(), None)
            assert isinstance(result, list)
            assert result[:2] == [version, fetch.CURRENT_URL]
            assert result[2].startswith("PyPoE/")


@pytest.mark.shared_native
def test_explicit_latest_does_not_substitute_a_different_build(
    native: Native | None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def offline(*_args: object, **_kwargs: object) -> NoReturn:
        raise OSError("offline")

    monkeypatch.setattr(urllib.request, "urlopen", offline)
    for game in fetch.FetchGame:
        with pytest.raises(RuntimeError, match=r"offline.*--patch BUILD"):
            pytest.fail(str(fetch.latest_build(game)))
    if native is not None:
        for game_id in (1, 2):
            reason = native.reject("cache.latest", game_id, b"", "offline")
            assert "offline" in reason
            assert "--patch BUILD" in reason


@pytest.mark.shared_native
def test_poe2_cache_uses_default_build_not_highest_version(
    native: Native | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("PYPOE2_DATA_DIR", raising=False)
    monkeypatch.setattr(discovery, "DEFAULT_CACHE_POE2", tmp_path / "patches")
    pinned = builds.PatchVersion("1.0.1")
    monkeypatch.setattr(discovery, "DEFAULT_BUILD", pinned)
    root = tmp_path / "patches"
    for name in ("0.9.9", "0.10.0", "here-be-dragons", "0.11.0", pinned.value, "2.0.0.1"):
        index = root / name / Index.PATH
        index.parent.mkdir(parents=True)
        if name != "0.11.0":
            index.touch()
    assert discovery.resolve_data_root(poe2=True) == root / pinned.value
    assert discovery.cached_roots(poe2=True)[0] == root / "2.0.0.1"
    assert (
        discovery.resolve_data_root(poe2=True, patch=builds.PatchVersion("0.9.9")) == root / "0.9.9"
    )
    if native is not None:
        assert native("cache.default", str(root), pinned.value, "0.9.9") == [
            str(root / pinned.value),
            str(root / "2.0.0.1"),
            str(root / "0.9.9"),
        ]


@pytest.mark.shared_native
def test_checkout_cache_is_found_outside_the_checkout(
    native: Native | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    checkout = tmp_path / "checkout"
    monkeypatch.setattr(discovery, "DIR", str(checkout / "PyPoE"))
    monkeypatch.chdir(tmp_path)
    patch = builds.PatchVersion("1.2.3")
    index = checkout / builds.DEFAULT_CACHE_POE2 / patch.value / Index.PATH
    index.parent.mkdir(parents=True)
    index.touch()
    assert discovery.resolve_data_root(poe2=True, patch=patch) == index.parents[1]
    if native is not None:
        assert native("cache.folder", 2, str(checkout), patch.value, None) == str(index.parents[1])


@pytest.mark.parametrize("poe2_mode", [0, 1])
@pytest.mark.shared_native
def test_explicit_build_ignores_local_overrides_and_never_uses_another_patch(
    native: Native | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, poe2_mode: int
) -> None:
    poe2 = bool(poe2_mode)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(discovery, "DIR", str(tmp_path / "PyPoE"))
    monkeypatch.setenv("PYPOE2_DATA_DIR", str(tmp_path / "not-the-build"))
    config = Settings()
    config.option["poe2_data_dir"] = config.option["ggpk_path"] = "missing"
    cache = tmp_path / (builds.DEFAULT_CACHE_POE2 if poe2 else builds.DEFAULT_CACHE_POE1)
    patch = builds.PatchVersion("1.2.3")
    root = cache / patch.value
    (root / ("Data/Balance" if poe2 else "Data")).mkdir(parents=True)
    assert discovery.resolve_data_root(poe2=poe2, patch=patch, settings=config) == root
    with pytest.raises(FileNotFoundError, match=r"Patch 1\.2\.4 not found"):
        pytest.fail(
            str(
                discovery.resolve_data_root(
                    poe2=poe2, patch=builds.PatchVersion("1.2.4"), settings=config
                )
            )
        )
    if native is not None:
        assert native("cache.folder", poe2_mode + 1, str(tmp_path), patch.value, "missing") == str(
            root
        )
        assert "Patch 1.2.4 not found" in native.reject(
            "cache.folder", poe2_mode + 1, str(tmp_path), "1.2.4", "missing"
        )


@pytest.mark.shared_native
def test_poe1_discovery_rejects_a_poe2_ggpk_path(
    native: Native | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(discovery, "DIR", str(tmp_path / "PyPoE"))
    settings = Settings()
    poe2 = tmp_path / "poe2"
    (poe2 / "Data" / "Balance").mkdir(parents=True)
    settings.option["ggpk_path"] = str(poe2)

    def no_poe1(*_: object) -> None:
        return None

    monkeypatch.setattr(discovery, "poe1_installation", no_poe1)
    with pytest.raises(FileNotFoundError, match="No local PoE 1 data found"):
        pytest.fail(str(discovery.resolve_data_root(poe2=False, settings=settings)))

    poe1 = tmp_path / "poe1"
    poe1.mkdir()
    settings.option["ggpk_path"] = str(poe1)
    assert discovery.resolve_data_root(poe2=False, settings=settings) == poe1
    if native is not None:
        assert "No local PoE 1 data found" in native.reject(
            "cache.folder", 1, str(tmp_path), None, str(poe2)
        )
        assert native("cache.folder", 1, str(tmp_path), None, str(poe1)) == str(poe1)


@pytest.mark.shared_native
def test_poe1_only_checks_the_manifest_for_an_explicit_patch(
    native: Native | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(discovery, "DIR", str(tmp_path / "PyPoE"))
    patch = builds.PatchVersion("3.4.5")
    root = tmp_path / builds.DEFAULT_CACHE_POE1 / patch.value
    (root / "Data").mkdir(parents=True)
    write_text(root / "manifest.json", "{}", encoding="utf-8")
    assert discovery.resolve_data_root(poe2=False, settings=Settings()) == root
    with pytest.raises(ValueError, match="Invalid patch manifest"):
        pytest.fail(str(discovery.resolve_data_root(poe2=False, patch=patch)))
    if native is not None:
        assert native("cache.folder", 1, str(tmp_path), None, None) == str(root)
        assert "Invalid patch manifest" in native.reject(
            "cache.folder", 1, str(tmp_path), patch.value, None
        )
