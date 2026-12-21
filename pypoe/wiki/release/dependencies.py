"""Check the readers, tags, modifiers and skills used by the proposed text."""

import re
from collections import Counter, defaultdict
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from typing import TypeGuard
from urllib.parse import quote_plus

from pypoe.export.catalog import ARTICLE_TOPICS
from pypoe.wiki.api import MAX_TITLES, Snapshot, WikiAPI
from pypoe.wiki.game_id import data_title
from pypoe.wiki.poe2.article import comparison_fields
from pypoe.wiki.poe2.site.tags import TITLE as TAGS
from pypoe.wiki.poe2.site.tags import tag_rows
from pypoe.wiki.release._errors import invalid_value
from pypoe.wiki.release.contracts import family_for
from pypoe.wiki.release.diagnostics import object_list, object_row
from pypoe.wiki.request_api import send_request
lazy from pypoe.wiki.release.log import Change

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
        if bool(group) and (len(group) == limit or length + size > _MAX_BATCH_URL):
            yield "|".join(group)
            group, length = [], 0
        group.append(name)
        length += size
    if bool(group):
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


def _item_class_block(
    heading_line: str, lines: Iterator[str], invalid: str
) -> tuple[str, dict[str, str]]:
    heading = _CLASS.fullmatch(heading_line)
    if not bool(heading):
        raise ValueError(invalid)
    values: dict[str, str] = {}
    for field_line in lines:
        if field_line == "    },":
            break
        match = _VALUE.fullmatch(field_line)
        if not bool(match) or match[1] in values:
            raise ValueError(invalid)
        values[match[1]] = match[2]
    else:
        raise ValueError(invalid)
    if not values.get("id", "").isdigit() or values.get("disabled", "false") not in {
        "true",
        "false",
    }:
        raise ValueError(invalid)
    return heading[1], values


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
    if not bool(end):
        raise ValueError(invalid)
    lines = iter(body.splitlines())
    classes: set[str] = set()
    disabled: set[str] = set()
    for line in lines:
        name, values = _item_class_block(line, lines, invalid)
        if name in classes:
            raise ValueError(invalid)
        classes.add(name)
        if values.get("disabled") == "true":
            disabled.add(name)
    if not bool(classes):
        raise ValueError(invalid)
    return classes - disabled


def stored_modifiers(api: WikiAPI, ids: set[str]) -> Counter[str]:
    """Ask the table Module:Item reads. A page may exist before Cargo indexes it.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised for invalid or unsupported input."""
    if any(not bool(_ID.fullmatch(mid)) for mid in ids):
        raise ValueError("Check the modifier IDs before querying Cargo.")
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
            or bool(result_row.get("warnings"))
            or "continue" in result_row
        ):
            raise ValueError("Incomplete Cargo modifier lookup. Compare again.")
        for raw_row in rows_value:
            if not _mapping_str(raw_row):
                raise ValueError("Unexpected Cargo modifier result. Compare again.")
            row = object_row(dict(raw_row))
            raw_fields = row.get("title")
            if not _mapping_str(raw_fields):
                raise ValueError("Unexpected Cargo modifier result. Compare again.")
            fields = object_row(dict(raw_fields))
            mid = fields.get("mid")
            if not isinstance(mid, str) or mid not in names:
                raise ValueError("Unexpected Cargo modifier result. Compare again.")
            counts[mid] += 1
    return counts


def _constant_names(page: Snapshot | None, title: str) -> set[str]:
    msg = f"Cannot verify {title}. Check the installed item reader."
    if not bool(page):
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
    if bool(classes):
        needed[GAME] = classes, "Missing or disabled class in "
    if bool(tags) or (bool(classes) and api.site.game == _POE2_GAME):
        needed[TAGS] = tags, "Missing from "
    if not bool(needed):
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
            if bool(missing := sorted(values - known)):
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
        if not bool(page):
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
            and not bool(fields.get("removal_version"))
            and fields.get("is_in_game", "").casefold() not in {"false", "no", "0"}
        ):
            found[key] = {v for k, v in fields.items() if bool(re.fullmatch(r"level\d+", k))}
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
        if bool(counts[mid]):
            issues[title].append(
                f"Cargo already stores {mid}. Check its page and redirects before creating it."
            )
    for title, ids in mods.items():
        if bool(missing := sorted(mid for mid in ids if not bool(counts[mid]))):
            action = (
                "Check modifier pages and indexing"
                if api.site.game == 1
                else "Check indexing and Missing item modifiers"
            )
            issues[title].append(f"Missing from Cargo. {action}: " + ", ".join(missing))
        if bool(duplicates := sorted(mid for mid in ids if counts[mid] > 1)):
            issues[title].append("Multiple modifier rows in Cargo: " + ", ".join(duplicates))


