"""Resolve PoE 2 item textures, including skill cards and covers."""

from collections import defaultdict
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, TypeGuard

from pypoe.export.draft import ItemKey
from pypoe.game.formats.dat import DatRecord, IndexResult, RelationalReader
from pypoe.wiki.game_id import game_id
from pypoe.wiki.images import Artwork, by_id, file_name
from pypoe.wiki.item_rules import DEFAULT
from pypoe.wiki.poe2.card_art import CardImage, asset_stem, card_images
from pypoe.wiki.poe2.gems.infobox import gem_name
from pypoe.wiki.poe2.gems.source import gem_variants
from pypoe.wiki.poe2.item_constants import RULES

if TYPE_CHECKING:
    from pypoe.export.context import DataContext

RowLike = DatRecord | Mapping[str, object]


def _is_mapping(value: object) -> TypeGuard[Mapping[str, object]]:
    return isinstance(value, Mapping)


def _lookup(row: object, key: str) -> object:
    if isinstance(row, DatRecord):
        return row.get(key)
    if _is_mapping(row):
        return row.get(key)
    return None


def _text(row: object, key: str) -> str:
    value = _lookup(row, key)
    return value if isinstance(value, str) else ""


def _record(value: object) -> RowLike | None:
    if isinstance(value, DatRecord) or _is_mapping(value):
        return value
    if isinstance(value, IndexResult) and len(value) == 1:
        return value.only()
    return None


def inventory_icons(rr: RelationalReader) -> defaultdict[str, list[DatRecord]]:
    """
    Group candidate owners once per client, resolving textures only for requested names.

    Returns:
        The computed value.
    """
    items = rr["BaseItemTypes.dat64"]
    items.ensure_index("Id")
    owners: defaultdict[str, list[DatRecord]] = defaultdict(list)
    for key, rows in items.index["Id"].items():
        if not isinstance(key, str):
            continue
        rule = RULES.get(key, DEFAULT)
        for row in rows:
            name = rule.name or rule.page or _text(row, "Name")
            if not bool(name):
                continue
            stem = rule.icon or name + (rule.suffix or "")
            try:
                # ItemBuilder strips colons before writing inventory_icon.
                filename = file_name(asset_stem(stem.replace(":", "")) + " inventory icon.png")
            except ValueError:
                continue
            owners[filename].append(row)
    return owners


def _is_sequence(value: object) -> TypeGuard[list[object] | tuple[object, ...]]:
    return isinstance(value, (list, tuple))


def _owner_rows(value: object) -> list[RowLike]:
    if not _is_sequence(value):
        return []
    return [row for row in value if isinstance(row, DatRecord) or _is_mapping(row)]


def _check_inventory_icon(
    context: DataContext, base: DatRecord, filename: str, visual: RowLike
) -> None:
    if context.inventory_icons is None:
        stored: dict[str, object] = {}
        for key, rows in inventory_icons(context.rr).items():
            stored[key] = list(rows)
        context.inventory_icons = stored
    owners = _owner_rows(context.inventory_icons.get(file_name(filename)))
    if not any(row is base for row in owners):
        raise ValueError(f"Inventory icon name differs from the client: {filename}")
    source = (_lookup(visual, "DDSFile"), _lookup(visual, "Composition"))
    for row in owners:
        other = _record(_lookup(row, "ItemVisualIdentity"))
        if other is None or not bool(_lookup(other, "DDSFile")):
            continue
        if (_lookup(other, "DDSFile"), _lookup(other, "Composition")) != source:
            raise ValueError(f"Ambiguous inventory artwork for {filename}")


@dataclass(frozen=True, slots=True)
class _ArtSource:
    context: DataContext
    fields: Mapping[str, object]
    base: DatRecord
    base_name: str
    variants: tuple[RowLike, ...]
    matches: list[RowLike]
    key: ItemKey
    name: str


