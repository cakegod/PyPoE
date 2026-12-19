#!/usr/bin/env python3

"""Fetch the poe2db unique item pages into one offline JSON file.

Use --refresh --out candidate.json for a patch. Compare the index with a
previous snapshot and fetch only added or changed details. Use --name for
specific fresh pages. Without a selection, rebuild from the HTML cache.
The exporter itself only reads JSON.
"""

from __future__ import annotations

import argparse
import json
import re
import time
import urllib.error
import urllib.request
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from html.parser import HTMLParser
from itertools import pairwise
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import (
    TYPE_CHECKING,
    ClassVar,
    Literal,
    NoReturn,
    Protocol,
    Self,
    TypedDict,
    runtime_checkable,
)
from urllib.parse import unquote


if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Mapping, Sequence

import msgspec
from typing_extensions import override

SNAPSHOT = Path(__file__).resolve().parents[2] / "PyPoE/resources/poe2/poe2db_uniques.json"
LIST_URL = "https://poe2db.tw/us/Unique_item"
SITE_ROOT = "https://poe2db.tw"
USER_AGENT = "PyPoE-poe2wiki-uniques/1.1 (offline unique cache; https://github.com/cakegod/PyPoE)"
_MAX_ATTEMPTS = 3
SECTION_NAMES = {
    "WeaponUnique": "Weapon Unique",
    "ArmourUnique": "Armour Unique",
    "OtherUnique": "Other Unique",
    "CultivatedUniques": "Cultivated Uniques",
}
CLASS_BY_CATEGORY = {
    "Amulets": "Amulet",
    "Belts": "Belt",
    "Body Armours": "Body Armour",
    "Boots": "Boots",
    "Bows": "Bow",
    "Bucklers": "Buckler",
    "Charms": "UtilityFlask",
    "Crossbows": "Crossbow",
    "Daggers": "Dagger",
    "Foci": "Focus",
    "Gloves": "Gloves",
    "Helmets": "Helmet",
    "Jewels": "Jewel",
    "Life Flasks": "LifeFlask",
    "Mana Flasks": "ManaFlask",
    "One Hand Axes": "One Hand Axe",
    "One Hand Maces": "One Hand Mace",
    "One Hand Swords": "One Hand Sword",
    "Quarterstaves": "Warstaff",
    "Quivers": "Quiver",
    "Rings": "Ring",
    "Relics": "Relic",
    "Sceptres": "Sceptre",
    "Tower Shields": "TowerShield",
    "Crest Shields": "CrestShield",
    "Shields": "Shield",
    "Spears": "Spear",
    "Staves": "Staff",
    "Talismans": "Talisman",
    "Tablet": "TowerAugmentation",
    "Targes": "Targe",
    "Two Hand Axes": "Two Hand Axe",
    "Vaal Staves": "Staff",
    "Two Hand Maces": "Two Hand Mace",
    "Two Hand Swords": "Two Hand Sword",
    "Wands": "Wand",
}


class _CardFields(TypedDict, total=False):
    base_item: str
    class_id: str
    requirements: str
    implicit_mods: list[str]
    explicit_mods: list[str]


class _Row(_CardFields, total=False):
    name: str
    source_url: str
    fetched_at: str
    slug: str
    section: str
    item_class_category: str
    requirements: str
    properties: list[str]
    implicit_mods: list[str]
    explicit_mods: list[str]
    flavour_text: str
    drop_info: str
    review_note: str
    is_corrupted: bool
    jewel_limit: int
    required_level: int
    required_strength: int
    required_dexterity: int
    required_intelligence: int
    quality: float
    physical_damage_min: int
    physical_damage_max: int
    armour_min: float
    armour_max: float
    evasion_min: float
    evasion_max: float
    energy_shield_min: float
    energy_shield_max: float
    armour: float
    evasion_rating: float
    energy_shield: float
    spirit: float
    block_chance: float
    critical_strike_chance: float
    attack_speed: float


class _ListRow(_CardFields):
    name: str
    source_url: str
    slug: str
    section: str


class _Snapshot(TypedDict, total=False):
    schema_version: int
    source: str
    fetched_at: str
    list_cards: int
    count: int
    coverage_note: str
    uniques: list[_Row]
    aliases: dict[str, str]
    unlisted: list[str]


class Node:
    tag: str
    attrs: dict[str, str]
    children: list[Node | str]
    parent: Node | None

    def __init__(
        self,
        tag: str = "",
        attrs: Sequence[tuple[str, str | None]] | None = None,
        parent: Node | None = None,
    ) -> None:
        self.tag = tag
        self.attrs = {key: value or "" for key, value in attrs or ()}
        self.children = []
        self.parent = parent

    def text(self, br: str = "\n") -> str:
        parts: list[str] = []
        for child in self.children:
            if isinstance(child, str):
                parts.append(child)
            elif child.tag == "br":
                parts.append(br)
            else:
                parts.append(child.text(br))
        return "".join(parts)


class TreeBuilder(HTMLParser):
    VOID: ClassVar[frozenset[str]] = frozenset(
        {
            "area",
            "base",
            "br",
            "col",
            "embed",
            "hr",
            "img",
            "input",
            "link",
            "meta",
            "param",
            "source",
            "track",
            "wbr",
        }
    )
    root: Node
    stack: list[Node]

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Node("root")
        self.stack = [self.root]

    @override
    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        node = Node(tag, attrs, self.stack[-1])
        self.stack[-1].children.append(node)
        if tag not in self.VOID:
            self.stack.append(node)

    @override
    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.stack[-1].children.append(Node(tag, attrs, self.stack[-1]))

    @override
    def handle_endtag(self, tag: str) -> None:
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                self.stack = self.stack[:index]
                return

    @override
    def handle_data(self, data: str) -> None:
        self.stack[-1].children.append(data)


def walk(node: Node) -> Iterator[Node]:
    yield node
    for child in node.children:
        if not isinstance(child, str):
            yield from walk(child)