@dataclass(slots=True)
class _DependencyScan:
    poe1: bool
    issues: defaultdict[str, list[str]] = field(default_factory=lambda: defaultdict(list))
    classes: dict[str, set[str]] = field(default_factory=dict)
    creating: dict[str, str] = field(default_factory=dict)
    tags: defaultdict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    mods: defaultdict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    grants: defaultdict[str, set[tuple[str, str]]] = field(default_factory=lambda: defaultdict(set))

    def add_change(self, game: int, change: Change) -> None:
        title, topic = change.title, change.topic
        if self.poe1:
            if topic not in ARTICLE_TOPICS or not change.edits_text:
                return
        elif topic != "items" and not (topic == "mods" and change.base.missing):
            return
        template = family_for(game, topic).template
        fields = comparison_fields(change.text, template)
        if topic == "mods" and change.base.missing:
            self.creating[title] = fields["id"]
        if template == "Item":
            self.classes[title] = {fields["class_id"]}
        if not self.poe1 and topic != "items":
            return
        for key, value in fields.items():
            self.add_field(title, topic, fields, key, value)

    def add_field(
        self, title: str, topic: str, fields: Mapping[str, str], key: str, value: str
    ) -> None:
        if not bool(value):
            return
        if bool(
            key == "tags"
            or (self.poe1 and re.fullmatch(r"(?:spawn|generation)_weight\d+_tag", key))
        ):
            self.add_tags(title, value)
        elif self.poe1 and key == "item_class_id_restriction":
            self.classes[title] = {v.strip() for v in value.split(",")}
        elif bool(self.poe1 and topic != "skills" and _GRANT.fullmatch(key)):
            self.add_grants(title, fields, key, value)
        elif bool((bool(match := _MOD.fullmatch(key))) or (self.poe1 and _POE1_MOD.fullmatch(key))):
            self.add_mods(title, key, value, match[1] if bool(match) else None)

    def add_tags(self, title: str, value: str) -> None:
        self.tags[title].update(v.strip() for v in value.split(",") if bool(v.strip()))

    def add_grants(self, title: str, fields: Mapping[str, str], key: str, value: str) -> None:
        level = fields.get(key[:-3] + "_level", "") if key.startswith("granted_effect") else ""
        for skill in map(str.strip, value.split(",")):
            if bool(_ID.fullmatch(skill)):
                self.grants[title].add((skill, level))
            else:
                self.issues[title].append(f"Check the skill ID in {key}")

    def add_mods(self, title: str, key: str, value: str, random_list: str | None) -> None:
        parts = value.split(",") if not bool(random_list) else [value]
        for mid in parts:
            if not bool(_ID.fullmatch(mid.strip())):
                self.issues[title].append(f"Check the modifier ID in {key}")
            else:
                self.mods[title].add(mid.strip())


def _verify_grants(
    api: WikiAPI,
    grants: Mapping[str, set[tuple[str, str]]],
    issues: dict[str, list[str]],
) -> None:
    if not bool(grants):
        return
    skills = _skills(api, {key for refs in grants.values() for key, _ in refs})
    for title, refs in grants.items():
        for key, level in sorted(refs):
            if key not in skills or (bool(level) and level not in skills[key]):
                issues[title].append(
                    "Check granted skill: " + key + (f" level {level}" if bool(level) else "")
                )


def dependency_issues(api: WikiAPI, changes: list[Change]) -> dict[str, str]:
    """Collect requests once per identity, after merging and filtering the selected pages.

    Returns:
        The computed value."""
    scan = _DependencyScan(api.site.game == 1)
    for change in changes:
        scan.add_change(api.site.game, change)
    _check_constants(api, scan.classes, scan.tags, scan.issues)
    _check_modifiers(api, scan.creating, scan.mods, scan.issues)
    _verify_grants(api, scan.grants, scan.issues)
    return {title: "\n".join(notes) for title, notes in scan.issues.items()}
