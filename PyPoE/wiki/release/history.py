"""Read-only checks for retired bases still present in BaseItemTypes."""

import re
from contextvars import ContextVar
from dataclasses import dataclass

from mwparserfromhell.nodes import Tag, Text

from PyPoE.export.draft import Draft, ItemKey
from PyPoE.game.source.builds import PatchVersion
from PyPoE.wiki.api import Snapshot
from PyPoE.wiki.numeric import item_update
from PyPoE.wiki.poe2.article import ArticleTemplate, comparison_fields
from PyPoE.wiki.release.contracts import FAMILIES
from PyPoE.wiki.release.tooltips import TOOLTIPS


@dataclass(frozen=True, slots=True)
class Retirement:
    reason: str
    fields: list[str]


prepared_removals: ContextVar[dict[str, str] | None] = ContextVar("prepared_removals", default=None)


def removal_note(article: ArticleTemplate, version: str) -> str:
    """Require a dated, active statement. A disabled flag alone is insufficient."""
    sections = article.code.get_sections(matches=r"(?i)^\s*version history\s*$", levels=[2])
    if len(sections) != 1:
        return ""
    rows = [
        row
        for row in sections[0].filter_templates(recursive=False)
        if row.name.matches("Version history table row") and row.has(1) and row.has(2)
    ]
    if any(
        re.search(r"reintroduced|drop enabled|(?:drop|obtainable|available) again", str(row), re.I)
        for row in rows
    ):
        return ""
    notes = [row.get(2).value for row in rows if str(row.get(1).value).strip() == version]
    if len(notes) != 1:
        return ""
    # Only plain bullets in the active history count, never text inside a
    # comment, quoted example, nested template or reference.
    nodes = notes[0].nodes
    for i, marker in enumerate(nodes[:-1]):
        if not isinstance(marker, Tag) or marker.wiki_markup != "*":
            continue
        if not isinstance(nodes[i + 1], Text):
            continue
        line = "".join(map(str, nodes[i + 1 :])).partition("\n")[0].strip()
        if match := re.fullmatch(
            r"(Drop disabled\.|Removed from the game\.|No longer in game\.)"
            r"(?:<ref>[^<>]+</ref>|\{\{Undocumented\}\})?",
            line,
        ):
            return match[1]
    return ""


def check_retired_item(source: Draft, page: Snapshot, build: str) -> Retirement | None:
    """Verify parity after the ordinary edit contract refused an unavailable item.

    A read-only result cannot become a Change or update a publishing checkpoint.
    Require all managed mechanics, even those normally omitted for zero, plus
    the exact generated tooltip text and a consistent release interval.
    """
    before = comparison_fields(page.text)
    after = comparison_fields(source.text, generated=True)
    released = before.get("release_version", "")
    removed = before.get("removal_version", "")
    if not all(re.fullmatch(r"[0-9]{1,4}(?:\.[0-9]{1,4}){2}", v) for v in (released, removed)):
        return None
    if not (
        before.get("drop_enabled", "").casefold() == "false"
        and before.get("is_in_game", "false").casefold() in {"false", "true"}
        and before.get("name")
        and before.get("name") == after.get("name")
        and before.get("class_id") == after.get("class_id")
        and source.key == ItemKey.from_fields(before) == ItemKey.from_fields(after)
        and not before.get("base_item")
        and PatchVersion(released).sort_key
        < PatchVersion(removed).sort_key
        <= PatchVersion(build).sort_key
    ):
        return None
    notes = prepared_removals.get()
    note = (
        notes[page.text]
        if notes and page.text in notes
        else removal_note(ArticleTemplate.read(page.text), removed)
    )
    if not note:
        return None
    numbers = item_update(before, after, source.cleared)
    keys = FAMILIES["items"].owned(before, after) | numbers.keys() | (set(TOOLTIPS) & after.keys())
    if not numbers or any(before.get(k) != after.get(k) for k in keys):
        return None
    return Retirement(
        f"Matched the client ID, name, class and {len(keys)} fields. Version {removed} records “{note}”",
        sorted(keys),
    )
