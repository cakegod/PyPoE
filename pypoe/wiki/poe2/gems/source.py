"""Select gem rows for artwork and wiki updates."""

from collections import defaultdict
lazy from collections.abc import Iterable

from pypoe.game.constants.poe2 import GemStyles
from pypoe.support.names import checked_local_name, id_words, suggestion
from pypoe.wiki.game_id import game_id
from pypoe.wiki.item_fields import gem_effects
from pypoe.wiki.poe2.gems.infobox import GEM_ITEM_CLASSES, UNCUT_GEM_CLASSES, gem_name
from pypoe.wiki.poe2.skill_stats import Row, is_row
from pypoe.wiki.selection import readonly_index
lazy from pypoe.game.formats.dat import DatRecord, RelationalReader

RowLike = Row
_MAX_MATCH_SUGGESTIONS = 6


def _lookup(row: object, key: str) -> object:
    return row.get(key) if is_row(row) else None


def _text(row: object, key: str) -> str:
    value = _lookup(row, key)
    return value if isinstance(value, str) else ""


def _indexed(
    rr: RelationalReader, table: str, column: str, value: DatRecord | int
) -> tuple[DatRecord, ...]:
    index = readonly_index(rr[table + ".dat64"], column)
    return tuple(index.get(value, ()))


def gem_variants(rr: RelationalReader, base: DatRecord) -> tuple[RowLike, ...]:
    found = _indexed(rr, "SkillGems", "BaseItemType", base.rowid)
    style = GemStyles.DEFAULT
    return tuple(effect for _, effect in gem_effects(found, style, strict=False))


def _gem_choices(
    rr: RelationalReader, *, item_id: str | None = None
) -> Iterable[tuple[DatRecord, tuple[RowLike, ...]]]:
    for base in rr["BaseItemTypes.dat64"]:
        cls = game_id(_lookup(base, "ItemClass"))
        if cls not in GEM_ITEM_CLASSES or (
            item_id is not None and game_id(base).casefold() != item_id.casefold()
        ):
            continue
        name = _text(base, "Name")
        if not name or "[DNT" in name or "[UNUSED" in name:
            continue
        variants = gem_variants(rr, base)
        if variants or cls in UNCUT_GEM_CLASSES:
            yield base, variants


def _qualified(name: str, base: DatRecord) -> str:
    """
    Distinguish identical game names using the readable part of the client ID.

    Returns:
        The computed value.
    """
    words = id_words(game_id(base))
    if words.casefold().endswith(" " + name.casefold()):
        words = words[: -len(name) - 1]
    return f"{name} ({words.removeprefix('Skill Gem ')})"


def gem_name_matches(query: str, name: str, base: DatRecord) -> bool:
    folded = name.casefold()
    return query == folded or (
        query.startswith(folded + " (") and query == _qualified(name, base).casefold()
    )


def gem_names(rr: RelationalReader) -> set[str]:
    groups: defaultdict[str, list[tuple[str, DatRecord]]] = defaultdict(list)
    for base, variants in _gem_choices(rr):
        names: dict[str, str] = {}
        for row in (base, *variants):
            if raw := _text(row, "Name"):
                name = gem_name(checked_local_name(raw))
                _ = names.setdefault(name.casefold(), name)
        for folded, name in names.items():
            groups[folded].append((name, base))
    return {
        name if len(group) == 1 else _qualified(name, base)
        for group in groups.values()
        for name, base in group
    }


def select_gem(rr: RelationalReader, query: str, effect: str | None) -> tuple[DatRecord, bool]:
    folded = query.casefold()
    by_id = folded.startswith("metadata/")
    matches: list[tuple[DatRecord, bool]] = []
    names: set[str] = set()
    for base, variants in _gem_choices(rr, item_id=query if by_id else None):
        filtered = variants
        if effect:
            filtered = tuple(v for v in variants if game_id(_lookup(v, "GrantedEffect")) == effect)
            if not filtered:
                continue
        display = gem_name(_text(base, "Name"))
        aliases = [gem_name(_text(v, "Name")) for v in filtered if _text(v, "Name")]
        names.add(display)
        names.update(aliases)
        primary = (
            by_id
            or folded == _text(base, "Name").casefold()
            or gem_name_matches(folded, display, base)
        )
        if primary or any(gem_name_matches(folded, alias, base) for alias in aliases):
            matches.append((base, primary))
    if not matches:
        if effect:
            msg = (
                f"No matching PoE 2 gem: {query!r} with granted effect {effect!r}.\n"
                "Check the granted effects with pypoe gem inspect NAME or pypoe gem inspect --id ID."
            )
            raise ValueError(msg)
        hint = suggestion(query, names) if not by_id else ""
        raise ValueError(
            f"No matching PoE 2 gem: {query!r}.{hint}\nFind names with pypoe gem find TEXT."
        )
    if len(matches) > _MAX_MATCH_SUGGESTIONS:
        raise ValueError(
            f"{len(matches)} gems match {query!r}. Choose a full name from pypoe gem find."
        )
    if len(matches) > 1:
        choices = ", ".join(_qualified(query, base) for base, _ in matches)
        ids = ", ".join(game_id(base) for base, _ in matches)
        raise ValueError(
            f"Ambiguous gem name {query!r}. Choose {choices} or use --id with an exact metadata ID: {ids}"
        )
    return matches[0]
