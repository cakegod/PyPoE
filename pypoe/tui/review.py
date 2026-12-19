"""Read the decisions of one local preview. Only load a diff when selected."""

from __future__ import annotations

import asyncio
from collections import Counter
from functools import partial
from typing import TYPE_CHECKING, ClassVar, TypeGuard, TypeVar, final

from textual.content import Content
from textual.widgets import Input, Static
from typing_extensions import override

from pypoe.export.catalog import LUA_TOPICS, RECHECK_TOPICS, comparisons
from pypoe.tui.appearance import AppearanceScreen
from pypoe.tui.apptypes import TuiApp, app_of
from pypoe.tui.calls import focus_widget, require_scheduled, stop_event
from pypoe.tui.choices import ActionMenu
from pypoe.tui.chrome import HeaderLine, NavigationLabel, semantic_color
from pypoe.tui.comparison_cache import fresh_request
from pypoe.tui.controls import (
    Confirm,
    DiscardMarks,
    MarkableMatches,
    Matches,
    ReviewActions,
    command_option,
)
from pypoe.tui.feedback import KeyBar, RowActions, StatusLine
from pypoe.tui.icons import icon_slot
from pypoe.tui.preview import literal
from pypoe.tui.readout import Readout, plain_text
from pypoe.tui.review_detail import ReviewDetail
from pypoe.wiki.contract import ReleasePreview, release_verify
from pypoe.wiki.release.review import (
    VERIFIED_STATUSES,
    Decision,
    PublicationStatus,
    Review,
    SavedSelection,
)
from pypoe.wiki.release.shared_icons import shared_icons
from pypoe.wiki.sites import SITES

if TYPE_CHECKING:
    from collections.abc import Callable, Collection, Iterable
    from pathlib import Path

    from textual import events
    from textual.app import ComposeResult
    from textual.binding import BindingType
    from textual.widgets.option_list import Option

    from pypoe.tui.apptypes import CallbackFlag


T = TypeVar("T")


_SUMMARY_WIDTH = 65


def _is_object_dict(value: object) -> TypeGuard[dict[str, object]]:
    return isinstance(value, dict)


def _is_sequence(value: object) -> TypeGuard[list[object] | tuple[object, ...]]:
    return isinstance(value, (list, tuple))


def _strings(value: object) -> tuple[str, ...]:
    if isinstance(value, str):
        return (value,)
    if _is_sequence(value):
        found: list[str] = [item for item in value if isinstance(item, str)]
        return tuple(found)
    return ()


def _int_value(value: object, default: int = 0) -> int:
    return value if type(value) is int else default


class SelectionReader:
    """Open a slow local selection without blocking the next choice."""

    actions: Matches
    status: StatusLine

    def __init__(self, actions: Matches, status: StatusLine) -> None:
        self.actions = actions
        self.status = status
        self.stop: Callable[[], None] | None = None
        actions.watch(actions, "highlighted", self.cancel, init=False)
        actions.watch(actions, "has_focus", self.focus_changed, init=False)
        actions.watch(actions.screen, "stack_updates", self.cancel, init=False)

    def focus_changed(self, focused: CallbackFlag) -> None:
        if not focused:
            self.cancel()

    def cancel(self) -> None:
        if self.stop:
            self.stop()

    def open(
        self,
        label: str,
        read: Callable[[], T],
        show: Callable[[T], object],
        failed: Callable[[str], object],
    ) -> None:
        if self.stop:
            return
        current = self.actions.highlighted_option
        status = self.status
        previous = str(status.content), status.display
        kind = next((name for name in status.kinds if status.has_class(name)), "info")
        status.display = True
        status.show(label, "working")

        def restore() -> None:
            self.stop = None
            if status.has_class("working"):
                status.show(previous[0], kind)
                status.display = previous[1]

        def cancel() -> None:
            worker.cancel()
            restore()

        async def deliver() -> None:
            try:
                result = await asyncio.to_thread(read)
            except (OSError, ValueError, TypeError, KeyError, RecursionError) as exc:
                callback = partial(failed, str(exc))
            else:
                callback = partial(show, result)
            finally:
                if self.stop is cancel:
                    restore()
            if (
                self.actions.has_focus
                and self.actions.screen.is_active
                and self.actions.highlighted_option is current
            ) and callback() is not None:
                return

        worker = self.actions.run_worker(deliver())
        self.stop = cancel


def count_text(n: int, noun: str) -> str:
    return f"{n:,} {noun}" + ("" if n == 1 else "s")


def review_noun(topics: Iterable[str]) -> str:
    topics = set(topics)
    if topics == {"artwork"}:
        return "file"
    return "page" if LUA_TOPICS & topics else "article"


def publish_label(changes: Collection[Decision]) -> str:
    edits = sum(row.status != "Artwork" for row in changes)
    files = len({file.name for row in changes for file in row.uploads})
    parts: list[str] = []
    if edits:
        noun = review_noun(d.topic for d in changes)
        parts.append(f"Publish {count_text(edits, noun)}")
    if files:
        verb = "upload" if edits else "Upload"
        parts.append(f"{verb} {count_text(files, 'PNG')}")
    return " and ".join(parts)


