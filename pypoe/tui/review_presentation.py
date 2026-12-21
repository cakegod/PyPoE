"""Formatting and value helpers shared by review screens."""

from __future__ import annotations

from typing import TYPE_CHECKING, TypeGuard

from pypoe.export.catalog import LUA_TOPICS
from pypoe.wiki.release.review import PublicationStatus

if TYPE_CHECKING:
    from collections.abc import Collection, Iterable

    from pypoe.wiki.release.review import Decision

SUMMARY_WIDTH = 65


def is_object_dict(value: object) -> TypeGuard[dict[str, object]]:
    return isinstance(value, dict)


def is_sequence(value: object) -> TypeGuard[list[object] | tuple[object, ...]]:
    return isinstance(value, (list, tuple))


def strings_value(value: object) -> tuple[str, ...]:
    if isinstance(value, str):
        return (value,)
    if is_sequence(value):
        found: list[str] = [item for item in value if isinstance(item, str)]
        return tuple(found)
    return ()


def int_value(value: object, default: int = 0) -> int:
    return value if type(value) is int else default


def count_text(n: int, noun: str) -> str:
    return f"{n:,} {noun}" + ("" if n == 1 else "s")


def review_noun(topics: Iterable[str]) -> str:
    topics = set(topics)
    if topics == {"artwork"}:
        return "file"
    return "page" if bool(LUA_TOPICS & topics) else "article"


def publish_label(changes: Collection[Decision]) -> str:
    edits = sum(row.status != "Artwork" for row in changes)
    files = len({file.name for row in changes for file in row.uploads})
    parts: list[str] = []
    if bool(edits):
        noun = review_noun(d.topic for d in changes)
        parts.append(f"Publish {count_text(edits, noun)}")
    if bool(files):
        verb = "upload" if bool(edits) else "Upload"
        parts.append(f"{verb} {count_text(files, 'PNG')}")
    return " and ".join(parts)


ROW_GLYPHS = {
    PublicationStatus.PENDING.casefold(): "warning",
    PublicationStatus.PUBLISHED.casefold(): "success",
    PublicationStatus.CURRENT.casefold(): "success",
    PublicationStatus.ARTWORK_VERIFIED.casefold(): "success",
    PublicationStatus.SAVED_WITH_ERRORS.casefold(): "error",
    PublicationStatus.UNVERIFIED.casefold(): "warning",
    PublicationStatus.BLOCKED.casefold(): "warning",
    PublicationStatus.FAILED.casefold(): "error",
    "artwork": "changed",
    "needs art": "warning",
    "check art": "warning",
    "art differs": "changed",
    "quest data": "warning",
    "text ok": "success",
    "update": "changed",
    "create": "new",
    "missing": "warning",
    "present": "warning",
    "conflict": "warning",
    "review": "warning",
    "saved": "success",
    "verified": "success",
    "pending": "warning",
    "deferred": "pending",
    "historical": "success",
    "skipped": "pending",
}


def row_glyph(status: str) -> str:
    return ROW_GLYPHS.get(status.casefold(), "error")


def publication_summary(results: list[Decision]) -> tuple[str, str]:
    noun = review_noun(row.topic for row in results)
    saved = sum(row.status == PublicationStatus.PUBLISHED for row in results)
    current = sum(row.status == PublicationStatus.CURRENT for row in results)
    artwork = sum(row.status == PublicationStatus.ARTWORK_VERIFIED for row in results)
    errors = sum(row.status == PublicationStatus.SAVED_WITH_ERRORS for row in results)
    outstanding = len(results) - saved - current - artwork - errors
    message: list[str] = []
    if bool(saved):
        message.append("Published " + count_text(saved, noun))
    if bool(errors):
        message.append(count_text(errors, noun) + " saved with errors")
    if bool(current):
        message.append(f"{current:,} already up to date")
    if bool(artwork):
        message.append(f"Artwork verified for {count_text(artwork, noun)}")
    if bool(outstanding):
        message.append(f"Check {count_text(outstanding, noun)}")
    verified = saved + current + artwork
    level = (
        "success"
        if not bool(outstanding) and not bool(errors)
        else "warning"
        if bool(verified)
        else "error"
    )
    return " · ".join(message), level