def _resolve_art_source(context: DataContext, fields: Mapping[str, object]) -> _ArtSource:
    rarity = fields.get("rarity_id", "")
    if (rarity if isinstance(rarity, str) else "").lower() != "normal":
        raise ValueError("Cannot infer variant or unique art from the base item")
    key = ItemKey.from_fields(fields)
    base = by_id(context.rr, "BaseItemTypes", key.metadata)
    base_name = _text(base, "Name")
    variants = gem_variants(context.rr, base)
    gem_id, skill_id = key.variant, key.skill
    matches = [
        variant
        for variant in variants
        if (not bool(gem_id) or game_id(variant) == gem_id)
        and (not bool(skill_id) or game_id(_lookup(variant, "GrantedEffect")) == skill_id)
    ]
    if (bool(bool(gem_id) or bool(skill_id) or variants)) and len(matches) != 1:
        raise ValueError("Missing or ambiguous gem variant; specify both effect IDs in the draft")
    raw_name = fields.get("name")
    field_name = raw_name if isinstance(raw_name, str) else ""
    rule = RULES.get(key.metadata, DEFAULT)
    name = asset_stem(field_name or rule.name or base_name)
    return _ArtSource(context, fields, base, base_name, variants, matches, key, name)


def _inventory_art(source: _ArtSource) -> Iterator[Artwork]:
    visual = _record(_lookup(source.base, "ItemVisualIdentity"))
    # Never populate an editor's shared alias (e.g. "Item") with an individual icon.
    if (
        visual is None
        or not bool(_lookup(visual, "DDSFile"))
        or (
            bool(source.fields.get("inventory_icon"))
            and source.fields["inventory_icon"] != source.name
        )
    ):
        return
    composition = _lookup(visual, "Composition")
    if composition not in {0, 1}:
        raise ValueError(f"Unsupported inventory composition: {composition}")
    filename = source.name + " inventory icon.png"
    if not bool(source.matches):
        _check_inventory_icon(source.context, source.base, filename, visual)
    path = _lookup(visual, "DDSFile")
    if isinstance(path, str):
        yield Artwork(filename, path, "flask" if composition == 1 else "inventory_icon")


def _skill_card_icon(source: _ArtSource, active: RowLike, art: CardImage) -> Artwork | None:
    """Render a skill card icon using the displayed name or gem package name.

    Returns:
        The rendered icon, or None when the editor already named it differently.
    """
    fields = source.fields
    active_name = fields.get("active_skill_name")
    displayed = _lookup(active, "DisplayedName")
    stem = next(
        (
            value
            for value in (active_name, displayed, source.name)
            if bool(isinstance(value, str) and value)
        ),
        source.name,
    )
    if not bool(fields.get("skill_icon")) or fields["skill_icon"] == stem:
        return Artwork(asset_stem(stem) + " skill icon.png", art.asset, art.field)
    gem_id, skill_id = source.key.variant, source.key.skill
    if not (bool(gem_id) and bool(skill_id) and fields["skill_icon"] == source.name):
        return None
    # A gem package names its icon after the gem, not its granted skill.
    owners = [
        game_id(variant)
        for variant in source.variants
        if file_name(asset_stem(gem_name(_text(variant, "Name") or source.base_name)))
        == file_name(source.name)
    ]
    variant_name = _text(source.matches[0], "Name") or source.base_name
    if owners == [gem_id] and fields.get("name") == gem_name(variant_name):
        return Artwork(art.filename, art.asset, art.field)
    return None


def _skill_card_art(source: _ArtSource, active: RowLike, art: CardImage) -> Artwork | None:
    if art.field == "skill_card_icon":
        return _skill_card_icon(source, active, art)
    if (
        not bool(source.fields.get("skill_card_cover"))
        or source.fields["skill_card_cover"] == art.filename
    ):
        return Artwork(art.filename, art.asset, art.field)
    return None


def _skill_art(source: _ArtSource) -> Iterator[Artwork]:
    if not bool(source.matches):
        return
    effect = _record(_lookup(source.matches[0], "GrantedEffect"))
    active = _record(_lookup(effect, "ActiveSkill")) if effect is not None else None
    if effect is None or active is None:
        return
    icon_path = _lookup(active, "Icon_DDSFile")
    art_index = source.context.file_system.index
    if not isinstance(icon_path, str) or art_index is None:
        return
    for art in card_images(
        art_index,
        source.key.metadata,
        source.name,
        icon_path,
        cover_ids=(game_id(active), game_id(effect)),
    ):
        if bool(rendered := _skill_card_art(source, active, art)):
            yield rendered


def item_art(context: DataContext, fields: Mapping[str, object]) -> Iterator[Artwork]:
    source = _resolve_art_source(context, fields)
    yield from _inventory_art(source)
    yield from _skill_art(source)
