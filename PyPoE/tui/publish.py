"""Confirm a limited live batch and follow the existing release CLI through verification."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from textual.app import ComposeResult
from textual.screen import ModalScreen
from textual.widgets import Static

from PyPoE.cli import contract
from PyPoE.tui.app import _literal, plain_text
from PyPoE.tui.choices import Choices
from PyPoE.tui.chrome import HeaderLine
from PyPoE.tui.controls import Confirmation, Document, Matches
from PyPoE.tui.feedback import KeyBar, StatusLine, usable
from PyPoE.tui.review import Pages, ReviewScreen, count_text
from PyPoE.tui.session import PublisherLogin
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
        yield Static(
            f"{self.preview.patch} · {count_text(len(self.changes), 'article')}", markup=False
        )
        details = [
            *(f"{row.status}   {row.title}" for row in self.changes),
            "",
            f"{count_text(len(self.changes) - self.creates, 'update')} · {count_text(self.creates, 'new page')}",
            "Checks only marked changes and verifies each save.",
        ]
        if self.preview.topic in {"gem", "item"}:
            details.append("Also checks the item index for duplicate game IDs.")
        # Leave room for titles even at 34x10; keep the target and scope pinned.
        self.messages = Document(
            Static(plain_text("\n".join(details)), markup=False), can_focus=False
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
            plain_text(f"www.poe2wiki.net · {self.publisher.user}"),
            "warning",
        )
        self.actions.offer(f"Publish {count_text(len(self.changes), 'article')}")

    def on_option_list_option_selected(self, event: Matches.OptionSelected) -> None:
        if (
            not self.is_active
            or not usable(self.app.size)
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
        if not self.publisher or self.app.write_task or not usable(self.app.size):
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
            # Once dispatched, an interrupted command is not proof that no edit
            # reached the wiki. Preserve verified saves and require a recheck
            # for any title without a final result, even if the runner failed.
            try:
                with self.status.activity("Checking revisions and publishing"):
                    result = await self.app.publish_reviewed(request, publisher)
                code, error = result.returncode, _literal(result.stderr)
            except (OSError, RuntimeError) as exc:
                code, error = 1, str(exc) or "Connection lost during publication."
            report = await asyncio.to_thread(Review.read, request.directory, mode="publish")
            results = await asyncio.to_thread(report.publication_results, self.changes)
            self.owner.apply_publication(self.changes, results)
            self.app.switch_screen(ReviewScreen(report, code, error, outcomes=results))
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
        self.info.update(f"Saved {count_text(self.selection.count, 'change')}. No wiki edits.")
        rows = [("back", "Continue reviewing", ""), ("file", "Open saved review file", "selection")]
        self.render_choices(rows, "Next steps")

    def choose(self, key: str) -> None:
        if key == "back":
            self.dismiss()
        elif key == "file":
            self.app.push_screen(Pages(str(self.selection.path), self.selection.path))