def classes(node: Node) -> set[str]:
    return set(node.attrs.get("class", "").split())


def clean(text: str) -> str:
    return " ".join(text.split())


def parse_html(text: str) -> Node:
    builder = TreeBuilder()
    builder.feed(text)
    return builder.root


def _fail(message: str) -> NoReturn:
    raise SystemExit(message)


def _invalid(message: str) -> NoReturn:
    raise ValueError(message)


@runtime_checkable
class _Headers(Protocol):
    def get(self, key: str, default: str = "") -> str: ...


@runtime_checkable
class _Response(Protocol):
    headers: _Headers

    def read(self) -> bytes: ...
    def __enter__(self) -> Self: ...
    def __exit__(self, *args: object) -> object: ...


def _open_url(request: urllib.request.Request, timeout: int) -> _Response:
    opener: Callable[..., object] = urllib.request.urlopen
    response = opener(request, timeout=timeout)
    if not isinstance(response, _Response):
        msg = "Unexpected response type from PoE2DB"
        raise OSError(msg)
    return response


def _download(url: str, cache_path: Path | None, delay: float) -> tuple[str, str]:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(1, _MAX_ATTEMPTS + 1):
        time.sleep(delay)
        try:
            with _open_url(request, 30) as response:
                body = response.read()
                content_type = response.headers.get("content-type", "")
        except urllib.error.HTTPError as exc:
            if exc.code in {403, 429}:
                _fail(f"poe2db refused the fetch with HTTP {exc.code} for {url}")
            if attempt == _MAX_ATTEMPTS:
                raise
            time.sleep(5 * attempt)
            continue
        except urllib.error.URLError as exc:
            if attempt == _MAX_ATTEMPTS:
                _fail(f"poe2db fetch failed for {url}: {exc}")
            time.sleep(5 * attempt)
            continue
        if not body or "text/html" not in content_type:
            _fail(f"poe2db returned no HTML for {url} (type {content_type})")
        if cache_path is not None:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            assert cache_path.write_bytes(body) is not None
        fetched_at = datetime.now(UTC).replace(microsecond=0).isoformat()
        return body.decode("utf-8", errors="replace"), fetched_at
    _fail("unreachable")


def fetch(url: str, cache_path: Path | None, delay: float) -> tuple[str, str]:
    """Read one PoE2DB page from cache or the network.

    Returns:
        The HTML text and its capture timestamp.
    """
    if cache_path is not None and cache_path.exists():
        # A cache hit did not contact the site now. Report when the cached
        # file was written, so the snapshot does not claim a newer fetch.
        fetched_at = (
            datetime.fromtimestamp(cache_path.stat().st_mtime, tz=UTC)
            .replace(microsecond=0)
            .isoformat()
        )
        return cache_path.read_text(encoding="utf-8"), fetched_at
    if not _item_link(url):
        _invalid("Expected an HTTPS PoE2DB item URL")
    return _download(url, cache_path, delay)


def canonical_url(href: str) -> str:
    if href.startswith("http"):
        return href
    if href.startswith("/"):
        return SITE_ROOT + href
    return SITE_ROOT + "/us/" + href


def count_list_cards(html: str) -> int:
    """Count index cards in one page.

    Returns:
        The number of card elements.
    """
    root = parse_html(html)
    return sum(node.tag == "div" and node.attrs.get("class") == "col" for node in walk(root))


def _item_link(url: str) -> bool:
    # A source change must not send requests to other sites or local cache paths.
    slug = url.removeprefix(SITE_ROOT + "/us/")
    return bool(
        slug != url
        and re.fullmatch(r"[a-zA-Z0-9_%.-]+", slug)
        and unquote(slug) not in {".", ".."}
        and "/" not in unquote(slug)
        and "\\" not in unquote(slug)
    )


def _modifiers(node: Node, kind: str) -> list[str]:
    return [
        clean(child.text())
        for child in walk(node)
        if child.tag == "div" and kind + "Mod" in classes(child)
    ]


def _card_fields(anchor: Node) -> _CardFields:
    """The index shows the normal base, unlike a page with several same-name variants.

    Returns:
        Card fields from the index, or an empty mapping when incomplete.
    """
    parent = anchor.parent
    if parent is None:
        return {}
    card: Node | None = parent
    while card is not None and "col" not in classes(card):
        card = card.parent
    base = first_text(anchor, "span", "uniqueTypeLine")
    grandparent = parent.parent
    if card is None or not base or grandparent is None:
        return {}
    # Category has no class; it is the sibling immediately after the title block.
    blocks = [n for n in grandparent.children if not isinstance(n, str)]
    category = next((b for a, b in pairwise(blocks) if a is parent), None)
    if category is None or category.tag != "div" or classes(category):
        return {}
    return {
        "base_item": base,
        "class_id": category_class(clean(category.text())),
        "requirements": first_text(card, "div", "requirements"),
        "implicit_mods": _modifiers(card, "implicit"),
        "explicit_mods": _modifiers(card, "explicit"),
    }


def _check_sections(root: Node) -> tuple[set[Node], set[str]]:
    """Reject partial captures and unrecognised variants before planning any requests.

    Returns:
        The set of card title anchors and variant parent links.
    """
    seen: set[str] = set()
    titles: set[Node] = set()
    parents: set[str] = set()
    for tab in walk(root):
        if "tab-pane" not in classes(tab):
            continue
        key = tab.attrs.get("id")
        if not key or key in seen:
            _fail(f"Missing or duplicate PoE2DB section id: {key!r}")
        seen.add(key)
        title = first_text(tab, "h5", "card-header")
        count = re.search(r"/\s*(\d+)$", title)
        cards = [n for n in walk(tab) if "col" in classes(n)]
        if not count or int(count[1]) != len(cards):
            _fail(f"Incomplete PoE2DB section: {title} ({len(cards)} cards)")
        for card in cards:
            if key == "CultivatedUniques":
                links = {
                    canonical_url(n.attrs.get("href", ""))
                    for n in walk(card)
                    if n.tag == "a" and "UniqueItem" in classes(n)
                }
                if len(links) != 1:
                    _fail("Unrecognised PoE2DB variant card")
                parents.update(links)
                continue
            anchors = [
                n for n in walk(card) if n.tag == "a" and first_text(n, "span", "uniqueName")
            ]
            if len(anchors) != 1:
                _fail(f"Unrecognised PoE2DB card in {title}")
            titles.add(anchors[0])
    missing = SECTION_NAMES.keys() - seen
    if missing:
        _fail("Missing PoE2DB sections: " + ", ".join(sorted(missing)))
    return titles, parents


