#!/usr/bin/env python3
"""Fetch the poe2db unique item pages into one offline JSON file.

A full run reuses cached HTML. With --name, fetch a fresh list and just the
named pages, then merge into --out or seed a new file from the bundled snapshot.
The exporter itself only reads JSON.
"""

import argparse
import json
import re
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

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
    "Shields": "Shield",
    "Spears": "Spear",
    "Staves": "Staff",
    "Talismans": "Talisman",
    "Tablet": "TowerAugmentation",
    "Two Hand Axes": "Two Hand Axe",
    "Vaal Staves": "Staff",
    "Two Hand Maces": "Two Hand Mace",
    "Two Hand Swords": "Two Hand Sword",
    "Wands": "Wand",
}


class Node:
    def __init__(self, tag="", attrs=None, parent=None):
        self.tag = tag
        self.attrs = dict(attrs or [])
        self.children = []
        self.parent = parent

    def text(self, br="\n"):
        parts = []
        for child in self.children:
            if isinstance(child, str):
                parts.append(child)
            elif child.tag == "br":
                parts.append(br)
            else:
                parts.append(child.text(br))
        return "".join(parts)


class TreeBuilder(HTMLParser):
    VOID = {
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

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("root")
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs, self.stack[-1])
        self.stack[-1].children.append(node)
        if tag not in self.VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.stack[-1].children.append(Node(tag, attrs, self.stack[-1]))

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                self.stack = self.stack[:index]
                return

    def handle_data(self, data):
        self.stack[-1].children.append(data)


def walk(node):
    yield node
    for child in node.children:
        if not isinstance(child, str):
            yield from walk(child)


def classes(node):
    return set(node.attrs.get("class", "").split())


def clean(text):
    return " ".join(text.split())


def parse_html(text):
    builder = TreeBuilder()
    builder.feed(text)
    return builder.root


def fetch(url, cache_path, delay):
    if cache_path is not None and cache_path.exists():
        # A cache hit did not contact the site now. Report when the cached
        # file was written, so the snapshot does not claim a newer fetch.
        fetched_at = (
            datetime.fromtimestamp(cache_path.stat().st_mtime, tz=UTC)
            .replace(microsecond=0)
            .isoformat()
        )
        return cache_path.read_text(encoding="utf-8"), fetched_at

    if urlsplit(url).scheme != "https":
        raise ValueError("PoE2DB URL must use HTTPS")
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})  # noqa: S310 - HTTPS only.
    for attempt in range(1, 4):
        time.sleep(delay)
        try:
            with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310 - HTTPS only.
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


def canonical_url(href):
    if href.startswith("http"):
        return href
    if href.startswith("/"):
        return SITE_ROOT + href
    return SITE_ROOT + "/us/" + href


def count_list_cards(html):
    root = parse_html(html)
    return sum(node.tag == "div" and node.attrs.get("class") == "col" for node in walk(root))


def parse_list(html):
    root = parse_html(html)
    rows = []
    seen = set()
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
            continue
        section = "Other"
        parent = anchor.parent
        while parent is not None:
            if "tab-pane" in classes(parent) and parent.attrs.get("id"):
                section = SECTION_NAMES.get(parent.attrs["id"], parent.attrs["id"])
                break
            parent = parent.parent
        source = canonical_url(href)
        if source in seen:
            continue
        seen.add(source)
        rows.append(
            {
                "name": clean(names[0].text()),
                "source_url": source,
                "slug": source.rstrip("/").rsplit("/", 1)[-1],
                "section": section,
            }
        )
    return rows


def first_node(root, tag, class_name):
    for node in walk(root):
        if node.tag == tag and class_name in classes(node):
            return node
    return None


def first_text(root, tag, class_name):
    node = first_node(root, tag, class_name)
    return clean(node.text("|")) if node else ""


def category_class(category):
    for category_name, class_id in CLASS_BY_CATEGORY.items():
        if category == category_name or category.endswith(" " + category_name):
            return class_id
    return category[:-1] if category.endswith("s") else category


def parse_number(value):
    match = re.search(r"-?\d+(?:\.\d+)?", value.replace(",", ""))
    return float(match.group()) if match else None


def parse_properties(properties):
    stats = {}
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


def parse_requirements(text):
    req = {}
    level = re.search(r"Level\s+(\d+)", text)
    if level:
        req["required_level"] = int(level.group(1))
    for amount, attribute in re.findall(r"(\d+)\s+(Str|Dex|Int)\b", text):
        req[
            "required_" + {"Str": "strength", "Dex": "dexterity", "Int": "intelligence"}[attribute]
        ] = int(amount)
    return req


def parse_drop_info(root):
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
        if "Dropped by" not in value:
            continue
        value = value.replace("Dropped by", "").strip()
        value = value.replace("「", "").replace("」", "").strip()
        if value:
            return "Dropped by " + value
    return ""


