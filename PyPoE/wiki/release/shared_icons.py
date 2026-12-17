"""One reviewed inventory icon can serve several Item templates."""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import asdict, dataclass, replace
from typing import TYPE_CHECKING

from PyPoE.export.catalog import ARTWORK_TOPICS
from PyPoE.wiki.assets import file_name
from PyPoE.wiki.poe2.article import ArticleTemplate
from PyPoE.wiki.poe2.card_art import asset_stem

if TYPE_CHECKING:
    from PyPoE.wiki.release.review import Decision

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


@dataclass(frozen=True, slots=True)
class Upload:
    """Pin the reviewed client PNG and the wiki checksum used to verify it."""

    name: str
    sha256: str
    sha1: str

    def __post_init__(self) -> None:
        if (
            file_name(self.name) != self.name
            or not self.name.endswith(".png")
            or not re.fullmatch(r"[a-f0-9]{64}", self.sha256)
            or not re.fullmatch(r"[a-f0-9]{40}", self.sha1)
        ):
            raise ValueError(f"Invalid reviewed artwork for {self.name!r}")

    @classmethod
    def for_article(cls, row: dict, game: int = 2) -> tuple[Upload, ...]:
        files = row.get("uploads", [])
        if not isinstance(files, list) or (
            files and row["topic"] not in ARTWORK_TOPICS[game] | {"artwork"}
        ):
            raise ValueError("Unexpected article artwork")
        uploads = tuple(cls(**file) for file in files)
        if len({file.name for file in uploads}) != len(uploads):
            raise ValueError("Duplicate artwork on one article")
        return uploads

    @classmethod
    def reused_icon(cls, row: dict) -> Upload | None:
        """An existing wiki file is a checked dependency, never an approved upload."""
        if "reuse_icon" not in row:
            return None
        file = cls(**row["reuse_icon"])
        if (
            not is_shared_icon(row["topic"], file.name)
            or icon_filename(file.name) != file.name
            or "shared_icon" in row
            or any(other.name == file.name for other in cls.for_article(row))
        ):
            raise ValueError("Invalid shared icon reference")
        return file


def unique_uploads(files: Iterable[Upload]) -> dict[str, Upload]:
    """Two articles may need the same file. They must agree on its bytes."""
    result: dict[str, Upload] = {}
    for file in files:
        if result.setdefault(file.name, file) != file:
            raise ValueError(f"Conflicting artwork for {file.name}")
    return result


def apply_choice(row: dict, choices: dict[str, str]) -> dict:
    """Keep the original plan intact. Pin both the new article and the upload in the review."""
    if row["topic"] not in SHARED_ICON_TOPICS:
        return row
    files = Upload.for_article(row)
    selected = [
        file for file in files if file.sha256 in choices and is_shared_icon(row["topic"], file.name)
    ]
    if not selected:
        return row
    if len(selected) != 1:
        raise ValueError(f"Ambiguous shared icon for {row['title']}.")
    file = selected[0]
    target = choices[file.sha256]
    fields = ArticleTemplate.read(row["after"]).fields
    if file_name(asset_stem(fields.get("name", "")) + SUFFIX) != file.name:
        raise ValueError(f"Cannot change the default icon for {row['title']}.")
    return {
        **row,
        "shared_icon": target,
        "after": link_icon(row["after"], target),
        "uploads": [asdict(replace(f, name=target) if f == file else f) for f in files],
    }
