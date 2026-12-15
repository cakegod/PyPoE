"""Confirm a limited live batch and follow the existing release CLI through verification."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from textual.app import ComposeResult
from textual.containers import VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Static

from PyPoE.cli import contract
from PyPoE.tui.app import Matches, _literal, plain_text
from PyPoE.tui.choices import Choices
from PyPoE.tui.chrome import HeaderLine
from PyPoE.tui.controls import Confirmation
from PyPoE.tui.feedback import KeyBar, StatusLine
from PyPoE.tui.review import Pages, ReviewScreen
from PyPoE.tui.session import PublisherLogin
from PyPoE.wiki.poe2.publishing.release import TOPICS
from PyPoE.wiki.poe2.publishing.release.review import Decision, Review, SavedSelection

if TYPE_CHECKING:
    from PyPoE.tui.shell import Shell


class PublishBatch(ModalScreen[None]):
    """Only a confirmed batch produces a selection file or starts a release."""

    app: Shell
    BINDINGS = [("escape", "back", "Cancel")]

    def __init__(
        self, preview: contract.ReleasePreview, owner: ReviewScreen, changes: list[Decision]
    ):
        super().__init__()
        self.preview = preview
        self.owner = owner
        self.changes = changes
        self.creates = sum(row.status == "Create" for row in changes)
        self.publisher: PublisherLogin | None = None

    def compose(self) -> ComposeResult:
        yield HeaderLine("Publish to PoE2Wiki", "live")
        self.status = StatusLine(id="status", markup=False)
        yield self.status
        details = [
            f"PoE 2 {self.preview.patch} · {len(self.changes) - self.creates:,} updates · {self.creates:,} new pages",
            *(f"{row.status}   {row.title}" for row in self.changes),
            "",
            "Checks live revisions before editing and verifies each save.",
        ]
        if self.preview.topic in {"gem", "item"}:
            details.append("Checks the item index for renamed or duplicate articles.")
        self.messages = VerticalScroll(
            Static(plain_text("\n".join(details)), markup=False), id="messages", can_focus=False
        )
        yield self.messages
        self.actions = Confirmation(id="confirm", markup=False)
        self.actions.details = self.messages
        yield self.actions
        self.keys = KeyBar(id="keys")
        yield self.keys

    def on_mount(self) -> None:
        self.configure()

    def configure(self) -> None:
        self.actions.focus()
        self.keys.update(Confirmation.HINT)
        self.publisher = None
        try:
            self.check_source()
        except (ValueError, OSError) as exc:
            self.status.show(plain_text(str(exc)), "error")
            self.actions.set_options(["Back"])
            self.actions.highlighted = 0
            return
        try:
            self.publisher = PublisherLogin.resolve(
                self.app.session.reader, create=bool(self.creates)
            )
        except (ValueError, OSError) as exc:
            self.status.show(plain_text(str(exc)), "error")
            self.actions.set_options(["Back"])
            self.actions.highlighted = 0
            return
        self.status.show(
            plain_text(
                f"Public edits as {self.publisher.user} · Up to {len(self.changes):,} edits"
            ),
            "warning",
        )
        self.actions.offer(
            f"Publish {len(self.changes):,} article" + ("s" if len(self.changes) != 1 else "")
        )

    def on_option_list_option_selected(self, event: Matches.OptionSelected) -> None:
        if (
            not self.is_active
            or self.app.write_task
            or event.option is not self.actions.highlighted_option
        ):
            return
        if self.publisher and event.option_index == 1:
            self.action_publish()
        else:
            self.action_back()

    def check_source(self) -> None:
        if self.app.session.offline or not self.preview.live:
            raise ValueError("Publishing requires a live comparison.")
        source = self.app.session.source
        if (
            source.game != 2
            or source.build != self.preview.patch
            or source.directory() != self.preview.data_dir
        ):
            raise ValueError("The game source changed. Compare again before publishing.")

    def action_publish(self) -> None:
        if not self.publisher or self.app.write_task:
            return
        self.actions.disabled = True
        self.keys.update("Publishing · Wait for verification before quitting")
        self.app.write_task = asyncio.create_task(self.publish(self.publisher))

    async def publish(self, publisher: PublisherLogin) -> None:
        try:
            self.check_source()
            if (
                PublisherLogin.resolve(self.app.session.reader, create=bool(self.creates))
                != publisher
            ):
                raise ValueError("The wiki account changed. Confirm again before publishing.")
            with self.status.activity("Checking selected changes"):
                saved = await asyncio.to_thread(self.owner.review.save_selection, self.changes)
            if saved.count != len(self.changes) or saved.creates != self.creates:
                raise ValueError("The selection changed. Compare again before publishing.")
            request = contract.release_publish(
                self.preview,
                reviewed=saved.path,
                digest=saved.digest,
                limit=saved.count,
                create=bool(saved.creates),
            )
            with self.status.activity("Checking revisions and publishing"):
                result = await self.app.publish_reviewed(request, publisher)
            error = _literal(result.stderr)
            report = await asyncio.to_thread(Review.read, request.directory, mode="publish")
            results = await asyncio.to_thread(report.publication_results, self.changes)
            self.owner.apply_publication(report, self.changes, results)
            self.app.switch_screen(ReviewScreen(report, result.returncode, error, outcomes=results))
        except (ValueError, RuntimeError, OSError) as exc:
            self.publisher = None
            self.actions.disabled = False
            self.actions.set_options(["Back"])
            self.actions.highlighted = 0
            self.actions.focus()
            self.status.show(plain_text(str(exc)), "error")
            self.keys.update("Esc Back · Check live pages before retrying")
        finally:
            self.app.write_task = None

    def action_back(self) -> None:
        if self.app.write_task:
            return
        self.dismiss()


class SavedReview(Choices):
    """The default action is always to return to the local review."""

    heading = "Review saved locally"
    kind = "success"
    help_text = "Saving a review never edits the wiki. Only a fresh live comparison can proceed to a separate publishing confirmation."

    def __init__(
        self,
        selection: SavedSelection,
        changes: list[Decision],
        build: str,
    ):
        super().__init__()
        self.selection = selection
        self.changes = changes
        self.build = build

    def refresh_choices(self) -> None:
        self.info.update(f"{self.selection.count:,} changes saved. No wiki edits.")
        rows = [("back", "Continue reviewing", ""), ("file", "Open saved review file", "selection")]
        if self.app.session.offline:
            self.status.update(
                "Restart online and reopen this review to compare live before publishing."
            )
        else:
            rows.append(("recheck", "Compare these changes with live pages…", "publish"))
            self.status.update("Publishing requires a fresh live comparison.")
        self.render_choices(rows, "Next steps")

    def choose(self, key: str) -> None:
        if key == "back":
            self.dismiss()
        elif key == "file":
            self.app.push_screen(Pages(str(self.selection.path), self.selection.path))
        elif self.app.session.offline:
            return
        elif key == "recheck":
            from PyPoE.tui.wiki_updates import WikiTask

            topic = next(k for k, v in TOPICS.items() if v == self.changes[0].topic)
            if self.app.session.source.game != 2:
                self.problem("Switch to PoE 2 in Game data before comparing.")
                return
            self.app.push_screen(
                WikiTask(
                    self.app.session.source,
                    topic,
                    export=False,
                    selection=self.selection.path,
                    create=bool(self.selection.creates),
                    build=self.build,
                )
            )
