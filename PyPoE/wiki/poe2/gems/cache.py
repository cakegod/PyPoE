"""Disposable, local wikitext index. Never used for verification or artwork."""

import hashlib
import json
import os
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path
from typing import cast

from PyPoE import DIR, __version__
from PyPoE.game.source.manifest import load_manifest
from PyPoE.game.storage.bundle import Index
from PyPoE.wiki.poe2.gems.infobox import gem_name

_ALIAS_COLLISION_LIMIT = 2

# Hash production exporter and preview roots only. A narrower hand-maintained
# import list let cached previews and gem text survive dependency changes.
_EXPORTER_DIRECTORIES = (
    "export",
    "game",
    "resources",
    "support",
    "table_export",
    "wiki",
)
_EXPORTER_FILES = (
    "cli/commands/gem_audit.py",
    "cli/commands/gem_package.py",
    "cli/commands/gem_review.py",
    "cli/data_paths.py",
    "cli/gem_cache.py",
    "tui/gem_reader.py",
)


def _stamp(folder: Path) -> bytes:
    # scandir avoids constructing and stat-ing every Path twice on each hit.
    with os.scandir(folder) as files:
        entries = sorted(files, key=lambda entry: entry.name)
    digest = hashlib.sha256()
    for entry in entries:
        if entry.name == "__pycache__":
            continue
        if entry.is_symlink():
            msg = "Cannot fingerprint linked inputs"
            raise OSError(msg)
        if entry.is_dir(follow_symlinks=False):
            digest.update(_stamp(Path(entry.path)))
        elif entry.is_file():
            st = entry.stat()
            digest.update(repr((entry.path, st.st_size, st.st_mtime_ns, st.st_ctime_ns)).encode())
    return digest.digest()


def exporter_stamp(root: Path) -> bytes:
    digest = hashlib.sha256()
    for relative in (*_EXPORTER_DIRECTORIES, *_EXPORTER_FILES):
        path = root / relative
        for parent in (path, *path.parents):
            if parent == root.parent:
                break
            if parent.is_symlink():
                msg = "Cannot fingerprint linked inputs"
                raise OSError(msg)
        if not path.exists():
            # A missing input is part of the state: creating or removing an
            # exporter module must change the stamp instead of hiding a failure.
            digest.update(("missing:" + relative).encode())
            continue
        if not path.is_dir() and not path.is_file():
            msg = f"Cannot fingerprint non-file input: {path}"
            raise OSError(msg)
        if path.is_dir():
            digest.update(("directory:" + relative).encode())
            digest.update(_stamp(path))
        else:
            st = path.stat()
            digest.update(repr((relative, st.st_size, st.st_mtime_ns, st.st_ctime_ns)).encode())
    return digest.digest()


def _manifest_fingerprint(root: Path, build: str, language: str) -> str | None:
    path = root / "manifest.json"
    manifest = load_manifest(path)
    if not manifest or manifest.patch.value != build or Index.PATH not in manifest.files:
        return None
    if (root / "Data").exists() or (root / "Content.ggpk").exists():
        return None
    key = hashlib.sha256(path.read_bytes())
    key.update(repr((build, language, __version__)).encode())
    key.update(_stamp(root / "Bundles2"))
    key.update(exporter_stamp(Path(DIR)))
    return key.hexdigest()


def fingerprint(root: Path, build: str, language: str) -> str | None:
    """Reuse a build only while the client data and gem exporter inputs are unchanged.

    Returns:
        The computed value.
    """
    try:
        return _manifest_fingerprint(root, build, language)
    except OSError:
        return None


def query_key(name: str, effect: str | None = None) -> str:
    if not name.casefold().startswith("metadata/"):
        name = name.casefold()
    return json.dumps([name, effect])


def read(root: Path, version: str | None, query: str) -> str | None:
    path = root / "gem-exports.sqlite3"
    if not version or not path.is_file():
        return None
    try:
        with closing(
            sqlite3.connect(path.absolute().as_uri() + "?mode=ro", uri=True, timeout=0)
        ) as db:
            row = cast(
                "tuple[object, object] | None",
                db.execute(
                    "SELECT text, digest FROM exports WHERE version=? AND query=?",
                    (version, query),
                ).fetchone(),
            )
            if row is not None:
                text, digest = row
                if (
                    isinstance(text, str)
                    and isinstance(digest, str)
                    and hashlib.sha256(text.encode()).hexdigest() == digest
                ):
                    return text
    except (sqlite3.Error, OSError):
        pass
    return None


def store(root: Path, version: str | None, entries: dict[str, str]) -> None:
    if not version or not entries:
        return
    try:
        with closing(sqlite3.connect(root / "gem-exports.sqlite3", timeout=0)) as db, db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS exports (query TEXT PRIMARY KEY, version TEXT, text TEXT, digest TEXT)"
            ).close()
            db.executemany(
                "INSERT OR REPLACE INTO exports VALUES (?,?,?,?)",
                (
                    (query, version, text, hashlib.sha256(text.encode()).hexdigest())
                    for query, text in entries.items()
                ),
            ).close()
    except (sqlite3.Error, OSError):
        pass  # Read-only or busy cache: the client export still succeeds.


class AuditCache:
    """Stage successful renders until the full audit is known to be error-free."""

    def __init__(self) -> None:
        self.exports: dict[str, str] = {}
        self.aliases: Counter[str] = Counter()

    def collect(self, metadata: str, name: str, aliases: set[str], text: str | None) -> None:
        # A held draft still makes another base's matching alias ambiguous.
        self.aliases.update(query_key(alias) for alias in aliases)
        if text is None:
            return
        for key in (metadata, name, gem_name(name)):
            self.exports[query_key(key)] = text

    def save(self, root: Path, version: str) -> None:
        store(
            root,
            version,
            {
                key: text
                for key, text in self.exports.items()
                if self.aliases[key] < _ALIAS_COLLISION_LIMIT
            },
        )
