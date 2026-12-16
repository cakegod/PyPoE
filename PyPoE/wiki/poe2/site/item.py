"""Check the installed item reader and Cargo before publishing base items."""

import re
from collections import Counter

from PyPoE.wiki.poe2.article import article_fields
from PyPoE.wiki.poe2.publishing.update_api import WikiAPI, _batches
from PyPoE.wiki.poe2.site.tags import TITLE as TAGS
from PyPoE.wiki.poe2.site.tags import tag_rows

GAME = "Module:Game"
_HEADER = "game.constants.item.classes = {\n"
_CLASS = re.compile(r"    \['([\w -]+)'\] = \{", re.ASCII)
_STRING = r"'(?:[^'\\]|\\.)*'"
_VALUE = re.compile(rf"        (\w+) = (true|false|\d+|{_STRING}|\{{(?:{_STRING})?\}}),")
_MOD = re.compile(r"(?:implicit|explicit|map_fragment_bonus)[1-9]\d*(_random_list)?")
_ID = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_ %.-]*")


def item_classes(text: str) -> set[str]:
    """Read literal class records only. Never run Lua retrieved from the site."""
    text = text.replace("\r\n", "\n")
    invalid = "Check Module:Game manually. Cannot verify the installed item class table."
    if text.count(_HEADER) != 1:
        raise ValueError(invalid)
    body, end, _ = text.split(_HEADER, 1)[1].partition("\n}")
    if not end:
        raise ValueError(invalid)
    lines = iter(body.splitlines())
    classes = set()
    disabled = set()
    for line in lines:
        heading = _CLASS.fullmatch(line)
        if not heading or heading[1] in classes:
            raise ValueError(invalid)
        classes.add(heading[1])
        values = {}
        for field in lines:
            if field == "    },":
                break
            match = _VALUE.fullmatch(field)
            if not match or match[1] in values:
                raise ValueError(invalid)
            values[match[1]] = match[2]
        else:
            raise ValueError(invalid)
        if not values.get("id", "").isdigit() or values.get("disabled", "false") not in {
            "true",
            "false",
        }:
            raise ValueError(invalid)
        if values.get("disabled") == "true":
            disabled.add(heading[1])
    if not classes:
        raise ValueError(invalid)
    return classes - disabled


def stored_modifiers(api: WikiAPI, ids: set[str]) -> Counter[str]:
    """Ask the table Module:Item reads. A page may exist before Cargo indexes it."""
    if any(not _ID.fullmatch(mid) for mid in ids):
        raise ValueError("Check the modifier IDs before querying Cargo.")
    counts: Counter[str] = Counter()
    for batch in _batches(sorted(ids)):
        names = batch.split("|")
        query = 'mods.id IN ("' + '","'.join(names) + '")'
        result = api._request(
            "GET",
            action="cargoquery",
            tables="mods",
            fields="mods.id=mid",
            where=query,
            limit=500,
            order_by="mods._ID",
        )
        rows = result.get("cargoquery")
        if (
            not isinstance(rows, list)
            or len(rows) >= 500
            or result.get("warnings")
            or "continue" in result
        ):
            raise ValueError("Incomplete Cargo modifier lookup. Compare again.")
        for row in rows:
            fields = row.get("title") if isinstance(row, dict) else None
            if not isinstance(fields, dict) or fields.get("mid") not in names:
                raise ValueError("Unexpected Cargo modifier result. Compare again.")
            counts[fields["mid"]] += 1
    return counts


def item_issues(api: WikiAPI, articles: dict[str, str]) -> dict[str, str]:
    if not articles:
        return {}
    modules = api.snapshots([GAME, TAGS])

    def reader(title: str) -> str:
        page = modules.get(title)
        if (
            not page
            or page.missing
            or page.redirect
            or page.title != title
            or page.namespace != 828
            or page.model != "Scribunto"
        ):
            raise ValueError(f"Cannot verify {title}. Check the installed item reader.")
        return page.text

    classes = item_classes(reader(GAME))
    known = tag_rows(reader(TAGS))
    issues: dict[str, list[str]] = {}
    references: dict[str, set[str]] = {}
    for title, text in articles.items():
        fields = article_fields(text)
        problems = issues[title] = []
        if fields["class_id"] not in classes:
            problems.append(f"Missing or disabled class in {GAME}: {fields['class_id']}")
        unknown = {t.strip() for t in fields.get("tags", "").split(",") if t.strip()} - known.keys()
        if unknown:
            problems.append(f"Missing from {TAGS}: {', '.join(sorted(unknown))}")
        ids = set()
        for key, value in fields.items():
            if value and (match := _MOD.fullmatch(key)):
                for mid in value.split(",") if match[1] else [value]:
                    if not _ID.fullmatch(mid.strip()):
                        problems.append(f"Check the modifier ID in {key}")
                    else:
                        ids.add(mid.strip())
        references[title] = ids
    counts = stored_modifiers(api, set().union(*references.values()))
    for title, ids in references.items():
        if missing := sorted(mid for mid in ids if not counts[mid]):
            issues[title].append(
                "Missing from Cargo. Check indexing and Missing item modifiers: "
                + ", ".join(missing)
            )
        if duplicates := sorted(mid for mid in ids if counts[mid] > 1):
            issues[title].append("Multiple modifier rows in Cargo: " + ", ".join(duplicates))
    return {title: "\n".join(notes) for title, notes in issues.items() if notes}