_ROW_GLYPHS = {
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
    return _ROW_GLYPHS.get(status.casefold(), "error")


def publication_summary(results: list[Decision]) -> tuple[str, str]:
    noun = review_noun(row.topic for row in results)
    saved = sum(row.status == PublicationStatus.PUBLISHED for row in results)
    current = sum(row.status == PublicationStatus.CURRENT for row in results)
    artwork = sum(row.status == PublicationStatus.ARTWORK_VERIFIED for row in results)
    errors = sum(row.status == PublicationStatus.SAVED_WITH_ERRORS for row in results)
    outstanding = len(results) - saved - current - artwork - errors
    message: list[str] = []
    if saved:
        message.append("Published " + count_text(saved, noun))
    if errors:
        message.append(count_text(errors, noun) + " saved with errors")
    if current:
        message.append(f"{current:,} already up to date")
    if artwork:
        message.append(f"Artwork verified for {count_text(artwork, noun)}")
    if outstanding:
        message.append(f"Check {count_text(outstanding, noun)}")
    verified = saved + current + artwork
    level = "success" if not outstanding and not errors else "warning" if verified else "error"
    return " · ".join(message), level


@final
class ReviewScreen(AppearanceScreen[None]):
    chosen: set[Decision]

    @property
    def help_text(self) -> str:
        if self.publication:
            return (
                "Enter opens a recorded result. Verify saved changes checks the live revisions, "
                "rendering, indexing and uploads for this approval. It never writes to the wiki."
            )
        if self.artwork:
            return (
                "Enter opens the local PNG and its sources. Filter by filename, article or status. "
                + (
                    "Mark missing files with Space. For duplicate images, choose one name. Existing files are kept."
                    if self.selectable
                    else "This saved preview is read-only. Compare online before uploading."
                )
            )
        report = self.review.report
        art = report.get("artwork", {})
        network = ""
        if "snapshot" in report:
            network = "Downloaded copy · No wiki requests.\n\n"
        elif _is_object_dict(stats := report.get("wiki_requests")):
            artwork_stats = ""
            if _is_object_dict(art) and "cached" in art and "image_requests" in art:
                cached = _int_value(art.get("cached"))
                requests = _int_value(art.get("image_requests"))
                artwork_stats = f" · {cached:,} image checks reused · {requests:,} image requests"
            reads = _int_value(stats.get("reads"))
            network = (
                f"Comparison · {reads:,} API reads"
                + artwork_stats
                + ". Reopening this report makes no requests.\n\n"
            )
        if self.cached_age is not None:
            network = (
                "Reopened without any requests. F5 runs a fresh comparison. "
                "Live previews can be reused for five minutes. Publishing always rechecks the wiki.\n\n"
            )
        text = network + (
            "Filter by title, status, field or warning. Enter opens the evidence and next step.\n\n"
            "Search includes current articles. Text OK only covers the article fields. "
            "Art differs means the pixels changed. Check art means the file differs and the "
            "pixels need a visual check. Enter opens the preview.\n\n"
            "Review means PyPoE needs more evidence to verify an article or field. "
            "Conflict means a proposed edit would overwrite a change or use a different page "
            "or revision than expected. Both stay out of the marked changes."
        )
        if not self.selectable:
            return text + " This report is read-only."
        text += " Mark all applies to matching changes across pages. Save review keeps your marks locally."
        if app_of(self).session.offline:
            return text + " Publishing is disabled offline."
        if self.can_resume:
            text += " Compare marked changes online before publishing."
        return text + (
            " Marking an article includes its missing PNGs. Shared inventory icons use one filename for the marked articles."
            " Review the filenames and edits together before confirming."
        )

    AUTO_FOCUS = "#results"
    DEFAULT_CSS = """
    ReviewScreen #warning { max-height: 2; padding: 0 1; }
    """
    BINDINGS: ClassVar[list[BindingType]] = [
        ("f5", "compare_again", "Refresh"),
        ("escape", "back", "Back"),
        ("down", "browse", "Browse"),
        ("space", "mark", "Mark change"),
        ("left", "page(-1)", "Previous"),
        ("right", "page(1)", "Next"),
    ]
    SIZE = 100

    @classmethod
    async def compare(
        cls,
        app: TuiApp,
        request: ReleasePreview,
        reviewed: tuple[Decision, ...] | None = None,
        *,
        refresh: bool = False,
    ) -> ReviewScreen:
        """Only unmarked previews can reopen a recent, unmodified report.

        Returns:
            The computed value.

        Raises:
            ValueError: Raised for invalid or unsupported input.
        """
        if app.session.offline and request.live:
            raise ValueError("Wiki access is disabled offline.")
        cache = app.comparisons
        key = cache.key(request, app.session.reader) if reviewed is None else None
        if key:
            if refresh:
                if key in cache.entries:
                    del cache.entries[key]
            elif hit := await asyncio.to_thread(cache.find, key):
                return cls(hit.review, hit.code, preview=hit.request, cached_age=hit.age)
        result = await app.run_wiki_task(request.argv)
        error = literal(result.stderr)
        if not request.directory.is_dir():
            raise ValueError(error or "No report was saved. Check the reports folder.")
        review = await asyncio.to_thread(Review.read, request.directory)
        if review.report and not SITES[request.game].owns_report(review.report):
            raise ValueError("This comparison belongs to a different wiki.")
        if review.report.get("reader_login_failed"):
            raise ValueError("Sign-in failed. Check Settings → Wiki account. No pages edited.")
        if request.topic == "artwork" and not review.completed:
            raise ValueError(error or " ".join(review.errors) or "Artwork check interrupted.")
        marked = None
        if reviewed is not None and not result.returncode and review.completed:
            expected = {(row.topic, row.title) for row in reviewed}
            if any((row.topic, row.title) not in expected for row in review.changes):
                raise ValueError("Recheck returned unexpected pages. Open the comparison again.")
            marked = set(review.changes)
        if key:
            await asyncio.to_thread(cache.remember, key, request, review, result.returncode)
        return cls(review, result.returncode, error, preview=request, marked=marked)

    def __init__(
        self,
        review: Review,
        exit_code: int,
        error: str = "",
        *,
        preview: ReleasePreview | None = None,
        cached_age: int | None = None,
        history: bool = False,
        saved: SavedSelection | None = None,
        marked: set[Decision] | None = None,
        outcomes: list[Decision] | None = None,
    ) -> None:
        super().__init__()
        self.review = review
        self.cached_age = cached_age
        self.refreshing = False
        self.artwork = review.report.get("topics") == ["artwork"]
        self.noun = review_noun(_strings(review.report.get("topics", ())))
        self.duplicates: Counter[str] = (
            Counter(f.sha256 for d in review.changes for f in d.uploads)
            if self.artwork
            else Counter()
        )
        self.exit_code = exit_code
        self.error = error
        self.outcomes = outcomes
        self.run_mode = review.report.get("mode")
        self.publication = outcomes is not None or self.run_mode in {"publish", "verify"}
        self.verifying = False
        self.uncertain: set[tuple[str, str]] = set()
        self.mode = "all" if self.publication or exit_code or not review.changes else "changes"
        self.initial_mode = self.mode
        self.remaining = (
            []
            if self.publication
            else [
                *review.changes,
                *(r for r in review.problems if r.status == "artwork_needed"),
            ]
        )
        self.problems = [
            r for r in review.problems if self.publication or r.status != "artwork_needed"
        ]
        self.art_changes = [
            r
            for r in self.problems
            if not self.publication
            and r.topic == "artwork"
            and r.reason_code in {"pixel_mismatch", "different"}
        ]

        def image_kind(entry: Decision) -> str:
            if entry.reason_code == "different":
                return "unverified"
            value = review.images.get(entry.title, {}).get("pixel_change", "pixels")
            return value if isinstance(value, str) else "pixels"

        self.art_counts = Counter(image_kind(r) for r in self.art_changes)
        priority = {"unverified": 0, "size": 1, "outline": 2, "opacity": 3, "color": 4}
        self.art_changes.sort(key=lambda r: priority.get(image_kind(r), 2))
        self.art_order = {r: i for i, r in enumerate(self.art_changes)}
        self.shared = shared_icons(self.remaining)
        self.legacy_artwork = (
            history
            and self.noun == "article"
            and "artwork" not in review.report
            and "snapshot" not in review.report
            and not any(row.uploads for row in review.changes)
        )
        self.return_to_articles = False
        self.history = history
        self.saved = saved
        self.original_marks = frozenset(marked or ())
        self.entries: list[Decision] = []
        self.positions: dict[str, Decision] = {}
        self.query_text = ""
        self.start = 0
        self.preview = preview
        self.chosen = marked or set()
        topic = (
            review.changes[0].topic
            if history and review.changes
            else comparisons(preview.game).get(preview.topic)
            if preview
            else None
        )
        self.selectable = bool(
            (preview or history)
            and not exit_code
            and review.completed
            and (
                not preview
                or (
                    review.directory == preview.directory
                    and SITES[preview.game].owns_report(review.report)
                )
            )
            and review.report.get("mode") == "preview"
            and isinstance(review.report.get("build"), str)
            and (not preview or review.report.get("build") == preview.patch)
            and review.report.get("topics") == [topic]
            and all(entry.topic == topic and entry.selectable for entry in review.changes)
            and review.changes
        )
        self.results = MarkableMatches(
            id="results", classes="inline-actions article-list", markup=False
        )
        self.batch_actions = ReviewActions(id="batch", markup=False)
        self.search = Input(
            value=self.query_text,
            placeholder="Filter by filename, article or status"
            if self.artwork
            else "Filter by title, status, field or warning",
            id="query",
            select_on_focus=False,
        )
        self.row_actions = RowActions(id="row-actions")
        self.keys = KeyBar(id="keys")
        self.bundle_policy = False
        self.total = 0
        self.reader: SelectionReader | None = None

    @override
    def compose(self) -> ComposeResult:
        report = self.review.report
        mode = (
            "Offline copy"
            if "snapshot" in report
            else app_of(self).session.source.site.live
            if report
            else "Comparison"
        )
        if self.history and "snapshot" not in report:
            mode = "Not refreshed"
        if self.cached_age is not None:
            mode = "Cached wiki" if self.preview and self.preview.live else "Cached copy"
        title = (
            "Verification results"
            if self.run_mode == "verify"
            else "Publication results"
            if self.publication
            else "Saved comparison"
            if self.history
            else "Comparison results"
        )
        self.header = HeaderLine(title, "history" if self.history else "wiki")
        self.header.context.update(
            plain_text(f"{mode} · {report['build']}" if report.get("build") else mode)
        )
        yield self.header
        level = "info"
        if self.outcomes is not None:
            info, level = publication_summary(self.outcomes)
        elif self.publication:
            count = len(self.review.references)
            if not self.review.completed or self.exit_code:
                info, level = "Incomplete · Check the recorded results", "error"
            elif self.problems or any(r.status == "deferred" for r in self.review.references):
                info, level = "Some results need review", "warning"
            elif not count:
                info = "No saved revisions or files were recorded."
            elif self.run_mode == "verify":
                info, level = f"Verified {count_text(count, 'write')}", "success"
            else:
                info = count_text(count, "recorded result")
        elif not self.review.completed or (
            self.exit_code
            and (
                self.exit_code != 1
                or not any(r.status == "conflict" for r in self.problems)
                or any(r.status in {"blocked", "error", "pending"} for r in self.problems)
            )
        ):
            info, level = "Comparison incomplete · Check the errors", "error"
        elif any(r.status in {"conflict", "review"} for r in self.problems) and not self.artwork:
            counts = Counter(r.status for r in self.problems)
            counts["review"] -= len(self.art_changes)
            info = "\n".join(
                f"{count_text(counts[kind], kind)} · {description}"
                for kind, description in (
                    ("conflict", "Blocked by a change to the article or its target"),
                    ("review", "Check the article or game data"),
                )
                if counts[kind]
            )
            level = "warning"
        elif self.artwork and self.problems:
            info = f"{count_text(len(self.problems), self.noun)} · Check the artwork"
            level = "warning"
        elif self.artwork and self.review.references and not self.remaining and not self.problems:
            info = (
                "Local files · Enter to view a PNG."
                if self.history
                else "All files are present. Enter to inspect a PNG."
            )
        elif not self.remaining and not self.problems:
            counts = report.get("counts")
            current = 0
            if _is_object_dict(counts):
                current = sum(
                    _int_value(c.get("current")) for c in counts.values() if _is_object_dict(c)
                )
            info = (
                f"1 {self.noun} is up to date."
                if current == 1
                else f"All {current:,} {self.noun}s are up to date."
                if current
                else "No changes needed."
            )
            level = "success"
        else:
            info = ""
        counts_value = report.get("counts")
        retired = 0
        if _is_object_dict(counts_value) and _is_object_dict(items := counts_value.get("items")):
            retired = _int_value(items.get("historical"))
        if retired and not info:
            info += (
                f"\n{retired:,} historical base items matched the client and their removal history."
            )
        art = report.get("artwork")
        if not self.publication and _is_object_dict(art):
            if self.art_changes:
                details = " · ".join(
                    f"{self.art_counts[kind]:,} {label}"
                    for kind, label in (
                        ("unverified", "unverified"),
                        ("size", "size"),
                        ("outline", "outline"),
                        ("opacity", "opacity"),
                        ("color", "color only"),
                        ("pixels", "pixels"),
                    )
                    if self.art_counts[kind]
                )
                info = f"Artwork · {details}" + (f"\n{info}" if info else "")
            elif not self.artwork and "checked" in art:
                checked = _int_value(art.get("checked"))
                if art.get("source") == "saved":
                    info += "\n" + (
                        count_text(checked, "saved artwork check")
                        if checked
                        else "Artwork unchecked · No matching saved images in this copy"
                    )
                else:
                    info += f"\n{checked:,} existing images checked"
            if not self.artwork:
                if unavailable := _int_value(art.get("unavailable")):
                    info += f" · {unavailable:,} unavailable"
                if self.cached_age is None and "image_requests" in art and "cached" in art:
                    cached = _int_value(art.get("cached"))
                    requests = _int_value(art.get("image_requests"))
                    info += f"\nImages · {cached:,} checks reused · {requests:,} requested"
        if report.get("discovery") == "quick":
            info += "\nQuick: renamed or duplicate pages may be missed."
        elif (
            self.cached_age is None and _is_object_dict(index := report.get("item_index")) and index
        ):
            info += "\n" + plain_text(
                f"{report.get('discovery')} · {index.get('candidates')} candidates · {index.get('cached')} cached · {index.get('downloads')} fetched"
            )
        if "snapshot" in report:
            info += "\nCopies may omit pages."
        if self.cached_age is not None:
            info = f"Cached · {self.cached_age}s old when opened · 0 requests · F5 Refresh\n" + info
        self.status.update(info.lstrip())
        self.status = self.status.set_classes(level)
        self.status.display = bool(info)
        yield self.status
        issue = ""
        if self.outcomes and self.error and self.review.errors:
            issue = self.error
        elif self.review.errors:
            issue = self.review.errors[0]
        elif self.error and self.exit_code and not self.problems:
            issue = self.error
        elif self.outcomes and self.outcomes[0].status not in VERIFIED_STATUSES:
            issue = self.outcomes[0].outcome.split("\n", 1)[0]
        if issue:
            yield Static(plain_text(issue), id="warning", markup=False)
        yield self.results
        yield self.batch_actions
        self.search.display = bool(self.query_text)
        self.results.search_field = self.batch_actions.search_field = self.search
        yield self.search
        yield self.row_actions
        yield self.keys

    @override
    def on_mount(self) -> None:
        self.bundle_policy = app_of(self).session.artwork_download
        self.reader = SelectionReader(self.results, self.status)
        self.filter()
        if not self.entries:
            self.batch_actions = self.batch_actions.focus()

    @override
    def resumed(self, *, appearance_changed: bool) -> None:
        if appearance_changed:
            self.action_page(0, index=self.results.highlighted or 0)
        elif self.bundle_policy != app_of(self).session.artwork_download:
            self.refresh_actions(len(self.chosen.difference(self.entries)))
        if self.return_to_articles:
            self.return_to_articles = False
            focus_widget(self.results if self.entries else self.batch_actions)

    def apply_publication(self, batch: list[Decision], results: list[Decision]) -> None:
        self.uncertain.update(
            (row.topic, row.title)
            for row in results
            if row.status
            in {
                PublicationStatus.UNVERIFIED,
                PublicationStatus.SAVED_WITH_ERRORS,
                PublicationStatus.PENDING,
            }
        )
        # A partial run can contain both edited and failed pages in plan.jsonl.
        resolved = {(row.topic, row.title) for row in results if row.status in VERIFIED_STATUSES}
        verified = {row for row in batch if (row.topic, row.title) in resolved}
        self.chosen -= verified
        self.original_marks -= verified
        if verified:
            self.saved = None
        self.remaining = [row for row in self.remaining if row not in verified]
        self.shared = shared_icons(self.remaining)
        self.return_to_articles = True
        if not self.remaining:
            self.initial_mode = self.mode = "all"
            self.search.display = False
            self.search.value = ""
        self.filter()
        summary, level = publication_summary(results)
        self.status.display = True
        self.status.show(f"{summary} · {len(self.remaining):,} left", level)

    def on_key(self, event: events.Key) -> None:
        self.results.navigate(event, self.batch_actions)

    def action_browse(self) -> None:
        if self.search.value != self.query_text:
            self.filter()
        if self.entries:
            self.results = self.results.focus()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        stop_event(event)
        if event.value == self.search.value:
            self.action_browse()
            if self.entries:
                self.results.action_select()

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.value == self.search.value and event.value != self.query_text:
            self.filter()

    def action_back(self) -> None:
        task = app_of(self).write_task
        if task:
            if self.verifying or self.refreshing:
                from pypoe.tui.runner import stop_progress

                stop_progress(task)
            return
        if self.search.display:
            self.search.value = ""
            self.search.display = False
            self.filter()
            self.action_browse()
        elif self.mode != self.initial_mode:
            self.switch(self.initial_mode)
        elif self.unsaved_marks:
            DiscardMarks.leave(self, self.unsaved_marks)
        else:
            require_scheduled(self.dismiss(), "screen dismissal")

    def action_compare_again(self) -> None:
        if app_of(self).write_task or not self.preview or self.cached_age is None:
            return
        if self.chosen or self.unsaved_marks:
            self.status.show("Save or clear the marked changes before refreshing.", "warning")
            return
        if self.preview.game != app_of(self).session.source.game or (
            self.preview.live
            and (
                app_of(self).session.offline
                or ("--login-reader" in self.preview.argv) != bool(app_of(self).session.reader)
            )
        ):
            self.status.show("Wiki settings changed. Start a new comparison.", "warning")
            return
        self.refreshing = True
        self.keys.update("Esc Stop")
        app_of(self).write_task = asyncio.create_task(self.compare_again(self.preview))

    async def compare_again(self, preview: ReleasePreview) -> None:
        try:
            await self._compare_again_work(preview)
        except asyncio.CancelledError:
            self.status.show("Refresh stopped · Cached results · F5 Refresh", "warning")
        except (OSError, ValueError, RuntimeError) as exc:
            self.status.show(plain_text(str(exc)) + " · Cached results · F5 Refresh", "error")
        finally:
            self.refreshing = False
            app_of(self).write_task = None
            self.update_keys()

    async def _compare_again_work(self, preview: ReleasePreview) -> None:
        with self.status.activity("Refreshing comparison", keys=self.keys):
            new = await self.compare(app_of(self), fresh_request(preview), refresh=True)
        if self.search.value:
            new.query_text = self.search.value
            new.search.value = self.search.value
        if self.mode in {"all", "images", "warnings", "changes"}:
            new.mode = self.mode
        require_scheduled(app_of(self).switch_screen(new), "screen switch")

    @property
    def unsaved_marks(self) -> str:
        if self.chosen != set(self.original_marks):
            return f"Unsaved changes to {self.noun} marks will be lost."
        return ""

    def action_files(self) -> None:
        directory = self.review.directory
        paths = [p for p in sorted(directory.glob("*")) if not p.is_symlink() and p.is_file()]
        modules = directory / "modules"
        if not modules.is_symlink():
            paths.extend(
                p for p in sorted(modules.glob("*.lua")) if not p.is_symlink() and p.is_file()
            )
        if not paths:
            self.status.display = True
            self.status.show("No report files found in this review.", "warning")
            return
        self.return_to_articles = True
        if len(paths) == 1:
            require_scheduled(
                app_of(self).push_screen(Readout(paths[0].name, paths[0])), "screen change"
            )
        else:
            require_scheduled(app_of(self).push_screen(Reports(paths)), "screen change")

    def action_mark(self) -> None:
        index = self.results.highlighted
        if (
            not self.selectable
            or not self.results.has_focus
            or index is None
            or app_of(self).write_task
            or not self.results.reveal_highlight()
        ):
            return
        entry = self.entries[self.start + index]
        if entry.selectable:
            if self.artwork and entry not in self.chosen:
                self.chosen = {
                    row for row in self.chosen if row.uploads[0].sha256 != entry.uploads[0].sha256
                }
            self.chosen.symmetric_difference_update([entry])
            self.redraw_selection()

    def bulk_rows(self) -> set[Decision]:
        return {row for row in self.entries if row.selectable and not self.duplicate(row)}

    def duplicate(self, row: Decision) -> bool:
        return bool(
            self.artwork and row.uploads and self.duplicates.get(row.uploads[0].sha256, 0) > 1
        )

    def action_mark_filtered(self) -> None:
        if not self.selectable or app_of(self).write_task:
            return
        rows = self.bulk_rows()
        if rows <= self.chosen:
            self.chosen -= rows
        else:
            self.chosen |= rows
        self.redraw_selection()

    def redraw_selection(self) -> None:
        self.action_page(0, index=self.results.highlighted or 0)

    @property
    def can_publish(self) -> bool:
        return bool(
            self.selectable
            and self.preview
            and self.preview.live
            and app_of(self).session.source.game == self.preview.game
            and not app_of(self).session.offline
            and not any((d.topic, d.title) in self.uncertain for d in self.chosen)
        )

    @property
    def can_resume(self) -> bool:
        return (
            self.selectable
            and self.review.changes[0].topic in RECHECK_TOPICS
            and not self.can_publish
            and not app_of(self).session.offline
        )

    def reveal_hidden(self) -> bool:
        if hidden := self.chosen.difference(self.entries):
            self.switch("changes", next(row for row in self.remaining if row in hidden))
            return True
        return False

    def resume_review(self) -> None:
        if (
            self.can_resume
            and self.chosen
            and not app_of(self).write_task
            and not self.reveal_hidden()
        ):
            source = app_of(self).session.source
            if not source.site.owns_report(self.review.report):
                self.status.display = True
                self.status.show("Select the matching game in Game data before comparing.", "error")
                return
            rows = tuple(row for row in self.remaining if row in self.chosen)
            saved = self.saved if self.chosen == set(self.original_marks) else None
            choices = comparisons(source.game)
            topic = self.review.report.get("scope") or next(
                (k for k, v in choices.items() if v == rows[0].topic), None
            )
            if not isinstance(topic, str) or choices.get(topic) != rows[0].topic:
                self.status.display = True
                self.status.show("This saved topic is unavailable for the selected game.", "error")
                return
            app_of(self).recheck(self.review, topic, rows, saved)

    @property
    def can_verify(self) -> bool:
        session = app_of(self).session
        return (
            self.run_mode == "publish"
            and not session.offline
            and session.source.site.owns_report(self.review.report)
            and isinstance(self.review.report.get("reviewed"), dict)
        )

    def confirm_verify(self) -> None:
        if not self.can_verify:
            return
        session = app_of(self).session
        reader = session.reader

        def start(confirmed: CallbackFlag | None) -> None:
            if not confirmed or app_of(self).write_task:
                return
            if not self.can_verify or session.reader is not reader:
                self.status.show("Wiki settings changed. Confirm again.", "error")
                return
            self.verifying = True
            self.keys.update("Esc Stop")
            app_of(self).write_task = asyncio.create_task(
                self.verify(login_reader=reader is not None)
            )

        require_scheduled(
            app_of(self).push_screen(
                Confirm(
                    "Verify saved changes?",
                    f"{session.source.site.domain} · {reader.user if reader else 'Anonymous'}\nBuild {self.review.report['build']} · {self.review.directory.name}\nCheck attempted writes for this approval online. No wiki edits or uploads.",
                    "Verify online",
                ),
                start,
            ),
            "screen change",
        )

    async def verify(self, *, login_reader: bool) -> None:
        try:
            await self._verify_work(login_reader=login_reader)
        except asyncio.CancelledError:
            self.status.show("Verification stopped.", "warning")
        except (ValueError, OSError, RuntimeError) as exc:
            self.status.show(plain_text(str(exc)), "error")
        finally:
            self.verifying = False
            app_of(self).write_task = None
            self.update_keys()

    async def _verify_work(self, *, login_reader: bool) -> None:
        argv, folder = release_verify(self.review.directory, login_reader=login_reader)
        with self.status.activity("Verifying saved changes", keys=self.keys):
            result = await app_of(self).run_wiki_task(argv)
            checked = await asyncio.to_thread(Review.read, folder, mode="verify")
        report = checked.report
        error = literal(result.stderr)
        if not report:
            raise ValueError(error or " ".join(checked.errors))
        if (
            not app_of(self).session.source.site.owns_report(report)
            or report.get("reviewed") != self.review.report["reviewed"]
            or report.get("publication") != self.review.directory.name
            or report.get("build") != self.review.report.get("build")
        ):
            msg = "This verification belongs to a different publication."
            raise ValueError(msg)
        self.status.show("Verification report saved.")
        require_scheduled(
            app_of(self).push_screen(ReviewScreen(checked, result.returncode, error)),
            "screen change",
        )

    def start_selection(self, *, publish: bool) -> None:
        if not self.selectable or app_of(self).write_task or self.reveal_hidden():
            return
        if not self.chosen:
            app_of(self).notify("Mark a change with Space first.")
            return
        if publish and self.can_publish and self.preview:
            app_of(self).confirm_changes(
                self, self.preview, [r for r in self.remaining if r in self.chosen]
            )
        else:
            app_of(self).write_task = asyncio.create_task(self.save_selection())

    def save_or_reuse(self, chosen: frozenset[Decision]) -> SavedSelection:
        if self.saved and chosen == self.original_marks and self.saved.matches(self.review, chosen):
            return self.saved
        return self.review.save_selection(chosen)

    async def save_selection(self) -> None:
        self.status.display = True
        try:
            await self._save_selection_work()
        except (OSError, RuntimeError, ValueError) as exc:
            self.status.show("Selection not saved", "error")
            require_scheduled(
                app_of(self).push_screen(Readout("Could not save selection", str(exc))),
                "screen change",
            )
        finally:
            app_of(self).write_task = None

    async def _save_selection_work(self) -> None:
        chosen = frozenset(self.chosen)
        with self.status.activity(f"Saving {len(chosen):,} changes locally"):
            saved = await asyncio.to_thread(self.save_or_reuse, chosen)
        self.original_marks = chosen
        self.saved = saved
        self.status.show(f"Saved · {saved.path.name}", "success")
        if app_of(self).screen is self:
            self.results = self.results.focus()
            if not self.can_publish:
                self.return_to_articles = True
                app_of(self).show_saved(self, saved)

    def remember_position(self) -> None:
        index = self.results.highlighted
        if not self.query_text and index is not None:
            self.positions[self.mode] = self.entries[self.start + index]

    def switch(self, mode: str, target: Decision | None = None) -> None:
        self.remember_position()
        self.mode = mode
        if target is not None:
            self.positions[mode] = target
        self.search.value = ""
        self.search.display = False
        self.filter(remember=False)
        self.results = self.results.focus()

    def display_status(self, entry: Decision) -> str:
        if entry.status == "artwork_needed":
            return "Needs art"
        if entry.topic == "artwork" and entry.status == "review":
            art = {"pixel_mismatch": "Art differs", "different": "Check art"}.get(
                entry.reason_code or ""
            )
            if art is not None:
                return art
        if (
            entry.status == "current"
            and entry.path.name == "coverage.jsonl"
            and not self.publication
        ):
            return "Text OK"
        if entry.topic == "items" and entry.summary.startswith("No matching QuestItems.dat64"):
            return "Quest data"
        return (
            entry.status.replace("_", " ").capitalize()
            if not (self.artwork and entry.status == "Artwork")
            else "Missing"
        )

    def label(self, entry: Decision) -> str:
        return f"{self.display_status(entry):<10} {entry.title}{self.artwork_label(entry)}"

    def _current_artwork_label(self, entry: Decision) -> str:
        rows = self.review.artwork_for(entry)
        states = {row["status"] for row in rows}
        if "pixel_mismatch" in states:
            return " · Artwork differs · Enter to compare"
        if "different" in states:
            return " · Check artwork · Enter to preview"
        if states and states <= {"identical", "pixel_match"}:
            return " · Artwork matches"
        return " · Artwork unchecked"

    def artwork_label(self, entry: Decision) -> str:
        if entry.outcome:
            return ""
        if self.artwork:
            return " · Same PNG, choose one name" if self.duplicate(entry) else ""
        if entry.status == "current" and not self.publication:
            return self._current_artwork_label(entry)
        shared = sum(file.sha256 in self.shared for file in entry.uploads)
        other = len(entry.uploads) - shared
        label = " · Shared icon" if shared else ""
        if entry.reuse_icon:
            label += f" · Link {entry.reuse_icon.name}"
        if other:
            label += f" · {count_text(other, 'PNG')} to upload"
        if entry.artwork_notes:
            label += " · Artwork needs review"
        return label

    def searchable(self, entry: Decision) -> str:
        images = self.review.images.get(entry.title)
        targets: object = []
        if isinstance(images, dict):
            targets = images.get("targets", images.get("owners", []))
        joined = " ".join(str(term) for term in targets) if _is_sequence(targets) else ""
        return f"{self.label(entry)} {entry.summary} {entry.search} {joined}".casefold()

    def filter(self, *, remember: bool = True) -> None:
        if remember:
            self.remember_position()
        self.query_text = self.search.value
        if self.outcomes is not None:
            self.entries = list(self.outcomes)
        elif self.mode == "warnings":
            self.entries = list(self.problems)
        elif self.mode == "images":
            self.entries = list(self.art_changes)
        elif self.mode == "changes":
            self.entries = [*self.art_changes, *self.remaining]
            if self.query_text.strip():
                self.entries.extend(self.review.matched)
        else:
            self.entries = [
                *self.problems,
                *self.remaining,
                *self.review.references,
                *self.review.matched,
            ]
        if self.art_changes and self.mode != "changes" and self.outcomes is None:
            self.entries.sort(key=lambda row: self.art_order.get(row, len(self.art_order)))
        self.total = len(self.entries)
        position = 0
        if terms := self.query_text.casefold().split():
            self.entries = [
                e for e in self.entries if all(term in self.searchable(e) for term in terms)
            ]
        elif (previous := self.positions.get(self.mode)) and previous in self.entries:
            position = self.entries.index(previous)
        self.start = position - position % self.SIZE
        self.action_page(0, index=position % self.SIZE)

    def action_page(self, delta: int, *, index: int = 0) -> None:
        if delta and not self.results.has_focus:
            return
        start = self.start + self.SIZE * delta
        if start < 0 or (start and start >= len(self.entries)):
            return
        self.start = start
        visible = self.entries[start : start + self.SIZE]
        options: list[NavigationLabel] = []
        for row in visible:
            status = self.display_status(row)
            mark = (
                self.results.checkbox(marked=(row in self.chosen if row.selectable else None))
                if self.selectable
                else Content("")
            )
            glyph = row_glyph(status)
            color = semantic_color(glyph)
            options.append(
                NavigationLabel(
                    Content.assemble(
                        mark,
                        (icon_slot(glyph), f"not bold {color}"),
                        (f" {plain_text(status):<10}", color),
                    ),
                    Content.assemble(
                        plain_text(row.title) + self.artwork_label(row),
                        (
                            " · "
                            + plain_text(row.summary[:_SUMMARY_WIDTH])
                            + ("…" if len(row.summary) > _SUMMARY_WIDTH else "")
                            if row.summary
                            else "",
                            semantic_color("secondary"),
                        ),
                    ),
                )
            )
        self.results = self.results.set_options(options)
        self.results.highlighted = index if visible else None
        require_scheduled(
            self.results.call_after_refresh(self.results.scroll_to_highlight), "refresh callback"
        )
        hidden = len(self.chosen.difference(self.entries)) if self.chosen else 0
        noun = {"warnings": "warning", "all": self.noun, "changes": "change", "images": "image"}[
            self.mode
        ]
        title = count_text(self.total, noun)
        if len(visible) < len(self.entries):
            page = f"{start + 1:,}-{start + len(visible):,} of {len(self.entries):,}"
            title = (
                f"{page} matches · {title}"
                if self.total != len(self.entries)
                else f"{page} {noun}s"
            )
        elif self.total != len(self.entries):
            title = f"{len(self.entries):,} of {title}"
        if self.selectable:
            title += f" · {len(self.chosen):,} marked"
        self.results.border_title = title
        self.results.display = bool(visible or self.search.value)
        self.results.can_focus = bool(visible)
        self.refresh_actions(hidden)

    def refresh_actions(self, hidden: int) -> None:
        actions: list[Option | None] = []

        def add(key: str, label: str) -> None:
            actions.append(command_option(key, label))

        if self.publication or (not self.remaining and not self.problems):
            add("back", "Back to review" if self.outcomes is not None else "Done")
            if self.can_verify:
                add("verify", "Verify saved changes…")
        else:
            if hidden:
                add("show", f"Show {count_text(hidden, 'hidden mark')}")
            elif self.chosen:
                label = count_text(len(self.chosen), self.noun)
                if self.can_publish:
                    if groups := shared_icons(self.chosen):
                        label = (
                            "Choose shared icon name"
                            if len(groups) == 1
                            else f"Name {len(groups)} shared icons"
                        )
                        add("publish", label + "…")
                    else:
                        add("publish", publish_label(self.chosen) + "…")
                elif self.can_resume:
                    add("resume", f"Compare {label} online…")
                add("save", "Save review")
            if self.selectable:
                capacity = 1 if app_of(self).session.offline else 2
                actions.extend([None] * (capacity - len(actions)))

            if self.art_changes and not self.artwork and self.mode == self.initial_mode:
                add("images", f"Artwork ({len(self.art_changes):,})")
            if self.remaining and self.mode == self.initial_mode:
                if self.problems:
                    add("warnings", f"Warnings ({len(self.problems):,})")
                if self.mode != "all" and (
                    self.problems or self.review.references or self.review.matched
                ):
                    add("all", f"All {self.noun}s")

            if self.selectable:
                rows = self.bulk_rows()
                verb = "Unmark" if rows <= self.chosen else "Mark"
                duplicates = self.artwork and any(count > 1 for count in self.duplicates.values())
                if bulk := self.results.bulk_action(verb, len(rows), skip_duplicates=duplicates):
                    actions.append(bulk)
                if self.legacy_artwork and not app_of(self).session.offline:
                    if self.chosen or self.highlighted_change():
                        scope = "all marks" if self.chosen else "highlighted change"
                        add("artwork", f"{app_of(self).session.artwork_action} · {scope}")
                    else:
                        actions.append(None)
        add("files", "View reports")
        self.bundle_policy = app_of(self).session.artwork_download
        self.batch_actions.offer(actions)
        self.update_keys()

    def highlighted_entry(self) -> Decision | None:
        index = self.results.highlighted
        if index is not None and self.start + index < len(self.entries):
            return self.entries[self.start + index]
        return None

    def highlighted_change(self) -> Decision | None:
        row = self.highlighted_entry()
        return row if row and row.selectable else None

    def on_descendant_focus(self) -> None:
        self.update_keys()

    def _legacy_artwork_active(self) -> bool:
        return self.selectable and not self.chosen and self.legacy_artwork and self.mode == "all"

    def on_option_list_option_highlighted(self, event: Matches.OptionHighlighted) -> None:
        if event.option_list is not self.results:
            self.update_keys()
            return
        if (
            not self._legacy_artwork_active()
            or self.publication
            or app_of(self).session.offline
            or not self.remaining
        ):
            self.update_keys()
            return
        if any(o.id == "artwork" for o in self.batch_actions.options) != bool(
            self.highlighted_change()
        ):
            self.refresh_actions(0)
        self.update_keys()

    def update_keys(self) -> None:
        change = self.highlighted_change()
        row = self.highlighted_entry()
        mark = ""
        if self.selectable and change:
            mark = "Unmark" if change in self.chosen else "Mark"
        detail = "Details"
        if change:
            detail = "Review" if change.uploads else "View diff"
        elif row and self.review.pictures(row):
            detail = "Preview artwork"
        elif row and row.status in {"conflict", "review"} and not self.publication:
            detail = "How to resolve"
        self.results.show_controls(
            self.batch_actions,
            detail=detail,
            mark=mark,
            paged=len(self.entries) > self.SIZE,
        )

    def action_artwork(self) -> None:
        if self.selectable and not app_of(self).write_task:
            # Filters change the visible rows, not the scope of a marked artwork check.
            decisions = [row for row in self.remaining if row in self.chosen]
            if not self.chosen and (row := self.highlighted_change()):
                decisions.append(row)
            build = self.review.report.get("build")
            if decisions and isinstance(build, str):
                app_of(self).check_artwork(decisions, build)

    def on_option_list_option_selected(self, event: Matches.OptionSelected) -> None:
        if app_of(self).write_task:
            return
        if self.batch_actions.accepts(event):
            if event.option_id == "back":
                self.action_back()
            elif event.option_id == "files":
                self.action_files()
            elif event.option_id == "show":
                if not self.reveal_hidden():
                    return
            elif event.option_id in {"warnings", "all", "images"}:
                self.switch(event.option_id)
            elif event.option_id == "toggle":
                self.action_mark_filtered()
            elif event.option_id == "artwork":
                self.action_artwork()
            elif event.option_id == "verify":
                self.confirm_verify()
            elif event.option_id == "resume":
                self.resume_review()
            elif event.option_id in {"save", "publish"}:
                self.start_selection(publish=event.option_id == "publish")
            return
        if not self.results.accepts(event):
            return
        entry = self.entries[self.start + event.option_index]
        if self.reader is not None:
            self.reader.open(
                "Opening review…",
                lambda: self.review.detail(entry),
                lambda detail: app_of(self).push_screen(
                    ReviewDetail(self, entry, detail, row_glyph(self.display_status(entry)))
                ),
                lambda error: app_of(self).push_screen(Readout("Could not read the record", error)),
            )


@final
class Reports(ActionMenu):
    def __init__(self, paths: list[Path]) -> None:
        self.paths = paths
        super().__init__(
            "Reports", [(str(i), path.name, "") for i, path in enumerate(paths)], kind="file"
        )

    @override
    def choose(self, key: str) -> None:
        path = self.paths[int(key)]
        if not path.is_symlink():
            require_scheduled(app_of(self).push_screen(Readout(path.name, path)), "screen change")
