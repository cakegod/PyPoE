"""Confirm a limited live batch and follow the existing release CLI through verification."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from textual.app import ComposeResult
from textual.containers import VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Input, Static

from PyPoE.cli import contract
from PyPoE.tui.app import _literal, plain_text
from PyPoE.tui.choices import Choices
from PyPoE.tui.chrome import HeaderLine
from PyPoE.tui.feedback import KeyBar, StatusLine
from PyPoE.tui.review import Pages, ReviewScreen
from PyPoE.wiki.poe2.publishing.release import TOPICS
from PyPoE.wiki.poe2.publishing.release.review import Decision, Review, SavedSelection
from PyPoE.wiki.poe2.publishing.update_api import API_URL

if TYPE_CHECKING:
    from PyPoE.tui.shell import Shell


class PublishBatch(ModalScreen[None]):
    """Saving a selection stays local. A separate confirmation starts the release."""

    app: Shell
    BINDINGS = [("escape", "back", "Back"), ("f9", "publish", "Publish reviewed batch")]
    DEFAULT_CSS = """
    PublishBatch #limit { height: 3; }
    PublishBatch #status { height: auto; max-height: 3; }
    """

    def __init__(
        self, preview: contract.ReleasePreview, selection: SavedSelection, changes: list[Decision]
    ):
        super().__init__()
        self.preview = preview
        self.selection = selection
        self.changes = changes
        self.request: contract.ReleasePublication | None = None

    def compose(self) -> ComposeResult:
        yield HeaderLine(
            "Wiki / Publish" if self.preview.live else "Wiki / Local selection",
            "live" if self.preview.live else "draft",
        )
        self.status = StatusLine(id="status", markup=False)
        yield self.status
        self.limit = Input("1", id="limit", type="integer", select_on_focus=True)
        self.limit.border_title = "Maximum live edits"
        yield self.limit
        self.summary = Static(markup=False)
        self.messages = VerticalScroll(self.summary, id="messages")
        yield self.messages
        self.keys = KeyBar(id="keys")
        yield self.keys

    def on_mount(self) -> None:
        self.configure()

    def configure(self, error: str = "") -> None:
        self.request = None
        live = self.preview.live and not self.app.session.offline
        self.limit.display = live
        self.status.show(
            plain_text(error) if error else "LOCAL · Selection saved locally",
            "error" if error else "success",
        )
        details = [
            f"PoE 2 {self.preview.patch} · {self.preview.topic}",
            f"{self.selection.count:,} selected · {self.selection.updates:,} updates · {self.selection.creates:,} new articles",
            str(self.selection.path),
            "",
        ]
        if live:
            details.extend(
                [
                    f"Target  {API_URL}",
                    "Start with one edit. Check the saved article before increasing the limit.",
                    "The CLI rechecks every selected change and uses your configured Bot Password.",
                ]
            )
            self.keys.update("Enter Review live batch  Esc Back")
            self.limit.focus()
        else:
            details.extend(
                [
                    "Local selection only. To recheck against live pages, open this topic online,",
                    "choose Live PoE2Wiki and select the saved review under Scope.",
                ]
            )
            self.keys.update("↑↓ Scroll  Esc Back")
            self.messages.focus()
        details.extend(["", *(f"{row.status}   {row.title}" for row in self.changes)])
        self.summary.update(plain_text("\n".join(details)))
        self.messages.scroll_home(animate=False)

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

    def on_input_submitted(self) -> None:
        if not self.limit.display or self.request or self.app.write_task:
            return
        try:
            self.check_source()
            number = self.limit.value
            if not number.isdecimal() or not 1 <= int(number) <= self.selection.count:
                raise ValueError(f"Choose an edit limit from 1 to {self.selection.count:,}.")
            self.request = contract.release_publish(
                self.preview,
                reviewed=self.selection.path,
                digest=self.selection.digest,
                limit=int(number),
                create=bool(self.selection.creates),
            )
        except (ValueError, OSError) as exc:
            self.configure(str(exc))
            return
        self.limit.display = False
        self.status.remove_class("error")
        self.status.show(
            f"LIVE EDIT · Public PoE2Wiki\nConfirm up to {int(number):,} live edits on PoE2Wiki",
            "warning",
        )
        self.messages.scroll_home(animate=False)
        self.messages.focus()
        self.keys.update("F9 Publish live  ↑↓ Review  Esc Cancel")

    def action_publish(self) -> None:
        if self.request is None or self.app.write_task:
            return
        try:
            self.check_source()
        except (ValueError, OSError) as exc:
            self.configure(str(exc))
            return
        self.keys.update("LIVE EDIT · Please wait. Quit locked.")
        self.app.write_task = asyncio.create_task(self.publish(self.request))

    async def publish(self, request: contract.ReleasePublication) -> None:
        try:
            with self.status.activity("Live release · Checking revisions", str(request.directory)):
                result = await self.app.publish_reviewed(request)
            error = _literal(result.stderr)
            if not request.report.is_file():
                raise ValueError(error or f"Check the release directory at {request.directory}")
            report = await asyncio.to_thread(Review.read, request.directory, mode="publish")
            self.configure()
            self.app.push_screen(ReviewScreen(report, result.returncode, error))
        except (ValueError, RuntimeError, OSError) as exc:
            self.configure(str(exc))
        finally:
            self.app.write_task = None

    def action_back(self) -> None:
        if self.app.write_task:
            return
        if self.request is not None:
            self.configure()
        else:
            self.dismiss()


class SavedReview(Choices):
    """The default action is always to return to the local review."""

    heading = "Review saved locally"
    kind = "success"
    help_text = "Saving a review never edits the wiki. Only a fresh live comparison can proceed to a separate publishing confirmation."

    def __init__(
        self,
        preview: contract.ReleasePreview | None,
        selection: SavedSelection,
        changes: list[Decision],
        build: str,
    ):
        super().__init__()
        self.preview = preview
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
        elif self.preview and self.preview.live:
            rows.append(("prepare", "Prepare for publishing…", "live"))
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
        elif key == "prepare" and self.preview and self.preview.live:
            self.app.push_screen(PublishBatch(self.preview, self.selection, self.changes))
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
