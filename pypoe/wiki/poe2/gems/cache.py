"""Disposable, local wikitext index. Never used for verification or artwork."""

import hashlib
import json
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path
from typing import cast

from pypoe import DIR, __version__
from pypoe.game.source.manifest import load_manifest
from pypoe.game.storage.bundle import Index
from pypoe.support.fingerprint import fingerprint_paths, fingerprint_tree
from pypoe.wiki.poe2.gems.infobox import gem_name

_ALIAS_COLLISION_LIMIT = 2

# Explicit runtime dependency manifests for gem exports and TUI previews.
# Include every production module and resource that can change rendered output,
# and update these lists when imports change. Tests cover representative
# dependency changes and unrelated-file stability.
_GEM_DEPENDENCIES = (
    "cli/arguments.py",
    "cli/commands/gem_audit.py",
    "cli/commands/gem_package.py",
    "cli/commands/gem_review.py",
    "cli/data_paths.py",
    "cli/destinations.py",
    "export/__init__.py",
    "export/catalog.py",
    "export/context.py",
    "export/draft.py",
    "export/jobs.py",
    "export/options.py",
    "export/render.py",
    "export/result.py",
    "game/__init__.py",
    "game/constants/__init__.py",
    "game/constants/poe1.py",
    "game/constants/poe2.py",
    "game/constants/shared.py",
    "game/formats/dat.py",
    "game/formats/identity.py",
    "game/formats/idl.py",
    "game/formats/it.py",
    "game/formats/languages.py",
    "game/formats/mat_table.py",
    "game/formats/ot.py",
    "game/formats/passive_graph.py",
    "game/formats/stat_filters.py",
    "game/formats/table_paths.py",
    "game/formats/translation_quantifiers.py",
    "game/formats/translations.py",
    "game/installation.py",
    "game/schemas/__init__.py",
    "game/schemas/errors.py",
    "game/schemas/fields.py",
    "game/simulation/poe2_formulas.py",
    "game/source/builds.py",
    "game/source/cdn_filesystem.py",
    "game/source/discovery.py",
    "game/source/fetch.py",
    "game/source/manifest.py",
    "game/storage/__init__.py",
    "game/storage/bundle.py",
    "game/storage/cache.py",
    "game/storage/common/__init__.py",
    "game/storage/filesystem.py",
    "game/storage/ggpk.py",
    "game/storage/keyvalues.py",
    "game/text.py",
    "resources/poe1/custom_descriptions.txt",
    "resources/poe2/custom_descriptions.txt",
    "resources/poe2/poe2db_uniques.json",
    "support/__init__.py",
    "support/arguments.py",
    "support/atomic.py",
    "support/decorators.py",
    "support/diagnostics.py",
    "support/distributor.py",
    "support/enums.py",
    "support/exit_codes.py",
    "support/fingerprint.py",
    "support/mixins.py",
    "support/murmur2.py",
    "support/names.py",
    "support/options.py",
    "support/paths.py",
    "support/progress.py",
    "support/settings.py",
    "support/strict_json.py",
    "table_export/json.py",
    "table_export/plan.py",
    "tui/__init__.py",
    "tui/calls.py",
    "tui/gem_reader.py",
    "tui/preview_cache.py",
    "tui/runner.py",
    "wiki/__init__.py",
    "wiki/columns.py",
    "wiki/description_tags.py",
    "wiki/game_id.py",
    "wiki/gem_constants.py",
    "wiki/gem_format.py",
    "wiki/images.py",
    "wiki/inventory.py",
    "wiki/item_fields.py",
    "wiki/item_infobox.py",
    "wiki/item_rules.py",
    "wiki/items.py",
    "wiki/lua_modules.py",
    "wiki/lua_tokens.py",
    "wiki/model.py",
    "wiki/numeric.py",
    "wiki/parser_base.py",
    "wiki/poe2/__init__.py",
    "wiki/poe2/article.py",
    "wiki/poe2/card_art.py",
    "wiki/poe2/catalog.py",
    "wiki/poe2/catalog_builder.py",
    "wiki/poe2/gem_projection.py",
    "wiki/poe2/gems/__init__.py",
    "wiki/poe2/gems/cache.py",
    "wiki/poe2/gems/checks.py",
    "wiki/poe2/gems/comparison.py",
    "wiki/poe2/gems/infobox.py",
    "wiki/poe2/gems/source.py",
    "wiki/poe2/item_audit.py",
    "wiki/poe2/item_constants.py",
    "wiki/poe2/item_infobox.py",
    "wiki/poe2/items.py",
    "wiki/poe2/keyword_links.py",
    "wiki/poe2/minion_commands.py",
    "wiki/poe2/parser.py",
    "wiki/poe2/publishing/article_review.py",
    "wiki/poe2/skill_properties.py",
    "wiki/poe2/skill_stats.py",
    "wiki/poe2/skills.py",
    "wiki/poe2/uniques.py",
    "wiki/render.py",
    "wiki/selection.py",
    "wiki/skill_effects.py",
    "wiki/skill_fields.py",
    "wiki/skill_progression.py",
    "wiki/wikitext.py",
)

