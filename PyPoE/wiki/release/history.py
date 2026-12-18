"""Read-only checks for retired bases still present in BaseItemTypes."""

import re
from contextvars import ContextVar
from dataclasses import dataclass

from mwparserfromhell.nodes import Tag

from PyPoE.export.draft import Draft
from PyPoE.wiki.api import Snapshot
from PyPoE.wiki.poe2.article import ArticleTemplate, comparison_fields
from PyPoE.wiki.poe2.item_constants import LEGACY_METADATA_ALIASES
from PyPoE.wiki.release.tooltips import TOOLTIPS


@dataclass(frozen=True, slots=True)
class Retirement:
    reason: str
    fields: list[str]


prepared_removals: ContextVar[dict[str, str] | None] = ContextVar("prepared_removals", default=None)

_VERSION = re.compile(r"[0-9]{1,4}(?:\.[0-9]{1,4}){2}[a-z]?")
_ROMAN = re.compile(r"(?:I|II|III|IV|V|VI|VII|VIII|IX|X)")


def _version_key(version: str) -> tuple[tuple[int, ...], str]:
    match = re.fullmatch(r"([0-9]+(?:\.[0-9]+){1,})([a-z]?)", version)
    if not match:
        raise ValueError(f"Invalid version {version!r}")
    numbers = tuple(int(part) for part in match[1].split("."))
    if len(numbers) > 6:
        raise ValueError(f"Invalid version {version!r}")
    return (numbers + (0,) * (6 - len(numbers))), match[2]


_HISTORICAL_TEMPLATE = re.compile(
    r"\{\{\s*(?:Template\s*:\s*)?(?:Historical[\s_]+content|Unreleased)\s*[|}]", re.I
)
_REMOVAL = re.compile(
    r"^(?:"
    r"Drop disabled\.|"
    r"Removed from the game\.|"
    r"No longer in game\.|"
    r".*?\bno longer drop(?:s)? and have been disabled\b|"
    r".*?\bcan no longer be obtained\b|"
    r".*?\b(?:is|are) no longer obtainable\b|"
    r".*?\bdisabled from dropping\b|"
    r".*?\bunable to drop\b|"
    r".*?\bno longer drop(?:s)?\b|"
    r".*?\bhas been (?:removed|disabled)\b|"
    r".*?\bLegacy Expedition Currency can now be sold to vendors for Gold\."
    r")",
    re.I,
)


def _rows(article: ArticleTemplate):
    sections = article.code.get_sections(
        matches=r"(?i)^\s*(?:version history|legacy variants)\s*$", levels=[2]
    )
    rows = []
    for section in sections:
        rows.extend(
            row
            for row in section.filter_templates(recursive=False)
            if row.name.matches("Version history table row") and row.has(1) and row.has(2)
        )
    return rows


def _lines(row) -> list[str]:
    """Plain top-level bullet lines in an active history row."""
    value = row.get(2).value
    nodes = value.nodes if hasattr(value, "nodes") else []
    lines: list[str] = []
    index = 0
    while index < len(nodes):
        marker = nodes[index]
        if not (isinstance(marker, Tag) and marker.wiki_markup == "*"):
            index += 1
            continue
        end = index + 1
        while end < len(nodes) and not (
            isinstance(nodes[end], Tag) and getattr(nodes[end], "wiki_markup", None) == "*"
        ):
            end += 1
        segment = "".join(map(str, nodes[index + 1 : end])).strip()
        if segment:
            lines.append(segment.splitlines()[0].strip())
        index = end
    return lines


def _clean_line(line: str) -> str:
    line = re.sub(r"<ref[^>]*>.*?</ref>", "", line, flags=re.I)
    line = re.sub(r"<ref[^>]*/\s*>", "", line, flags=re.I)
    line = re.sub(r"\{\{\s*Undocumented\s*\}\}", "", line, flags=re.I)
    return line.strip()


def _reintroduced(line: str) -> bool:
    if not re.search(
        r"\b(?:reintroduced|drop enabled|obtainable again|available again|re-enabled|reenabled)\b",
        line,
        re.I,
    ):
        return False
    # This note is about unique items that can drop from the key, not the key
    # itself being re-enabled.
    return not re.search(r"uniques can no longer drop.*will be reintroduced", line, re.I)


def removal_note(article: ArticleTemplate, version: str) -> str:
    """Require a dated, active statement. A disabled flag alone is insufficient."""
    rows = _rows(article)
    if not rows:
        return ""
    if any(_reintroduced(_clean_line(line)) for row in rows for line in _lines(row)):
        return ""
    for row in rows:
        if str(row.get(1).value).strip() != version:
            continue
        for line in _lines(row):
            cleaned = _clean_line(line)
            if _REMOVAL.search(cleaned):
                return cleaned
    return ""