def _section_name(anchor: Node) -> str:
    parent = anchor.parent
    while parent is not None:
        section_id = parent.attrs.get("id")
        if "tab-pane" in classes(parent) and section_id:
            return SECTION_NAMES.get(section_id, section_id)
        parent = parent.parent
    return "Other"


@dataclass
class _ParseState:
    seen: set[str] = field(default_factory=set)
    seen_names: set[str] = field(default_factory=set)
    titles: set[Node] = field(default_factory=set)
    parents: set[str] = field(default_factory=set)


def _validate_card(
    state: _ParseState,
    anchor: Node,
    names: Sequence[Node],
    row: _ListRow,
    fields: _CardFields,
) -> None:
    source, name = row["source_url"], row["name"]
    if anchor not in state.titles:
        _fail(f"Unexpected PoE2DB item outside normal cards: {name!r}")
    if len(names) != 1 or not name or not _item_link(source):
        _fail(f"Unexpected PoE2DB item link for {name!r}: {source}")
    if source in state.seen or name.casefold() in state.seen_names:
        _fail(f"Ambiguous PoE2DB item: {name!r} ({source})")
    if not fields.get("class_id") or not fields.get("explicit_mods"):
        _fail(f"Incomplete PoE2DB card for {name!r}")
    state.seen_names.add(name.casefold())


def _list_row(anchor: Node, *, strict: bool) -> tuple[_ListRow, list[Node], _CardFields] | None:
    names = [node for node in walk(anchor) if node.tag == "span" and "uniqueName" in classes(node)]
    if not names:
        return None
    href = anchor.attrs.get("href", "")
    if not href:
        if strict:
            _fail("Missing PoE2DB item link")
        return None
    source = canonical_url(href)
    name = clean(names[0].text())
    fields = _card_fields(anchor)
    row: _ListRow = {
        "name": name,
        "source_url": source,
        "slug": source.rstrip("/").rsplit("/", 1)[-1],
        "section": _section_name(anchor),
        **fields,
    }
    return row, names, fields


def parse_list(html: str, *, strict: bool = False) -> list[_ListRow]:
    root = parse_html(html)
    rows: list[_ListRow] = []
    state = _ParseState()
    if strict:
        state.titles, state.parents = _check_sections(root)
    for anchor in walk(root):
        if anchor.tag != "a":
            continue
        parsed = _list_row(anchor, strict=strict)
        if parsed is None:
            continue
        row, names, fields = parsed
        if strict:
            _validate_card(state, anchor, names, row, fields)
        if row["source_url"] in state.seen:
            continue
        state.seen.add(row["source_url"])
        rows.append(row)
    if strict and not state.parents <= state.seen:
        _fail("PoE2DB variant links to an unknown item; review the index")
    return rows


def first_node(root: Node, tag: str, class_name: str) -> Node | None:
    for node in walk(root):
        if node.tag == tag and class_name in classes(node):
            return node
    return None


def first_text(root: Node, tag: str, class_name: str) -> str:
    node = first_node(root, tag, class_name)
    return clean(node.text("|")) if node else ""


def category_class(category: str) -> str:
    for category_name, class_id in CLASS_BY_CATEGORY.items():
        if category == category_name or category.endswith(" " + category_name):
            return class_id
    return category.removesuffix("s")


def parse_number(value: str) -> float | None:
    match = re.search(r"-?\d+(?:\.\d+)?", value.replace(",", ""))
    return float(match.group()) if match else None


_NUMERIC_PROPERTIES = {
    "armour": "armour",
    "evasion rating": "evasion_rating",
    "energy shield": "energy_shield",
    "spirit": "spirit",
    "block chance": "block_chance",
}
_RATE_PROPERTIES = {
    "critical hit chance": "critical_strike_chance",
    "attacks per second": "attack_speed",
}


def _physical_damage(value: str) -> dict[str, float | int]:
    match = re.match(r"(\d+)-(\d+)", value)
    if not match:
        return {}
    return {
        "physical_damage_min": int(match.group(1)),
        "physical_damage_max": int(match.group(2)),
    }


def parse_properties(properties: Sequence[str]) -> dict[str, float | int]:
    stats: dict[str, float | int] = {}
    for prop in properties:
        if ":" not in prop:
            continue
        key, value = prop.split(":", 1)
        key = key.strip().lower()
        value = value.strip()
        if key == "physical damage":
            stats.update(_physical_damage(value))
        elif key in _NUMERIC_PROPERTIES:
            number = parse_number(value)
            if number is not None:
                stats[_NUMERIC_PROPERTIES[key]] = number
        elif key in _RATE_PROPERTIES:
            number = parse_number(value)
            if number is not None:
                stats[_RATE_PROPERTIES[key]] = number
        elif key == "quality":
            number = parse_number(value)
            if number is not None:
                stats["quality"] = number
    return stats


def parse_requirements(text: str) -> dict[str, int]:
    req: dict[str, int] = {}
    level = re.search(r"Level\s+(\d+)", text)
    if level:
        req["required_level"] = int(level.group(1))
    for match in re.finditer(r"(\d+)\s+(Str|Dex|Int)\b", text):
        amount, attribute = match.group(1), match.group(2)
        req[
            "required_" + {"Str": "strength", "Dex": "dexterity", "Int": "intelligence"}[attribute]
        ] = int(amount)
    return req


