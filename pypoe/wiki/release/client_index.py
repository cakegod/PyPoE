"""PoE 2 base-item facts prepared once per local game installation."""

import os
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING

import msgspec

from pypoe.export import context as export_context
from pypoe.game.formats.identity import Language
from pypoe.game.source.manifest import checked_manifest, pinned_index_sha256
from pypoe.game.storage.bundle import Index
from pypoe.game.storage.common import ParserError
from pypoe.support.file_version import file_version
from pypoe.support.progress import report_progress
from pypoe.wiki.inventory import Inventory, build_inventory
from pypoe.wiki.poe2.article import comparison_fields, prepared_drafts
from pypoe.wiki.poe2.assets import item_art
from pypoe.wiki.poe2.publishing.article_review import require_editable_article
from pypoe.wiki.release.indexes import digest, read, store

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping
    from contextlib import ExitStack

    from pypoe.export.context import DataContext
    from pypoe.export.draft import Draft
    from pypoe.game.source.builds import PatchVersion
    from pypoe.wiki.images import Artwork

_POE2_GAME = 2


def _files(
    root: Path, *, code: bool = False
) -> Iterator[tuple[str, tuple[int, int, int, int, int] | None]]:
    for directory, subdirs, files in os.walk(root):
        subdirs[:] = sorted(d for d in subdirs if d != "__pycache__")
        for name in sorted(files):
            if not code or name.endswith((".py", ".txt", ".json", ".csd")):
                path = Path(directory) / name
                yield str(path.relative_to(root)), file_version(path)


def _stamp_client(root: Path, patch: PatchVersion) -> tuple[str, str] | None:
    manifest = checked_manifest(root, patch)
    if not bool(manifest) or manifest.partial or Index.PATH not in manifest.files:
        return None
    bundles = dict(_files(root / "Bundles2"))
    for path, entry in manifest.files.items():
        stamp = bundles.get(path.removeprefix("Bundles2/"))
        if stamp is None or stamp[2] != entry.size:
            return None
    package = Path(__file__).parents[2]
    code = [
        list(_files(package / folder, code=True))
        for folder in ("export", "game", "wiki", "resources/poe2", "support")
    ]
    stamp = digest(
        (
            patch.value,
            str(root.resolve()),
            (root / "manifest.json").read_bytes(),
            bundles,
            code,
            file_version(Path(__file__)),
        )
    )
    return stamp, manifest.files[Index.PATH].sha256


def client_key(root: Path, patch: PatchVersion) -> tuple[str, str] | None:
    """Any changed bundle or exporter invalidates the entire local projection.

    Returns:
        The computed value."""
    if not (root / "manifest.json").is_file() or (root / "Content.ggpk").exists():
        return None
    try:
        return _stamp_client(root, patch)
    except OSError:
        return None


def _icon_key(fields: Mapping[str, str]) -> str:
    name = fields.get("name", "")
    icon = fields.get("inventory_icon") or name
    return digest(
        (
            name,
            icon,
            *(
                fields.get(k)
                for k in ("metadata_id", "base_item_id", "rarity_id", "skill_id", "gem_effect_id")
            ),
        )
    )


class GameItems(msgspec.Struct):
    digest: str
    drafts: list[Draft]
    skipped: list[tuple[str, str, str]]
    fields: list[dict[str, str]]
    icons: dict[str, list[Artwork]]
    audit: dict[str, object] = msgspec.field(default_factory=dict)

    def inventory(self, stack: ExitStack) -> Inventory:
        lookup = {d.text: f for d, f in zip(self.drafts, self.fields, strict=True)}
        restore = stack.callback(prepared_drafts.reset, prepared_drafts.set(lookup))
        del restore
        return Inventory(pages={"items": self.drafts}, skipped=self.skipped, audit=self.audit)

    def artwork(self, text: str) -> list[Artwork] | None:
        require_editable_article(text)
        return self.icons.get(_icon_key(comparison_fields(text)))


def read_items(patch: PatchVersion, key: tuple[str, str]) -> GameItems | None:
    index = read("items-" + patch.value, key[0], GameItems)
    if index is None or index.digest != key[1] or len(index.drafts) != len(index.fields):
        return None
    return index


def store_items(
    context: DataContext, patch: PatchVersion, key: tuple[str, str], inventory: Inventory
) -> None:
    if bool(inventory.failures) or not bool(inventory.pages.get("items")):
        return
    drafts: list[Draft] = []
    fields: list[dict[str, str]] = []
    icons: dict[str, list[Artwork]] = {}
    for draft in inventory.pages["items"]:
        if draft.game != _POE2_GAME or draft.topic != "items":
            return
        try:
            values = comparison_fields(draft.text, generated=True)
        except ValueError:
            return
        drafts.append(replace(draft, fields=None))
        fields.append(values)
        if bool(not bool(draft.key) or bool(draft.key.variant) or draft.key.skill):
            continue
        try:
            icons[_icon_key(values)] = list(item_art(context, values))
        except ValueError, LookupError, OSError, ParserError:
            # An ambiguous lookup must still reach the ordinary diagnostics.
            continue
    if key == client_key(Path(context.base_path), patch):
        store(
            "items-" + patch.value,
            key[0],
            GameItems(key[1], drafts, inventory.skipped, fields, icons, audit=inventory.audit),
        )


def prepare_client(root: Path, patch: PatchVersion) -> None:
    key = client_key(root, patch)
    if bool(not bool(key) or read_items(patch, key)):
        return
    report_progress("Indexing base items")
    digest = pinned_index_sha256(root, patch)
    context = export_context.DataContext(str(root), Language("English"), patch)
    with TemporaryDirectory() as output:
        inventory = build_inventory(context, {"items"}, Path(output), digest)
    if key[1] == digest:
        store_items(context, patch, key, inventory)
