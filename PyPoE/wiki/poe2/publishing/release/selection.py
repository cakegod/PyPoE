"""Constrain a fresh article comparison to reviewed rows from plan.jsonl."""

import json
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from PyPoE.wiki.poe2.publishing.update_api import Snapshot
from PyPoE.wiki.poe2.titles import normalize_title
from PyPoE.wiki.wikitext import content_digest

ARTICLE_TOPICS = frozenset({"gems", "items", "mods", "passives", "areas", "ascendancies"})


@dataclass(frozen=True, slots=True)
class ReviewedEdit:
    topic: str
    page_id: int
    revision: int
    before: str
    after: str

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
                        or before == after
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
                        topic, page, revision, content_digest(before), content_digest(after)
                    )
                except (ValueError, KeyError, TypeError) as exc:
                    raise ValueError(f"Invalid --reviewed row {number} in {path}. {exc}") from exc
        if not pending:
            raise ValueError("--reviewed requires at least one row from plan.jsonl.")
        return cls(pending, digest.hexdigest(), source_titles)
