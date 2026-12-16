"""One reviewed inventory icon can serve several Item templates."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import asdict, replace
from typing import TYPE_CHECKING

from PyPoE.wiki.poe2.article import ArticleTemplate
from PyPoE.wiki.poe2.assets import file_name
from PyPoE.wiki.poe2.card_art import asset_stem

if TYPE_CHECKING:
    from PyPoE.wiki.poe2.publishing.release.review import Decision

SUFFIX = " inventory icon.png"
SHARED_ICON_TOPICS = frozenset({"items", "gems"})


def is_shared_icon(topic: str, filename: object) -> bool:
    """Only item and gem inventory icons can share one reviewed upload."""
    return topic in SHARED_ICON_TOPICS and isinstance(filename, str) and filename.endswith(SUFFIX)


def icon_filename(value: str) -> str:
    """Accept a short name or the complete wiki filename. Never accept wiki markup."""
    if not isinstance(value, str) or not value.isprintable():
        raise ValueError("Enter a single name without control characters.")
    stem = value.replace("_", " ").strip()
    if stem.casefold().endswith(".png"):
        stem = stem[:-4].strip()
    if stem.endswith(" inventory icon"):
        stem = stem.removesuffix(" inventory icon").strip()
    if not stem or stem.endswith(".") or "&" in stem or "''" in stem:
        raise ValueError("Enter a plain name for the icon.")
    return file_name(stem + SUFFIX)


def link_icon(text: str, filename: str) -> str:
    """Apply just the reviewed link to a freshly generated article."""
    if icon_filename(filename) != filename:
        raise ValueError("Invalid shared inventory icon name.")
    article = ArticleTemplate.read(text)
    fields = article.fields
    stem = filename.removesuffix(SUFFIX)
    if "inventory_icon" in fields:
        if fields["inventory_icon"] != stem:
            raise ValueError("An existing inventory_icon field needs manual review.")
        return text
    if not fields.get("name"):
        raise ValueError("The item has no unambiguous default icon name.")
    if file_name(asset_stem(fields["name"]) + SUFFIX) == filename:
        return text
    article.template.add("inventory_icon", stem, preserve_spacing=True)
    return str(article.code)


def shared_icons(rows: Iterable[Decision]) -> dict[str, tuple[str, ...]]:
    """Only mark names interchangeable when the rendered PNGs are byte-identical."""
    groups: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        for file in row.uploads:
            if is_shared_icon(row.topic, file.name):
                groups[file.sha256].add(file.name)
    return {digest: tuple(sorted(names)) for digest, names in groups.items() if len(names) > 1}


def apply_choice(row: dict, choices: dict[str, str]) -> dict:
    """Keep the original plan intact. Pin both the new article and the upload in the review."""
    from PyPoE.wiki.poe2.publishing.release.selection import Upload

    files = Upload.for_article(row)
    selected = [file for file in files if file.sha256 in choices]
    if not selected:
        return row
    if len(selected) != 1 or row["topic"] not in SHARED_ICON_TOPICS:
        raise ValueError(f"Ambiguous shared icon for {row['title']}.")
    file = selected[0]
    target = choices[file.sha256]
    fields = ArticleTemplate.read(row["after"]).fields
    if (
        not is_shared_icon(row["topic"], file.name)
        or file_name(asset_stem(fields.get("name", "")) + SUFFIX) != file.name
    ):
        raise ValueError(f"Cannot change the default icon for {row['title']}.")
    return {
        **row,
        "shared_icon": target,
        "after": link_icon(row["after"], target),
        "uploads": [asdict(replace(f, name=target) if f == file else f) for f in files],
    }