def _drop_value(card: Node) -> str | None:
    name_node = None
    value_node = None
    for child in walk(card):
        if child.tag == "div" and child.attrs.get("class") == "name":
            name_node = child
        elif child.tag == "div" and child.attrs.get("class") == "value":
            value_node = child
    if name_node is None or clean(name_node.text()) not in {"Limit", "Drops from"}:
        return None
    if value_node is None:
        return None
    value = clean(value_node.text())
    if value.strip("「」") == "Drop disabled":
        return "Drop disabled"
    if "Dropped by" not in value:
        return None
    value = value.replace("Dropped by", "").strip()
    value = value.replace("「", "").replace("」", "").strip()
    return "Dropped by " + value if value else None


def parse_drop_info(root: Node) -> str:
    for card in walk(root):
        if card.tag == "div" and "name-value" in classes(card):
            value = _drop_value(card)
            if value:
                return value
    return ""


def _find_popup(root: Node, row: _ListRow, name: str, *, require_single: bool) -> Node:
    matches = [
        node
        for node in walk(root)
        if node.tag == "div"
        and {"newItemPopup", "UniquePopup"} <= classes(node)
        and first_text(node, "div", "itemName") == name
        and (
            not row.get("base_item") or first_text(node, "div", "typeLine") == row.get("base_item")
        )
    ]
    base_item = row.get("base_item")
    if require_single and len(matches) > 1 and base_item is not None:
        # A Raven-Touched version can share both the name and the base.
        # The normal card must identify exactly one complete set of mechanics.
        matches = [
            node
            for node in matches
            if _modifiers(node, "implicit") == row.get("implicit_mods", [])
            and _modifiers(node, "explicit") == row.get("explicit_mods", [])
            and first_text(node, "div", "requirements") == row.get("requirements", "")
            and category_class(first_text(node, "div", "property")) == row.get("class_id")
        ]
    if not matches:
        _invalid(f"no matching unique item popup for {name}")
    if require_single and len(matches) != 1:
        _invalid(f"multiple unique item popups for {name}")
    return matches[0]


def _popup_type_line(popup: Node) -> str:
    item_names = [node for node in walk(popup) if node.tag == "div" and "itemName" in classes(node)]
    for node in item_names[1:]:
        if "typeLine" in classes(node):
            return clean(node.text())
    return ""


def _flavour_text(popup: Node) -> str:
    flavour_node = first_node(popup, "div", "FlavourText")
    if flavour_node is None:
        return ""
    return "\n".join(clean(line) for line in flavour_node.text("\n").split("\n") if line.strip())


def parse_item(html: str, row: _ListRow, fetched_at: str, *, require_single: bool = False) -> _Row:
    root = parse_html(html)
    name = clean(row["name"])
    popup = _find_popup(root, row, name, require_single=require_single)
    type_line = _popup_type_line(popup)
    if not name or not type_line:
        _invalid("missing item name or base type")
    category = first_text(popup, "div", "property")
    properties = [
        clean(node.text())
        for node in walk(popup)
        if node.tag == "div" and "property" in classes(node)
    ]
    requirements = first_text(popup, "div", "requirements")
    class_id = category_class(category)
    data: dict[str, object] = {
        "name": name,
        "source_url": row["source_url"],
        "fetched_at": fetched_at,
        "section": row["section"],
        "class_id": class_id,
        "base_item": type_line,
        "item_class_category": category,
        "requirements": requirements,
        "properties": properties,
        "implicit_mods": _modifiers(popup, "implicit"),
        "explicit_mods": _modifiers(popup, "explicit"),
        "flavour_text": _flavour_text(popup),
        "drop_info": parse_drop_info(root),
    }
    if first_text(popup, "div", "corrupted") == "Corrupted":
        data["is_corrupted"] = True
    if class_id == "Jewel":
        for prop in properties:
            if limit := re.fullmatch(r"Limited To: (\d+)", prop):
                data["jewel_limit"] = int(limit[1])
    data.update(parse_requirements(requirements))
    data.update(parse_properties(properties))
    return msgspec.convert(data, type=_Row)


def _timestamp(value: str) -> datetime:
    """Cache mtimes and snapshot dates must refer to comparable instants.

    Returns:
        The parsed timezone-aware timestamp.
    """
    try:
        stamp = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        stamp = None
    if stamp is None or stamp.tzinfo is None:
        _fail(f"Invalid unique capture timestamp: {value!r}")
    return stamp


REQUIRED_ROW_FIELDS = ("name", "base_item", "class_id", "source_url", "fetched_at")


def _valid_required(row: _Row) -> bool:
    for key in REQUIRED_ROW_FIELDS:
        value = row.get(key)
        if not isinstance(value, str) or not value.strip():
            return False
    return _item_link(row.get("source_url", ""))


def _valid_mods(value: object) -> bool:
    try:
        mods = msgspec.convert(value, type=list[str])
    except ValueError:
        return False
    return all(mod.strip() for mod in mods)


def _valid_row(row: _Row) -> bool:
    jewel_limit = row.get("jewel_limit", 1)
    return bool(
        _valid_required(row)
        and type(row.get("is_corrupted", False)) is bool
        and type(jewel_limit) is int
        and jewel_limit >= 1
        and all(
            isinstance(row.get(key, ""), str)
            for key in ("flavour_text", "drop_info", "review_note")
        )
        and _valid_mods(row.get("implicit_mods"))
        and _valid_mods(row.get("explicit_mods"))
    )


def _load_snapshot(path: Path) -> tuple[dict[str, object], list[_Row]]:
    """Decode a snapshot file without trusting its JSON shape.

    Returns:
        The decoded mapping and its unique row list.
    """
    try:
        raw = msgspec.json.decode(path.read_text(encoding="utf-8"), type=object)
    except (OSError, ValueError) as exc:
        _fail(f"Cannot read unique snapshot {path}: {exc}")
    if not isinstance(raw, dict):
        _fail(f"Not a valid version 1 PoE2DB unique snapshot: {path}")
    snapshot = msgspec.convert(raw, type=dict[str, object])
    rows_obj = snapshot.get("uniques")
    if not isinstance(rows_obj, list):
        _fail(f"Not a valid version 1 PoE2DB unique snapshot: {path}")
    try:
        rows = msgspec.convert(rows_obj, type=list[_Row])
    except ValueError:
        _fail(f"Not a valid version 1 PoE2DB unique snapshot: {path}")
    return snapshot, rows


