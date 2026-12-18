"""Constrain a fresh comparison to reviewed rows from plan.jsonl."""

from collections.abc import Iterable
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Annotated

import msgspec

from PyPoE.export.catalog import ARTICLE_TOPICS
from PyPoE.export.catalog import ARTWORK_TOPICS
from PyPoE.export.catalog import LUA_TOPICS, comparisons
from PyPoE.wiki.api import Snapshot
from PyPoE.wiki.release.diagnostics import load_row
from PyPoE.wiki.release.shared_icons import Upload
from PyPoE.wiki.release.shared_icons import (
    icon_filename,
    is_shared_icon,
    link_icon,
)
from PyPoE.wiki.release.shared_icons import unique_uploads
from PyPoE.wiki.sites import POE2, Site
from PyPoE.wiki.wikitext import content_digest

WRITE_TOPICS = ARTICLE_TOPICS | LUA_TOPICS | {"artwork"}


_Title = Annotated[str, msgspec.Meta(pattern=r"\S")]
_Id = Annotated[int, msgspec.Meta(ge=0)]


class PlanRow(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """The same proposal is written, displayed and checked before hashing it."""

    topic: str
    site: str = POE2.api
    title: _Title
    source_title: _Title = ""
    identity: str = ""
    page_id: _Id
    revision: _Id
    before: str
    after: str
    uploads: tuple[Upload, ...] = ()
    reuse_icon: Upload | None = None
    shared_icon: _Title = ""
    artwork_notes: tuple[str, ...] = ()

    @classmethod
    def read(cls, row: dict[str, object], site: Site) -> "PlanRow":
        plan = msgspec.convert(row, type=cls)
        if plan.site != site.api:
            msg = "This selection belongs to a different wiki."
            raise ValueError(msg)
        if plan.uploads and plan.topic not in ARTWORK_TOPICS[site.game] | {"artwork"}:
            msg = "Unexpected article artwork"
            raise ValueError(msg)
        if "reuse_icon" in row and not plan.reuse_icon:
            msg = "Invalid shared icon reference"
            raise ValueError(msg)
        return plan

    def __post_init__(self) -> None:
        if bool(self.page_id) != bool(self.revision) or (not self.page_id and self.before):
            msg = "Inconsistent page ID, revision or original text"
            raise ValueError(msg)
        if self.topic == "artwork":
            if (
                self.page_id
                or self.after
                or len(self.uploads) != 1
                or self.title != "File:" + self.uploads[0].name
            ):
                msg = "Expected one reviewed artwork upload"
                raise ValueError(msg)
        elif not self.after.strip():
            msg = "Missing proposed article text"
            raise ValueError(msg)
        if not self.uploads and self.before == self.after:
            msg = "Expected a complete change for a selected article topic"
            raise ValueError(msg)
        if not (self.uploads or self.reuse_icon or self.shared_icon):
            return
        names = {f.name for f in self.uploads}
        if len(names) != len(self.uploads):
            msg = "Duplicate artwork on one article"
            raise ValueError(msg)
        # A reused file is a checked dependency, never an approved upload.
        icon = self.reuse_icon.name if self.reuse_icon else self.shared_icon
        if icon and (
            not is_shared_icon(self.topic, icon)
            or icon_filename(icon) != icon
            or (self.shared_icon and icon not in names)
            or (self.reuse_icon and (self.shared_icon or icon in names))
        ):
            msg = "Invalid shared icon reference"
            raise ValueError(msg)

    @property
    def status(self) -> str:
        if self.before == self.after:
            return "Artwork"
        return "Update" if self.page_id else "Create"

    def choose(self, icons: dict[str, str]) -> "PlanRow":
        """Resolve the reviewed icon without rewriting the saved evidence.

        Returns:
            The computed value.

        Raises:
            ValueError: Raised for invalid or unsupported input."""
        selected = [
            f for f in self.uploads if f.sha256 in icons and is_shared_icon(self.topic, f.name)
        ]
        if not selected:
            return self
        if len(selected) != 1:
            msg = f"Ambiguous shared icon for {self.title}."
            raise ValueError(msg)
        file = selected[0]
        target = icons[file.sha256]
        return msgspec.structs.replace(
            self,
            shared_icon=target,
            after=link_icon(self.after, target, original=file.name),
            uploads=tuple(
                msgspec.structs.replace(f, name=target) if f == file else f for f in self.uploads
            ),
        )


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
        cls,
        lines: Iterable[bytes],
        topics: set[str],
        *,
        create: bool,
        site: Site = POE2,
        icons: dict[str, str] | None = None,
    ) -> "Selection":
        if not topics or not topics <= WRITE_TOPICS.intersection(comparisons(site.game).values()):
            msg = "Choose only supported changes from a comparison."
            raise ValueError(msg)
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
                plan = PlanRow.read(load_row(line), site)
                if icons:
                    plan = plan.choose(icons)
                topic, title, page = plan.topic, plan.title, plan.page_id
                if topic not in topics:
                    msg = "Expected a complete change for a selected article topic"
                    raise ValueError(msg)
                source = plan.source_title or title
                source_titles.add((topic, site.normalize(source)[0]))
                name = site.normalize(title)[0]
                if name in titles or (page and page in pages):
                    msg = f"Duplicate reviewed page {title!r}"
                    raise ValueError(msg)
                if not page and not create and topic != "artwork":
                    msg = f"Reviewed creation of {title!r} requires --create"
                    raise ValueError(msg)
                pages.add(page)
                titles.add(name)
                pending[title] = ReviewedEdit(
                    topic,
                    page,
                    plan.revision,
                    content_digest(plan.before),
                    content_digest(plan.after),
                    plan.uploads,
                    plan.shared_icon,
                    plan.reuse_icon,
                    plan.identity,
                    source,
                )
            except (ValueError, KeyError, TypeError) as exc:
                msg = f"Invalid review row {number}. {exc}"
                raise ValueError(msg) from exc
        if not pending:
            msg = "A review requires at least one row from plan.jsonl."
            raise ValueError(msg)
        return cls(pending, digest.hexdigest(), source_titles, site)
