"""A new comparison may reuse source facts, never prior editorial decisions."""

import gzip
import hashlib
import json
from contextlib import ExitStack
from dataclasses import asdict

import pytest

from PyPoE.wiki.api import Snapshot
from PyPoE.wiki.poe2.article import comparison_fields, prepared_items
from PyPoE.wiki.sites import POE2


def snapshot(tmp_path):
    path = tmp_path / "pages.jsonl.gz"
    page = Snapshot("Ring", 1, 2, "{{Item|name=Ring}}", "now")
    path.write_bytes(gzip.compress((json.dumps(asdict(page)) + "\n").encode()))
    report = {
        "wiki": POE2.api,
        "source": "live",
        "pages": 1,
        "complete_namespaces": [0],
        "snapshot_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }
    path.with_name("report.json").write_text(json.dumps(report))
    return path, page


def test_prepared_copy_needs_the_original_integrity_and_namespace_checks(tmp_path, monkeypatch):
    from PyPoE.wiki.release import indexes

    monkeypatch.setattr(indexes, "CACHE", tmp_path / "cache")
    path, page = snapshot(tmp_path)
    indexes.index_snapshot(path, POE2)
    with ExitStack() as stack:
        wiki = indexes.indexed_snapshot(stack, path, POE2)
        assert wiki is not None
        assert wiki.pages == {"Ring": page} and wiki.complete == {0}
        assert prepared_items.get() == {page.text: {"name": "Ring"}}
        assert comparison_fields(page.text)["name"] == "Ring"
    assert prepared_items.get() is None
    path.write_bytes(path.read_bytes() + b"changed")
    with ExitStack() as stack, pytest.raises(ValueError, match="changed"):
        indexes.indexed_snapshot(stack, path, POE2)


def test_tampered_index_never_supplies_a_page_or_a_generated_field(tmp_path, monkeypatch):
    from PyPoE.wiki.release import indexes

    monkeypatch.setattr(indexes, "CACHE", tmp_path / "cache")
    path, _ = snapshot(tmp_path)
    indexes.index_snapshot(path, POE2)
    [stored] = indexes.CACHE.iterdir()
    stored.write_bytes(stored.read_bytes()[:-2])
    with ExitStack() as stack:
        assert indexes.indexed_snapshot(stack, path, POE2) is None
    assert prepared_items.get() is None


def test_client_index_is_discarded_when_a_bundle_or_its_manifest_changes(tmp_path, monkeypatch):
    from PyPoE.game.source.builds import PatchVersion
    from PyPoE.wiki.release.client_index import client_key

    patch = PatchVersion("1.0.0.5.2")
    directory = tmp_path / "Bundles2"
    directory.mkdir()
    manifest = tmp_path / "manifest.json"
    files = {}
    for name in ("_.index.bin", "Tiny.bundle.bin"):
        (directory / name).write_bytes(b"test")
        files["Bundles2/" + name] = {"size": 4, "sha256": hashlib.sha256(b"test").hexdigest()}
    manifest.write_text(json.dumps({"patch": patch.value, "tables": {}, "files": files}))
    original = client_key(tmp_path, patch)
    assert original and original == client_key(tmp_path, patch)
    (directory / "Tiny.bundle.bin").write_bytes(b"diff")
    assert original != client_key(tmp_path, patch)
    (directory / "_.index.bin").unlink()
    assert client_key(tmp_path, patch) is None
