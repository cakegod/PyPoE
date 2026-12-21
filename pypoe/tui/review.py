"""Read the decisions of one local preview. Only load a diff when selected."""

from __future__ import annotations

import asyncio
from collections import Counter
from typing import TYPE_CHECKING, ClassVar, TypedDict, cast, final, override

from textual.widgets import Input, Static

from pypoe.export.catalog import RECHECK_TOPICS, comparisons
from pypoe.support.options import validate_options
from pypoe.tui.appearance import AppearanceScreen
from pypoe.tui.apptypes import TuiApp, app_of
from pypoe.tui.calls import focus_widget, require_scheduled
from pypoe.tui.comparison_cache import fresh_request
from pypoe.tui.controls import MarkableMatches, ReviewActions
from pypoe.tui.feedback import KeyBar, RowActions
from pypoe.tui.preview import literal
from pypoe.tui.readout import Readout, plain_text
from pypoe.tui.review_actions import ReviewActionsMixin
from pypoe.tui.review_browse import ReviewBrowseMixin
from pypoe.tui.review_controls import ReviewControlsMixin
from pypoe.tui.review_detail import ReviewDetail
from pypoe.tui.review_marking import ReviewSelectionMixin
from pypoe.tui.review_presentation import (
    ROW_GLYPHS,
    count_text,
    publication_summary,
    publish_label,
    review_noun,
    row_glyph,
    strings_value,
)
from pypoe.tui.review_reports import Reports
from pypoe.tui.review_selection import SelectionReader
from pypoe.tui.review_status import ReviewStatusMixin
from pypoe.wiki.contract import ReleasePreview, release_verify
from pypoe.wiki.release.review import Decision, Review, SavedSelection
from pypoe.wiki.release.shared_icons import shared_icons
from pypoe.wiki.sites import SITES

if TYPE_CHECKING:
    from textual.app import ComposeResult
    from textual.binding import BindingType

    from pypoe.tui.controls import Matches

__all__ = [
    "_ROW_GLYPHS",
    "Reports",
    "ReviewScreen",
    "SelectionReader",
    "count_text",
    "publication_summary",
    "publish_label",
    "review_noun",
    "row_glyph",
]

_ROW_GLYPHS = ROW_GLYPHS


class _ReviewScreenOptions(TypedDict, total=False):
    preview: ReleasePreview | None
    cached_age: int | None
    history: bool
    saved: SavedSelection | None
    marked: set[Decision] | None
    outcomes: list[Decision] | None


