"""Resolve PoE 2 item textures, including skill cards and covers."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator, Mapping
from typing import TYPE_CHECKING, TypeGuard

from PyPoE.export.draft import ItemKey
from PyPoE.game.formats.dat import DatRecord, IndexResult, RelationalReader
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.images import Artwork, by_id, file_name
from PyPoE.wiki.item_rules import DEFAULT
from PyPoE.wiki.poe2.card_art import asset_stem, card_images
from PyPoE.wiki.poe2.gems.infobox import gem_name
from PyPoE.wiki.poe2.gems.source import gem_variants
from PyPoE.wiki.poe2.item_constants import RULES

if TYPE_CHECKING:
    from PyPoE.export.context import DataContext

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
            if not name:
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
        msg = f"Inventory icon name differs from the client: {filename}"
        raise ValueError(msg)
    source = (_lookup(visual, "DDSFile"), _lookup(visual, "Composition"))
    for row in owners:
        other = _record(_lookup(row, "ItemVisualIdentity"))
        if other is None or not _lookup(other, "DDSFile"):
            continue
        if (_lookup(other, "DDSFile"), _lookup(other, "Composition")) != source:
            msg = f"Ambiguous inventory artwork for {filename}"
            raise ValueError(msg)


def item_art(context: DataContext, fields: Mapping[str, object]) -> Iterator[Artwork]:
    rr = context.rr
    rarity = fields.get("rarity_id", "")
    if (rarity if isinstance(rarity, str) else "").lower() != "normal":
        msg = "Cannot infer variant or unique art from the base item"
        raise ValueError(msg)
    key = ItemKey.from_fields(fields)
    identity = key.metadata
    base = by_id(rr, "BaseItemTypes", identity)
    base_name = _text(base, "Name")
    variants = gem_variants(rr, base)
    gem_id, skill_id = key.variant, key.skill
    matches = [
        v
        for v in variants
        if (not gem_id or game_id(v) == gem_id)
        and (not skill_id or game_id(_lookup(v, "GrantedEffect")) == skill_id)
    ]
    if (gem_id or skill_id or variants) and len(matches) != 1:
        msg = "Missing or ambiguous gem variant; specify both effect IDs in the draft"
        raise ValueError(msg)
    raw_name = fields.get("name")
    field_name = raw_name if isinstance(raw_name, str) else ""
    rule = RULES.get(identity, DEFAULT)
    name = asset_stem(field_name or rule.name or base_name)
    visual = _record(_lookup(base, "ItemVisualIdentity"))
    # Never populate an editor's shared alias (e.g. "Item") with an individual icon.
    if (
        (not fields.get("inventory_icon") or fields["inventory_icon"] == name)
        and visual is not None
        and _lookup(visual, "DDSFile")
    ):
        composition = _lookup(visual, "Composition")
        if composition not in {0, 1}:
            msg = f"Unsupported inventory composition: {composition}"
            raise ValueError(msg)
        filename = name + " inventory icon.png"
        if not matches:
            _check_inventory_icon(context, base, filename, visual)
        path = _lookup(visual, "DDSFile")
        if isinstance(path, str):
            yield Artwork(
                filename,
                path,
                "flask" if composition == 1 else "inventory_icon",
            )
    if matches:
        effect = _record(_lookup(matches[0], "GrantedEffect"))
        active = _record(_lookup(effect, "ActiveSkill")) if effect is not None else None
        if effect is not None and active is not None:
            icon_path = _lookup(active, "Icon_DDSFile")
            art_index = context.file_system.index
            if isinstance(icon_path, str) and art_index is not None:
                for art in card_images(
                    art_index,
                    identity,
                    name,
                    icon_path,
                    cover_ids=(game_id(active), game_id(effect)),
                ):
                    if art.field == "skill_card_icon":
                        active_name = fields.get("active_skill_name")
                        displayed = _lookup(active, "DisplayedName")
                        stem = next(
                            (
                                value
                                for value in (active_name, displayed, name)
                                if isinstance(value, str) and value
                            ),
                            name,
                        )
                        if not fields.get("skill_icon") or fields["skill_icon"] == stem:
                            yield Artwork(
                                asset_stem(stem) + " skill icon.png", art.asset, art.field
                            )
                        elif gem_id and skill_id and fields["skill_icon"] == name:
                            # A gem package names its icon after the gem, not its granted skill.
                            owners = [
                                game_id(v)
                                for v in variants
                                if file_name(asset_stem(gem_name(_text(v, "Name") or base_name)))
                                == file_name(name)
                            ]
                            variant_name = _text(matches[0], "Name") or base_name
                            if owners == [gem_id] and fields.get("name") == gem_name(variant_name):
                                yield Artwork(art.filename, art.asset, art.field)
                    elif (
                        not fields.get("skill_card_cover")
                        or fields["skill_card_cover"] == art.filename
                    ):
                        yield Artwork(art.filename, art.asset, art.field)
