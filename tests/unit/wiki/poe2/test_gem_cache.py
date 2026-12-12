import json
import sqlite3
from contextlib import closing

from PyPoE.cli import gem_cache
from PyPoE.game.storage.bundle import Index


def test_cached_exports_are_scoped_and_disposable(tmp_path):
    key = gem_cache.query_key("Ice Nova")
    gem_cache.store(tmp_path, "a", {key: "text"})
    assert gem_cache.read(tmp_path, "a", gem_cache.query_key("ICE NOVA")) == "text"
    assert gem_cache.read(tmp_path, "b", key) is None
    assert gem_cache.read(tmp_path, "a", gem_cache.query_key("Ice Nova", "other")) is None
    path = tmp_path / "gem-exports.sqlite3"
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE exports SET text = 'broken'")
    assert gem_cache.read(tmp_path, "a", key) is None
    path.write_bytes(b"bad database")
    assert gem_cache.read(tmp_path, "a", key) is None
    gem_cache.store(tmp_path, "a", {key: "text"})


def test_fingerprint_tracks_client_and_exporter(tmp_path, monkeypatch):
    version = "1.0.0.1"
    source = tmp_path / "source"
    source.mkdir()
    monkeypatch.setattr(gem_cache, "DIR", str(source))
    index = tmp_path / Index.PATH
    index.parent.mkdir()
    index.write_bytes(b"index")

    def fingerprint():
        return gem_cache.fingerprint(tmp_path, version, "English")

    assert fingerprint() is None
    (tmp_path / "manifest.json").write_text(
        json.dumps(
            {"patch": version, "tables": {}, "files": {Index.PATH: {"size": 5, "sha256": "0" * 64}}}
        )
    )
    initial = fingerprint()
    assert initial and initial != gem_cache.fingerprint(tmp_path, version, "French")
    (source / "code.py").touch()
    changed = fingerprint()
    assert changed and changed != initial
    index.write_bytes(b"new index")
    assert changed != fingerprint()
