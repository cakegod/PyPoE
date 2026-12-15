"""Home and navigation for the optional terminal application."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Literal

from textual import events, work
from textual.app import ComposeResult
from textual.reactive import reactive
from textual.screen import ModalScreen
from textual.widgets import Input, OptionList
from textual.widgets.option_list import Option

from PyPoE.cli.contract import ReleasePublication
from PyPoE.support.bot_login import BotLogin
from PyPoE.tui.app import Runner, plain_text, save_result
from PyPoE.tui.browser import Browser
from PyPoE.tui.choices import ActionMenu, matches_query
from PyPoE.tui.chrome import (
    CONTRAST_THEME,
    POE_THEME,
    SHELL_CSS,
    HeaderLine,
    destination_kind,
    navigation_label,
)
from PyPoE.tui.controls import Confirm, DiscardMarks, Matches, TerminalApp
from PyPoE.tui.feedback import GLOBAL_KEYS, KeyBar, RowActions, StatusLine, shortcut_help
from PyPoE.tui.gem_reader import GemReader
from PyPoE.tui.manage import Manage
from PyPoE.tui.reader_login import ReaderSetup
from PyPoE.tui.review import Pages
from PyPoE.tui.runner import Result, run_cli, run_publication
from PyPoE.tui.save import SaveNew
from PyPoE.tui.session import RESOURCES, PublisherLogin, Session
from PyPoE.tui.task_browser import BrowserState, TaskBrowser
from PyPoE.tui.wiki_card import GemRenderer
from PyPoE.tui.wiki_library import History, WikiCopies
from PyPoE.tui.wiki_updates import WikiUpdates, task_screen, task_verb, topic_tasks, workflows

HOME = {
    "browse": ("Browse", "Local game resources", "search resources"),
    "wiki": (
        "Wiki",
        "Drafts and comparisons",
        "tools",
    ),
    "data": (
        "Game data",
        "Builds and installations",
        "version build download verify folder cache install",
    ),
    "settings": ("Settings", "Language, contrast, account", "preferences"),
    "help": ("Help", "Guide and CLI reference", "guide"),
}


def destinations(session: Session, query: str = "") -> list[tuple[str, str, str]]:
    rows = [(key, title, terms) for key, (title, _, terms) in HOME.items()]
    rows.extend((key, title, "") for key, title in RESOURCES.items())
    rows.extend(
        [
            ("reference", "CLI reference", "commands manual"),
            ("setting:language", "Language", "settings"),
            ("setting:theme", "High contrast", "settings appearance theme colors contrast"),
            ("setting:icons", "Icons", "settings unicode font symbols"),
        ]
    )
    if not session.offline:
        rows.append(("setting:account", "Wiki account", "bot login credentials sign in settings"))
    if session.source.game == 2:
        rows.extend(workflows(session.offline))
    rows.extend(topic_tasks(session.source.game, query))
    return rows


class Destinations(Matches):
    """Search navigates to the same screens as the visible hierarchy."""

    app: Shell

    def on_resize(self) -> None:
        self.populate()
        super().on_resize()

    section = "browse"
    query = ""

    def populate(self) -> None:
        query = self.app.search.value.strip()
        current = self.highlighted_option
        if current and not self.query:
            self.section = current.id or self.section
        options = []
        session = self.app.session
        if query:
            for key, label, aliases in destinations(session, query):
                if matches_query(query, label, aliases):
                    kind = destination_kind(key)
                    options.append(Option(navigation_label(kind, label), id=key))
            options.append(Option(navigation_label("all", "Search resources"), id="all"))
            selected = current.id if query == self.query and current else None
        else:
            for key, (title, description, _) in HOME.items():
                if key == "settings" and session.offline:
                    description = "Language and display"
                if key == "wiki" and session.source.game == 1:
                    description = "Save local drafts"
                hint = description if self.size.width >= 44 else ""
                options.append(Option(navigation_label(key, title.ljust(12), hint), id=key))
            selected = self.section
        self.query = query
        self.set_options(options)
        self.restore(selected)


class Shell(TerminalApp):
    restoring_reader = reactive(False)
    AUTO_FOCUS = "#home"
    BINDINGS = [("f1", "context_help", "Help"), ("f2", "open_settings", "Settings")]
    CSS = SHELL_CSS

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
        self.header = HeaderLine("Home", "home")
        self.context = self.header.context
        yield self.header
        self.login_status = StatusLine(markup=False)
        self.login_status.display = False
        yield self.login_status
        self.home = Destinations(id="home", classes="inline-actions", markup=False)
        yield self.home
        self.notice = StatusLine(id="notice", markup=False)
        yield self.notice
        self.warning = StatusLine(id="warning", markup=False)
        yield self.warning
        self.search = Input(
            placeholder="Type a resource or task",
            id="home-search",
            select_on_focus=False,
            max_length=512,
        )
        self.home.search_field = self.search
        self.search.border_title = "Search"
        yield self.search
        self.row_actions = RowActions(id="row-actions")
        yield self.row_actions
        self.keys = KeyBar(id="keys")
        yield self.keys

    def on_mount(self) -> None:
        self.update_home()
        if not self.session.offline and self.session.reader is None:
            self.restoring_reader = True
            self.restore_reader()
        if self.initial:
            self.navigate(self.initial)

    @work(description="Restore saved Wiki account")
    async def restore_reader(self) -> None:
        """Try the remembered reader once per launch, never environment or publisher logins."""
        try:
            try:
                pair = await asyncio.to_thread(BotLogin.READER.load)
            except ValueError:
                return  # The native keyring is optional.
            if not pair or self.session.offline or self.session.reader is not None:
                return
            self.login_status.display = True
            try:
                with self.login_status.activity("Signing in to PoE2Wiki", plain_text(pair[0])):
                    reader = await ReaderSetup.connect(*pair)
            except (ValueError, KeyError, OSError):
                self.login_status.show(
                    "Wiki sign-in failed. Reading anonymously. Retry in Settings → Wiki account.",
                    "warning",
                )
                return
            if not self.session.offline and self.session.reader is None:
                self.session.reader = reader
            else:
                reader.close()
            self.login_status.display = False
        finally:
            self.restoring_reader = False

    def update_home(self, notice: str = "") -> None:
        source = self.session.source
        self.filter_home()
        self.context.update(source.summary)
        warning = self.session.warning
        if not warning or warning.startswith("No game data found."):
            warning = "Choose Game data for setup" if not source.root else ""
        self.notice.display = bool(notice)
        self.notice.show(notice, "success")
        self.warning.display = bool(warning)
        self.warning.show(plain_text(warning), "warning")

    def filter_home(self) -> None:
        self.home.populate()
        self.home_keys()

    def on_descendant_focus(self, event: events.DescendantFocus) -> None:
        if event.widget in (self.home, self.search):
            self.home_keys()

    def on_option_list_option_highlighted(self, event: OptionList.OptionHighlighted) -> None:
        if event.option_list is self.home:
            self.home_keys()

    def home_keys(self) -> None:
        if self.search.value:
            move = "↓ Results" if self.search.has_focus else "↑↓ Move"
            option = self.home.highlighted_option
            verb = task_verb(option.id or "") if option else "Open"
            self.row_actions.update(f"Enter {verb}")
            self.keys.update(f"{move}  Esc Clear  {GLOBAL_KEYS}")
        elif self.search.has_focus:
            self.row_actions.update("")
            self.keys.update(f"↓ List  Enter Search all  Esc Back  {GLOBAL_KEYS}")
        else:
            self.row_actions.update("Enter Open")
            self.keys.update(f"↑↓ Move  {GLOBAL_KEYS}")

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input is self.search and event.value == self.search.value:
            self.filter_home()

    def on_key(self, event: events.Key) -> None:
        if self.screen is not self.home.screen:
            return
        if self.search.has_focus and event.key in ("up", "down"):
            self.home.focus()
            event.stop()
        elif (self.search.has_focus or self.search.value) and event.key == "escape":
            self.search.value = ""
            self.home.focus()
            event.stop()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input is self.search and self.screen is self.home.screen:
            if event.value != self.search.value:
                return
            if event.value.strip() and self.home.highlighted_option:
                self.open_home(self.home.highlighted_option.id)
            else:
                self.open_home("all")

    def open_home(self, key: str | None) -> None:
        if key == "all":
            self.session.positions[self.session.source, "all"] = (self.search.value, 0)
        if key in HOME:
            self.home.section = key
        elif key and key.startswith("setting:"):
            self.home.section = "settings"
        elif key == "reference":
            self.home.section = "help"
        else:
            self.home.section = "browse" if key in RESOURCES or key == "all" else "wiki"
        self.home.focus()
        self.search.value = ""
        self.navigate(key)

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        if (
            event.option_list is self.home
            and self.screen is self.home.screen
            and event.option is self.home.highlighted_option
        ):
            self.open_home(event.option.id)

    def action_context_help(self) -> None:
        if self.write_task or isinstance(self.screen, Pages):
            return
        text = getattr(self.screen, "save_error", "") or getattr(self.screen, "help_text", None)
        if not text:
            text = (
                "Type on Home to find destinations or search resources. Open a resource and press Enter in Details for actions. Game data selects a game folder or downloads a build. Settings manages language, contrast, icons and your wiki account.\n\n"
                "Wiki: compare a topic against English wiki pages or generate local files. Live reads require internet, not a login. Offline copies store page text for later comparisons. Review history reopens comparisons. Publishing is always separate.\n\n"
                "Use arrows to browse, Enter to choose, Esc to go back, F2 opens Settings, Ctrl+Q quits. The CLI reference lists commands without running them."
            )
        self.push_screen(Pages("Help", shortcut_help(self.screen, text)))

    def action_open_settings(self) -> None:
        if self.write_task:
            return
        current = self.screen
        if isinstance(current, ModalScreen) and not (
            isinstance(current, Manage) and not current.settings
        ):
            return
        if current is self.home.screen:
            self.home.focus()
            self.search.value = ""
            self.home.section = "settings"
        menu = Manage(True)
        self.push_screen(menu, lambda _: self.managed(menu))

    def navigate(self, key: str | None) -> None:
        if not key or self.screen is not self.home.screen:
            return
        self.notice.display = False
        if key == "browse":
            rows = [(k, v, "") for k, v in RESOURCES.items()]
            rows.append(("all", "All resources", "search"))
            recent = self.session.recent
            self.push_screen(
                ActionMenu("Browse", rows, kind="browse", initial=recent[0] if recent else None),
                self.navigate,
            )
            return
        if key == "help":
            self.push_screen(
                ActionMenu(
                    "Help",
                    [("guide", "Using PyPoE", "guide"), ("reference", "CLI reference", "commands")],
                    kind="help",
                ),
                self.navigate,
            )
            return
        if key == "guide":
            self.action_context_help()
            return
        if key == "reference":
            self.push_screen(TaskBrowser(self.reference, available=set(), reference=True))
            return
        if key in ("data", "settings") or key.startswith("setting:"):
            settings = Manage(key != "data")
            self.push_screen(settings, lambda _: self.managed(settings))
            if key.startswith("setting:"):
                settings.call_after_refresh(settings.locate, key.split(":")[1])
            return
        source = self.session.source
        if key == "artwork":
            from PyPoE.tui.artwork import Artwork

            self.push_screen(Artwork())
            return
        if key == "history":
            self.push_screen(History())
            return
        if key == "copies":
            self.push_screen(WikiCopies(), self.copy_changed)
            return
        if key in ("gem", "item") and (not source.root or source.game != 2):
            self.pending_resource = key
            setup = Manage()
            self.push_screen(setup, self.managed)
            setup.call_after_refresh(lambda: setup.message.show("Select local PoE 2 data first."))
            return
        if key == "wiki":
            self.push_screen(WikiUpdates())
            return
        if key in ("draft", "compare"):
            self.push_screen(WikiUpdates(key))
            return
        if key.startswith(("compare:", "draft:", "module:")):
            group = key.partition(":")[0]
            if source.game == 1:
                initial = "draft:module" if group == "module" else key
            else:
                initial = "draft" if group == "module" else group
            self.push_screen(
                task_screen(source, key),
                lambda _: self.push_screen(WikiUpdates(initial=initial)),
            )
            return
        if key in RESOURCES or key == "all":
            self.session.recent = [key, *[k for k in self.session.recent if k != key]][:3]
            self.push_screen(Browser(key))

    def managed(self, menu: Manage | None = None) -> None:
        if self.session.reader:
            self.login_status.display = False
        self.header.refresh_icon()
        if self.gems and not self.session.names:
            self.gems.invalidate()
        self.update_home("Preferences saved." if menu and menu.saved else "")
        pending, self.pending_resource = self.pending_resource, None
        if pending and self.session.source.root and self.session.source.game == 2:
            self.navigate(pending)

    def copy_changed(self, selection: Path | Literal["live"] | None) -> None:
        if selection == "live":
            self.update_home("Live wiki selected.")
        elif selection is not None:
            self.update_home("Offline copy selected.")

    def confirm_browser(self, url: str) -> None:
        if not self.session.offline:
            self.push_screen(
                Confirm(
                    "Open external browser?",
                    f"Your browser will open:\n{url}",
                    "Open website",
                    kind="external",
                ),
                lambda yes: self.open_url(url) if yes and not self.session.offline else None,
            )

    async def run_wiki_task(self, argv: tuple[str, ...]) -> Result:
        if self.session.offline and "--live" in argv:
            raise ValueError("Wiki access is disabled offline.")
        if self.runner is run_cli and "--login-reader" in argv:
            return await run_cli(argv, durable=True, reader=self.session.reader)
        return await self.runner(argv, durable=True)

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
        if self.write_task:
            return
        # Quitting leaves every stacked review, not just the visible one.
        warnings = []
        for screen in reversed(self.screen_stack):
            if isinstance(screen, DiscardMarks):
                return
            if message := getattr(screen, "unsaved_marks", ""):
                warnings.append(message)
            guard = getattr(screen, "guard_quit", None)
            if guard and guard():
                return
        if warnings:
            self.push_screen(
                DiscardMarks("\n".join(warnings), quit_app=True),
                lambda discard: self.exit() if discard else None,
            )
            return
        await super().action_quit()

    async def on_unmount(self) -> None:
        try:
            if self.gems:
                await self.gems.close()
            await self.renderer.close()
            if self.write_task:
                await self.write_task
        finally:
            self.session.reader = None
