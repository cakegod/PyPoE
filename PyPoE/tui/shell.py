"""Home and navigation for the optional terminal application."""

from __future__ import annotations

import asyncio
from pathlib import Path

from textual import events
from textual.app import App, ComposeResult
from textual.content import Content
from textual.screen import ModalScreen
from textual.widgets import Input, OptionList, Static
from textual.widgets.option_list import Option

from PyPoE.cli.contract import ReleasePublication
from PyPoE.tui.app import Matches, Runner, plain_text, save_result
from PyPoE.tui.browser import Browser
from PyPoE.tui.chrome import CONTRAST_THEME, POE_THEME, SHELL_CSS, HeaderLine, navigation_label
from PyPoE.tui.controls import Confirm
from PyPoE.tui.feedback import KeyBar, StatusLine, icon
from PyPoE.tui.gem_reader import GemReader
from PyPoE.tui.manage import Manage
from PyPoE.tui.review import Pages
from PyPoE.tui.runner import Result, run_cli, run_publication
from PyPoE.tui.save import SaveNew
from PyPoE.tui.session import RESOURCES, PublisherLogin, Session
from PyPoE.tui.task_browser import BrowserState, TaskBrowser
from PyPoE.tui.wiki_card import GemRenderer
from PyPoE.tui.wiki_library import History, WikiCopies
from PyPoE.tui.wiki_updates import WikiUpdates

ACTIONS = {
    **RESOURCES,
    "all": "Search all resources",
    "wiki": "Wiki tools",
    "history": "Review history",
    "copies": "Offline copies",
    "data": "Game data",
    "settings": "Settings",
    "help": "CLI reference",
}


ALIASES = {
    "wiki": "compare draft wikitext export differences update outdated",
    "history": "saved reviews batches",
    "copies": "wiki download snapshot import audit",
    "data": "version build download",
    "help": "help commands",
}