def _valid_header(snapshot: dict[str, object], rows: list[_Row]) -> bool:
    count = snapshot.get("count")
    return bool(
        rows
        and type(snapshot.get("schema_version")) is int
        and snapshot.get("schema_version") == 1
        and snapshot.get("source") == LIST_URL
        and isinstance(snapshot.get("fetched_at"), str)
        and bool(snapshot.get("fetched_at"))
        and type(count) is int
        and count == len(rows)
        and all(_valid_row(row) for row in rows)
    )


def _validated_names(
    snapshot: dict[str, object], rows: list[_Row], path: Path
) -> tuple[dict[str, _Row], set[str]]:
    by_name: dict[str, _Row] = {}
    for row in rows:
        name = row.get("name")
        if name is None:
            _fail(f"Not a valid version 1 PoE2DB unique snapshot: {path}")
        by_name[name.casefold()] = row
    if len(by_name) != len(rows) or len({row.get("source_url") for row in rows}) != len(rows):
        _fail(f"Duplicate unique names or URLs in {path}")
    names = {row.get("name", "") for row in rows}
    assert _timestamp(str(snapshot.get("fetched_at", ""))) is not None
    for row in rows:
        assert _timestamp(str(row.get("fetched_at", ""))) is not None
    if len({s.replace("/", "_").casefold() for s in names}) != len(rows):
        _fail(f"Conflicting output filenames in {path}")
    return by_name, names


def _valid_unlisted(snapshot: dict[str, object], names: set[str], path: Path) -> list[str]:
    unlisted_obj = snapshot.get("unlisted", [])
    if not isinstance(unlisted_obj, list):
        _fail(f"Invalid unlisted names in {path}")
    try:
        unlisted = msgspec.convert(unlisted_obj, type=list[str])
    except ValueError:
        _fail(f"Invalid unlisted names in {path}")
    if not all(name in names for name in unlisted):
        _fail(f"Invalid unlisted names in {path}")
    return unlisted


def _valid_aliases(
    snapshot: dict[str, object], by_name: dict[str, _Row], names: set[str], path: Path
) -> dict[str, str]:
    aliases_obj = snapshot.get("aliases", {})
    if not isinstance(aliases_obj, dict):
        _fail(f"Invalid unique aliases in {path}")
    try:
        aliases = msgspec.convert(aliases_obj, type=dict[str, str])
    except ValueError:
        _fail(f"Invalid unique aliases in {path}")
    valid_targets = all(alias.strip() and target in names for alias, target in aliases.items())
    keys = by_name.keys() | {key.casefold() for key in aliases}
    if not valid_targets or len(keys) != len(by_name) + len(aliases):
        _fail(f"Invalid unique aliases in {path}")
    return aliases


def _snapshot_value(snapshot: dict[str, object], rows: list[_Row], path: Path) -> _Snapshot:
    fetched_at = snapshot.get("fetched_at")
    if not isinstance(fetched_at, str):
        _fail(f"Not a valid version 1 PoE2DB unique snapshot: {path}")
    by_name, names = _validated_names(snapshot, rows, path)
    unlisted = _valid_unlisted(snapshot, names, path)
    aliases = _valid_aliases(snapshot, by_name, names, path)
    typed: _Snapshot = {
        "schema_version": 1,
        "source": LIST_URL,
        "fetched_at": fetched_at,
    }
    count = snapshot.get("count")
    if isinstance(count, int):
        typed["count"] = count
    typed["uniques"] = rows
    typed["aliases"] = aliases
    typed["unlisted"] = unlisted
    list_cards = snapshot.get("list_cards")
    if isinstance(list_cards, int):
        typed["list_cards"] = list_cards
    note = snapshot.get("coverage_note")
    if isinstance(note, str):
        typed["coverage_note"] = note
    return typed


def _merge_base(path: Path) -> tuple[_Snapshot, dict[str, _Row]]:
    """Refuse to replace an unrelated file or silently discard duplicate records.

    Returns:
        The validated snapshot and its rows indexed by lower-case name.
    """
    snapshot, rows = _load_snapshot(path)
    if not _valid_header(snapshot, rows):
        _fail(f"Not a valid version 1 PoE2DB unique snapshot: {path}")
    by_name, _ = _validated_names(snapshot, rows, path)
    return _snapshot_value(snapshot, rows, path), by_name


def _named_rows(
    rows: Sequence[_ListRow],
    names: Sequence[str],
    previous: Mapping[str, _Row],
    aliases: Mapping[str, str] | None = None,
) -> list[_ListRow]:
    by_url: dict[str, _Row] = {}
    for previous_row in previous.values():
        url = previous_row.get("source_url")
        if url is not None:
            by_url[url] = previous_row
    by_name: defaultdict[str, list[_ListRow]] = defaultdict(list)
    for row in rows:
        by_name[row["name"]].append(row)
    selected: dict[str, _ListRow] = {}
    for name in dict.fromkeys(names):
        matches = by_name[name]
        if len(matches) != 1:
            _fail(f"Expected one exact PoE2DB link for {name!r}, found {len(matches)}")
        row = matches[0]
        url = row["source_url"]
        if not _item_link(url):
            _fail(f"Unexpected PoE2DB link for {name!r}: {url}")
        old = previous.get(name.casefold())
        owner = by_url.get(url)
        owner_name = owner.get("name") if owner is not None else None
        rename = (
            old is None
            and owner_name is not None
            and aliases is not None
            and aliases.get(owner_name) == name
        )
        if not rename and (old is not owner or (old is not None and old.get("name") != name)):
            _fail(f"Name or URL changed for {name!r}; review the existing entry")
        if name.casefold() in selected:
            _fail(f"Duplicate unique name: {name}")
        selected[name.casefold()] = row
    return list(selected.values())