def _historical_removal(
    article: ArticleTemplate, released: str, build: str
) -> tuple[str, str] | None:
    """Find dated removal evidence for a historical-template page without removal_version."""
    try:
        release_key = _version_key(released)
        build_key = _version_key(build)
    except ValueError:
        return None
    rows = _rows(article)
    if not rows:
        return None
    if any(_reintroduced(_clean_line(line)) for row in rows for line in _lines(row)):
        return None
    for row in rows:
        version = str(row.get(1).value).strip()
        if not _VERSION.fullmatch(version):
            continue
        try:
            version_key = _version_key(version)
        except ValueError:
            continue
        if not (release_key < version_key <= build_key):
            continue
        for line in _lines(row):
            cleaned = _clean_line(line)
            if _REMOVAL.search(cleaned):
                return version, cleaned
    return None


def _retirement_fields(before: dict[str, str], after: dict[str, str]) -> list[str]:
    keys = (set(before) | set(after) | (set(TOOLTIPS) & after.keys())) - {
        "rarity_id",
        "id",
    }
    return sorted(keys)


def check_retired_item(source: Draft, page: Snapshot, build: str) -> Retirement | None:
    """Verify an explicitly retired article by identity, dates and availability.

    Historical pages are read-only. Current-client mechanics can legitimately
    drift after an item leaves the game, so they are not required to match;
    identity, release/removal interval, availability and dated history evidence
    are still validated.
    """
    before = comparison_fields(page.text)
    after = comparison_fields(source.text, generated=True)
    historical = bool(_HISTORICAL_TEMPLATE.search(page.text))
    released = before.get("release_version", "").strip()
    removed = before.get("removal_version", "").strip()
    if (released and not _VERSION.fullmatch(released)) or (
        removed and not _VERSION.fullmatch(removed)
    ):
        return None
    in_game_false = before.get("is_in_game", "").strip().casefold() in {"false", "no", "0"}
    drop_disabled = before.get("drop_enabled", "").strip().casefold() == "false"
    if not (historical or in_game_false or drop_disabled):
        return None
    if not before.get("name"):
        return None
    name_matches = before.get("name") == after.get("name")
    if not name_matches and historical and released and removed:
        before_name, after_name = before.get("name", ""), after.get("name", "")
        if after_name.startswith(before_name + " ") and _ROMAN.fullmatch(
            after_name[len(before_name) + 1 :]
        ):
            name_matches = True
    if not name_matches and not (in_game_false and not released and not removed):
        return None
    if before.get("base_item"):
        return None
    if before.get("class_id") != after.get("class_id"):
        if not (
            before.get("class_id") == "Shield"
            and after.get("class_id") in {"TowerShield", "CrestShield", "Targe"}
        ):
            return None
    before_metadata = before.get("metadata_id", "")
    after_metadata = after.get("metadata_id", "")
    if before_metadata != after_metadata:
        if LEGACY_METADATA_ALIASES.get(before_metadata) != after_metadata:
            return None
    if before.get("rarity_id", "normal") != "normal":
        return None
    try:
        build_key = _version_key(build)
    except ValueError:
        return None

    note = ""
    reason_version = removed
    if released and removed:
        try:
            release_key = _version_key(released)
            removal_key = _version_key(removed)
        except ValueError:
            return None
        if not (release_key < removal_key <= build_key):
            return None
        notes = prepared_removals.get()
        note = (
            notes[page.text]
            if notes and page.text in notes
            else removal_note(ArticleTemplate.read(page.text), removed)
        )
        if not note and not historical:
            return None
        # A historical template is itself explicit evidence when a dated row is
        # present even if its wording has no removal keyword.
        if not note:
            rows = _rows(ArticleTemplate.read(page.text))
            active = [
                line
                for row in rows
                if str(row.get(1).value).strip() == removed
                for line in _lines(row)
            ]
            if historical and active:
                note = _clean_line(active[0])
    elif released:
        try:
            release_key = _version_key(released)
        except ValueError:
            return None
        if release_key > build_key:
            return None
        if historical:
            evidence = _historical_removal(ArticleTemplate.read(page.text), released, build)
            if evidence:
                reason_version, note = evidence
    elif removed:
        return None

    if not note and not (in_game_false or historical):
        return None
    if note:
        reason = (
            f"Matched metadata ID, name and class with {len(_retirement_fields(before, after))} "
            f"fields. Version {reason_version} records “{note}”"
        )
    else:
        reason = (
            "Matched metadata ID, name and class; page explicitly marks the item unavailable"
            + (f" (release {released})" if released else "")
        )
    return Retirement(reason, _retirement_fields(before, after))