_BUNDLED_DEPENDENCIES = (
    "export/catalog.py",
    "export/context.py",
    "export/draft.py",
    "export/options.py",
    "export/render.py",
    "export/result.py",
    "game/__init__.py",
    "game/constants/__init__.py",
    "game/constants/poe1.py",
    "game/constants/poe2.py",
    "game/constants/shared.py",
    "game/formats/dat.py",
    "game/formats/identity.py",
    "game/formats/idl.py",
    "game/formats/it.py",
    "game/formats/ot.py",
    "game/formats/table_paths.py",
    "game/formats/translation_quantifiers.py",
    "game/formats/translations.py",
    "game/schemas/__init__.py",
    "game/schemas/errors.py",
    "game/schemas/fields.py",
    "game/source/builds.py",
    "game/source/fetch.py",
    "game/source/manifest.py",
    "game/storage/__init__.py",
    "game/storage/bundle.py",
    "game/storage/cache.py",
    "game/storage/common/__init__.py",
    "game/storage/filesystem.py",
    "game/storage/ggpk.py",
    "game/storage/keyvalues.py",
    "resources/poe1/custom_descriptions.txt",
    "resources/poe2/custom_descriptions.txt",
    "resources/poe2/poe2db_uniques.json",
    "support/__init__.py",
    "support/atomic.py",
    "support/decorators.py",
    "support/diagnostics.py",
    "support/distributor.py",
    "support/enums.py",
    "support/exit_codes.py",
    "support/fingerprint.py",
    "support/mixins.py",
    "support/murmur2.py",
    "support/names.py",
    "support/options.py",
    "support/paths.py",
    "support/progress.py",
    "support/settings.py",
    "support/strict_json.py",
    "table_export/plan.py",
    "tui/gem_reader.py",
    "wiki/__init__.py",
    "wiki/columns.py",
    "wiki/game_id.py",
    "wiki/gem_constants.py",
    "wiki/gem_format.py",
    "wiki/item_infobox.py",
    "wiki/lua_modules.py",
    "wiki/lua_tokens.py",
    "wiki/model.py",
    "wiki/numeric.py",
    "wiki/poe2/uniques.py",
    "wiki/render.py",
    "wiki/skill_fields.py",
    "wiki/wikitext.py",
)


def exporter_stamp(root: Path) -> bytes:
    """Hash the production inputs for gem exports and local previews.

    Returns:
        The SHA-256 digest of the dependency files.
    """
    return fingerprint_paths(root, _GEM_DEPENDENCIES)


def package_stamp(root: Path) -> bytes:
    """Hash the production inputs for bundled previews.

    Returns:
        The SHA-256 digest of the dependency files.
    """
    return fingerprint_paths(root, _BUNDLED_DEPENDENCIES)


def _manifest_fingerprint(root: Path, build: str, language: str) -> str | None:
    path = root / "manifest.json"
    manifest = load_manifest(path)
    if not manifest or manifest.patch.value != build or Index.PATH not in manifest.files:
        return None
    if (root / "Data").exists() or (root / "Content.ggpk").exists():
        return None
    key = hashlib.sha256(path.read_bytes())
    key.update(repr((build, language, __version__)).encode())
    key.update(fingerprint_tree(root / "Bundles2"))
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
