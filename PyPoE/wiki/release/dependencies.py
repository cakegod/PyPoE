"""Check the readers, tags, modifiers and skills used by the proposed text."""

import re
from collections import Counter, defaultdict
from collections.abc import Iterator, Mapping
from typing import TypeGuard
from urllib.parse import quote_plus

from PyPoE.export.catalog import ARTICLE_TOPICS
from PyPoE.wiki.api import MAX_TITLES, Snapshot, WikiAPI
from PyPoE.wiki.game_id import data_title
from PyPoE.wiki.poe2.article import comparison_fields
from PyPoE.wiki.poe2.site.tags import TITLE as TAGS
from PyPoE.wiki.poe2.site.tags import tag_rows
from PyPoE.wiki.release._errors import invalid_value
from PyPoE.wiki.release.contracts import family_for
from PyPoE.wiki.release.diagnostics import object_list, object_row
from PyPoE.wiki.release.log import Change
from PyPoE.wiki.request_api import send_request

_MAX_BATCH_URL = 6000
_CARGO_LIMIT = 500
_POE2_GAME = 2
_MODULE_NAMESPACE = 828
_MODULE_TALK_NAMESPACE = 10010


def _mapping_str(value: object) -> TypeGuard[Mapping[str, object]]:
    return isinstance(value, Mapping)


def _batches(names: list[str], limit: int = MAX_TITLES) -> Iterator[str]:
    group: list[str] = []
    length = 0
    for name in names:
        size = len(quote_plus(name)) + 3
        if group and (len(group) == limit or length + size > _MAX_BATCH_URL):
            yield "|".join(group)
            group, length = [], 0
        group.append(name)
        length += size
    if group:
        yield "|".join(group)


GAME = "Module:Game"
_HEADER = "game.constants.item.classes = {\n"
_CLASS = re.compile(r"    \['([\w -]+)'\] = \{", re.ASCII)
_STRING = r"'(?:[^'\\]|\\.)*'"
_VALUE = re.compile(rf"        (\w+) = (true|false|\d+|{_STRING}|\{{(?:{_STRING})?\}}),")
_MOD = re.compile(r"(?:implicit|explicit|map_fragment_bonus)[1-9]\d*(_random_list)?")
_POE1_MOD = re.compile(r"enchantment\d+|modifier_ids|(?:(?:part[12]|endgame)_)?mod_ids")
_GRANT = re.compile(
    r"(?:(?:ruthless_)?(?:secondary_)?|graft_|tattoo_)skill_id|skill_ids|granted_skill|granted_effect\d+_id"
)
_ID = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_ %.-]*")


def item_classes(text: str) -> set[str]:
    """Read literal class records only. Never run Lua retrieved from the site.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised for invalid or unsupported input."""
    text = text.replace("\r\n", "\n")
    invalid = "Check Module:Game manually. Cannot verify the installed item class table."
    if text.count(_HEADER) != 1:
        raise ValueError(invalid)
    body, end, _ = text.split(_HEADER, 1)[1].partition("\n}")
    if not end:
        raise ValueError(invalid)
    lines = iter(body.splitlines())
    classes: set[str] = set()
    disabled: set[str] = set()
    for line in lines:
        heading = _CLASS.fullmatch(line)
        if not heading or heading[1] in classes:
            raise ValueError(invalid)
        classes.add(heading[1])
        values: dict[str, str] = {}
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
    """Ask the table Module:Item reads. A page may exist before Cargo indexes it.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised for invalid or unsupported input."""
    if any(not _ID.fullmatch(mid) for mid in ids):
        msg = "Check the modifier IDs before querying Cargo."
        raise ValueError(msg)
    counts: Counter[str] = Counter()
    for batch in _batches(sorted(ids)):
        names = batch.split("|")
        query = 'mods.id IN ("' + '","'.join(names) + '")'
        result = send_request(
            api,
            "GET",
            action="cargoquery",
            tables="mods",
            fields="mods.id=mid",
            where=query,
            limit=500,
            order_by="mods._ID",
        )
        result_row = object_row(result)
        rows_value = object_list(result_row.get("cargoquery"))
        if (
            rows_value is None
            or len(rows_value) >= _CARGO_LIMIT
            or result_row.get("warnings")
            or "continue" in result_row
        ):
            msg = "Incomplete Cargo modifier lookup. Compare again."
            raise ValueError(msg)
        for raw_row in rows_value:
            if not _mapping_str(raw_row):
                msg = "Unexpected Cargo modifier result. Compare again."
                raise ValueError(msg)
            row = object_row(dict(raw_row))
            raw_fields = row.get("title")
            if not _mapping_str(raw_fields):
                msg = "Unexpected Cargo modifier result. Compare again."
                raise ValueError(msg)
            fields = object_row(dict(raw_fields))
            mid = fields.get("mid")
            if not isinstance(mid, str) or mid not in names:
                msg = "Unexpected Cargo modifier result. Compare again."
                raise ValueError(msg)
            counts[mid] += 1
    return counts


def _constant_names(page: Snapshot | None, title: str) -> set[str]:
    msg = f"Cannot verify {title}. Check the installed item reader."
    if not page:
        invalid_value(msg)
    if (
        page.missing
        or page.redirect
        or page.title != title
        or page.namespace != _MODULE_NAMESPACE
        or page.model != "Scribunto"
    ):
        invalid_value(msg)
    return item_classes(page.text) if title == GAME else set(tag_rows(page.text))