# Only compare fields actually shown on both the index and individual pages.
# Properties, drops and flavour cannot be inferred from index cards.
CARD_FIELDS: tuple[
    Literal["base_item", "class_id", "requirements", "implicit_mods", "explicit_mods"], ...
] = (
    "base_item",
    "class_id",
    "requirements",
    "implicit_mods",
    "explicit_mods",
)


def _differences(index: _ListRow | _Row, detail: _ListRow | _Row) -> list[str]:
    return [field for field in CARD_FIELDS if index.get(field) != detail.get(field)]


def _report(title: str, names: Sequence[str]) -> None:
    print(f"{title} ({len(names)}): " + ", ".join(sorted(names)))


def _cards_with_unlisted(
    rows: list[_ListRow], unlisted: Sequence[tuple[str, str]]
) -> tuple[dict[str, _ListRow], set[str]]:
    cards: dict[str, _ListRow] = {row["name"]: row for row in rows}
    links = {row["source_url"] for row in rows}
    direct: set[str] = set()
    for name, slug in unlisted:
        url = SITE_ROOT + "/us/" + slug
        if not name.strip() or name in cards or not _item_link(url) or url in links:
            _fail(f"Invalid or duplicate unlisted item: {name!r}, {slug!r}")
        cards[name] = {"name": name, "section": "Unlisted", "source_url": url, "slug": slug}
        links.add(url)
        direct.add(name)
    return cards, direct


def _apply_new_aliases(
    cards: Mapping[str, _ListRow],
    previous: Mapping[str, _Row],
    aliases: dict[str, str],
    new_aliases: Sequence[tuple[str, str]],
) -> None:
    for old, new in new_aliases:
        if old in aliases and aliases[old] != new:
            _fail(f"Conflicting alias for {old!r}")
        if new not in cards:
            _fail(f"Alias target not in the index: {new!r}")
        old_row = previous.get(old.casefold())
        if old_row is not None and old_row.get("review_note"):
            _fail(f"{old!r} is held for review; resolve its review_note first")
        # A later rename of the current target must also update its older spellings.
        for alias, target in aliases.items():
            if target == old:
                aliases[alias] = new
        aliases[old] = new


def _validate_alias_names(
    cards: Mapping[str, _ListRow],
    direct: set[str],
    previous: Mapping[str, _Row],
    aliases: Mapping[str, str],
) -> None:
    known = {row.get("name", "") for row in previous.values()} | cards.keys()
    for old, new in aliases.items():
        if not old.strip() or new not in known or new in aliases:
            _fail(f"Invalid alias {old!r} -> {new!r}")
        # Reviewed old and current cards may list different level requirements.
        # Do not silently hide different bases or different sets of modifiers.
        if old in cards and (
            old in direct
            or new in direct
            or new not in cards
            or set(_differences(cards[old], cards[new])) - {"requirements"}
        ):
            _fail(f"Alias {old!r} and {new!r} have different cards; review both")
    names = known | aliases.keys()
    if len({s.casefold() for s in names}) != len(names):
        _fail("Ambiguous item or alias capitalization; review the snapshot")


@dataclass(frozen=True, slots=True)
class _AliasContext:
    cards: Mapping[str, _ListRow]
    aliases: Mapping[str, str]
    direct: set[str]
    unlisted: Sequence[str]


def _changed_rows(
    listed: Sequence[_ListRow], previous: Mapping[str, _Row], context: _AliasContext
) -> tuple[list[str], list[str], list[_ListRow], list[str], list[str]]:
    missing = [
        str(row.get("name", ""))
        for row in previous.values()
        if row.get("name") not in context.cards and row.get("name") not in context.aliases
    ]
    added: list[str] = []
    changed: list[str] = []
    selected: list[_ListRow] = []
    held = [str(row.get("name", "")) for row in previous.values() if row.get("review_note")]
    for row in listed:
        old = previous.get(row["name"].casefold())
        if old is not None and old.get("review_note"):
            continue
        if (
            old is None
            or row["name"] in context.direct
            or row["name"] in context.unlisted
            or _differences(row, old)
        ):
            selected.append(row)
            (changed if old is not None else added).append(row["name"])
    return added, changed, selected, missing, held


def _refresh_rows(
    rows: list[_ListRow],
    result: _Snapshot,
    previous: Mapping[str, _Row],
    new_aliases: Sequence[tuple[str, str]],
    unlisted: Sequence[tuple[str, str]] = (),
) -> list[_ListRow]:
    """Plan a conservative merge. No fuzzy matching or automatic removals.

    Returns:
        The rows whose details must be fetched again.
    """
    cards, direct = _cards_with_unlisted(rows, unlisted)
    aliases = result.get("aliases")
    if aliases is None:
        aliases = {}
        result["aliases"] = aliases
    _apply_new_aliases(cards, previous, aliases, new_aliases)
    _validate_alias_names(cards, direct, previous, aliases)
    listed = [card for name, card in cards.items() if name not in aliases]
    assert _named_rows(listed, [row["name"] for row in listed], previous, aliases) is not None
    context = _AliasContext(cards, aliases, direct, result.get("unlisted", []))
    added, changed, selected, missing, held = _changed_rows(listed, previous, context)
    _report("Added", added)
    _report("Changed", changed)
    _report("Missing from index, retained", missing)
    _report("Held for manual review", held)
    _report("Reviewed aliases", [f"{old} -> {new}" for old, new in aliases.items()])
    if direct:
        _report("Explicit unlisted details", sorted(direct))
    result["unlisted"] = sorted(set(missing) | direct)
    return selected


@dataclass(frozen=True, slots=True)
class _Args:
    out: Path
    cache: Path | None
    delay: float
    limit: int | None
    name: list[str]
    refresh: bool
    alias: list[tuple[str, str]]
    unlisted: list[tuple[str, str]]


