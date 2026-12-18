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
from collections.abc import Iterator, Sequence
from datetime import UTC, datetime
from html.parser import HTMLParser
from itertools import pairwise
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import ClassVar, NoReturn, TypedDict
from urllib.parse import unquote

from typing_extensions import override

SNAPSHOT = Path(__file__).resolve().parents[2] / "PyPoE/resources/poe2/poe2db_uniques.json"
LIST_URL = "https://poe2db.tw/us/Unique_item"
SITE_ROOT = "https://poe2db.tw"
USER_AGENT = "PyPoE-poe2wiki-uniques/1.1 (offline unique cache; https://github.com/cakegod/PyPoE)"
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


class _ListRow(_CardFields):
    name: str
    source_url: str
    slug: str
    section: str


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


def fetch(url: str, cache_path: Path | None, delay: float) -> tuple[str, str]:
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
        raise ValueError("Expected an HTTPS PoE2DB item URL")
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(1, 4):
        time.sleep(delay)
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                body = response.read()
                content_type = response.headers.get("content-type", "")
        except urllib.error.HTTPError as exc:
            if exc.code in (403, 429):
                raise SystemExit(
                    "poe2db refused the fetch with HTTP %s for %s" % (exc.code, url)
                ) from None
            if attempt == 3:
                raise
            time.sleep(5 * attempt)
            continue
        except urllib.error.URLError as exc:
            if attempt == 3:
                raise SystemExit("poe2db fetch failed for %s: %s" % (url, exc)) from None
            time.sleep(5 * attempt)
            continue
        if not body or "text/html" not in content_type:
            raise SystemExit("poe2db returned no HTML for %s (type %s)" % (url, content_type))
        if cache_path is not None:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_bytes(body)
        fetched_at = datetime.now(UTC).replace(microsecond=0).isoformat()
        return body.decode("utf-8", errors="replace"), fetched_at
    raise AssertionError("unreachable")


def canonical_url(href: str) -> str:
    if href.startswith("http"):
        return href
    if href.startswith("/"):
        return SITE_ROOT + href
    return SITE_ROOT + "/us/" + href


def count_list_cards(html: str) -> int:
    root = parse_html(html)
    return sum(node.tag == "div" and node.attrs.get("class") == "col" for node in walk(root))