def _check_constants(
    api: WikiAPI,
    classes: dict[str, set[str]],
    tags: dict[str, set[str]],
    issues: dict[str, list[str]],
) -> None:
    needed: dict[str, tuple[dict[str, set[str]], str]] = {}
    if classes:
        needed[GAME] = classes, "Missing or disabled class in "
    if tags or (classes and api.site.game == _POE2_GAME):
        needed[TAGS] = tags, "Missing from "
    if not needed:
        return
    modules = api.snapshots(needed)
    for title, (references, label) in needed.items():
        try:
            known = _constant_names(modules.get(title), title)
        except ValueError as exc:
            if api.site.game == _POE2_GAME:
                raise
            for name in references:
                issues[name].append(str(exc))
            continue
        for name, values in references.items():
            if missing := sorted(values - known):
                issues[name].append(f"{label}{title}: {', '.join(missing)}")


def _skills(api: WikiAPI, ids: set[str]) -> dict[str, set[str]]:
    """A grant requires a real skill article with the exact ID and, if specified, level.

    Returns:
        The computed value."""
    titles = {key: data_title("Skill", key) for key in sorted(ids)}
    pages = api.snapshots(titles.values())
    found: dict[str, set[str]] = {}
    for key, title in titles.items():
        page = pages.get(title)
        if not page:
            continue
        if (
            page.missing
            or page.redirect
            or page.namespace != _MODULE_TALK_NAMESPACE
            or page.model != "wikitext"
            or page.title != api.site.normalize(title)[0]
        ):
            continue
        try:
            fields = comparison_fields(page.text, "Skill")
        except ValueError:
            continue
        if (
            fields.get("skill_id") == key
            and not fields.get("removal_version")
            and fields.get("is_in_game", "").casefold() not in {"false", "no", "0"}
        ):
            found[key] = {v for k, v in fields.items() if re.fullmatch(r"level\d+", k)}
    return found


def _check_modifiers(
    api: WikiAPI,
    creating: dict[str, str],
    mods: dict[str, set[str]],
    issues: dict[str, list[str]],
) -> None:
    all_ids = set(creating.values())
    for ids in mods.values():
        all_ids.update(ids)
    counts = stored_modifiers(api, all_ids)
    for title, mid in creating.items():
        if counts[mid]:
            issues[title].append(
                f"Cargo already stores {mid}. Check its page and redirects before creating it."
            )
    for title, ids in mods.items():
        if missing := sorted(mid for mid in ids if not counts[mid]):
            action = (
                "Check modifier pages and indexing"
                if api.site.game == 1
                else "Check indexing and Missing item modifiers"
            )
            issues[title].append(f"Missing from Cargo. {action}: " + ", ".join(missing))
        if duplicates := sorted(mid for mid in ids if counts[mid] > 1):
            issues[title].append("Multiple modifier rows in Cargo: " + ", ".join(duplicates))


def dependency_issues(api: WikiAPI, changes: list[Change]) -> dict[str, str]:
    """Collect requests once per identity, after merging and filtering the selected pages.

    Returns:
        The computed value."""
    poe1 = api.site.game == 1
    issues: defaultdict[str, list[str]] = defaultdict(list)
    classes: dict[str, set[str]] = {}
    creating: dict[str, str] = {}
    tags: defaultdict[str, set[str]] = defaultdict(set)
    mods: defaultdict[str, set[str]] = defaultdict(set)
    grants: defaultdict[str, set[tuple[str, str]]] = defaultdict(set)
    for change in changes:
        title, topic = change.title, change.topic
        if poe1:
            if topic not in ARTICLE_TOPICS or not change.edits_text:
                continue
        elif topic != "items" and not (topic == "mods" and change.base.missing):
            continue
        template = family_for(api.site.game, topic).template
        fields = comparison_fields(change.text, template)
        if topic == "mods" and change.base.missing:
            creating[title] = fields["id"]
        if template == "Item":
            classes[title] = {fields["class_id"]}
        if not poe1 and topic != "items":
            continue
        for key, value in fields.items():
            if not value:
                continue
            if key == "tags" or (poe1 and re.fullmatch(r"(?:spawn|generation)_weight\d+_tag", key)):
                tags[title].update(v.strip() for v in value.split(",") if v.strip())
            elif poe1 and key == "item_class_id_restriction":
                classes[title] = {v.strip() for v in value.split(",")}
            elif poe1 and topic != "skills" and _GRANT.fullmatch(key):
                level = (
                    fields.get(key[:-3] + "_level", "") if key.startswith("granted_effect") else ""
                )
                for skill in map(str.strip, value.split(",")):
                    if _ID.fullmatch(skill):
                        grants[title].add((skill, level))
                    else:
                        issues[title].append(f"Check the skill ID in {key}")
            elif (match := _MOD.fullmatch(key)) or (poe1 and _POE1_MOD.fullmatch(key)):
                for mid in value.split(",") if not match or match[1] else [value]:
                    if not _ID.fullmatch(mid.strip()):
                        issues[title].append(f"Check the modifier ID in {key}")
                    else:
                        mods[title].add(mid.strip())

    _check_constants(api, classes, tags, issues)
    _check_modifiers(api, creating, mods, issues)
    if grants:
        skills = _skills(api, {key for refs in grants.values() for key, _ in refs})
        for title, refs in grants.items():
            for key, level in sorted(refs):
                if key not in skills or (level and level not in skills[key]):
                    issues[title].append(
                        "Check granted skill: " + key + (f" level {level}" if level else "")
                    )
    return {title: "\n".join(notes) for title, notes in issues.items()}
