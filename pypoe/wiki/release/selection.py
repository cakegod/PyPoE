"""Constrain a fresh comparison to reviewed rows from plan.jsonl."""

from dataclasses import dataclass, field
from hashlib import sha256
from typing import Annotated
lazy from collections.abc import Iterable
lazy from pathlib import Path

import msgspec

from pypoe.export.catalog import ARTICLE_TOPICS, ARTWORK_TOPICS, LUA_TOPICS, comparisons
from pypoe.wiki.release._errors import invalid_value
from pypoe.wiki.release.diagnostics import load_row
from pypoe.wiki.release.shared_icons import (
    Upload,
    icon_filename,
    is_shared_icon,
    link_icon,
    unique_uploads,
)
from pypoe.wiki.sites import POE2, Site
from pypoe.wiki.wikitext import content_digest
lazy from pypoe.wiki.api import Snapshot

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
    def read(cls, row: dict[str, object], site: Site) -> PlanRow:
        plan = msgspec.convert(row, type=cls)
        if plan.site != site.api:
            raise ValueError("This selection belongs to a different wiki.")
        if bool(plan.uploads) and plan.topic not in ARTWORK_TOPICS[site.game] | {"artwork"}:
            raise ValueError("Unexpected article artwork")
        if "reuse_icon" in row and not bool(plan.reuse_icon):
            raise ValueError("Invalid shared icon reference")
        return plan

    def _validate_base(self) -> None:
        if bool(
            bool(self.page_id) != bool(self.revision) or (not bool(self.page_id) and self.before)
        ):
            msg = "Inconsistent page ID, revision or original text"
            raise ValueError(msg)
        if self.topic == "artwork":
            if (
                bool(self.page_id)
                or bool(self.after)
                or len(self.uploads) != 1
                or self.title != "File:" + self.uploads[0].name
            ):
                msg = "Expected one reviewed artwork upload"
                raise ValueError(msg)
        elif not bool(self.after.strip()):
            msg = "Missing proposed article text"
            raise ValueError(msg)
        if not bool(self.uploads) and self.before == self.after:
            msg = "Expected a complete change for a selected article topic"
            raise ValueError(msg)

    def _validate_icons(self) -> None:
        if not (bool(bool(self.uploads) or bool(self.reuse_icon) or self.shared_icon)):
            return
        names = {f.name for f in self.uploads}
        if len(names) != len(self.uploads):
            msg = "Duplicate artwork on one article"
            raise ValueError(msg)
        # A reused file is a checked dependency, never an approved upload.
        icon = self.reuse_icon.name if bool(self.reuse_icon) else self.shared_icon
        msg = "Invalid shared icon reference"
        if bool(icon) and not is_shared_icon(self.topic, icon):
            raise ValueError(msg)
        if bool(icon) and icon_filename(icon) != icon:
            raise ValueError(msg)
        if bool(icon) and bool(self.shared_icon) and icon not in names:
            raise ValueError(msg)
        if bool(icon) and bool(self.reuse_icon) and (bool(self.shared_icon) or icon in names):
            raise ValueError(msg)

    def __post_init__(self) -> None:
        self._validate_base()
        self._validate_icons()

    @property
    def status(self) -> str:
        if self.before == self.after:
            return "Artwork"
        return "Update" if bool(self.page_id) else "Create"

    def choose(self, icons: dict[str, str]) -> PlanRow:
        """Resolve the reviewed icon without rewriting the saved evidence.

        Returns:
            The computed value.

        Raises:
            ValueError: Raised for invalid or unsupported input."""
        selected = [
            f for f in self.uploads if f.sha256 in icons and is_shared_icon(self.topic, f.name)
        ]
        if not bool(selected):
            return self
        if len(selected) != 1:
            raise ValueError(f"Ambiguous shared icon for {self.title}.")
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
            from pypoe.wiki.poe2.catalog import CATALOG

            return "activate" if title == CATALOG else "stage"
        return "create" if not bool(self.page_id) else "update"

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

    def subset(self, titles: set[str]) -> Selection:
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
    def read(cls, path: Path, topics: set[str], *, create: bool, site: Site = POE2) -> Selection:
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
    ) -> Selection:
        if not bool(topics) or not topics <= WRITE_TOPICS.intersection(
            comparisons(site.game).values()
        ):
            msg = "Choose only supported changes from a comparison."
            raise ValueError(msg)
        builder = _SelectionBuilder(topics, site, create, icons)
        digest = sha256()
        # Retain hashes only. Neither article text nor wiki revisions for the
        # writer can come from the file supplied by the editor.
        for number, line in enumerate(lines, 1):
            digest.update(line)
            try:
                builder.add_line(line)
            except (ValueError, KeyError, TypeError) as exc:
                msg = f"Invalid review row {number}. {exc}"
                raise ValueError(msg) from exc
        if not bool(builder.pending):
            msg = "A review requires at least one row from plan.jsonl."
            raise ValueError(msg)
        return cls(builder.pending, digest.hexdigest(), builder.source_titles, site)


@dataclass(slots=True)
class _SelectionBuilder:
    topics: set[str]
    site: Site
    create: bool
    icons: dict[str, str] | None
    pending: dict[str, ReviewedEdit] = field(default_factory=dict)
    pages: set[int] = field(default_factory=set)
    titles: set[str] = field(default_factory=set)
    source_titles: set[tuple[str, str]] = field(default_factory=set)

    def add_line(self, line: bytes) -> None:
        plan = PlanRow.read(load_row(line), self.site)
        if bool(self.icons):
            plan = plan.choose(self.icons)
        self._add_plan(plan)

    def _add_plan(self, plan: PlanRow) -> None:
        topic, title, page = plan.topic, plan.title, plan.page_id
        if topic not in self.topics:
            msg = "Expected a complete change for a selected article topic"
            invalid_value(msg)
        source = plan.source_title or title
        self.source_titles.add((topic, self.site.normalize(source)[0]))
        name = self.site.normalize(title)[0]
        if name in self.titles or (bool(page) and page in self.pages):
            msg = f"Duplicate reviewed page {title!r}"
            invalid_value(msg)
        if not bool(page) and not self.create and topic != "artwork":
            msg = f"Reviewed creation of {title!r} requires --create"
            invalid_value(msg)
        self.pages.add(page)
        self.titles.add(name)
        self.pending[title] = ReviewedEdit(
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