def _paired(value: object) -> list[tuple[str, str]]:
    if value is None:
        return []
    try:
        return msgspec.convert(value, type=list[tuple[str, str]])
    except ValueError as exc:
        msg = "Expected repeated two-item options"
        raise TypeError(msg) from exc


def _parse_args(parser: argparse.ArgumentParser, argv: Sequence[str] | None) -> _Args:
    args = parser.parse_args(argv)
    out = getattr(args, "out", None)
    cache = getattr(args, "cache", None)
    delay = getattr(args, "delay", 0.5)
    limit = getattr(args, "limit", None)
    names = getattr(args, "name", None)
    refresh = getattr(args, "refresh", False)
    if not isinstance(out, Path):
        msg = "--out is required"
        raise TypeError(msg)
    if cache is not None and not isinstance(cache, Path):
        msg = "Invalid --cache option"
        raise TypeError(msg)
    if not isinstance(delay, float | int) or isinstance(delay, bool):
        msg = "Invalid --delay option"
        raise TypeError(msg)
    if limit is not None and (not isinstance(limit, int) or isinstance(limit, bool)):
        msg = "Invalid --limit option"
        raise TypeError(msg)
    if not isinstance(refresh, bool):
        msg = "Invalid --refresh option"
        raise TypeError(msg)
    if names is None:
        parsed_names: list[str] = []
    else:
        try:
            parsed_names = msgspec.convert(names, type=list[str])
        except ValueError as exc:
            msg = "Invalid --name option"
            raise TypeError(msg) from exc
    return _Args(
        out=out,
        cache=cache,
        delay=float(delay),
        limit=limit,
        name=parsed_names,
        refresh=refresh,
        alias=_paired(getattr(args, "alias", None)),
        unlisted=_paired(getattr(args, "unlisted", None)),
    )


def _merge_item(
    item: _Row,
    row: _ListRow,
    previous_by_url: Mapping[str, _Row],
    page_fetched_at: str,
    *,
    refresh: bool,
) -> _Row:
    if not item.get("class_id") or not item.get("explicit_mods"):
        msg = "missing item class or modifiers"
        raise ValueError(msg)
    if "base_item" in row and (fields := _differences(row, item)):
        msg = "index and detail disagree on " + ", ".join(fields)
        raise ValueError(msg)
    # _named_rows verified URL ownership, including reviewed renames.
    # Check freshness and drops by URL, but retain prose only by title.
    old = previous_by_url.get(item.get("source_url", ""))
    old_fetched_at = old.get("fetched_at", "") if old is not None else ""
    if (
        refresh
        and old is not None
        and old_fetched_at
        and _timestamp(page_fetched_at) < _timestamp(old_fetched_at)
    ):
        msg = "item capture predates the snapshot; choose a fresh cache"
        raise ValueError(msg)
    item["flavour_text"] = (
        old.get("flavour_text", "")
        if old is not None and old.get("name") == item.get("name")
        else ""
    )
    drop_info = old.get("drop_info") if old is not None else None
    if not item.get("drop_info") and drop_info:
        item["drop_info"] = drop_info
        print(f"Review retained drop info: {item.get('name', '')}")
    return item


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    assert (
        parser.add_argument(
            "--out",
            type=Path,
            required=True,
            help="Separate candidate JSON file. Never overwrites the bundled snapshot.",
        )
        is not None
    )
    assert (
        parser.add_argument(
            "--cache",
            type=Path,
            help="Reuse a capture directory. Use a new directory for each patch. Only full rebuilds default to .cache/poe2db.",
        )
        is not None
    )
    assert (
        parser.add_argument(
            "--delay",
            type=float,
            default=0.5,
            help="Seconds between network requests. The default is 2 requests per second.",
        )
        is not None
    )
    selection = parser.add_mutually_exclusive_group()
    assert (
        selection.add_argument(
            "--limit", type=int, help="Fetch only the first N pages, for a test."
        )
        is not None
    )
    assert (
        selection.add_argument(
            "--name",
            action="append",
            help="Refresh one exact name, bypassing the HTML cache. Repeat for more names.",
        )
        is not None
    )
    assert (
        selection.add_argument(
            "--refresh",
            action="store_true",
            help="Reconcile all index cards and fetch only new or changed details.",
        )
        is not None
    )
    assert (
        parser.add_argument(
            "--alias",
            action="append",
            nargs=2,
            metavar=("OLD", "CURRENT"),
            default=[],
            help="With --refresh, record a reviewed rename or alternate spelling. Repeatable.",
        )
        is not None
    )
    assert (
        parser.add_argument(
            "--unlisted",
            action="append",
            nargs=2,
            metavar=("NAME", "SLUG"),
            default=[],
            help="With --refresh, check an exact unlisted PoE2DB name and /us/ slug. Repeatable.",
        )
        is not None
    )
    return parser


def _resolve_target(parser: argparse.ArgumentParser, args: _Args) -> tuple[Path, bool]:
    if (args.alias or args.unlisted) and not args.refresh:
        parser.error("--alias and --unlisted require --refresh")
    if args.out.resolve() == SNAPSHOT.resolve():
        parser.error("Choose an --out FILE distinct from the bundled snapshot")
    if args.limit is not None and args.limit < 1:
        parser.error("--limit needs a positive count")
    if args.delay < 0:
        parser.error("--delay must be non-negative")
    merge = bool(args.name or args.refresh)
    if not merge and args.out.exists():
        parser.error("Use a new --out FILE for a raw full or limited rebuild")
    return args.out, merge


def _merge_state(
    parser: argparse.ArgumentParser, out: Path, *, merge: bool
) -> tuple[_Snapshot, dict[str, _Row]]:
    if not merge:
        return {}, {}
    if out.is_symlink() or (out.exists() and not out.is_file()):
        parser.error("A merge needs a regular output file")
    return _merge_base(out if out.exists() else SNAPSHOT)


@dataclass(slots=True)
class _BaseState:
    result: _Snapshot
    previous: dict[str, _Row]
    fetched_at: str


