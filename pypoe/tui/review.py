"""Read the decisions of one local preview. Only load a diff when selected."""

from __future__ import annotations

import asyncio
from collections import Counter
from functools import partial
from typing import TYPE_CHECKING, ClassVar, TypedDict, TypeGuard, TypeVar, cast, final

from textual.content import Content
from textual.widgets import Input, Static
from typing_extensions import override

from pypoe.export.catalog import LUA_TOPICS, RECHECK_TOPICS, comparisons
from pypoe.support.options import validate_options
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


class _ReviewScreenOptions(TypedDict, total=False):
    preview: ReleasePreview | None
    cached_age: int | None
    history: bool
    saved: SavedSelection | None
    marked: set[Decision] | None
    outcomes: list[Decision] | None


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


class _ReviewSelectionMixin:
    """Cohesive screen behavior extracted from ReviewScreen."""

    def apply_publication(self, batch: list[Decision], results: list[Decision]) -> None:
        owner = cast("ReviewScreen", cast("object", self))
        owner.uncertain.update(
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
        owner.chosen -= verified
        owner.original_marks -= verified
        if verified:
            owner.saved = None
        owner.remaining = [row for row in owner.remaining if row not in verified]
        owner.shared = shared_icons(owner.remaining)
        owner.return_to_articles = True
        if not owner.remaining:
            owner.initial_mode = owner.mode = "all"
            owner.search.display = False
            owner.search.value = ""
        owner.filter()
        summary, level = publication_summary(results)
        owner.status.display = True
        owner.status.show(f"{summary} · {len(owner.remaining):,} left", level)

    def on_key(self, event: events.Key) -> None:
        owner = cast("ReviewScreen", cast("object", self))
        owner.results.navigate(event, owner.batch_actions)

    def action_browse(self) -> None:
        owner = cast("ReviewScreen", cast("object", self))
        if owner.search.value != owner.query_text:
            owner.filter()
        if owner.entries:
            owner.results = owner.results.focus()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        owner = cast("ReviewScreen", cast("object", self))
        stop_event(event)
        if event.value == owner.search.value:
            owner.action_browse()
            if owner.entries:
                owner.results.action_select()

    def on_input_changed(self, event: Input.Changed) -> None:
        owner = cast("ReviewScreen", cast("object", self))
        if event.value == owner.search.value and event.value != owner.query_text:
            owner.filter()

    def action_back(self) -> None:
        owner = cast("ReviewScreen", cast("object", self))
        task = app_of(owner).write_task
        if task:
            if owner.verifying or owner.refreshing:
                from pypoe.tui.runner import stop_progress

                stop_progress(task)
            return
        if owner.search.display:
            owner.search.value = ""
            owner.search.display = False
            owner.filter()
            owner.action_browse()
        elif owner.mode != owner.initial_mode:
            owner.switch(owner.initial_mode)
        elif owner.unsaved_marks:
            DiscardMarks.leave(owner, owner.unsaved_marks)
        else:
            require_scheduled(owner.dismiss(), "screen dismissal")

    def action_compare_again(self) -> None:
        owner = cast("ReviewScreen", cast("object", self))
        if app_of(owner).write_task or not owner.preview or owner.cached_age is None:
            return
        if owner.chosen or owner.unsaved_marks:
            owner.status.show("Save or clear the marked changes before refreshing.", "warning")
            return
        if owner.preview.game != app_of(owner).session.source.game or (
            owner.preview.live
            and (
                app_of(owner).session.offline
                or ("--login-reader" in owner.preview.argv) != bool(app_of(owner).session.reader)
            )
        ):
            owner.status.show("Wiki settings changed. Start a new comparison.", "warning")
            return
        owner.refreshing = True
        owner.keys.update("Esc Stop")
        app_of(owner).write_task = asyncio.create_task(owner.compare_again(owner.preview))

    def action_files(self) -> None:
        owner = cast("ReviewScreen", cast("object", self))
        directory = owner.review.directory
        paths = [p for p in sorted(directory.glob("*")) if not p.is_symlink() and p.is_file()]
        modules = directory / "modules"
        if not modules.is_symlink():
            paths.extend(
                p for p in sorted(modules.glob("*.lua")) if not p.is_symlink() and p.is_file()
            )
        if not paths:
            owner.status.display = True
            owner.status.show("No report files found in this review.", "warning")
            return
        owner.return_to_articles = True
        if len(paths) == 1:
            require_scheduled(
                app_of(owner).push_screen(Readout(paths[0].name, paths[0])), "screen change"
            )
        else:
            require_scheduled(app_of(owner).push_screen(Reports(paths)), "screen change")

    def action_mark(self) -> None:
        owner = cast("ReviewScreen", cast("object", self))
        index = owner.results.highlighted
        if (
            not owner.selectable
            or not owner.results.has_focus
            or index is None
            or app_of(owner).write_task
            or not owner.results.reveal_highlight()
        ):
            return
        entry = owner.entries[owner.start + index]
        if entry.selectable:
            if owner.artwork and entry not in owner.chosen:
                owner.chosen = {
                    row for row in owner.chosen if row.uploads[0].sha256 != entry.uploads[0].sha256
                }
            owner.chosen.symmetric_difference_update([entry])
            owner.redraw_selection()

    def bulk_rows(self) -> set[Decision]:
        owner = cast("ReviewScreen", cast("object", self))
        return {row for row in owner.entries if row.selectable and not owner.duplicate(row)}

    def duplicate(self, row: Decision) -> bool:
        owner = cast("ReviewScreen", cast("object", self))
        return bool(
            owner.artwork and row.uploads and owner.duplicates.get(row.uploads[0].sha256, 0) > 1
        )

    def action_mark_filtered(self) -> None:
        owner = cast("ReviewScreen", cast("object", self))
        if not owner.selectable or app_of(owner).write_task:
            return
        rows = owner.bulk_rows()
        if rows <= owner.chosen:
            owner.chosen -= rows
        else:
            owner.chosen |= rows
        owner.redraw_selection()

    def redraw_selection(self) -> None:
        owner = cast("ReviewScreen", cast("object", self))
        owner.action_page(0, index=owner.results.highlighted or 0)

    def reveal_hidden(self) -> bool:
        owner = cast("ReviewScreen", cast("object", self))
        if hidden := owner.chosen.difference(owner.entries):
            owner.switch("changes", next(row for row in owner.remaining if row in hidden))
            return True
        return False


class _ReviewActionsMixin:
    """Cohesive screen behavior extracted from ReviewScreen."""

    def resume_review(self) -> None:
        owner = cast("ReviewScreen", cast("object", self))
        if (
            owner.can_resume
            and owner.chosen
            and not app_of(owner).write_task
            and not owner.reveal_hidden()
        ):
            source = app_of(owner).session.source
            if not source.site.owns_report(owner.review.report):
                owner.status.display = True
                owner.status.show(
                    "Select the matching game in Game data before comparing.", "error"
                )
                return
            rows = tuple(row for row in owner.remaining if row in owner.chosen)
            saved = owner.saved if owner.chosen == set(owner.original_marks) else None
            choices = comparisons(source.game)
            topic = owner.review.report.get("scope") or next(
                (k for k, v in choices.items() if v == rows[0].topic), None
            )
            if not isinstance(topic, str) or choices.get(topic) != rows[0].topic:
                owner.status.display = True
                owner.status.show("This saved topic is unavailable for the selected game.", "error")
                return
            app_of(owner).recheck(owner.review, topic, rows, saved)

    def confirm_verify(self) -> None:
        owner = cast("ReviewScreen", cast("object", self))
        if not owner.can_verify:
            return
        session = app_of(owner).session
        reader = session.reader

        def start(confirmed: CallbackFlag | None) -> None:
            if not confirmed or app_of(owner).write_task:
                return
            if not owner.can_verify or session.reader is not reader:
                owner.status.show("Wiki settings changed. Confirm again.", "error")
                return
            owner.verifying = True
            owner.keys.update("Esc Stop")
            app_of(owner).write_task = asyncio.create_task(
                owner.verify(login_reader=reader is not None)
            )

        require_scheduled(
            app_of(owner).push_screen(
                Confirm(
                    "Verify saved changes?",
                    f"{session.source.site.domain} · {reader.user if reader else 'Anonymous'}\nBuild {owner.review.report['build']} · {owner.review.directory.name}\nCheck attempted writes for this approval online. No wiki edits or uploads.",
                    "Verify online",
                ),
                start,
            ),
            "screen change",
        )

    def start_selection(self, *, publish: bool) -> None:
        owner = cast("ReviewScreen", cast("object", self))
        if not owner.selectable or app_of(owner).write_task or owner.reveal_hidden():
            return
        if not owner.chosen:
            app_of(owner).notify("Mark a change with Space first.")
            return
        if publish and owner.can_publish and owner.preview:
            app_of(owner).confirm_changes(
                owner, owner.preview, [r for r in owner.remaining if r in owner.chosen]
            )
        else:
            app_of(owner).write_task = asyncio.create_task(owner.save_selection())

    def save_or_reuse(self, chosen: frozenset[Decision]) -> SavedSelection:
        owner = cast("ReviewScreen", cast("object", self))
        if (
            owner.saved
            and chosen == owner.original_marks
            and owner.saved.matches(owner.review, chosen)
        ):
            return owner.saved
        return owner.review.save_selection(chosen)

    def remember_position(self) -> None:
        owner = cast("ReviewScreen", cast("object", self))
        index = owner.results.highlighted
        if not owner.query_text and index is not None:
            owner.positions[owner.mode] = owner.entries[owner.start + index]

    def switch(self, mode: str, target: Decision | None = None) -> None:
        owner = cast("ReviewScreen", cast("object", self))
        owner.remember_position()
        owner.mode = mode
        if target is not None:
            owner.positions[mode] = target
        owner.search.value = ""
        owner.search.display = False
        owner.filter(remember=False)
        owner.results = owner.results.focus()

    def display_status(self, entry: Decision) -> str:
        owner = cast("ReviewScreen", cast("object", self))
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
            and not owner.publication
        ):
            return "Text OK"
        if entry.topic == "items" and entry.summary.startswith("No matching QuestItems.dat64"):
            return "Quest data"
        return (
            entry.status.replace("_", " ").capitalize()
            if not (owner.artwork and entry.status == "Artwork")
            else "Missing"
        )

    def label(self, entry: Decision) -> str:
        owner = cast("ReviewScreen", cast("object", self))
        return f"{owner.display_status(entry):<10} {entry.title}{owner.artwork_label(entry)}"

    def searchable(self, entry: Decision) -> str:
        owner = cast("ReviewScreen", cast("object", self))
        images = owner.review.images.get(entry.title)
        targets: object = []
        if isinstance(images, dict):
            targets = images.get("targets", images.get("owners", []))
        joined = " ".join(str(term) for term in targets) if _is_sequence(targets) else ""
        return f"{owner.label(entry)} {entry.summary} {entry.search} {joined}".casefold()

    def filter(self, *, remember: bool = True) -> None:
        owner = cast("ReviewScreen", cast("object", self))
        if remember:
            owner.remember_position()
        owner.query_text = owner.search.value
        if owner.outcomes is not None:
            owner.entries = list(owner.outcomes)
        elif owner.mode == "warnings":
            owner.entries = list(owner.problems)
        elif owner.mode == "images":
            owner.entries = list(owner.art_changes)
        elif owner.mode == "changes":
            owner.entries = [*owner.art_changes, *owner.remaining]
            if owner.query_text.strip():
                owner.entries.extend(owner.review.matched)
        else:
            owner.entries = [
                *owner.problems,
                *owner.remaining,
                *owner.review.references,
                *owner.review.matched,
            ]
        if owner.art_changes and owner.mode != "changes" and owner.outcomes is None:
            owner.entries.sort(key=lambda row: owner.art_order.get(row, len(owner.art_order)))
        owner.total = len(owner.entries)
        position = 0
        if terms := owner.query_text.casefold().split():
            owner.entries = [
                e for e in owner.entries if all(term in owner.searchable(e) for term in terms)
            ]
        elif (previous := owner.positions.get(owner.mode)) and previous in owner.entries:
            position = owner.entries.index(previous)
        owner.start = position - position % owner.SIZE
        owner.action_page(0, index=position % owner.SIZE)

    def action_page(self, delta: int, *, index: int = 0) -> None:
        owner = cast("ReviewScreen", cast("object", self))
        if delta and not owner.results.has_focus:
            return
        start = owner.start + owner.SIZE * delta
        if start < 0 or (start and start >= len(owner.entries)):
            return
        owner.start = start
        visible = owner.entries[start : start + owner.SIZE]
        options: list[NavigationLabel] = []
        for row in visible:
            status = owner.display_status(row)
            mark = (
                owner.results.checkbox(marked=(row in owner.chosen if row.selectable else None))
                if owner.selectable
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
                        plain_text(row.title) + owner.artwork_label(row),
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
        owner.results = owner.results.set_options(options)
        owner.results.highlighted = index if visible else None
        require_scheduled(
            owner.results.call_after_refresh(owner.results.scroll_to_highlight), "refresh callback"
        )
        hidden = len(owner.chosen.difference(owner.entries)) if owner.chosen else 0
        noun = {"warnings": "warning", "all": owner.noun, "changes": "change", "images": "image"}[
            owner.mode
        ]
        title = count_text(owner.total, noun)
        if len(visible) < len(owner.entries):
            page = f"{start + 1:,}-{start + len(visible):,} of {len(owner.entries):,}"
            title = (
                f"{page} matches · {title}"
                if owner.total != len(owner.entries)
                else f"{page} {noun}s"
            )
        elif owner.total != len(owner.entries):
            title = f"{len(owner.entries):,} of {title}"
        if owner.selectable:
            title += f" · {len(owner.chosen):,} marked"
        owner.results.border_title = title
        owner.results.display = bool(visible or owner.search.value)
        owner.results.can_focus = bool(visible)
        owner.refresh_actions(hidden)

    def highlighted_entry(self) -> Decision | None:
        owner = cast("ReviewScreen", cast("object", self))
        index = owner.results.highlighted
        if index is not None and owner.start + index < len(owner.entries):
            return owner.entries[owner.start + index]
        return None

    def highlighted_change(self) -> Decision | None:
        owner = cast("ReviewScreen", cast("object", self))
        row = owner.highlighted_entry()
        return row if row and row.selectable else None


@final
class ReviewScreen(_ReviewSelectionMixin, _ReviewActionsMixin, AppearanceScreen[None]):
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

    @staticmethod
    def _validate_review(request: ReleasePreview, review: Review, error: str) -> None:
        if review.report and not SITES[request.game].owns_report(review.report):
            raise ValueError("This comparison belongs to a different wiki.")
        if review.report.get("reader_login_failed"):
            raise ValueError("Sign-in failed. Check Settings → Wiki account. No pages edited.")
        if request.topic == "artwork" and not review.completed:
            raise ValueError(error or " ".join(review.errors) or "Artwork check interrupted.")

    @staticmethod
    def _marked_changes(
        reviewed: tuple[Decision, ...] | None, returncode: int, review: Review
    ) -> set[Decision] | None:
        if reviewed is None or returncode or not review.completed:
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
        if key:
            if refresh:
                _ = cache.entries.pop(key, None)
            elif hit := await asyncio.to_thread(cache.find, key):
                return cls(hit.review, hit.code, preview=hit.request, cached_age=hit.age)
        result = await app.run_wiki_task(request.argv)
        error = literal(result.stderr)
        if not request.directory.is_dir():
            raise ValueError(error or "No report was saved. Check the reports folder.")
        review = await asyncio.to_thread(Review.read, request.directory)
        self_validate = cls._validate_review
        self_validate(request, review, error)
        marked = cls._marked_changes(reviewed, result.returncode, review)
        if key:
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
            if history and review.changes
            else comparisons(preview.game).get(preview.topic)
            if preview
            else None
        )
        return bool(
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
        self.noun = review_noun(_strings(review.report.get("topics", ())))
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
        self._init_artwork(review, history=history)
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

    def _compose_header(self, report: dict[str, object]) -> HeaderLine:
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
        return self.header

    def _publication_status(self) -> tuple[str, str]:
        count = len(self.review.references)
        if not self.review.completed or self.exit_code:
            return "Incomplete · Check the recorded results", "error"
        if self.problems or any(r.status == "deferred" for r in self.review.references):
            return "Some results need review", "warning"
        if not count:
            return "No saved revisions or files were recorded.", "info"
        if self.run_mode == "verify":
            return f"Verified {count_text(count, 'write')}", "success"
        return count_text(count, "recorded result"), "info"

    def _comparison_incomplete(self) -> bool:
        return not self.review.completed or (
            bool(self.exit_code)
            and (
                self.exit_code != 1
                or not any(r.status == "conflict" for r in self.problems)
                or any(r.status in {"blocked", "error", "pending"} for r in self.problems)
            )
        )

    def _conflict_status(self) -> tuple[str, str]:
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
        return info, "warning"

    def _current_status(self) -> tuple[str, str]:
        report = self.review.report
        counts = report.get("counts")
        current = 0
        if _is_object_dict(counts):
            current = sum(
                _int_value(c.get("current")) for c in counts.values() if _is_object_dict(c)
            )
        if current == 1:
            info = f"1 {self.noun} is up to date."
        elif current:
            info = f"All {current:,} {self.noun}s are up to date."
        else:
            info = "No changes needed."
        return info, "success"

    def _status_summary(self) -> tuple[str, str]:
        if self.outcomes is not None:
            result = publication_summary(self.outcomes)
        elif self.publication:
            result = self._publication_status()
        elif self._comparison_incomplete():
            result = ("Comparison incomplete · Check the errors", "error")
        elif any(r.status in {"conflict", "review"} for r in self.problems) and not self.artwork:
            result = self._conflict_status()
        elif self.artwork and self.problems:
            result = (
                f"{count_text(len(self.problems), self.noun)} · Check the artwork",
                "warning",
            )
        elif self.artwork and self.review.references and not self.remaining and not self.problems:
            info = (
                "Local files · Enter to view a PNG."
                if self.history
                else "All files are present. Enter to inspect a PNG."
            )
            result = (info, "info")
        elif not self.remaining and not self.problems:
            result = self._current_status()
        else:
            result = ("", "info")
        return result

    @staticmethod
    def _retired_note(info: str, report: dict[str, object]) -> str:
        counts_value = report.get("counts")
        retired = 0
        if _is_object_dict(counts_value) and _is_object_dict(items := counts_value.get("items")):
            retired = _int_value(items.get("historical"))
        if retired and not info:
            return info + (
                f"\n{retired:,} historical base items matched the client and their removal history."
            )
        return info

    def _artwork_info(self, info: str, report: dict[str, object]) -> str:
        art = report.get("artwork")
        if self.publication or not _is_object_dict(art):
            return info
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
            return f"Artwork · {details}" + (f"\n{info}" if info else "")
        if not self.artwork and "checked" in art:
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
        return info

    def _location_notes(self, info: str, report: dict[str, object]) -> str:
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
        return info

    def _issue_text(self) -> str:
        if self.outcomes and self.error and self.review.errors:
            return self.error
        if self.review.errors:
            return self.review.errors[0]
        if self.error and self.exit_code and not self.problems:
            return self.error
        if self.outcomes and self.outcomes[0].status not in VERIFIED_STATUSES:
            return self.outcomes[0].outcome.split("\n", 1)[0]
        return ""

    @override
    def compose(self) -> ComposeResult:
        report = self.review.report
        yield self._compose_header(report)
        info, level = self._status_summary()
        info = self._retired_note(info, report)
        info = self._artwork_info(info, report)
        info = self._location_notes(info, report)
        self.status.update(info.lstrip())
        self.status = self.status.set_classes(level)
        self.status.display = bool(info)
        yield self.status
        if issue := self._issue_text():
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

    def _add_done_actions(self, actions: list[Option | None]) -> None:
        actions.append(
            command_option("back", "Back to review" if self.outcomes is not None else "Done")
        )
        if self.can_verify:
            actions.append(command_option("verify", "Verify saved changes…"))

    def _add_chosen_actions(self, actions: list[Option | None], hidden: int) -> None:
        if hidden:
            actions.append(command_option("show", f"Show {count_text(hidden, 'hidden mark')}"))
            return
        if not self.chosen:
            return
        label = count_text(len(self.chosen), self.noun)
        if self.can_publish:
            if groups := shared_icons(self.chosen):
                label = (
                    "Choose shared icon name"
                    if len(groups) == 1
                    else f"Name {len(groups)} shared icons"
                )
                actions.append(command_option("publish", label + "…"))
            else:
                actions.append(command_option("publish", publish_label(self.chosen) + "…"))
        elif self.can_resume:
            actions.append(command_option("resume", f"Compare {label} online…"))
        actions.append(command_option("save", "Save review"))

    def _add_filter_actions(self, actions: list[Option | None]) -> None:
        if self.selectable:
            capacity = 1 if app_of(self).session.offline else 2
            actions.extend([None] * (capacity - len(actions)))
        if self.art_changes and not self.artwork and self.mode == self.initial_mode:
            actions.append(command_option("images", f"Artwork ({len(self.art_changes):,})"))
        if self.remaining and self.mode == self.initial_mode:
            if self.problems:
                actions.append(command_option("warnings", f"Warnings ({len(self.problems):,})"))
            if self.mode != "all" and (
                self.problems or self.review.references or self.review.matched
            ):
                actions.append(command_option("all", f"All {self.noun}s"))

    def _add_bulk_actions(self, actions: list[Option | None]) -> None:
        if not self.selectable:
            return
        rows = self.bulk_rows()
        verb = "Unmark" if rows <= self.chosen else "Mark"
        duplicates = self.artwork and any(count > 1 for count in self.duplicates.values())
        if bulk := self.results.bulk_action(verb, len(rows), skip_duplicates=duplicates):
            actions.append(bulk)
        if self.legacy_artwork and not app_of(self).session.offline:
            if self.chosen or self.highlighted_change():
                scope = "all marks" if self.chosen else "highlighted change"
                actions.append(
                    command_option("artwork", f"{app_of(self).session.artwork_action} · {scope}")
                )
            else:
                actions.append(None)

    def refresh_actions(self, hidden: int) -> None:
        actions: list[Option | None] = []
        if self.publication or (not self.remaining and not self.problems):
            self._add_done_actions(actions)
        else:
            self._add_chosen_actions(actions, hidden)
            self._add_filter_actions(actions)
            self._add_bulk_actions(actions)
        actions.append(command_option("files", "View reports"))
        self.bundle_policy = app_of(self).session.artwork_download
        self.batch_actions.offer(actions)
        self.update_keys()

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
        if app_of(self).write_task:
            return
        if self.batch_actions.accepts(event):
            self._handle_batch_action(event.option_id or "")
            return
        if not self.results.accepts(event):
            return
        self._open_selected_result(event.option_index)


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
