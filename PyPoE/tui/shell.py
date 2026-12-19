"""Home and navigation for the optional terminal application."""

from __future__ import annotations

import asyncio
import os
import sys
from contextlib import suppress
from typing import TYPE_CHECKING, ClassVar, final

from textual import events, work
from textual.reactive import reactive
from textual.screen import ModalScreen
from textual.widgets import Input, OptionList
from textual.widgets.option_list import Option
from typing_extensions import override

from PyPoE.export.resources import ALL_RESOURCES, RESOURCES
from PyPoE.support.bot_login import BotLogin
from PyPoE.tui.apptypes import app_of
from PyPoE.tui.browser import Browser
from PyPoE.tui.calls import require_scheduled, stop_event
from PyPoE.tui.choices import ActionMenu, matches_query, ranked_choices
from PyPoE.tui.chrome import (
    CONTRAST_THEME,
    POE_THEME,
    SHELL_CSS,
    HeaderLine,
    SourceLabel,
    destination_kind,
    navigation_label,
    use_theme_app,
)
from PyPoE.tui.comparison_cache import ComparisonCache
from PyPoE.tui.controls import Confirm, DiscardMarks, Matches, TerminalApp
from PyPoE.tui.feedback import GLOBAL_KEYS, KeyBar, RowActions, StatusLine, shortcut_help
from PyPoE.tui.gem_reader import GemReader
from PyPoE.tui.icons import use_icon_app
from PyPoE.tui.manage import Manage, settings_rows
from PyPoE.tui.preview import save_result
from PyPoE.tui.reader_login import ReaderSetup
from PyPoE.tui.readout import Readout, plain_text
from PyPoE.tui.runner import Result, Runner, run_cli, run_publication
from PyPoE.tui.session import PublisherLogin, Session
from PyPoE.tui.wiki_card import GemRenderer
from PyPoE.tui.wiki_updates import open_wiki, task_verb, wiki_destinations

if TYPE_CHECKING:
    from pathlib import Path

    from textual.app import ComposeResult
    from textual.binding import BindingType
    from textual_image.widget import AutoImage, SixelImage, TGPImage

    from PyPoE.tui.review import ReviewScreen
    from PyPoE.tui.save import SaveNew
    from PyPoE.wiki.contract import ReleasePreview, ReleasePublication
    from PyPoE.wiki.release.review import Decision, Review, SavedSelection

HOME = {
    "browse": ("Browse", "Local game resources", "search resources"),
    "export": ("Export", "Save local drafts", "draft save generate"),
    "wiki": ("Wiki", "Compare and review", "tools"),
    "data": (
        "Game data",
        "Builds and installations",
        "version build download verify folder cache install",
    ),
    "settings": ("Settings", "Language, display, account", "preferences"),
}


_POE2 = 2


_MIN_HINT_WIDTH = 44


def browse_rows() -> list[tuple[str, str, str]]:
    return [
        (key, title, "uniques" if key == "unique" else key) for key, title in RESOURCES.items()
    ] + [("all", ALL_RESOURCES, "search")]


def destinations(session: Session, query: str = "") -> list[tuple[str, str, str]]:
    rows = [(key, title, terms) for key, (title, _, terms) in HOME.items()]
    rows.extend(browse_rows())
    rows.extend((f"setting:{key}", label, aliases) for key, label, aliases in settings_rows())
    rows.extend(wiki_destinations(session, query))
    return rows


@final
class Destinations(Matches):
    """Search navigates to the same screens as the visible hierarchy."""

    @override
    def on_resize(self) -> None:
        self.populate()
        super().on_resize()

    section = "browse"
    active_query = ""

    def populate(self) -> None:
        query = app_of(self).search.value.strip()
        current = self.highlighted_option
        if current and not self.active_query:
            self.section = current.id or self.section
        options: list[Option] = []
        session = app_of(self).session
        if query:
            for key, label, aliases in ranked_choices(destinations(session, query), query):
                if matches_query(query, label, aliases):
                    kind = destination_kind(key)
                    options.append(Option(navigation_label(kind, label), id=key))
            if not any(option.id == "all" for option in options):
                options.append(Option(navigation_label("all", ALL_RESOURCES), id="all"))
            selected = current.id if query == self.active_query and current else None
        else:
            for key, (title, description, _) in HOME.items():
                hint = description if self.size.width >= _MIN_HINT_WIDTH else ""
                options.append(Option(navigation_label(key, title.ljust(15), hint), id=key))
            selected = self.section
        self.active_query = query
        require_scheduled(self.set_options(options), "option update")
        self.restore(selected)