def _select_rows(
    parser: argparse.ArgumentParser,
    args: _Args,
    rows: list[_ListRow],
    state: _BaseState,
) -> tuple[list[_ListRow], dict[str, str]]:
    if args.refresh:
        if _timestamp(state.fetched_at) < _timestamp(state.result.get("fetched_at", "")):
            _fail("Index capture predates the snapshot; choose a fresh cache")
        return _refresh_rows(
            rows, state.result, state.previous, args.alias, args.unlisted
        ), state.result.get("aliases", {})
    if args.name:
        snapshot_aliases = state.result.get("aliases", {})
        for name in args.name:
            if name in snapshot_aliases:
                parser.error(f"{name!r} is an alias; use {snapshot_aliases[name]!r}")
            old_row = state.previous.get(name.casefold())
            if old_row is not None and old_row.get("review_note"):
                parser.error(f"{name!r} is held for review; resolve its review_note first")
        return _named_rows(rows, args.name, state.previous), {}
    if args.limit is not None:
        return rows[: args.limit], {}
    return rows, {}


def _collect_rows(
    rows: list[_ListRow],
    cache: Path | None,
    args: _Args,
    previous_by_url: Mapping[str, _Row],
) -> tuple[list[_Row], list[str]]:
    uniques: list[_Row] = []
    errors: list[str] = []
    merge = bool(args.name or args.refresh)
    for index, row in enumerate(rows, start=1):
        cache_name = re.sub(r"[^A-Za-z0-9_.-]+", "_", row["slug"]) + ".html"
        try:
            html, page_fetched_at = fetch(
                row["source_url"], cache / "pages" / cache_name if cache else None, args.delay
            )
            item = parse_item(html, row, page_fetched_at, require_single=merge)
            if merge:
                item = _merge_item(
                    item, row, previous_by_url, page_fetched_at, refresh=args.refresh
                )
            uniques.append(item)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError) as exc:
            errors.append(f"{row['source_url']}: {exc}")
        print(f"{index:4d}/{len(rows)} {row['name']}", flush=True)
    return uniques, errors


@dataclass(frozen=True, slots=True)
class _MergeWork:
    result: _Snapshot
    previous: dict[str, _Row]
    aliases: Mapping[str, str]
    uniques: list[_Row]
    html: str
    fetched_at: str
    refresh: bool


def _merge_result(work: _MergeWork) -> None:
    work.previous.update((str(row.get("name", "")).casefold(), row) for row in work.uniques)
    for alias_name in work.aliases:
        key = alias_name.casefold()
        if key in work.previous:
            del work.previous[key]
    work.result["uniques"] = list(work.previous.values())
    work.result["count"] = len(work.previous)
    if work.refresh:
        work.result["fetched_at"] = work.fetched_at
        work.result["list_cards"] = count_list_cards(work.html)
        work.result["coverage_note"] = (
            "Index date and card count include variants. Each row has its own detail URL "
            "and capture date. Unlisted rows do not establish availability. "
            "Reviewed aliases resolve to one draft; check review_note for held items."
        )
    elif "unlisted" not in work.result:
        work.result["coverage_note"] = (
            "List date and card count refer to the original list, not a full refresh. "
            "Individual pages may be newer; see each source_url and fetched_at."
        )


def _rows_by_url(previous: Mapping[str, _Row]) -> dict[str, _Row]:
    rows: dict[str, _Row] = {}
    for row in previous.values():
        url = row.get("source_url")
        if url is not None:
            rows[url] = row
    return rows


def _new_snapshot(list_html: str, list_fetched_at: str, uniques: list[_Row]) -> _Snapshot:
    return {
        "schema_version": 1,
        "source": LIST_URL,
        "fetched_at": list_fetched_at,
        "list_cards": count_list_cards(list_html),
        "count": len(uniques),
        "coverage_note": (
            "The list has variant cards that point to existing unique pages. "
            "Pages that are not linked from the list are not included."
        ),
        "uniques": uniques,
    }


def _write_snapshot(out: Path, result: _Snapshot, *, merge: bool) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as workdir:
        temporary = Path(workdir) / out.name
        text = json.dumps(result, ensure_ascii=False, indent=1) + "\n"
        if temporary.write_text(text, encoding="utf-8") != len(text):
            msg = f"Short write for {temporary}"
            raise OSError(msg)
        if merge:
            _base_snapshot, _base_rows = _merge_base(temporary)
        replaced = temporary.replace(out)
        if replaced != out:
            msg = f"Could not publish snapshot {out}"
            raise OSError(msg)


def main(argv: Sequence[str] | None = None) -> None:
    parser = _build_parser()
    args = _parse_args(parser, argv)
    out, merge = _resolve_target(parser, args)
    result, previous = _merge_state(parser, out, merge=merge)
    previous_by_url = _rows_by_url(previous)
    cache = None if args.name else args.cache
    if not merge and not cache:
        cache = Path(".cache/poe2db")
    list_html, list_fetched_at = fetch(
        LIST_URL, cache / "Unique_item.html" if cache else None, args.delay
    )
    rows = parse_list(list_html, strict=args.refresh)
    if not rows:
        _fail("poe2db unique list had no unique links")
    state = _BaseState(result, previous, list_fetched_at)
    rows, aliases = _select_rows(parser, args, rows, state)
    uniques, errors = _collect_rows(rows, cache, args, previous_by_url)
    if errors:
        print("\n".join(errors), flush=True)
        _fail(f"{len(errors)} unique page(s) could not be parsed")
    if merge:
        _merge_result(
            _MergeWork(
                state.result,
                state.previous,
                aliases,
                uniques,
                list_html,
                list_fetched_at,
                args.refresh,
            )
        )
    else:
        result = _new_snapshot(list_html, list_fetched_at, uniques)
    _write_snapshot(out, result, merge=merge)
    print(f"Wrote {result.get('count', 0)} unique pages to {out}")


if __name__ == "__main__":
    main()
