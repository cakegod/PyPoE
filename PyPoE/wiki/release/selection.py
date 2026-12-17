"""Constrain a fresh comparison to reviewed rows from plan.jsonl."""

from collections.abc import Iterable
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Annotated

import msgspec

from PyPoE.export.catalog import ARTICLE_TOPICS as ARTICLE_TOPICS
from PyPoE.export.catalog import ARTWORK_TOPICS as ARTWORK_TOPICS
from PyPoE.export.catalog import LUA_TOPICS, comparisons
from PyPoE.support import strict_json
from PyPoE.wiki.api import Snapshot
from PyPoE.wiki.release.shared_icons import Upload, icon_filename, is_shared_icon, unique_uploads
from PyPoE.wiki.sites import POE2, Site
from PyPoE.wiki.wikitext import content_digest

WRITE_TOPICS = ARTICLE_TOPICS | LUA_TOPICS | {"artwork"}


_Title = Annotated[str, msgspec.Meta(pattern=r"\S")]
_Id = Annotated[int, msgspec.Meta(ge=0)]


class PlanRow(msgspec.Struct, frozen=True):
    topic: str
    title: _Title
    page_id: _Id
    revision: _Id
    before: str
    after: str
    site: str = POE2.api
    identity: str = ""
    source_title: _Title | msgspec.UnsetType = msgspec.UNSET
    artwork_notes: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if bool(self.page_id) != bool(self.revision) or (not self.page_id and self.before):
            raise ValueError("Inconsistent page ID, revision or original text")
        if self.topic != "artwork" and not self.after.strip():
            raise ValueError("Missing proposed article text")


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
    identity: str = ""
    source: str = ""

    @property
    def model(self) -> str:
        return "Scribunto" if self.topic in LUA_TOPICS else "wikitext"

    def operation(self, title: str) -> str:
        if self.before == self.after:
            return "upload"
        if self.topic == "data":
            from PyPoE.wiki.poe2.catalog import CATALOG

            return "activate" if title == CATALOG else "stage"
        return "create" if not self.page_id else "update"

    def matches(self, page: Snapshot, proposed: str) -> bool:
        if content_digest(proposed) != self.after:
            return False
        return (
            not page.redirect
            and page.model == self.model
            and self.page_id == page.page_id
            and self.revision == page.revision
            and self.before == content_digest(page.text)
        )


@dataclass(slots=True)
class Selection:
    pending: dict[str, ReviewedEdit]
    digest: str
    source_titles: set[tuple[str, str]]
    site: Site = POE2

    @property
    def uploads(self) -> dict[str, Upload]:
        return unique_uploads(file for edit in self.pending.values() for file in edit.uploads)

    @property
    def edit_count(self) -> int:
        return sum(row.before != row.after for row in self.pending.values())

    def subset(self, titles: set[str]) -> "Selection":
        pending = {t: e for t, e in self.pending.items() if t in titles}
        return Selection(
            pending,
            self.digest,
            {(e.topic, self.site.normalize(e.source)[0]) for e in pending.values()},
            self.site,
        )

    def includes(self, topic: str, title: str) -> bool:
        return (topic, self.site.normalize(title)[0]) in self.source_titles

    @classmethod
    def read(cls, path: Path, topics: set[str], *, create: bool, site: Site = POE2) -> "Selection":
        with path.open("rb") as stream:
            return cls.parse(stream, topics, create=create, site=site)

    @classmethod
    def parse(
        cls, lines: Iterable[bytes], topics: set[str], *, create: bool, site: Site = POE2
    ) -> "Selection":
        if not topics or not topics <= WRITE_TOPICS.intersection(comparisons(site.game).values()):
            raise ValueError("Choose only supported changes from a comparison.")
        pending: dict[str, ReviewedEdit] = {}
        pages: set[int] = set()
        titles: set[str] = set()
        source_titles: set[tuple[str, str]] = set()
        digest = sha256()
        # Retain hashes only. Neither article text nor wiki revisions for the
        # writer can come from the file supplied by the editor.
        for number, line in enumerate(lines, 1):
            digest.update(line)
            try:
                row = strict_json.loads(line)
                plan = msgspec.convert(row, type=PlanRow)
                topic, title = plan.topic, plan.title
                # Preserve the exact bytes of PoE 2 plans made before multi-site support.
                if plan.site != site.api:
                    raise ValueError("This selection belongs to a different wiki.")
                page, revision = plan.page_id, plan.revision
                before, after = plan.before, plan.after
                uploads = Upload.for_article(row, site.game)
                shared_icon = row.get("shared_icon", "")
                if "shared_icon" in row and (
                    icon_filename(shared_icon) != shared_icon
                    or not is_shared_icon(topic, shared_icon)
                    or not any(f.name == shared_icon for f in uploads)
                ):
                    raise ValueError("Expected a reviewed upload for the shared inventory icon")
                if (
                    topic not in topics
                    or (
                        topic == "artwork"
                        and (
                            page
                            or before
                            or after
                            or len(uploads) != 1
                            or title != "File:" + uploads[0].name
                        )
                    )
                    or (before == after and not uploads)
                ):
                    raise ValueError("Expected a complete change for a selected article topic")
                source = title if plan.source_title is msgspec.UNSET else plan.source_title
                source_titles.add((topic, site.normalize(source)[0]))
                name = site.normalize(title)[0]
                if name in titles or (page and page in pages):
                    raise ValueError(f"Duplicate reviewed page {title!r}")
                if not page and not create and topic != "artwork":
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
                    plan.identity,
                    source,
                )
            except (ValueError, KeyError, TypeError) as exc:
                raise ValueError(f"Invalid review row {number}. {exc}") from exc
        if not pending:
            raise ValueError("A review requires at least one row from plan.jsonl.")
        return cls(pending, digest.hexdigest(), source_titles, site)