def _ioctl_cell_size(fd: int) -> tuple[int, int] | None:
    from array import array
    from fcntl import ioctl
    from termios import TIOCGWINSZ

    buffer = array("H", [0, 0, 0, 0])
    ioctl(fd, TIOCGWINSZ, buffer)
    rows, columns, screen_width, screen_height = buffer
    if rows and columns:
        return int(screen_width / columns), int(screen_height / rows)
    return None


def _terminal_cell_size() -> tuple[int, int]:
    """Read terminal cell pixels without consuming probe responses again.

    Returns:
        The terminal cell width and height in pixels.
    """
    width = height = 0
    with suppress(ImportError, OSError):
        if sys.__stdout__ is not None and sys.__stdout__.isatty():
            size = _ioctl_cell_size(sys.__stdout__.fileno())
            if size is not None:
                width, height = size
    if width == 0 or height == 0:
        env_width = os.environ.get("TEXTUAL_CELL_WIDTH", "")
        env_height = os.environ.get("TEXTUAL_CELL_HEIGHT", "")
        if env_width.isdigit() and env_height.isdigit():
            width = int(env_width)
            height = int(env_height)
    return (width or 10, height or 20)


@final
class Shell(TerminalApp):
    header: HeaderLine
    context: SourceLabel
    login_status: StatusLine
    home: Destinations
    notice: StatusLine
    warning: StatusLine
    search: Input
    row_actions: RowActions
    keys: KeyBar
    image_widget: type[AutoImage | SixelImage | TGPImage] | None
    HORIZONTAL_BREAKPOINTS: list[tuple[int, str]] | None = [(0, "slim"), (56, "wide")]
    VERTICAL_BREAKPOINTS: list[tuple[int, str]] | None = [(0, "compact"), (19, "regular")]
    restoring_reader = reactive(default=False)
    AUTO_FOCUS = "#home"
    BINDINGS: ClassVar[list[BindingType]] = [
        ("f1", "context_help", "Help"),
        ("f2", "open_settings", "Settings"),
    ]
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
        self.context = SourceLabel(markup=False)
        self.theme = self.session.theme
        use_theme_app(self)
        use_icon_app(self)
        self.runner = runner
        self.gems = GemReader() if runner is run_cli else None
        self.renderer = GemRenderer()
        self.initial = initial
        self.write_task: asyncio.Task[None] | None = None
        self.pending_resource: str | None = None
        self.image_widget = None
        self.cell_pixels = 8
        self.cell_height = 16
        self.sixel_height = 0
        self.wiki_cards: dict[str, bytes] = {}
        self.comparisons = ComparisonCache()
        self.header = HeaderLine("", "")
        self.home = Destinations()
        self.keys = KeyBar("")
        self.login_status = StatusLine(markup=False)
        self.notice = StatusLine(markup=False)
        self.row_actions = RowActions()
        self.search = Input()
        self.warning = StatusLine(markup=False)

    def prepare_graphics(self) -> None:
        """Probe before Textual takes over stdin; never display text as pixel art."""
        if self.session.offline:
            return
        try:
            from textual_image import renderable, widget
        except (ImportError, OSError):
            return
        if renderable.Image in {renderable.SixelImage, renderable.TGPImage}:
            cell_width, cell_height = _terminal_cell_size()
            self.cell_pixels = max(1, cell_width)
            self.cell_height = max(1, cell_height)
            if renderable.Image is renderable.SixelImage:
                self.sixel_height = self.cell_height
            self.image_widget = widget.Image

    @override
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
            require_scheduled(self.restore_reader(), "reader restore")
        if self.initial:
            self.navigate(self.initial)

    @work(description="Restore saved Wiki account")
    async def restore_reader(self) -> None:
        """Restore only the reader remembered for the selected site at launch."""
        site = self.session.source.site
        try:
            try:
                pair = await asyncio.to_thread(BotLogin.READER.for_game(site.game).load)
            except ValueError:
                return  # The native keyring is optional.
            if (
                not pair
                or self.session.offline
                or self.session.source.site != site
                or self.session.reader is not None
            ):
                return
            self.login_status.display = True
            try:
                with self.login_status.activity(f"Signing in to {site.label}", plain_text(pair[0])):
                    reader = await ReaderSetup.connect(*pair, site.game)
            except (ValueError, KeyError, OSError):
                self.login_status.show(
                    "Wiki sign-in failed. Reading anonymously. Retry in Settings → Wiki account.",
                    "warning",
                )
                return
            if (
                not self.session.offline
                and self.session.source.site == site
                and self.session.reader is None
            ):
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
        if event.widget in {self.home, self.search}:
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
            self.keys.update(f"Enter Open  ↓ List  Esc Back  {GLOBAL_KEYS}")
        else:
            self.row_actions.update("Enter Open")
            self.keys.update(f"↑↓ Move  {GLOBAL_KEYS}")

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input is self.search and event.value == self.search.value:
            self.filter_home()

    def on_key(self, event: events.Key) -> None:
        if self.screen is not self.home.screen:
            return
        if self.search.has_focus and event.key in {"up", "down"}:
            self.home = self.home.focus()
            stop_event(event)
        elif (self.search.has_focus or self.search.value) and event.key == "escape":
            self.search.value = ""
            self.home = self.home.focus()
            stop_event(event)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input is self.search and self.screen is self.home.screen:
            if event.value != self.search.value:
                return
            if self.home.highlighted_option:
                self.open_home(self.home.highlighted_option.id)

    def open_home(self, key: str | None) -> None:
        if key == "all":
            term = self.search.value.strip()
            if term.casefold() in {"all", "resources", ALL_RESOURCES.casefold(), "search all"}:
                term = ""
            self.session.positions[self.session.source, "all"] = (term, 0)
        if key in HOME:
            self.home.section = key
        elif key and key.startswith(("draft:", "module:")):
            self.home.section = "export"
        elif key and key.startswith("setting:"):
            self.home.section = "settings"
        else:
            self.home.section = "browse" if key in RESOURCES or key == "all" else "wiki"
        self.home = self.home.focus()
        self.search.value = ""
        self.navigate(key)

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        if self.home.accepts(event):
            self.open_home(event.option.id)

    def action_context_help(self) -> None:
        if self.write_task or isinstance(self.screen, Readout):
            return
        text = getattr(self.screen, "save_error", "") or getattr(self.screen, "help_text", None)
        if not text:
            text = (
                "Type a name to search local resources, or a task such as “compare gems” to go straight to it. "
                "Open a result to see its actions beside the preview.\n\n"
                "Choose Game data to use a local folder or download a build. "
                "Bundled unique items and table names work without setup.\n\n"
                "Export saves local drafts. Wiki compares pages and opens reviews. Publishing needs separate approval. "
                "Settings includes the CLI reference."
            )
        require_scheduled(
            self.push_screen(Readout("Help", shortcut_help(self.screen, text), kind="help")),
            "screen change",
        )

    @property
    def settings_open(self) -> bool:
        return any(isinstance(screen, Manage) and screen.settings for screen in self.screen_stack)

    def action_open_settings(self) -> None:
        current = self.screen
        if self.write_task or self.settings_open or isinstance(current, ModalScreen):
            return
        if current is self.home.screen:
            self.home = self.home.focus()
            self.search.value = ""
            self.home.section = "settings"
        menu = Manage(settings=True)
        require_scheduled(self.push_screen(menu, lambda _: self.managed(menu)), "screen change")

    def navigate(self, key: object) -> None:
        if not isinstance(key, str) or not key or self.screen is not self.home.screen:
            return
        self.notice.display = False
        if key == "browse":
            rows = browse_rows()
            recent = self.session.recent
            require_scheduled(
                self.push_screen(
                    ActionMenu(
                        "Browse", rows, kind="browse", initial=recent[0] if recent else None
                    ),
                    self.navigate,
                ),
                "screen change",
            )
            return
        if key in {"data", "settings"} or key.startswith("setting:"):
            settings = Manage(settings=key != "data")
            require_scheduled(
                self.push_screen(settings, lambda _: self.managed(settings)), "screen change"
            )
            if key.startswith("setting:"):
                require_scheduled(
                    settings.call_after_refresh(settings.locate, key.split(":")[1]),
                    "refresh callback",
                )
            return
        source = self.session.source
        if key in {"gem", "item"} and (not source.root or source.game != _POE2):
            self.pending_resource = key
            setup = Manage()
            require_scheduled(self.push_screen(setup, self.managed), "screen change")
            require_scheduled(
                setup.call_after_refresh(
                    lambda: setup.message.show("Select local PoE 2 data first.")
                ),
                "refresh callback",
            )
            return
        if key in RESOURCES or key == "all":
            self.session.recent = [key, *[k for k in self.session.recent if k != key]][:3]
            require_scheduled(self.push_screen(Browser(key)), "screen change")
        else:
            open_wiki(app_of(self), key)

    def managed(self, menu: Manage | None = None) -> None:
        if self.session.reader:
            self.login_status.display = False
        self.header.refresh_icon()
        if self.gems and not self.session.names:
            self.gems.invalidate()
        self.update_home("Preferences saved." if menu and menu.saved else "")
        self.notice = self.notice.refresh()
        self.warning = self.warning.refresh()
        self.login_status = self.login_status.refresh()
        pending, self.pending_resource = self.pending_resource, None
        if pending and self.session.source.root and self.session.source.game == _POE2:
            self.navigate(pending)

    def recheck(
        self, review: Review, topic: str, rows: tuple[Decision, ...], saved: SavedSelection | None
    ) -> None:
        from PyPoE.tui.wiki_updates import Recheck, WikiTask

        raw_build = review.report.get("build")
        build = raw_build if isinstance(raw_build, str) else None
        require_scheduled(
            self.push_screen(
                WikiTask(
                    self.session.source,
                    topic,
                    export=False,
                    direct=True,
                    selection=Recheck(review, rows, saved),
                    create=any(row.status == "Create" for row in rows),
                    build=build,
                )
            ),
            "screen change",
        )

    def confirm_changes(
        self, owner: ReviewScreen, preview: ReleasePreview, changes: list[Decision]
    ) -> None:
        from PyPoE.tui.publish import PublishBatch, SharedIconPicker
        from PyPoE.wiki.release.shared_icons import shared_icons

        if groups := shared_icons(changes):
            require_scheduled(
                self.push_screen(SharedIconPicker(preview, owner, changes, groups)), "screen change"
            )
        else:
            require_scheduled(
                self.push_screen(PublishBatch(preview, owner, changes)), "screen change"
            )

    def show_saved(self, owner: ReviewScreen, saved: SavedSelection) -> None:
        from PyPoE.tui.publish import SavedReview

        require_scheduled(self.push_screen(SavedReview(saved, owner)), "screen change")

    def check_artwork(self, decisions: list[Decision], build: str) -> None:
        from PyPoE.tui.artwork import Artwork

        require_scheduled(
            self.push_screen(Artwork(decisions=decisions, build=build)), "screen change"
        )

    def confirm_browser(self, url: str) -> None:
        if not self.session.offline:
            require_scheduled(
                self.push_screen(
                    Confirm(
                        "Open external browser?",
                        f"Your browser will open:\n{url}",
                        "Open website",
                        kind="external",
                    ),
                    lambda yes: self.open_url(url) if yes and not self.session.offline else None,
                ),
                "screen change",
            )

    async def run_wiki_task(self, argv: tuple[str, ...]) -> Result:
        if self.session.offline and ("--live" in argv or argv[:2] == ("wiki", "verify")):
            msg = "Wiki access is disabled offline."
            raise ValueError(msg)
        if self.runner is run_cli and "--login-reader" in argv:
            return await run_cli(argv, durable=True, reader=self.session.reader)
        return await self.runner(argv, durable=True)

    async def publish_reviewed(
        self, request: ReleasePublication, publisher: PublisherLogin
    ) -> Result:
        if self.session.offline:
            msg = "Publishing is disabled offline."
            raise ValueError(msg)
        self.comparisons.clear()
        if self.runner is run_cli:
            return await run_publication(request, publisher)
        return await self.runner(request.argv, durable=True)

    def start_save(self, dialog: SaveNew, target: Path, argv: tuple[str, ...]) -> None:
        if self.screen is not dialog or self.write_task:
            msg = "Return to the preview and try again."
            raise ValueError(msg)
        self.write_task = asyncio.create_task(self.save(dialog, target, argv))

    async def save(self, dialog: SaveNew, target: Path, argv: tuple[str, ...]) -> None:
        try:
            with dialog.status.activity("Creating local file", target.name):
                error, diagnostics = await save_result(self.runner, target, argv)
            if dialog.is_mounted:
                dialog.finish(error, diagnostics)
        finally:
            self.write_task = None

    @override
    async def action_quit(self) -> None:
        if self.write_task:
            return
        # Quitting leaves every stacked review, not just the visible one.
        warnings: list[str] = []
        for screen in reversed(self.screen_stack):
            if isinstance(screen, DiscardMarks):
                return
            if message := getattr(screen, "unsaved_marks", ""):
                warnings.append(message)
            guard = getattr(screen, "guard_quit", None)
            if guard and guard():
                return
        if warnings:
            require_scheduled(
                self.push_screen(
                    DiscardMarks("\n".join(warnings), quit_app=True),
                    lambda discard: self.exit() if discard else None,
                ),
                "screen change",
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
            self.session.close_readers()
