"""A new comparison may reuse source facts, never prior editorial decisions."""

import gzip
import hashlib
import json
from contextlib import ExitStack
from dataclasses import asdict
from typing import TYPE_CHECKING, cast
lazy from pathlib import Path

import pytest

from pypoe.wiki.api import Snapshot
from pypoe.wiki.poe2.article import comparison_fields, prepared_items
from pypoe.wiki.sites import POE2
lazy from tests._native import Native

from ._access import get_attribute
from ._checks import expect_result
from ._io import write_bytes as _write_bytes
from ._io import write_text as _write_text

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping


def snapshot(tmp_path: Path) -> tuple[Path, Snapshot]:
    path = tmp_path / "pages.jsonl.gz"
    page = Snapshot("Ring", 1, 2, "{{Item|name=Ring}}", "now")
    _write_bytes(path, gzip.compress((json.dumps(asdict(page)) + "\n").encode()))
    report = {
        "wiki": POE2.api,
        "source": "live",
        "pages": 1,
        "complete_namespaces": [0],
        "snapshot_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }
    _write_text(path.with_name("report.json"), json.dumps(report))
    return path, page


@pytest.mark.shared_native
def test_prepared_copy_needs_the_original_integrity_and_namespace_checks(
    native: Native | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pypoe.wiki.release import indexes

    monkeypatch.setattr(indexes, "CACHE", tmp_path / "cache")
    path, page = snapshot(tmp_path)
    expect_result(indexes.index_snapshot(path, POE2))
    with ExitStack() as stack:
        wiki = indexes.indexed_snapshot(stack, path, POE2)
        assert wiki is not None
        assert wiki.pages == {"Ring": page}
        assert wiki.complete == {0}
        assert prepared_items.get() == {page.text: {"name": "Ring"}}
        assert comparison_fields(page.text)["name"] == "Ring"
    assert prepared_items.get() is None
    if native is not None:
        from tests._native import _transport

        assert native("snapshot.index", str(path), str(indexes.CACHE), 2) == _transport(
            [{"Ring": page}, [0], {page.text: {"name": "Ring"}}]
        )
    _write_bytes(path, path.read_bytes() + b"changed")
    if native is not None:
        assert "changed" in native.reject("snapshot.index", str(path), str(indexes.CACHE), 2)
    with ExitStack() as stack, pytest.raises(ValueError, match="changed"):
        expect_result(indexes.indexed_snapshot(stack, path, POE2))


@pytest.mark.shared_native
def test_tampered_index_never_supplies_a_page_or_a_generated_field(
    native: Native | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pypoe.wiki.release import indexes

    monkeypatch.setattr(indexes, "CACHE", tmp_path / "cache")
    path, _ = snapshot(tmp_path)
    expect_result(indexes.index_snapshot(path, POE2))
    [stored] = indexes.CACHE.iterdir()
    _write_bytes(stored, stored.read_bytes()[:-2])
    with ExitStack() as stack:
        assert indexes.indexed_snapshot(stack, path, POE2) is None
    assert prepared_items.get() is None
    if native is not None:
        assert native("snapshot.index", str(path), str(indexes.CACHE), 2) == None


@pytest.mark.shared_native
def test_client_index_is_discarded_when_a_bundle_or_its_manifest_changes(
    native: Native | None, tmp_path: Path
) -> None:
    from pypoe.game.source.builds import PatchVersion
    from pypoe.wiki.release.client_index import client_key

    patch = PatchVersion("1.0.0.5.2")
    directory = tmp_path / "Bundles2"
    directory.mkdir()
    manifest = tmp_path / "manifest.json"
    files = {}
    for name in ("_.index.bin", "Tiny.bundle.bin"):
        _write_bytes(directory / name, b"test")
        files["Bundles2/" + name] = {"size": 4, "sha256": hashlib.sha256(b"test").hexdigest()}
    _write_text(manifest, json.dumps({"patch": patch.value, "tables": {}, "files": files}))
    original = client_key(tmp_path, patch)
    assert original
    assert original == client_key(tmp_path, patch)
    if native is not None:
        initial = native("cache.client", str(tmp_path), patch.value)
        assert initial
        assert initial == native("cache.client", str(tmp_path), patch.value)
    _write_bytes(directory / "Tiny.bundle.bin", b"diff")
    assert original != client_key(tmp_path, patch)
    if native is not None:
        assert initial != native("cache.client", str(tmp_path), patch.value)
    (directory / "_.index.bin").unlink()
    assert client_key(tmp_path, patch) is None
    if native is not None:
        assert native("cache.client", str(tmp_path), patch.value) is None


@pytest.mark.shared_native
def test_saved_pixel_fingerprints_are_checked_for_each_file_and_never_blindly_reused(
    native: Native | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from PIL import Image

    from pypoe.wiki import artwork
    from pypoe.wiki.release import indexes
    from pypoe.wiki.release.preview_images import PreviewImages

    monkeypatch.setattr(indexes, "CACHE", tmp_path / "cache")
    path = tmp_path / "images" / "Oil.png"
    path.parent.mkdir()
    Image.new("RGBA", (108, 108), "blue").save(path)
    png = path.read_bytes()
    row = {
        "name": path.name,
        "sha1": hashlib.sha1(png, usedforsecurity=False).hexdigest(),
        "sha256": hashlib.sha256(png).hexdigest(),
    }
    index = PreviewImages(tmp_path)
    facts = index.read(tmp_path, row)
    index.save()
    assert facts == artwork.pixel_hashes(png)
    fresh = PreviewImages(tmp_path)
    read = artwork.read_image
    from unittest.mock import Mock

    logged = Mock(wraps=read)
    monkeypatch.setattr(artwork, "read_image", logged)
    assert fresh.read(tmp_path, row) == facts
    logged.assert_not_called()
    wrong = row | {"sha1": "a" * 40}
    with pytest.raises(ValueError, match="changed since preview"):
        expect_result(fresh.read(tmp_path, wrong))
    if native is not None:
        from tests._native import _transport

        assert native("art.cached", str(tmp_path), row, 2) == _transport([facts, 1])
        assert "changed since preview" in native.reject("art.cached", str(tmp_path), wrong, 1)
    _write_bytes(path, b"X" + png[1:])
    if native is not None:
        assert "changed since preview" in native.reject("art.cached", str(tmp_path), row, 1)
    with pytest.raises(ValueError, match="changed since preview"):
        expect_result(fresh.read(tmp_path, row))


@pytest.mark.shared_native
def test_pixel_comparison_is_exact_for_all_channels(native: Native | None) -> None:
    from io import BytesIO

    from PIL import Image

    from pypoe.wiki import artwork

    def png(color: tuple[int, int, int, int]) -> bytes:
        data = BytesIO()
        Image.new("RGBA", (13, 10), color).save(data, "PNG")
        return data.getvalue()

    for before, after, change in [
        ((10, 20, 30, 0), (40, 30, 20, 0), ""),
        ((10, 20, 30, 1), (10, 20, 31, 1), "color"),
        ((10, 20, 30, 2), (10, 20, 30, 1), "opacity"),
        ((10, 20, 30, 0), (10, 20, 30, 1), "outline"),
    ]:
        left, right = png(before), png(after)
        assert artwork.pixel_hashes(left).difference(artwork.pixel_hashes(right)) == change
        assert artwork.pixel_change(left, right) == change
        if native is not None:
            assert native("art.difference", left, right) == change


@pytest.mark.shared_native
def test_saved_file_resolves_only_the_actual_artwork_targets(
    native: Native | None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from typing import cast

    from pypoe.wiki.api import Snapshot
    from pypoe.wiki.release import snapshot_artwork
    from pypoe.wiki.release.log import Change, ReleaseLog
    from pypoe.wiki.sites import POE2
    from pypoe.wiki.snapshot import SnapshotWiki

    name = "Bow inventory icon.png"
    row = {
        "name": name,
        "remote_sha1": "b" * 40,
        "file_revision": 31,
        "sha1": "a" * 40,
        "sha256": "c" * 64,
        "sources": [["Art/Bow.dds", "inventory_icon"]],
        "owners": ["Bow", "Currency table"],
        "targets": ["Bow"],
        "status": "different",
    }
    revisions = {"Bow": 1, "Currency table": 2}
    plan: dict[str, object] = {"files": [row], "revisions": revisions}
    articles = {
        title: Change("items", Snapshot(title, 1, rev, "", "now"), "")
        for title, rev in revisions.items()
    }
    wiki = SnapshotWiki([Snapshot("File:" + name, 12, 31, "Summary", "now", 6)], site=POE2)
    log = cast("ReleaseLog", cast("object", None))
    evidence = cast(
        "Callable[[ReleaseLog, SnapshotWiki, dict[str, Change]], Iterable[tuple[str, Path, Mapping[str, object], set[str]]]]",
        get_attribute(snapshot_artwork, "_evidence"),
    )

    def saved_plans(_log: object) -> list[tuple[str, Path, dict[str, object]]]:
        return [("now", tmp_path, plan)]

    monkeypatch.setattr(snapshot_artwork, "saved_plans", saved_plans)
    assert list(evidence(log, wiki, articles)) == [("now", tmp_path, row, {"Bow"})]
    if native is not None:
        assert native("art.evidence", plan, wiki.pages, articles) == ["Bow"]
    row["file_revision"] = 32
    assert not list(evidence(log, wiki, articles))
    if native is not None:
        assert native("art.evidence", plan, wiki.pages, articles) == []
    expect_result(row.pop("file_revision"))
    assert not list(evidence(log, wiki, articles))
    if native is not None:
        assert native("art.evidence", plan, wiki.pages, articles) == []
    row["file_revision"] = 31
    row["targets"] = ["Not an owner"]
    assert not list(evidence(log, wiki, articles))
    if native is not None:
        assert native("art.evidence", plan, wiki.pages, articles) == []


@pytest.mark.shared_native
def test_snapshot_index_key_tracks_snapshot_and_parser_dependencies(
    native: Native | None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from pypoe.wiki.release import indexes

    versions: dict[str, int] = {}
    seen: list[str] = []

    def version(path: Path) -> tuple[str, int]:
        seen.append(path.name)
        return path.name, versions.get(path.name, 0)

    monkeypatch.setattr(indexes, "file_version", version)
    report: dict[str, object] = {"snapshot_sha256": "a" * 64}
    snapshot_key = cast(
        "Callable[[object, dict[str, object]], str]", get_attribute(indexes, "_snapshot_key")
    )
    first = snapshot_key(POE2, report)
    assert {"indexes.py", "history.py", "snapshot.py", "api.py", "sites.py", "article.py"} <= set(
        seen
    )
    versions["snapshot.py"] = 1
    assert snapshot_key(POE2, report) != first
    versions["api.py"] = 1
    assert snapshot_key(POE2, report) != first
    if native is not None:
        for current in ({}, {"snapshot.py": 1}, {"snapshot.py": 1, "api.py": 1}):
            versions.clear()
            versions.update(current)
            assert native("snapshot.key", 2, report, current) == snapshot_key(POE2, report)


@pytest.mark.shared_native
def test_index_snapshot_skips_recursive_parse_errors(
    native: Native | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pypoe.wiki.release import indexes

    monkeypatch.setattr(indexes, "CACHE", tmp_path / "cache")
    path, page = snapshot(tmp_path)

    def fail(_text: str) -> None:
        raise RecursionError("deep template")

    monkeypatch.setattr(indexes, "comparison_fields", fail)
    index = indexes.index_snapshot(path, POE2)
    assert index.pages == [page]
    assert index.fields == {}
    if native is not None:
        from tests._native import _transport

        assert native("snapshot.fields", [page], 1, [0]) == _transport([[page], [], []])


@pytest.mark.shared_native
def test_parallel_snapshot_fields_keep_page_indices_and_skip_invalid_articles(
    native: Native | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pypoe.wiki.release import indexes
    from pypoe.wiki.snapshot import SnapshotWiki

    path, _ = snapshot(tmp_path)
    pages = [
        Snapshot(f"Item {i}", i, 1, "{{Item|name=" + str(i) + "}}", "now") for i in range(1, 72)
    ]
    pages.insert(1, Snapshot("Prose", 100, 1, "No template", "now"))
    pages.insert(33, Snapshot("Broken", 101, 1, "{{Item|name=A|name=B}}", "now"))
    wiki = SnapshotWiki(pages)
    monkeypatch.setattr(indexes, "_parser_workers", lambda: 2)
    result = indexes.index_snapshot(path, POE2, wiki=wiki)
    expected = [
        (i, {"name": str(page.page_id)})
        for i, page in enumerate(pages)
        if page.title.startswith("Item ")
    ]
    assert list(result.fields.items()) == expected
    assert not result.removals
    if native is not None:
        assert native("snapshot.fields", pages, 2, []) == [
            json.loads(json.dumps([asdict(p) for p in pages])),
            [list(r) for r in expected],
            [],
        ]