class Destinations(Matches):
    """Use spare rows for grouping, never at the expense of an action."""

    app: Shell

    def on_resize(self) -> None:
        self.populate()
        super().on_resize()

    def populate(self) -> None:
        query = self.app.search.value.strip()
        if query:
            current = self.highlighted_option if self.has_focus else None
            options = Palette.destinations(query, include_all=False)
            options.append(
                Option(
                    navigation_label("all", plain_text(f"Search resources for “{query}”")), id="all"
                )
            )
            self.set_options(options)
            self.highlighted = next(
                (i for i, row in enumerate(options) if current and row.id == current.id), 0
            )
            return
        source = self.app.session.source
        limited = not source.root or source.game != 2
        # Allow three cells of option padding and one for the scrollbar.
        width = self.size.width - 4
        descriptions = {
            "gem": ("Browse skills and support gems", "Skills and supports"),
            "item": ("Browse equipment base types", "Equipment types"),
            "unique": ("Browse bundled unique items", "Bundled"),
            "table": ("Inspect game tables and schemas", "Local" if source.root else "Schemas"),
            "wiki": ("Compare articles or save drafts", "Compare or draft"),
            "copies": ("Manage downloaded wiki pages", "Wiki pages"),
            "history": ("Resume previous comparisons", "Past comparisons"),
            "data": ("Manage builds and installations", "Set up" if limited else "Switch builds"),
            "settings": ("Choose language and theme", "Language, theme"),
            "help": ("Explore command-line tools", "Commands"),
        }
        if source.game == 1:
            descriptions["wiki"] = ("Save local drafts and Lua modules", "Save drafts")
        if limited:
            for key in ("gem", "item"):
                descriptions[key] = ("Set up local PoE 2 data", "Set up PoE 2")
        sections = {"gem": "BROWSE", "wiki": "WIKI", "data": "MANAGE"}
        spare = self.size.height - len(descriptions) - len(sections)
        column = min(26, max(17, width // 3))
        remaining = width - column - 4  # fixed icon gutter
        options = []
        for key, label in ACTIONS.items():
            if key == "all":
                continue  # Search is the persistent input, not a second destination.
            if key in sections:
                title = sections[key]
                heading = Content.assemble(
                    "\n" if spare >= 2 and key != "gem" else "",
                    (title, "bold #daba80"),
                    ("  " + "─" * max(0, width - len(title) - 2), "#404957"),
                    "\n" if spare >= 5 else "",
                )
                options.append(Option(heading, disabled=True))
            hint = next((h for h in descriptions[key] if len(h) <= remaining), "")
            warning = limited and key in ("gem", "item")
            text = label.ljust(column) if hint else label
            options.append(Option(navigation_label(key, text, hint, warning=warning), id=key))
        pos = self.highlighted or 1
        self.set_options(options)
        self.highlighted = pos


class Palette(ModalScreen[str | None]):
    AUTO_FOCUS = "Input"
    BINDINGS = [
        ("escape", "back", "Back"),
        ("down", "browse", "Browse"),
        ("slash", "search", "Search"),
    ]

    @staticmethod
    def destinations(query: str = "", *, include_all: bool = True) -> list[Option]:
        needle = query.casefold()
        return [
            Option(navigation_label(key, label), id=key)
            for key, label in ACTIONS.items()
            if (include_all or key != "all")
            and all(term in f"{label.casefold()} {ALIASES.get(key, '')}" for term in needle.split())
        ]

    def compose(self) -> ComposeResult:
        self.items = Matches(*self.destinations(), id="commands")
        self.items.border_title = "Go to"
        yield self.items
        self.search = Input(placeholder="Filter destinations", select_on_focus=False)
        self.search.border_title = "Search"
        yield self.search
        self.keys = KeyBar("Enter Open  Esc Back", id="keys")
        yield self.keys

    def on_resize(self, event: events.Resize) -> None:
        self.set_class(event.size.height < 19, "compact")

    def on_input_changed(self, event: Input.Changed) -> None:
        self.items.set_options(self.destinations(event.value))
        found = bool(self.items.option_count)
        self.items.highlighted = 0 if found else None
        self.items.border_title = "Go to" if found else "No matches · Esc to clear"
        self.keys.update("Enter Open  Esc Back" if found else "Esc Clear search")

    def action_back(self) -> None:
        if self.search.value:
            self.search.value = ""
            self.search.focus()
        else:
            self.dismiss()

    def action_search(self) -> None:
        self.search.focus()

    def on_key(self, event: events.Key) -> None:
        if (
            self.items.has_focus
            and event.is_printable
            and event.character
            and event.character != "/"
        ):
            self.search.focus()
            self.search.insert_text_at_cursor(event.character)
            event.stop()

    def action_browse(self) -> None:
        if self.items.option_count:
            self.items.focus()

    def on_input_submitted(self) -> None:
        if self.items.highlighted_option:
            self.dismiss(self.items.highlighted_option.id)

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        if event.option is self.items.highlighted_option:
            self.dismiss(event.option.id)


class Shell(App[None]):
    ENABLE_COMMAND_PALETTE = False
    AUTO_FOCUS = "#home"
    BINDINGS = [
        ("f1", "context_help", "Help"),
        ("f3", "data", "Game data"),
        ("f4,ctrl+p", "palette", "Menu"),
        ("slash", "global_search", "Search all"),
        ("1", "recent_resource(0)", "Recent"),
        ("2", "recent_resource(1)", "Recent"),
        ("3", "recent_resource(2)", "Recent"),
    ]
    CSS = SHELL_CSS

    def on_resize(self, event: events.Resize) -> None:
        self.screen.set_class(event.size.height < 19, "compact")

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
        self.register_theme(POE_THEME)
        self.register_theme(CONTRAST_THEME)
        self.session = session or Session(config_path, offline=offline)
        if session is None:
            self.session.discover()
        self.theme = self.session.theme
        self.runner = runner
        self.gems = GemReader() if runner is run_cli else None
        self.renderer = GemRenderer()
        self.initial = initial
        self.write_task: asyncio.Task[None] | None = None
        self.reference = BrowserState()
        self.pending_resource: str | None = None
        self.image_widget = None
        self.cell_pixels = 8
        self.sixel_height = 0
        self.wiki_cards: dict[str, bytes] = {}

    def prepare_graphics(self) -> None:
        """Probe before Textual takes over stdin; never display text as pixel art."""
        if self.session.offline:
            return
        try:
            from textual_image import renderable, widget
        except (ImportError, OSError):
            return
        if renderable.Image in (renderable.SixelImage, renderable.TGPImage):
            self.cell_pixels = max(1, widget.get_cell_size().width)
            if renderable.Image is renderable.SixelImage:
                self.sixel_height = max(1, widget.get_cell_size().height)
            self.image_widget = widget.Image

    def compose(self) -> ComposeResult:
        header = HeaderLine("Home", "home")
        self.context = header.context
        yield header
        self.warning = StatusLine(id="warning", markup=False)
        yield self.warning
        self.home = Destinations(id="home", markup=False)
        yield self.home
        self.recent = Static(id="recent")
        yield self.recent
        self.search = Input(
            placeholder="Search all resources",
            id="home-search",
            select_on_focus=False,
            max_length=512,
        )
        self.search.border_title = "Search"
        yield self.search
        self.keys = KeyBar(id="keys")
        yield self.keys

    def on_mount(self) -> None:
        self.update_home()
        if self.initial:
            self.navigate(self.initial)

    def update_home(self) -> None:
        source = self.session.source
        limited = not source.root or source.game != 2
        self.filter_home()
        self.recent.display = bool(self.session.recent)
        self.recent.update(
            f"{icon('history')} Recent: "
            + "   ·   ".join(f"{i} {RESOURCES[k]}" for i, k in enumerate(self.session.recent, 1))
        )
        self.context.update(source.summary)
        warning = self.session.warning
        if not warning or warning.startswith("No game data found."):
            warning = "Choose Game data to set up PoE 2 gems and items" if limited else ""
        self.warning.display = bool(warning)
        self.warning.show(plain_text(warning), "warning")
        self.search.placeholder = "Find a destination or resource"

    def filter_home(self) -> None:
        self.home.populate()
        self.keys.update(
            "↓ Results  Enter Open  Esc Clear"
            if self.search.value
            else "↑↓ Move  Enter Open  Type to search  F1 Help  Ctrl+Q Quit"
        )

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input is self.search:
            self.filter_home()

    def on_key(self, event: events.Key) -> None:
        if self.screen is not self.home.screen:
            return
        if self.search.has_focus and event.key == "down":
            self.home.focus()
            event.stop()
        elif (self.search.has_focus or self.search.value) and event.key == "escape":
            self.search.value = ""
            self.home.focus()
            event.stop()
        elif (
            self.home.has_focus
            and event.is_printable
            and event.character
            and event.character not in "/123"
        ):
            self.search.focus()
            self.search.insert_text_at_cursor(event.character)
            event.stop()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input is self.search and self.screen is self.home.screen:
            if event.value.strip() and self.home.highlighted_option:
                self.open_home(self.home.highlighted_option.id)
            else:
                self.open_home("all")

    def open_home(self, key: str | None) -> None:
        if key == "all":
            self.session.positions[self.session.source, "all"] = (self.search.value, 0)
        self.home.focus()
        self.navigate(key)

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        if (
            event.option_list is self.home
            and self.screen is self.home.screen
            and event.option is self.home.highlighted_option
        ):
            self.open_home(event.option.id)

    def can_navigate(self) -> bool:
        return self.screen is self.home.screen or isinstance(self.screen, Browser)

    def action_recent_resource(self, index: int) -> None:
        if self.screen is self.home.screen and index < len(self.session.recent):
            self.navigate(self.session.recent[index])

    def action_global_search(self) -> None:
        if self.screen is self.home.screen:
            self.navigate("all")

    def action_context_help(self) -> None:
        if self.write_task or isinstance(self.screen, Pages):
            return
        text = getattr(self.screen, "help_text", None)
        if not text:
            text = (
                "Type on Home to find destinations or search resources. Open a resource and press Enter in Details for actions. Game data selects a game folder or downloads a build. Settings offers Save preferences and Cancel.\n\n"
                "Wiki tools: compare a topic against English wiki pages or generate local files. Live reads require internet, not a login. Offline copies store page text for later comparisons. Review history reopens comparisons. Publishing is always separate.\n\n"
                "Use arrows to browse, Enter to choose, Esc to go back, Ctrl+Q to quit. The CLI reference lists commands without running them."
            )
        self.push_screen(Pages("Help", text))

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
        source = self.session.source
        if key == "history":
            self.push_screen(History())
            return
        if key == "copies":
            self.push_screen(
                WikiCopies(),
                lambda path: (
                    self.notify("Offline copy selected for comparisons.") if path else None
                ),
            )
            return
        if key in ("gem", "item") and (not source.root or source.game != 2):
            self.pending_resource = key
            self.notify("Select local PoE 2 data first.")
            self.push_screen(Manage(), self.managed)
            return
        if key == "wiki":
            self.push_screen(WikiUpdates())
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
        if self.gems and not self.session.names:
            self.gems.invalidate()
        self.update_home()
        pending, self.pending_resource = self.pending_resource, None
        if pending and self.session.source.root and self.session.source.game == 2:
            self.navigate(pending)
            return
        if isinstance(self.screen, Browser):
            if self.screen.kind in ("gem", "item") and self.session.source.game != 2:
                self.screen.dismiss()
            elif self.screen.source != self.session.source or not self.session.names:
                self.screen.remember()
                self.screen.reload()

    def confirm_browser(self, url: str) -> None:
        if not self.session.offline:
            self.push_screen(
                Confirm(
                    "Open external browser?", f"Your browser will open:\n{url}", "Open website"
                ),
                lambda yes: self.open_url(url) if yes and not self.session.offline else None,
            )

    async def publish_reviewed(
        self, request: ReleasePublication, publisher: PublisherLogin
    ) -> Result:
        if self.session.offline:
            raise ValueError("Publishing is unavailable offline.")
        if self.runner is run_cli:
            return await run_publication(request, publisher)
        return await self.runner(request.argv, durable=True)

    def start_save(self, dialog: SaveNew, target: Path, argv: tuple[str, ...]) -> None:
        if self.screen is not dialog or self.write_task:
            raise ValueError("Return to the preview and try again.")
        self.write_task = asyncio.create_task(self.save(dialog, target, argv))

    async def save(self, dialog: SaveNew, target: Path, argv: tuple[str, ...]) -> None:
        try:
            with dialog.status.activity("Creating local file", target.name):
                error, diagnostics = await save_result(self.runner, target, argv)
            if dialog.is_mounted:
                dialog.finish(error, diagnostics)
        finally:
            self.write_task = None

    async def action_quit(self) -> None:
        if not self.write_task:
            await super().action_quit()

    async def on_unmount(self) -> None:
        if self.gems:
            await self.gems.close()
        await self.renderer.close()
        if self.write_task:
            await self.write_task
