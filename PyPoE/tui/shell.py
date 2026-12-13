"""Home and navigation for the optional terminal application."""

from __future__ import annotations

import asyncio
from pathlib import Path

from textual.app import App, ComposeResult
from textual.screen import ModalScreen
from textual.widgets import Input, OptionList, Static
from textual.widgets.option_list import Option

from PyPoE.tui.app import PreviewApp, Runner, plain_text, save_result
from PyPoE.tui.browser import Browser
from PyPoE.tui.manage import Manage
from PyPoE.tui.runner import run_cli
from PyPoE.tui.save import SaveNew
from PyPoE.tui.session import RESOURCES, Session
from PyPoE.tui.task_browser import BrowserState, TaskBrowser

ACTIONS = {
    **RESOURCES,
    "all": "Search all resources",
    "data": "Game Data",
    "settings": "Settings",
    "help": "CLI reference",
}


class Palette(ModalScreen[str | None]):
    AUTO_FOCUS = "Input"
    BINDINGS = [("escape", "dismiss", "Close"), ("down", "browse", "Browse")]

    def compose(self) -> ComposeResult:
        yield Static("Go to", id="source")
        yield Input(placeholder="Filter commands")
        self.items = OptionList(*(Option(v, id=k) for k, v in ACTIONS.items()))
        yield self.items
        yield Static("Enter Open  Esc Back", id="keys")

    def on_input_changed(self, event: Input.Changed) -> None:
        self.items.set_options(
            [Option(v, id=k) for k, v in ACTIONS.items() if event.value.casefold() in v.casefold()]
        )

        self.items.highlighted = 0

    def action_browse(self) -> None:
        self.items.focus()

    def on_input_submitted(self) -> None:
        if self.items.highlighted_option:
            self.dismiss(self.items.highlighted_option.id)

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        self.dismiss(event.option.id)


