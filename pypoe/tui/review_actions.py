"""Publication, verification and saved-selection actions for a review."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, cast

from pypoe.export.catalog import comparisons
from pypoe.tui.calls import require_scheduled
from pypoe.tui.controls import Confirm

if TYPE_CHECKING:
    from pypoe.tui.apptypes import CallbackFlag
    from pypoe.tui.review_host import ReviewHost
    from pypoe.wiki.release.review import Decision, SavedSelection


class ReviewActionsMixin:
    """Cohesive screen behavior extracted from ReviewScreen."""

    def resume_review(self) -> None:
        owner = cast("ReviewHost", cast("object", self))
        if (
            owner.can_resume
            and owner.chosen
            and not owner.app.write_task
            and not owner.reveal_hidden()
        ):
            source = owner.app.session.source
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
            owner.app.recheck(owner.review, topic, rows, saved)

    def confirm_verify(self) -> None:
        owner = cast("ReviewHost", cast("object", self))
        if not owner.can_verify:
            return
        session = owner.app.session
        reader = session.reader

        def start(confirmed: CallbackFlag | None) -> None:
            if not confirmed or owner.app.write_task:
                return
            if not owner.can_verify or session.reader is not reader:
                owner.status.show("Wiki settings changed. Confirm again.", "error")
                return
            owner.verifying = True
            owner.keys.update("Esc Stop")
            owner.app.write_task = asyncio.create_task(
                owner.verify(login_reader=reader is not None)
            )

        require_scheduled(
            owner.app.push_screen(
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
        owner = cast("ReviewHost", cast("object", self))
        if not owner.selectable or owner.app.write_task or owner.reveal_hidden():
            return
        if not owner.chosen:
            owner.app.notify("Mark a change with Space first.")
            return
        if publish and owner.can_publish and owner.preview:
            owner.app.confirm_changes(
                owner, owner.preview, [r for r in owner.remaining if r in owner.chosen]
            )
        else:
            owner.app.write_task = asyncio.create_task(owner.save_selection())

    def save_or_reuse(self, chosen: frozenset[Decision]) -> SavedSelection:
        owner = cast("ReviewHost", cast("object", self))
        if (
            owner.saved
            and chosen == owner.original_marks
            and owner.saved.matches(owner.review, chosen)
        ):
            return owner.saved
        return owner.review.save_selection(chosen)
