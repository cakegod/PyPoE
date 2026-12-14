"""Choose a release topic, then run a read-only comparison in the background."""

from __future__ import annotations

import asyncio
from pathlib import Path
from time import monotonic
from typing import TYPE_CHECKING

from textual.app import ComposeResult
from textual.screen import Screen
from textual.widgets import Input, OptionList, Static
from textual.widgets.option_list import Option

from PyPoE.cli import contract
from PyPoE.tui.app import _literal, plain_text
from PyPoE.tui.chrome import HeaderLine
from PyPoE.tui.review import ReviewScreen
from PyPoE.tui.session import Source
from PyPoE.wiki.poe2.publishing.release.review import Review

if TYPE_CHECKING:
    from PyPoE.tui.shell import Shell

TOPICS = {"gem": "gems"}


class WikiUpdates(Screen[None]):
    app: Shell
    AUTO_FOCUS = "#actions"
    BINDINGS = [("escape", "dismiss", "Back")]

    def compose(self) -> ComposeResult:
        self.source = self.app.session.source
        header = HeaderLine("Wiki updates")
        header.context.update(f"PoE {self.source.game} · {self.source.build}")
        yield header
        yield Static(
            "Compare English pages and save reports. No changes go to the wiki.", id="info"
        )
        actions = OptionList(
            *(Option("Preview " + name, id=key) for key, name in TOPICS.items()), id="actions"
        )
        actions.border_title = "PoE2Wiki"
        yield actions
        yield Static("Enter Choose   Esc Back", id="keys")

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        if event.option.id:
            self.app.push_screen(Preview(self.source, event.option.id))


class Preview(Screen[None]):
    app: Shell
    AUTO_FOCUS = "#snapshot"
    BINDINGS = [
        ("escape", "back", "Back"),
        ("f5", "compare", "Compare"),
        ("f6", "mode", "Switch source"),
    ]
    DEFAULT_CSS = """
    Preview HeaderLine { margin: 0 0 1 0; }
    Preview #source-path { max-height: 2; padding: 0 1; }
    Preview #status { height: auto; max-height: 3; }
    Preview #keys { dock: bottom; }
    """

    def __init__(self, source: Source, topic: str):
        super().__init__()
        self.source = source
        self.topic = topic
        self.live = False
        self.busy = False

    def compose(self) -> ComposeResult:
        header = HeaderLine("Preview " + TOPICS[self.topic])
        header.context.update(f"{self.source.build} · English")
        yield header
        yield Static(plain_text(str(self.source.root)), id="source-path", markup=False)
        self.mode = Static(id="info")
        yield self.mode
        self.snapshot = Input(placeholder="Path to pages.jsonl.gz", id="snapshot")
        self.snapshot.border_title = "Saved wiki snapshot"
        yield self.snapshot
        self.output = Input(str(Path("releases").absolute()), id="state-dir", select_on_focus=True)
        self.output.border_title = "Reports folder"
        yield self.output
        self.status = Static(markup=False, id="status")
        yield self.status
        self.keys = Static(id="keys")
        yield self.keys

    def on_mount(self) -> None:
        self.refresh_mode()

    def refresh_mode(self) -> None:
        self.snapshot.display = not self.live
        self.mode.update(
            "Live · Read PoE2Wiki now" if self.live else "Snapshot · Read a saved wiki offline"
        )
        switch = (
            ""
            if self.app.session.offline
            else "F6 " + ("Use file" if self.live else "Use live wiki")
        )
        self.keys.update(f"F5 Compare   {switch}   Esc Back")
        self.status.remove_class("error")
        self.status.update(
            "This comparison only saves local reports."
            if self.live
            else "A partial snapshot can show missing pages."
        )
        (self.output if self.live else self.snapshot).focus()

    def action_mode(self) -> None:
        if not self.busy and not self.app.session.offline:
            self.live = not self.live
            self.refresh_mode()

    def action_back(self) -> None:
        if not self.busy:
            self.dismiss()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input is self.snapshot and event.value:
            self.output.focus()
        else:
            self.action_compare()

    def action_compare(self) -> None:
        if self.busy:
            return
        try:
            if not self.source.build:
                raise ValueError("Choose an exact build in Game Data (F3).")
            request = contract.release_preview(
                self.topic,
                patch=self.source.build,
                data_dir=self.source.directory(),
                state_dir=self.output.value,
                snapshot=None if self.live else self.snapshot.value,
                live=self.live,
                game=self.source.game,
            )
        except (ValueError, OSError) as exc:
            self.problem(str(exc))
            return
        self.busy = True
        self.output.disabled = self.snapshot.disabled = True
        self.status.remove_class("error")
        self.keys.update("Writing local reports. No wiki edits.")
        self.app.write_task = asyncio.create_task(self.compare(request))

    def problem(self, message: str) -> None:
        self.status.add_class("error")
        self.status.update(plain_text(message))

    async def compare(self, request: contract.ReleasePreview) -> None:
        start = monotonic()

        def progress() -> None:
            self.status.update(
                f"Comparing {TOPICS[self.topic]} · {int(monotonic() - start)}s\n{request.directory}"
            )

        progress()
        timer = self.set_interval(1, progress)
        message, failed = "Preview interrupted.", True
        try:
            result = await self.app.runner(request.argv, durable=True)
            if not request.directory.is_dir():
                raise ValueError(
                    _literal(result.stderr) or "No report was saved. Check the reports folder."
                )
            review = await asyncio.to_thread(Review.read, request.directory)
            message, failed = f"Reports saved in {request.directory}", False
            self.app.push_screen(ReviewScreen(review, result.returncode, _literal(result.stderr)))
        except (OSError, RuntimeError, ValueError) as exc:
            message, failed = str(exc) or "The preview timed out.", True
        finally:
            timer.stop()
            self.output.disabled = self.snapshot.disabled = False
            self.busy = False
            self.app.write_task = None
            self.refresh_mode()
            self.status.update(plain_text(message))
            self.status.set_class(failed, "error")
