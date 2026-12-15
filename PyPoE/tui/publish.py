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
from PyPoE.tui.feedback import KeyBar, StatusLine
from PyPoE.tui.reader_login import ReaderSetup
from PyPoE.tui.review import Pages, ReviewScreen
from PyPoE.tui.session import PublisherLogin
from PyPoE.wiki.poe2.publishing.release import TOPICS
from PyPoE.wiki.poe2.publishing.release.review import Decision, Review, SavedSelection

if TYPE_CHECKING:
    from PyPoE.tui.shell import Shell


class PublishBatch(ModalScreen[None]):
    """Saving a selection stays local. A separate confirmation starts the release."""

    app: Shell
    BINDINGS = [("escape", "back", "Cancel")]
    DEFAULT_CSS = "PublishBatch #confirm { height: 2; }"

    def __init__(
        self, preview: contract.ReleasePreview, selection: SavedSelection, changes: list[Decision]
    ):
        super().__init__()
        self.preview = preview
        self.selection = selection
        self.changes = changes
        self.publisher: PublisherLogin | None = None

    def compose(self) -> ComposeResult:
        yield HeaderLine("Publish to PoE2Wiki", "live")
        self.status = StatusLine(id="status", markup=False)
        yield self.status
        details = [
            f"PoE 2 {self.preview.patch} · {self.selection.updates:,} updates · {self.selection.creates:,} new pages",
            *(f"{row.status}   {row.title}" for row in self.changes),
            "",
            "Checks live revisions before editing and verifies each save.",
        ]
        if self.preview.topic in {"gem", "item"}:
            details.append("Checks the item index for renamed or duplicate articles.")
        self.messages = VerticalScroll(
            Static(plain_text("\n".join(details)), markup=False), id="messages"
        )
        yield self.messages
        self.actions = Matches(id="confirm", markup=False)
        yield self.actions
        self.keys = KeyBar(id="keys")
        yield self.keys

    def on_mount(self) -> None:
        self.configure()

    def configure(self) -> None:
        self.actions.focus()
        self.keys.update("↑↓ Move  Enter Choose  Tab Page list  Esc Cancel")
        self.publisher = None
        try:
            self.check_source()
            self.publisher = PublisherLogin.resolve(
                self.app.session.reader, create=bool(self.selection.creates)
            )
        except (ValueError, OSError) as exc:
            self.status.show(plain_text(str(exc)), "error")
            self.actions.set_options(["Bot login…", "Cancel"])
            self.actions.highlighted = 0
            return
        self.status.show(
            plain_text(
                f"LIVE EDIT · Up to {self.selection.count:,} edits as {self.publisher.user}"
            ),
            "warning",
        )
        self.actions.set_options(["Cancel", f"Publish {self.selection.count:,} live edits"])
        self.actions.highlighted = 0

    def on_option_list_option_selected(self, event: Matches.OptionSelected) -> None:
        if self.app.write_task or event.option is not self.actions.highlighted_option:
            return
        if self.publisher and event.option_index == 1:
            self.action_publish()
        elif not self.publisher and event.option_index == 0:
            self.action_login()
        else:
            self.action_back()

    def action_login(self) -> None:
        if not self.app.write_task and not self.app.session.offline:
            self.app.push_screen(ReaderSetup(), lambda _: self.configure())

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
        try:
            self.check_source()
            request = contract.release_publish(
                self.preview,
                reviewed=self.selection.path,
                digest=self.selection.digest,
                limit=self.selection.count,
                create=bool(self.selection.creates),
            )
        except (ValueError, OSError) as exc:
            self.status.show(plain_text(str(exc)), "error")
            return
        self.actions.disabled = True
        self.keys.update("LIVE EDIT · Please wait. Quit locked.")
        self.app.write_task = asyncio.create_task(self.publish(request, self.publisher))

    async def publish(
        self, request: contract.ReleasePublication, publisher: PublisherLogin
    ) -> None:
        try:
            with self.status.activity("Live release · Checking revisions", str(request.directory)):
                result = await self.app.publish_reviewed(request, publisher)
            error = _literal(result.stderr)
            if not request.report.is_file():
                raise ValueError(error or f"Check the release directory at {request.directory}")
            report = await asyncio.to_thread(Review.read, request.directory, mode="publish")
            self.app.switch_screen(ReviewScreen(report, result.returncode, error))
        except (ValueError, RuntimeError, OSError) as exc:
            self.publisher = None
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