def parse_item(html, row, fetched_at, *, require_single=False):
    root = parse_html(html)
    popup = None
    name = ""
    for node in walk(root):
        if node.tag != "div" or "newItemPopup" not in classes(node):
            continue
        if "UniquePopup" not in classes(node):
            continue
        item_names = [
            child for child in walk(node) if child.tag == "div" and "itemName" in classes(child)
        ]
        candidate = clean(item_names[0].text()) if item_names else ""
        if candidate == clean(row["name"]):
            if popup is not None:
                raise ValueError(f"multiple unique item popups for {candidate}")
            popup = node
            name = candidate
            if not require_single:
                break
    if popup is None:
        raise ValueError("no unique item popup for %s" % row["name"])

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
    implicit = [
        clean(node.text())
        for node in walk(popup)
        if node.tag == "div" and "implicitMod" in classes(node)
    ]
    explicit = [
        clean(node.text())
        for node in walk(popup)
        if node.tag == "div" and "explicitMod" in classes(node)
    ]
    flavour = ""
    flavour_node = first_node(popup, "div", "FlavourText")
    if flavour_node is not None:
        flavour = "\n".join(
            clean(line) for line in flavour_node.text("\n").split("\n") if line.strip()
        )

    class_id = category_class(category)
    data = {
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
    data.update(parse_requirements(requirements))
    data.update(parse_properties(properties))
    return data


def _merge_base(path):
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
            or not row["source_url"].startswith(SITE_ROOT + "/us/")
            or not all(isinstance(row.get(key, ""), str) for key in ("flavour_text", "drop_info"))
            or not all(
                isinstance(row.get(key), list) and all(isinstance(mod, str) for mod in row[key])
                for key in ("implicit_mods", "explicit_mods")
            )
            for row in rows
        )
    ):
        raise SystemExit(f"Not a valid version 1 PoE2DB unique snapshot: {path}")
    by_name = {row["name"].casefold(): row for row in rows}
    if len(by_name) != len(rows) or len({r["source_url"] for r in rows}) != len(rows):
        raise SystemExit(f"Duplicate unique names or URLs in {path}")
    return snapshot, by_name


def _named_rows(rows, names, previous):
    by_url = {row["source_url"]: row for row in previous.values()}
    selected = {}
    for name in dict.fromkeys(names):
        matches = [row for row in rows if row["name"] == name]
        if len(matches) != 1:
            raise SystemExit(f"Expected one exact PoE2DB link for {name!r}, found {len(matches)}")
        row = matches[0]
        url = row["source_url"]
        if not url.startswith(SITE_ROOT + "/us/"):
            raise SystemExit(f"Unexpected PoE2DB link for {name!r}: {url}")
        old = previous.get(name.casefold())
        if old is not by_url.get(url) or (old and old["name"] != name):
            raise SystemExit(f"Name or URL changed for {name!r}; review the existing entry")
        if name.casefold() in selected:
            raise SystemExit(f"Duplicate unique name: {name}")
        selected[name.casefold()] = row
    return list(selected.values())


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        type=Path,
        help="JSON file to write (default for full runs: bundled snapshot).",
    )
    parser.add_argument(
        "--cache",
        type=Path,
        default=Path(".cache/poe2db"),
        help="Raw HTML cache. Ignored by git.",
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
    args = parser.parse_args(argv)
    if args.name and not args.out:
        parser.error("--name requires --out FILE")
    out = args.out or SNAPSHOT
    if args.name:
        if out.is_symlink() or (out.exists() and not out.is_file()):
            parser.error("--name needs a regular output file")
        result, previous = _merge_base(out if out.exists() else SNAPSHOT)

    cache = None if args.name else args.cache
    list_html, list_fetched_at = fetch(
        LIST_URL, cache / "Unique_item.html" if cache else None, args.delay
    )
    rows = parse_list(list_html)
    if not rows:
        raise SystemExit("poe2db unique list had no unique links")
    if args.name:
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
            item = parse_item(html, row, page_fetched_at, require_single=bool(args.name))
            if args.name:
                if not item["class_id"] or not (item["implicit_mods"] or item["explicit_mods"]):
                    raise ValueError("missing item class or modifiers")
                # A targeted mechanics refresh does not import new flavour prose.
                old = previous.get(item["name"].casefold(), {})
                item["flavour_text"] = old.get("flavour_text", "")
            uniques.append(item)
        except Exception as exc:
            errors.append("%s: %s" % (row["source_url"], exc))
        print("%4d/%d %s" % (index, len(rows), row["name"]), flush=True)

    if errors:
        print("\n".join(errors), flush=True)
        raise SystemExit("%d unique page(s) could not be parsed" % len(errors))

    if args.name:
        previous.update((row["name"].casefold(), row) for row in uniques)
        result["uniques"] = list(previous.values())
        result["count"] = len(previous)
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
        temporary.replace(out)
    print(f"Wrote {result['count']} unique pages to {out}")


if __name__ == "__main__":
    main()