class Shell(App[None]):
    ENABLE_COMMAND_PALETTE = False
    AUTO_FOCUS = "#home"
    BINDINGS = [
        ("f3", "data", "Game Data"),
        ("f4,ctrl+p", "palette", "Menu"),
        ("slash", "global_search", "Search all"),
        ("1", "recent_resource(0)", "Recent"),
        ("2", "recent_resource(1)", "Recent"),
        ("3", "recent_resource(2)", "Recent"),
    ]
    CSS = (
        PreviewApp.CSS
        + """
    Browser, ModalScreen { background: $surface; }
    #home { height: 1fr; margin: 0 2; }
    #welcome { color: $accent; margin: 1 3 0 3; text-style: bold; }
    #recent, #info { padding: 1 2; }
    #context { padding: 0 2; color: $accent; max-height: 3; }
    #keys { color: $text-muted; }
    Browser #details { width: 1fr; }
    Browser.narrow #matches { width: 1fr; }
    #actions { height: 1fr; }
    """
    )

    def __init__(
        self,
        *,
        config_path: Path | None = None,
        offline: bool = False,
        runner: Runner = run_cli,
        session: Session | None = None,
        initial: str | None = None,
    ) -> None:
        super().__init__()
        self.session = session or Session(config_path, offline=offline)
        if session is None:
            self.session.discover()
        self.runner = runner
        self.initial = initial
        self.write_task: asyncio.Task[None] | None = None
        self.reference = BrowserState()
        self.pending_resource: str | None = None

    def compose(self) -> ComposeResult:
        yield Static("PyPoE   /   Home", id="source")
        yield Static("Browse game data", id="welcome")
        self.home = OptionList(id="home", markup=False)
        yield self.home
        self.recent = Static(id="recent")
        yield self.recent
        self.context = Static(id="context", markup=False)
        yield self.context
        yield Static(
            "↑↓ Browse  Enter Open  / Search all  F3 Game Data  F4 Menu  Ctrl+Q Quit", id="keys"
        )

    def on_mount(self) -> None:
        self.update_home()
        if self.initial:
            self.navigate(self.initial)

    def update_home(self) -> None:
        source = self.session.source
        descriptions = {
            "gem": "Skills and support gems",
            "item": "Base types and requirements",
            "unique": "Bundled snapshot",
            "table": "Local rows and bundled schemas",
            "all": "Search across resources",
            "data": "Switch, download or verify builds",
            "settings": "Language and preferences",
            "help": "Command-line help",
        }
        pos = self.home.highlighted or 0
        options = []
        for key, label in ACTIONS.items():
            hint = descriptions[key]
            if key in ("gem", "item") and (not source.root or source.game != 2):
                hint = "Requires local PoE 2 data"
            options.append(Option(f"{label:<23} {hint}", id=key))
        self.home.set_options(options)
        self.home.highlighted = pos
        self.recent.display = bool(self.session.recent)
        self.recent.update(
            "Recent: "
            + "   ·   ".join(f"{i} {RESOURCES[k]}" for i, k in enumerate(self.session.recent, 1))
        )
        summary = source.summary
        if source.root:
            summary += (
                " · Local cache"
                if source.root.parent.name in {"pypoe", "pypoe2"}
                else " · Local folder"
            )
        self.context.update(
            plain_text(summary + ("\n" + self.session.warning if self.session.warning else ""))
        )

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        if (
            event.option_list is self.home
            and self.screen is self.home.screen
            and event.option is self.home.highlighted_option
        ):
            self.navigate(event.option.id)

    def can_navigate(self) -> bool:
        return self.screen is self.home.screen or isinstance(self.screen, Browser)

    def action_recent_resource(self, index: int) -> None:
        if self.screen is self.home.screen and index < len(self.session.recent):
            self.navigate(self.session.recent[index])

    def action_global_search(self) -> None:
        if self.screen is self.home.screen:
            self.navigate("all")

    def action_data(self) -> None:
        if self.can_navigate():
            self.navigate("data")

    def action_palette(self) -> None:
        if self.can_navigate():
            self.push_screen(Palette(), self.navigate)

    def navigate(self, key: str | None) -> None:
        if not key or not self.can_navigate():
            return
        if key == "help":
            self.push_screen(TaskBrowser(self.reference, available=set(), reference=True))
            return
        if key in ("data", "settings"):
            self.push_screen(Manage(key == "settings"), self.managed)
            return
        if key in ("gem", "item") and (
            not self.session.source.root or self.session.source.game != 2
        ):
            self.pending_resource = key
            self.notify("Select local PoE 2 data first.")
            self.push_screen(Manage(), self.managed)
            return
        if key in RESOURCES:
            self.session.recent = [key, *[k for k in self.session.recent if k != key]][:3]
        if isinstance(self.screen, Browser):
            self.screen.remember()
            self.switch_screen(Browser(key))
        else:
            self.push_screen(Browser(key))
        self.update_home()

    def managed(self, _: None) -> None:
        self.update_home()
        pending, self.pending_resource = self.pending_resource, None
        if pending and self.session.source.game == 2 and self.session.source.root:
            self.navigate(pending)
            return
        if isinstance(self.screen, Browser):
            if self.screen.kind in ("gem", "item") and self.session.source.game != 2:
                self.screen.dismiss()
            elif self.screen.source != self.session.source or not self.session.names:
                self.screen.remember()
                self.screen.reload()

    def start_save(self, dialog: SaveNew, target: Path, argv: tuple[str, ...]) -> None:
        if self.screen is not dialog or self.write_task:
            raise ValueError("Return to the preview and try again.")
        self.write_task = asyncio.create_task(self.save(dialog, target, argv))

    async def save(self, dialog: SaveNew, target: Path, argv: tuple[str, ...]) -> None:
        try:
            error, diagnostics = await save_result(self.runner, target, argv)
            if dialog.is_mounted:
                dialog.finish(error, diagnostics)
        finally:
            self.write_task = None

    async def action_quit(self) -> None:
        if not self.write_task:
            await super().action_quit()

    async def on_unmount(self) -> None:
        if self.write_task:
            await self.write_task
