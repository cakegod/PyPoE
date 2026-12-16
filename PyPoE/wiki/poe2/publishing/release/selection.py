"""Constrain a fresh article comparison to reviewed rows from plan.jsonl."""

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from PyPoE.wiki.poe2.assets import file_name
from PyPoE.wiki.poe2.publishing.release.shared_icons import icon_filename, is_shared_icon
from PyPoE.wiki.poe2.publishing.update_api import Snapshot
from PyPoE.wiki.poe2.titles import normalize_title
from PyPoE.wiki.wikitext import content_digest

ARTICLE_TOPICS = frozenset({"gems", "items", "mods", "passives", "areas", "ascendancies"})
ARTWORK_TOPICS = frozenset({"gems", "items", "passives", "areas"})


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
    def for_article(cls, row: dict) -> tuple["Upload", ...]:
        files = row.get("uploads", [])
        if not isinstance(files, list) or (files and row["topic"] not in ARTWORK_TOPICS):
            raise ValueError("Unexpected article artwork")
        uploads = tuple(cls(**file) for file in files)
        if len({file.name for file in uploads}) != len(uploads):
            raise ValueError("Duplicate artwork on one article")
        return uploads

    @classmethod
    def reused_icon(cls, row: dict) -> "Upload | None":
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


@dataclass(frozen=True, slots=True)
class ReviewedEdit:
    topic: str
    page_id: int
    revision: int
    before: str
    after: str
    uploads: tuple[Upload, ...] = ()
    shared_icon: str = ""
    reuse_icon: Upload | None = None

    def matches(self, page: Snapshot, proposed: str) -> bool:
        if content_digest(proposed) != self.after:
            return False
        if not page.missing and page.text == proposed:
            # A previous pilot or bounded batch may already have saved this row.
            return not self.page_id or page.page_id == self.page_id
        return (
            self.page_id == page.page_id
            and self.revision == page.revision
            and self.before == content_digest(page.text)
        )


@dataclass(slots=True)
class Selection:
    pending: dict[str, ReviewedEdit]
    digest: str
    source_titles: set[tuple[str, str]]

    @property
    def uploads(self) -> dict[str, Upload]:
        return unique_uploads(file for edit in self.pending.values() for file in edit.uploads)

    @property
    def edit_count(self) -> int:
        return sum(row.before != row.after for row in self.pending.values())

    def includes(self, topic: str, title: str) -> bool:
        return (topic, normalize_title(title)[0]) in self.source_titles

    @classmethod
    def read(cls, path: Path, topics: set[str], *, create: bool) -> "Selection":
        if not topics or not topics <= ARTICLE_TOPICS:
            raise ValueError("--reviewed requires explicit article topics such as --topic gem.")
        pending: dict[str, ReviewedEdit] = {}
        pages: set[int] = set()
        titles: set[str] = set()
        source_titles: set[tuple[str, str]] = set()
        digest = sha256()
        # Retain hashes only. Neither article text nor wiki revisions for the
        # writer can come from the file supplied by the editor.
        with path.open("rb") as stream:
            for number, line in enumerate(stream, 1):
                digest.update(line)
                try:
                    row = json.loads(line)
                    topic, title = row["topic"], row["title"]
                    page, revision = row["page_id"], row["revision"]
                    before, after = row["before"], row["after"]
                    uploads = Upload.for_article(row)
                    shared_icon = row.get("shared_icon", "")
                    if "shared_icon" in row and (
                        icon_filename(shared_icon) != shared_icon
                        or not is_shared_icon(topic, shared_icon)
                        or not any(f.name == shared_icon for f in uploads)
                    ):
                        raise ValueError("Expected a reviewed upload for the shared inventory icon")
                    if (
                        topic not in topics
                        or not isinstance(title, str)
                        or not title.strip()
                        or type(page) is not int
                        or page < 0
                        or type(revision) is not int
                        or revision < 0
                        or bool(page) != bool(revision)
                        or not isinstance(before, str)
                        or (not page and before)
                        or not isinstance(after, str)
                        or not after.strip()
                        or (before == after and not uploads)
                    ):
                        raise ValueError("Expected a complete change for a selected article topic")
                    source = row.get("source_title", title)
                    if not isinstance(source, str) or not source.strip():
                        raise ValueError("Invalid source title")
                    source_titles.add((topic, normalize_title(source)[0]))
                    name = normalize_title(title)[0]
                    if name in titles or (page and page in pages):
                        raise ValueError(f"Duplicate reviewed page {title!r}")
                    if not page and not create:
                        raise ValueError(f"Reviewed creation of {title!r} requires --create")
                    pages.add(page)
                    titles.add(name)
                    pending[title] = ReviewedEdit(
                        topic,
                        page,
                        revision,
                        content_digest(before),
                        content_digest(after),
                        uploads,
                        shared_icon,
                        Upload.reused_icon(row),
                    )
                except (ValueError, KeyError, TypeError) as exc:
                    raise ValueError(f"Invalid --reviewed row {number} in {path}. {exc}") from exc
        if not pending:
            raise ValueError("--reviewed requires at least one row from plan.jsonl.")
        return cls(pending, digest.hexdigest(), source_titles)
