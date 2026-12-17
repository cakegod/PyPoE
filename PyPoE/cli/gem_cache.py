"""Disposable, local wikitext index. Never used for verification or artwork."""

import hashlib
import json
import os
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

from PyPoE import DIR, __version__
from PyPoE.game.source.manifest import load_manifest
from PyPoE.game.storage.bundle import Index
from PyPoE.wiki.poe2.gems.infobox import gem_name

# The gem renderer is small; unrelated tools and TUI modules must not invalidate
# cached gem text. Update these roots/files when the export import path changes.
_EXPORTER_DIRECTORIES = ("export", "game/formats", "game/schemas", "wiki/poe2/gems")
_EXPORTER_FILES = (
    "cli/commands/gem_package.py",
    "game/constants/poe2.py",
    "game/constants/shared.py",
    "game/simulation/mods.py",
    "game/simulation/poe2_formulas.py",
    "game/text.py",
    "support/decorators.py",
    "support/diagnostics.py",
    "support/names.py",
    "wiki/columns.py",
    "wiki/description_tags.py",
    "wiki/game_id.py",
    "wiki/images.py",
    "wiki/item_fields.py",
    "wiki/item_rules.py",
    "wiki/items.py",
    "wiki/lua_modules.py",
    "wiki/lua_tokens.py",
    "wiki/model.py",
    "wiki/numeric.py",
    "wiki/parser_base.py",
    "wiki/poe2/article.py",
    "wiki/poe2/card_art.py",
    "wiki/poe2/catalog.py",
    "wiki/poe2/item_constants.py",
    "wiki/poe2/item_infobox.py",
    "wiki/poe2/items.py",
    "wiki/poe2/keyword_links.py",
    "wiki/poe2/minion_commands.py",
    "wiki/poe2/parser.py",
    "wiki/poe2/skill_properties.py",
    "wiki/poe2/skill_stats.py",
    "wiki/poe2/skills.py",
    "wiki/selection.py",
    "wiki/skill_effects.py",
    "wiki/skill_fields.py",
    "wiki/skill_progression.py",
    "wiki/wikitext.py",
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
            raise OSError("Cannot fingerprint linked inputs")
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
                raise OSError("Cannot fingerprint linked inputs")
        if not path.exists():
            # A missing input is part of the state: creating or removing an
            # exporter module must change the stamp instead of hiding a failure.
            digest.update(("missing:" + relative).encode())
            continue
        if not path.is_dir() and not path.is_file():
            raise OSError(f"Cannot fingerprint non-file input: {path}")
        if path.is_dir():
            digest.update(("directory:" + relative).encode())
            digest.update(_stamp(path))
        else:
            st = path.stat()
            digest.update(repr((relative, st.st_size, st.st_mtime_ns, st.st_ctime_ns)).encode())
    return digest.digest()


def fingerprint(root: Path, build: str, language: str) -> str | None:
    """Reuse a build only while the client data and gem exporter inputs are unchanged."""
    try:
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
            row = db.execute(
                "SELECT text, digest FROM exports WHERE version=? AND query=?", (version, query)
            ).fetchone()
            if (
                row
                and isinstance(row[0], str)
                and hashlib.sha256(row[0].encode()).hexdigest() == row[1]
            ):
                return row[0]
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
            )
            db.executemany(
                "INSERT OR REPLACE INTO exports VALUES (?,?,?,?)",
                (
                    (query, version, text, hashlib.sha256(text.encode()).hexdigest())
                    for query, text in entries.items()
                ),
            )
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
            {key: text for key, text in self.exports.items() if self.aliases[key] < 2},
        )