def _item_link(url: str) -> bool:
    # A source change must not send requests to other sites or local cache paths.
    slug = url.removeprefix(SITE_ROOT + "/us/")
    return (
        slug != url
        and re.fullmatch(r"[a-zA-Z0-9_%.-]+", slug)
        and unquote(slug) not in (".", "..")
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
    """The index shows the normal base, unlike a page with several same-name variants."""
    card = anchor.parent
    while card is not None and "col" not in classes(card):
        card = card.parent
    base = first_text(anchor, "span", "uniqueTypeLine")
    if card is None or not base or anchor.parent.parent is None:
        return {}
    # Category has no class; it is the sibling immediately after the title block.
    blocks = [n for n in anchor.parent.parent.children if not isinstance(n, str)]
    category = next((b for a, b in pairwise(blocks) if a is anchor.parent), None)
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
    """Reject partial captures and unrecognised variants before planning any requests."""
    seen: set[str] = set()
    titles: set[Node] = set()
    parents: set[str] = set()
    for tab in walk(root):
        if "tab-pane" not in classes(tab):
            continue
        key = tab.attrs.get("id")
        if not key or key in seen:
            raise SystemExit(f"Missing or duplicate PoE2DB section id: {key!r}")
        seen.add(key)
        title = first_text(tab, "h5", "card-header")
        count = re.search(r"/\s*(\d+)$", title)
        cards = [n for n in walk(tab) if "col" in classes(n)]
        if not count or int(count[1]) != len(cards):
            raise SystemExit(f"Incomplete PoE2DB section: {title} ({len(cards)} cards)")
        for card in cards:
            if key == "CultivatedUniques":
                links = {
                    canonical_url(n.attrs.get("href", ""))
                    for n in walk(card)
                    if n.tag == "a" and "UniqueItem" in classes(n)
                }
                if len(links) != 1:
                    raise SystemExit("Unrecognised PoE2DB variant card")
                parents.update(links)
                continue
            anchors = [
                n for n in walk(card) if n.tag == "a" and first_text(n, "span", "uniqueName")
            ]
            if len(anchors) != 1:
                raise SystemExit(f"Unrecognised PoE2DB card in {title}")
            titles.add(anchors[0])
    missing = SECTION_NAMES.keys() - seen
    if missing:
        raise SystemExit("Missing PoE2DB sections: " + ", ".join(sorted(missing)))
    return titles, parents


def parse_list(html: str, *, strict: bool = False) -> list[_ListRow]:
    root = parse_html(html)
    rows: list[_ListRow] = []
    seen: set[str] = set()
    seen_names: set[str] = set()
    titles: set[Node] = set()
    parents: set[str] = set()
    if strict:
        titles, parents = _check_sections(root)
    for anchor in walk(root):
        if anchor.tag != "a":
            continue
        names = [
            node for node in walk(anchor) if node.tag == "span" and "uniqueName" in classes(node)
        ]
        if not names:
            continue
        href = anchor.attrs.get("href", "")
        if not href:
            if strict:
                raise SystemExit("Missing PoE2DB item link")
            continue
        section = "Other"
        parent = anchor.parent
        while parent is not None:
            if "tab-pane" in classes(parent) and parent.attrs.get("id"):
                section = SECTION_NAMES.get(parent.attrs["id"], parent.attrs["id"])
                break
            parent = parent.parent
        source = canonical_url(href)
        name = clean(names[0].text())
        fields = _card_fields(anchor)
        if strict:
            if anchor not in titles:
                raise SystemExit(f"Unexpected PoE2DB item outside normal cards: {name!r}")
            if len(names) != 1 or not name or not _item_link(source):
                raise SystemExit(f"Unexpected PoE2DB item link for {name!r}: {source}")
            if source in seen or name.casefold() in seen_names:
                raise SystemExit(f"Ambiguous PoE2DB item: {name!r} ({source})")
            if not fields or not fields["class_id"] or not any(fields["explicit_mods"]):
                raise SystemExit(f"Incomplete PoE2DB card for {name!r}")
            seen_names.add(name.casefold())
        if source in seen:
            continue
        seen.add(source)
        rows.append(
            {
                "name": name,
                "source_url": source,
                "slug": source.rstrip("/").rsplit("/", 1)[-1],
                "section": section,
                **fields,
            }
        )
    if strict and not parents <= seen:
        raise SystemExit("PoE2DB variant links to an unknown item; review the index")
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


def parse_properties(properties: Sequence[str]) -> dict[str, float | int]:
    stats: dict[str, float | int] = {}
    for prop in properties:
        if ":" not in prop:
            continue
        key, value = prop.split(":", 1)
        key = key.strip().lower()
        value = value.strip()
        if key == "physical damage":
            match = re.match(r"(\d+)-(\d+)", value)
            if match:
                stats["physical_damage_min"] = int(match.group(1))
                stats["physical_damage_max"] = int(match.group(2))
        elif key in (
            "armour",
            "evasion rating",
            "energy shield",
            "spirit",
            "block chance",
        ):
            number = parse_number(value)
            if number is not None:
                stats[key.replace(" ", "_")] = number
        elif key in ("critical hit chance", "attacks per second"):
            number = parse_number(value)
            if number is not None:
                stats[
                    "critical_strike_chance" if key == "critical hit chance" else "attack_speed"
                ] = number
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
    for amount, attribute in re.findall(r"(\d+)\s+(Str|Dex|Int)\b", text):
        req[
            "required_" + {"Str": "strength", "Dex": "dexterity", "Int": "intelligence"}[attribute]
        ] = int(amount)
    return req


def parse_drop_info(root: Node) -> str:
    for card in walk(root):
        if card.tag != "div" or "name-value" not in classes(card):
            continue
        name_node = None
        value_node = None
        for child in walk(card):
            if child.tag == "div" and child.attrs.get("class") == "name":
                name_node = child
            elif child.tag == "div" and child.attrs.get("class") == "value":
                value_node = child
        if name_node is None or clean(name_node.text()) not in ("Limit", "Drops from"):
            continue
        if value_node is None:
            continue
        value = clean(value_node.text())
        if value.strip("「」") == "Drop disabled":
            return "Drop disabled"
        if "Dropped by" not in value:
            continue
        value = value.replace("Dropped by", "").strip()
        value = value.replace("「", "").replace("」", "").strip()
        if value:
            return "Dropped by " + value
    return ""


def parse_item(
    html: str, row: _ListRow, fetched_at: str, *, require_single: bool = False
) -> dict[str, object]:
    root = parse_html(html)
    name = clean(row["name"])
    matches = [
        node
        for node in walk(root)
        if node.tag == "div"
        and {"newItemPopup", "UniquePopup"} <= classes(node)
        and first_text(node, "div", "itemName") == name
        and (not row.get("base_item") or first_text(node, "div", "typeLine") == row["base_item"])
    ]
    if require_single and len(matches) > 1 and "base_item" in row:
        # A Raven-Touched version can share both the name and the base.
        # The normal card must identify exactly one complete set of mechanics.
        matches = [
            node
            for node in matches
            if _modifiers(node, "implicit") == row["implicit_mods"]
            and _modifiers(node, "explicit") == row["explicit_mods"]
            and first_text(node, "div", "requirements") == row["requirements"]
            and category_class(first_text(node, "div", "property")) == row["class_id"]
        ]
    if not matches:
        raise ValueError(f"no matching unique item popup for {name}")
    if require_single and len(matches) != 1:
        raise ValueError(f"multiple unique item popups for {name}")
    popup = matches[0]
    item_names = [node for node in walk(popup) if node.tag == "div" and "itemName" in classes(node)]
    type_line = ""
    for node in item_names[1:]:
        if "typeLine" in classes(node):
            type_line = clean(node.text())
            break
    if not name or not type_line:
        raise ValueError("missing item name or base type")

    category = first_text(popup, "div", "property")
    properties = [
        clean(node.text())
        for node in walk(popup)
        if node.tag == "div" and "property" in classes(node)
    ]
    requirements = first_text(popup, "div", "requirements")
    implicit = _modifiers(popup, "implicit")
    explicit = _modifiers(popup, "explicit")
    flavour = ""
    flavour_node = first_node(popup, "div", "FlavourText")
    if flavour_node is not None:
        flavour = "\n".join(
            clean(line) for line in flavour_node.text("\n").split("\n") if line.strip()
        )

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
        "implicit_mods": implicit,
        "explicit_mods": explicit,
        "flavour_text": flavour,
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
    return data


def _timestamp(value: str) -> datetime:
    """Cache mtimes and snapshot dates must refer to comparable instants."""
    try:
        stamp = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        stamp = None
    if stamp is None or stamp.tzinfo is None:
        raise SystemExit(f"Invalid unique capture timestamp: {value!r}")
    return stamp


def _merge_base(path: Path) -> tuple[dict[str, object], dict[str, _ListRow]]:
    """Refuse to replace an unrelated file or silently discard duplicate records."""
    try:
        snapshot = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SystemExit(f"Cannot read unique snapshot {path}: {exc}") from exc
    rows = snapshot.get("uniques") if isinstance(snapshot, dict) else None
    required = ("name", "base_item", "class_id", "source_url", "fetched_at")
    if (
        not isinstance(rows, list)
        or not rows
        or type(snapshot.get("schema_version")) is not int
        or snapshot.get("schema_version") != 1
        or snapshot.get("source") != LIST_URL
        or not isinstance(snapshot.get("fetched_at"), str)
        or not snapshot["fetched_at"]
        or type(snapshot.get("count")) is not int
        or snapshot.get("count") != len(rows)
        or any(
            not isinstance(row, dict)
            or not all(isinstance(row.get(key), str) and row[key].strip() for key in required)
            or not _item_link(row["source_url"])
            or type(row.get("is_corrupted", False)) is not bool
            or type(row.get("jewel_limit", 1)) is not int
            or row.get("jewel_limit", 1) < 1
            or not all(
                isinstance(row.get(key, ""), str)
                for key in ("flavour_text", "drop_info", "review_note")
            )
            or not all(
                isinstance(row.get(key), list)
                and all(isinstance(mod, str) and mod.strip() for mod in row[key])
                for key in ("implicit_mods", "explicit_mods")
            )
            for row in rows
        )
    ):
        raise SystemExit(f"Not a valid version 1 PoE2DB unique snapshot: {path}")
    by_name = {row["name"].casefold(): row for row in rows}
    if len(by_name) != len(rows) or len({r["source_url"] for r in rows}) != len(rows):
        raise SystemExit(f"Duplicate unique names or URLs in {path}")
    names = {row["name"] for row in rows}
    _timestamp(snapshot["fetched_at"])
    for row in rows:
        _timestamp(row["fetched_at"])
    unlisted = snapshot.get("unlisted", [])
    if not isinstance(unlisted, list) or not all(
        isinstance(n, str) and n in names for n in unlisted
    ):
        raise SystemExit(f"Invalid unlisted names in {path}")
    if len({s.replace("/", "_").casefold() for s in names}) != len(rows):
        raise SystemExit(f"Conflicting output filenames in {path}")
    aliases = snapshot.get("aliases", {})
    if (
        not isinstance(aliases, dict)
        or any(
            not alias.strip() or not isinstance(target, str) or target not in names
            for alias, target in aliases.items()
        )
        or len(by_name.keys() | {key.casefold() for key in aliases}) != len(rows) + len(aliases)
    ):
        raise SystemExit(f"Invalid unique aliases in {path}")
    return snapshot, by_name


def _named_rows(
    rows: Sequence[_ListRow],
    names: Sequence[str],
    previous: dict[str, _ListRow],
    aliases: dict[str, str] | None = None,
) -> list[_ListRow]:
    by_url = {row["source_url"]: row for row in previous.values()}
    by_name: defaultdict[str, list[_ListRow]] = defaultdict(list)
    for row in rows:
        by_name[row["name"]].append(row)
    selected = {}
    for name in dict.fromkeys(names):
        matches = by_name[name]
        if len(matches) != 1:
            raise SystemExit(f"Expected one exact PoE2DB link for {name!r}, found {len(matches)}")
        row = matches[0]
        url = row["source_url"]
        if not _item_link(url):
            raise SystemExit(f"Unexpected PoE2DB link for {name!r}: {url}")
        old = previous.get(name.casefold())
        owner = by_url.get(url)
        rename = old is None and owner and aliases and aliases.get(owner["name"]) == name
        if not rename and (old is not owner or (old and old["name"] != name)):
            raise SystemExit(f"Name or URL changed for {name!r}; review the existing entry")
        if name.casefold() in selected:
            raise SystemExit(f"Duplicate unique name: {name}")
        selected[name.casefold()] = row
    return list(selected.values())


# Only compare fields actually shown on both the index and individual pages.
# Properties, drops and flavour cannot be inferred from index cards.
CARD_FIELDS = ("base_item", "class_id", "requirements", "implicit_mods", "explicit_mods")


def _differences(index: _ListRow, detail: dict[str, object]) -> list[str]:
    return [field for field in CARD_FIELDS if index[field] != detail.get(field)]


def _report(title: str, names: Sequence[str]) -> None:
    print(f"{title} ({len(names)}): " + ", ".join(sorted(names)))


def _refresh_rows(
    rows: list[_ListRow],
    result: dict[str, object],
    previous: dict[str, _ListRow],
    new_aliases: Sequence[tuple[str, str]],
    unlisted: Sequence[tuple[str, str]] = (),
) -> list[_ListRow]:
    """Plan a conservative merge. No fuzzy matching or automatic removals."""
    cards = {row["name"]: row for row in rows}
    links = {row["source_url"] for row in rows}
    direct = set()
    for name, slug in unlisted:
        url = SITE_ROOT + "/us/" + slug
        if not name.strip() or name in cards or not _item_link(url) or url in links:
            raise SystemExit(f"Invalid or duplicate unlisted item: {name!r}, {slug!r}")
        cards[name] = {"name": name, "section": "Unlisted", "source_url": url, "slug": slug}
        links.add(url)
        direct.add(name)
    aliases = result.setdefault("aliases", {})
    for old, new in new_aliases:
        if old in aliases and aliases[old] != new:
            raise SystemExit(f"Conflicting alias for {old!r}")
        if new not in cards:
            raise SystemExit(f"Alias target not in the index: {new!r}")
        if previous.get(old.casefold(), {}).get("review_note"):
            raise SystemExit(f"{old!r} is held for review; resolve its review_note first")
        # A later rename of the current target must also update its older spellings.
        for alias, target in aliases.items():
            if target == old:
                aliases[alias] = new
        aliases[old] = new

    known = {row["name"] for row in previous.values()} | cards.keys()
    for old, new in aliases.items():
        if not old.strip() or not isinstance(new, str) or new not in known or new in aliases:
            raise SystemExit(f"Invalid alias {old!r} -> {new!r}")
        # Reviewed old and current cards may list different level requirements.
        # Do not silently hide different bases or different sets of modifiers.
        if old in cards and (
            old in direct
            or new in direct
            or new not in cards
            or set(_differences(cards[old], cards[new])) - {"requirements"}
        ):
            raise SystemExit(f"Alias {old!r} and {new!r} have different cards; review both")
    names = known | aliases.keys()
    if len({s.casefold() for s in names}) != len(names):
        raise SystemExit("Ambiguous item or alias capitalization; review the snapshot")

    listed = [card for name, card in cards.items() if name not in aliases]
    _named_rows(listed, [r["name"] for r in listed], previous, aliases)
    missing = [
        r["name"] for r in previous.values() if r["name"] not in cards and r["name"] not in aliases
    ]
    added, changed, selected = [], [], []
    held = [r["name"] for r in previous.values() if r.get("review_note")]
    for row in listed:
        old = previous.get(row["name"].casefold())
        if old and old.get("review_note"):
            continue
        if (
            not old
            or row["name"] in direct
            or row["name"] in result.get("unlisted", ())
            or _differences(row, old)
        ):
            selected.append(row)
            (changed if old else added).append(row["name"])

    _report("Added", added)
    _report("Changed", changed)
    _report("Missing from index, retained", missing)
    _report("Held for manual review", held)
    _report("Reviewed aliases", [f"{old} -> {new}" for old, new in aliases.items()])
    if direct:
        _report("Explicit unlisted details", direct)
    result["unlisted"] = sorted(set(missing) | direct)
    return selected


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        type=Path,
        required=True,
        help="Separate candidate JSON file. Never overwrites the bundled snapshot.",
    )
    parser.add_argument(
        "--cache",
        type=Path,
        help="Reuse a capture directory. Use a new directory for each patch. "
        "Only full rebuilds default to .cache/poe2db.",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.5,
        help="Seconds between network requests. The default is 2 requests per second.",
    )
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--limit", type=int, help="Fetch only the first N pages, for a test.")
    selection.add_argument(
        "--name",
        action="append",
        help="Refresh one exact name, bypassing the HTML cache. Repeat for more names.",
    )
    selection.add_argument(
        "--refresh",
        action="store_true",
        help="Reconcile all index cards and fetch only new or changed details.",
    )
    parser.add_argument(
        "--alias",
        action="append",
        nargs=2,
        metavar=("OLD", "CURRENT"),
        default=[],
        help="With --refresh, record a reviewed rename or alternate spelling. Repeatable.",
    )
    parser.add_argument(
        "--unlisted",
        action="append",
        nargs=2,
        metavar=("NAME", "SLUG"),
        default=[],
        help="With --refresh, check an exact unlisted PoE2DB name and /us/ slug. Repeatable.",
    )
    args = parser.parse_args(argv)
    if (args.alias or args.unlisted) and not args.refresh:
        parser.error("--alias and --unlisted require --refresh")
    if args.out.resolve() == SNAPSHOT.resolve():
        parser.error("Choose an --out FILE distinct from the bundled snapshot")
    if args.limit is not None and args.limit < 1:
        parser.error("--limit needs a positive count")
    if args.delay < 0:
        parser.error("--delay must be non-negative")
    out = args.out
    merge = args.name or args.refresh
    if not merge and out.exists():
        parser.error("Use a new --out FILE for a raw full or limited rebuild")
    if merge:
        if out.is_symlink() or (out.exists() and not out.is_file()):
            parser.error("A merge needs a regular output file")
        result, previous = _merge_base(out if out.exists() else SNAPSHOT)
        previous_by_url = {row["source_url"]: row for row in previous.values()}

    cache = None if args.name else args.cache
    if not merge and not cache:
        cache = Path(".cache/poe2db")
    list_html, list_fetched_at = fetch(
        LIST_URL, cache / "Unique_item.html" if cache else None, args.delay
    )
    rows = parse_list(list_html, strict=args.refresh)
    if not rows:
        raise SystemExit("poe2db unique list had no unique links")
    aliases = {}
    if args.refresh:
        if _timestamp(list_fetched_at) < _timestamp(result["fetched_at"]):
            raise SystemExit("Index capture predates the snapshot; choose a fresh cache")
        rows = _refresh_rows(rows, result, previous, args.alias, args.unlisted)
        aliases = result["aliases"]
    elif args.name:
        for name in args.name:
            if name in result.get("aliases", {}):
                parser.error(f"{name!r} is an alias; use {result['aliases'][name]!r}")
            if previous.get(name.casefold(), {}).get("review_note"):
                parser.error(f"{name!r} is held for review; resolve its review_note first")
        rows = _named_rows(rows, args.name, previous)
    elif args.limit:
        rows = rows[: args.limit]

    uniques = []
    errors = []
    for index, row in enumerate(rows, start=1):
        cache_name = re.sub(r"[^A-Za-z0-9_.-]+", "_", row["slug"]) + ".html"
        try:
            html, page_fetched_at = fetch(
                row["source_url"], cache / "pages" / cache_name if cache else None, args.delay
            )
            item = parse_item(html, row, page_fetched_at, require_single=bool(merge))
            if merge:
                if not item["class_id"] or not any(item["explicit_mods"]):
                    raise ValueError("missing item class or modifiers")
                if "base_item" in row and (fields := _differences(row, item)):
                    raise ValueError("index and detail disagree on " + ", ".join(fields))
                # _named_rows verified URL ownership, including reviewed renames.
                # Check freshness and drops by URL, but retain prose only by title.
                old = previous_by_url.get(item["source_url"], {})
                if (
                    args.refresh
                    and old
                    and _timestamp(page_fetched_at) < _timestamp(old["fetched_at"])
                ):
                    raise ValueError("item capture predates the snapshot; choose a fresh cache")
                item["flavour_text"] = (
                    old.get("flavour_text", "") if old.get("name") == item["name"] else ""
                )
                if not item["drop_info"] and old.get("drop_info"):
                    item["drop_info"] = old["drop_info"]
                    print(f"Review retained drop info: {item['name']}")
            uniques.append(item)
        except Exception as exc:
            errors.append("%s: %s" % (row["source_url"], exc))
        print("%4d/%d %s" % (index, len(rows), row["name"]), flush=True)

    if errors:
        print("\n".join(errors), flush=True)
        raise SystemExit("%d unique page(s) could not be parsed" % len(errors))

    if merge:
        previous.update((row["name"].casefold(), row) for row in uniques)
        for old in aliases:
            previous.pop(old.casefold(), None)
        result["uniques"] = list(previous.values())
        result["count"] = len(previous)
        if args.refresh:
            result["fetched_at"] = list_fetched_at
            result["list_cards"] = count_list_cards(list_html)
            result["coverage_note"] = (
                "Index date and card count include variants. Each row has its own detail URL "
                "and capture date. Unlisted rows do not establish availability. "
                "Reviewed aliases resolve to one draft; check review_note for held items."
            )
        elif "unlisted" not in result:
            result["coverage_note"] = (
                "List date and card count refer to the original list, not a full refresh. "
                "Individual pages may be newer; see each source_url and fetched_at."
            )
    else:
        result = {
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
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as workdir:
        temporary = Path(workdir) / out.name
        temporary.write_text(
            json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
        )
        if merge:
            _merge_base(temporary)
        temporary.replace(out)
    print(f"Wrote {result['count']} unique pages to {out}")


if __name__ == "__main__":
    main()