@final
class ReviewScreen(
    ReviewSelectionMixin,
    ReviewBrowseMixin,
    ReviewActionsMixin,
    ReviewStatusMixin,
    ReviewControlsMixin,
    AppearanceScreen[None],
):
    chosen: set[Decision]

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

    @staticmethod
    def _validate_review(request: ReleasePreview, review: Review, error: str) -> None:
        if bool(review.report) and not SITES[request.game].owns_report(review.report):
            raise ValueError("This comparison belongs to a different wiki.")
        if bool(review.report.get("reader_login_failed")):
            raise ValueError("Sign-in failed. Check Settings → Wiki account. No pages edited.")
        if request.topic == "artwork" and not review.completed:
            raise ValueError(error or " ".join(review.errors) or "Artwork check interrupted.")

    @staticmethod
    def _marked_changes(
        reviewed: tuple[Decision, ...] | None, returncode: int, review: Review
    ) -> set[Decision] | None:
        if reviewed is None or bool(returncode) or not review.completed:
            return None
        expected = {(row.topic, row.title) for row in reviewed}
        if any((row.topic, row.title) not in expected for row in review.changes):
            raise ValueError("Recheck returned unexpected pages. Open the comparison again.")
        return set(review.changes)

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
        if bool(key):
            if refresh:
                _ = cache.entries.pop(key, None)
            elif bool(hit := await asyncio.to_thread(cache.find, key)):
                return cls(hit.review, hit.code, preview=hit.request, cached_age=hit.age)
        result = await app.run_wiki_task(request.argv)
        error = literal(result.stderr)
        if not request.directory.is_dir():
            raise ValueError(error or "No report was saved. Check the reports folder.")
        review = await asyncio.to_thread(Review.read, request.directory)
        self_validate = cls._validate_review
        self_validate(request, review, error)
        marked = cls._marked_changes(reviewed, result.returncode, review)
        if bool(key):
            await asyncio.to_thread(cache.remember, key, request, review, result.returncode)
        return cls(review, result.returncode, error, preview=request, marked=marked)

    def _init_artwork(self, review: Review, *, history: bool) -> None:
        self.duplicates: Counter[str] = (
            Counter(f.sha256 for d in review.changes for f in d.uploads)
            if self.artwork
            else Counter()
        )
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

    def _selectable(self, preview: ReleasePreview | None, exit_code: int, *, history: bool) -> bool:
        review = self.review
        topic = (
            review.changes[0].topic
            if bool(history and review.changes)
            else comparisons(preview.game).get(preview.topic)
            if bool(preview)
            else None
        )
        return bool(
            (preview or history)
            and not bool(exit_code)
            and review.completed
            and (
                not bool(preview)
                or (
                    review.directory == preview.directory
                    and SITES[preview.game].owns_report(review.report)
                )
            )
            and review.report.get("mode") == "preview"
            and isinstance(review.report.get("build"), str)
            and (not bool(preview) or review.report.get("build") == preview.patch)
            and review.report.get("topics") == [topic]
            and all(entry.topic == topic and entry.selectable for entry in review.changes)
            and review.changes
        )

    def __init__(self, review: Review, exit_code: int, error: str = "", **options: object) -> None:
        validate_options("ReviewScreen", options, _ReviewScreenOptions)
        values = dict(options)
        preview = cast("ReleasePreview | None", values.get("preview"))
        cached_age = cast("int | None", values.get("cached_age"))
        history = cast("bool", values.get("history", False))
        saved = cast("SavedSelection | None", values.get("saved"))
        marked = cast("set[Decision] | None", values.get("marked"))
        outcomes = cast("list[Decision] | None", values.get("outcomes"))
        super().__init__()
        self.review = review
        self.cached_age = cached_age
        self.refreshing = False
        self.artwork = review.report.get("topics") == ["artwork"]
        self.noun = review_noun(strings_value(review.report.get("topics", ())))
        self.exit_code = exit_code
        self.error = error
        self.outcomes = outcomes
        self.run_mode = review.report.get("mode")
        self.publication = outcomes is not None or self.run_mode in {"publish", "verify"}
        self.verifying = False
        self.uncertain: set[tuple[str, str]] = set()
        self.mode = (
            "all"
            if (self.publication or bool(exit_code) or not bool(review.changes))
            else "changes"
        )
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
        self._init_artwork(review, history=history)
        self.return_to_articles = False
        self.history = history
        self.saved = saved
        self.original_marks = frozenset(marked or ())
        self.entries: list[Decision] = []
        self.bulk_rows: set[Decision] = set()
        self.search_index: list[tuple[Decision, str]] = []
        self.positions: dict[str, Decision] = {}
        self.query_text = ""
        self.start = 0
        self.preview = preview
        self.chosen = marked or set()
        self.selectable = self._selectable(preview, exit_code, history=history)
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
        yield self.compose_header(report)
        info, level = self.status_summary()
        info = self.retired_note(info, report)
        info = self.artwork_info(info, report)
        info = self.location_notes(info, report)
        self.status.update(info.lstrip())
        self.status = self.status.set_classes(level)
        self.status.display = bool(info)
        yield self.status
        if bool(issue := self.issue_text()):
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
        if not bool(self.entries):
            self.batch_actions = self.batch_actions.focus()

    @override
    def resumed(self, *, appearance_changed: bool) -> None:
        if appearance_changed:
            self.action_page(0, index=self.results.highlighted or 0)
        elif self.bundle_policy != app_of(self).session.artwork_download:
            self.refresh_actions(len(self.chosen.difference(self.entries)))
        if self.return_to_articles:
            self.return_to_articles = False
            focus_widget(self.results if bool(self.entries) else self.batch_actions)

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
        if bool(self.search.value):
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

    @property
    def can_verify(self) -> bool:
        session = app_of(self).session
        return (
            self.run_mode == "publish"
            and not session.offline
            and session.source.site.owns_report(self.review.report)
            and isinstance(self.review.report.get("reviewed"), dict)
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
        if not bool(report):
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

    def _current_artwork_label(self, entry: Decision) -> str:
        rows = self.review.artwork_for(entry)
        states = {row["status"] for row in rows}
        if "pixel_mismatch" in states:
            return " · Artwork differs · Enter to compare"
        if "different" in states:
            return " · Check artwork · Enter to preview"
        if bool(states) and states <= {"identical", "pixel_match"}:
            return " · Artwork matches"
        return " · Artwork unchecked"

    def artwork_label(self, entry: Decision) -> str:
        if bool(entry.outcome):
            return ""
        if self.artwork:
            return " · Same PNG, choose one name" if self.duplicate(entry) else ""
        if entry.status == "current" and not self.publication:
            return self._current_artwork_label(entry)
        shared = sum(file.sha256 in self.shared for file in entry.uploads)
        other = len(entry.uploads) - shared
        label = " · Shared icon" if shared else ""
        if bool(entry.reuse_icon):
            label += f" · Link {entry.reuse_icon.name}"
        if bool(other):
            label += f" · {count_text(other, 'PNG')} to upload"
        if bool(entry.artwork_notes):
            label += " · Artwork needs review"
        return label

    def _handle_batch_action(self, option_id: str) -> None:
        if option_id == "back":
            self.action_back()
        elif option_id == "files":
            self.action_files()
        elif option_id == "show":
            _ = self.reveal_hidden()
        elif option_id in {"warnings", "all", "images"}:
            self.switch(option_id)
        elif option_id == "toggle":
            self.action_mark_filtered()
        elif option_id == "artwork":
            self.action_artwork()
        elif option_id == "verify":
            self.confirm_verify()
        elif option_id == "resume":
            self.resume_review()
        elif option_id in {"save", "publish"}:
            self.start_selection(publish=option_id == "publish")

    def _open_selected_result(self, option_index: int) -> None:
        entry = self.entries[self.start + option_index]
        if self.reader is not None:
            self.reader.open(
                "Opening review…",
                lambda: self.review.detail(entry),
                lambda detail: app_of(self).push_screen(
                    ReviewDetail(self, entry, detail, row_glyph(self.display_status(entry)))
                ),
                lambda error: app_of(self).push_screen(Readout("Could not read the record", error)),
            )

    def on_option_list_option_selected(self, event: Matches.OptionSelected) -> None:
        if bool(app_of(self).write_task):
            return
        if self.batch_actions.accepts(event):
            self._handle_batch_action(event.option_id or "")
            return
        if not self.results.accepts(event):
            return
        self._open_selected_result(event.option_index)
