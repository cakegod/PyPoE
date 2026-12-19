"""One reviewed inventory icon can serve several Item templates."""

from __future__ import annotations

import re
from collections import defaultdict
from typing import TYPE_CHECKING, Protocol, runtime_checkable

import msgspec

from PyPoE.wiki.images import file_name
from PyPoE.wiki.poe2.article import ArticleTemplate
from PyPoE.wiki.poe2.card_art import asset_stem

if TYPE_CHECKING:
    from collections.abc import Iterable

SUFFIX = " inventory icon.png"
SHARED_ICON_TOPICS = frozenset({"items", "gems"})


def is_shared_icon(topic: str, filename: object) -> bool:
    """Only item and gem inventory icons can share one reviewed upload.

    Returns:
        The computed value."""
    return topic in SHARED_ICON_TOPICS and isinstance(filename, str) and filename.endswith(SUFFIX)


def icon_filename(value: str) -> str:
    """Accept a short name or the complete wiki filename. Never accept wiki markup.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised for invalid or unsupported input."""
    if not value.isprintable():
        msg = "Enter a single name without control characters."
        raise ValueError(msg)
    stem = value.replace("_", " ").strip()
    if stem.casefold().endswith(".png"):
        stem = stem[:-4].strip()
    if stem.endswith(" inventory icon"):
        stem = stem.removesuffix(" inventory icon").strip()
    if not stem or stem.endswith(".") or "&" in stem or "''" in stem:
        msg = "Enter a plain name for the icon."
        raise ValueError(msg)
    return file_name(stem + SUFFIX)


def link_icon(text: str, filename: str, *, original: str = "") -> str:
    """Apply just the reviewed link to a freshly generated article.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised for invalid or unsupported input."""
    if icon_filename(filename) != filename:
        msg = "Invalid shared inventory icon name."
        raise ValueError(msg)
    article = ArticleTemplate.read(text)
    fields = article.fields
    if original and file_name(asset_stem(fields.get("name", "")) + SUFFIX) != original:
        msg = f"Cannot change the default icon {original!r}."
        raise ValueError(msg)
    stem = filename.removesuffix(SUFFIX)
    if "inventory_icon" in fields:
        if fields["inventory_icon"] != stem:
            msg = "An existing inventory_icon field needs manual review."
            raise ValueError(msg)
        return text
    if not fields.get("name"):
        msg = "The item has no unambiguous default icon name."
        raise ValueError(msg)
    if file_name(asset_stem(fields["name"]) + SUFFIX) == filename:
        return text
    parameter = article.template.add("inventory_icon", stem, preserve_spacing=True)
    del parameter
    return str(article.code)


@runtime_checkable
class _IconOwner(Protocol):
    @property
    def topic(self) -> str: ...

    @property
    def uploads(self) -> tuple[Upload, ...]: ...


def shared_icons(rows: Iterable[_IconOwner]) -> dict[str, tuple[str, ...]]:
    """Only mark names interchangeable when the rendered PNGs are byte-identical.

    Returns:
        The computed value."""
    groups: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        for file in row.uploads:
            if is_shared_icon(row.topic, file.name):
                groups[file.sha256].add(file.name)
    return {digest: tuple(sorted(names)) for digest, names in groups.items() if len(names) > 1}


class Upload(msgspec.Struct, frozen=True, forbid_unknown_fields=True):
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
            msg = f"Invalid reviewed artwork for {self.name!r}"
            raise ValueError(msg)


def unique_uploads(files: Iterable[Upload]) -> dict[str, Upload]:
    """Two articles may need the same file. They must agree on its bytes.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised for invalid or unsupported input."""
    result: dict[str, Upload] = {}
    for file in files:
        if result.setdefault(file.name, file) != file:
            msg = f"Conflicting artwork for {file.name}"
            raise ValueError(msg)
    return result
