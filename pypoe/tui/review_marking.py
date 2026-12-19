"""Marking and keyboard behavior for one review screen."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, cast

from pypoe.tui.calls import require_scheduled, stop_event
from pypoe.tui.controls import DiscardMarks
from pypoe.tui.readout import Readout
from pypoe.tui.review_host import screen_host
from pypoe.tui.review_presentation import publication_summary
from pypoe.tui.review_reports import Reports
from pypoe.wiki.release.review import VERIFIED_STATUSES, PublicationStatus
from pypoe.wiki.release.shared_icons import shared_icons

if TYPE_CHECKING:
    from textual import events
    from textual.widgets import Input

    from pypoe.tui.review_host import ReviewHost
    from pypoe.wiki.release.review import Decision


class ReviewSelectionMixin:
    """Cohesive screen behavior extracted from ReviewScreen."""

    def apply_publication(self, batch: list[Decision], results: list[Decision]) -> None:
        owner = cast("ReviewHost", cast("object", self))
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
        owner = cast("ReviewHost", cast("object", self))
        owner.results.navigate(event, owner.batch_actions)

    def action_browse(self) -> None:
        owner = cast("ReviewHost", cast("object", self))
        if owner.search.value != owner.query_text:
            owner.filter()
        if owner.entries:
            owner.results = owner.results.focus()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        owner = cast("ReviewHost", cast("object", self))
        stop_event(event)
        if event.value == owner.search.value:
            owner.action_browse()
            if owner.entries:
                owner.results.action_select()

    def on_input_changed(self, event: Input.Changed) -> None:
        owner = cast("ReviewHost", cast("object", self))
        if event.value == owner.search.value and event.value != owner.query_text:
            owner.filter()

    def action_back(self) -> None:
        owner = cast("ReviewHost", cast("object", self))
        task = owner.app.write_task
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
            DiscardMarks.leave(screen_host(owner), owner.unsaved_marks)
        else:
            require_scheduled(screen_host(owner).dismiss(), "screen dismissal")

    def action_compare_again(self) -> None:
        owner = cast("ReviewHost", cast("object", self))
        if owner.app.write_task or not owner.preview or owner.cached_age is None:
            return
        if owner.chosen or owner.unsaved_marks:
            owner.status.show("Save or clear the marked changes before refreshing.", "warning")
            return
        if owner.preview.game != owner.app.session.source.game or (
            owner.preview.live
            and (
                owner.app.session.offline
                or ("--login-reader" in owner.preview.argv) != bool(owner.app.session.reader)
            )
        ):
            owner.status.show("Wiki settings changed. Start a new comparison.", "warning")
            return
        owner.refreshing = True
        owner.keys.update("Esc Stop")
        owner.app.write_task = asyncio.create_task(owner.compare_again(owner.preview))

    def action_files(self) -> None:
        owner = cast("ReviewHost", cast("object", self))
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
                owner.app.push_screen(Readout(paths[0].name, paths[0])), "screen change"
            )
        else:
            require_scheduled(owner.app.push_screen(Reports(paths)), "screen change")

    def action_mark(self) -> None:
        owner = cast("ReviewHost", cast("object", self))
        index = owner.results.highlighted
        if (
            not owner.selectable
            or not owner.results.has_focus
            or index is None
            or owner.app.write_task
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
        owner = cast("ReviewHost", cast("object", self))
        return {row for row in owner.entries if row.selectable and not owner.duplicate(row)}

    def duplicate(self, row: Decision) -> bool:
        owner = cast("ReviewHost", cast("object", self))
        return bool(
            owner.artwork and row.uploads and owner.duplicates.get(row.uploads[0].sha256, 0) > 1
        )

    def action_mark_filtered(self) -> None:
        owner = cast("ReviewHost", cast("object", self))
        if not owner.selectable or owner.app.write_task:
            return
        rows = owner.bulk_rows()
        if rows <= owner.chosen:
            owner.chosen -= rows
        else:
            owner.chosen |= rows
        owner.redraw_selection()

    def redraw_selection(self) -> None:
        owner = cast("ReviewHost", cast("object", self))
        owner.action_page(0, index=owner.results.highlighted or 0)

    def reveal_hidden(self) -> bool:
        owner = cast("ReviewHost", cast("object", self))
        if hidden := owner.chosen.difference(owner.entries):
            owner.switch("changes", next(row for row in owner.remaining if row in hidden))
            return True
        return False
