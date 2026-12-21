"""Home and navigation for the optional terminal application."""

from __future__ import annotations

import asyncio
import os
import sys
from contextlib import suppress
from typing import TYPE_CHECKING, ClassVar, final, override

from textual import events, work
from textual.reactive import reactive
from textual.screen import ModalScreen
from textual.widgets import Input, OptionList
from textual.widgets.option_list import Option

from pypoe.export.resources import ALL_RESOURCES, RESOURCES
from pypoe.support.bot_login import BotLogin
from pypoe.tui.apptypes import app_of
from pypoe.tui.browser import Browser
from pypoe.tui.calls import require_scheduled, stop_event
from pypoe.tui.choices import ActionMenu, matches_query, ranked_choices
from pypoe.tui.chrome import (
    CONTRAST_THEME,
    POE_THEME,
    SHELL_CSS,
    HeaderLine,
    SourceLabel,
    destination_kind,
    navigation_label,
    use_theme_app,
)
from pypoe.tui.comparison_cache import ComparisonCache
from pypoe.tui.controls import Confirm, DiscardMarks, Matches, TerminalApp
from pypoe.tui.feedback import GLOBAL_KEYS, KeyBar, RowActions, StatusLine, shortcut_help
from pypoe.tui.gem_reader import GemReader
from pypoe.tui.icons import use_icon_app
from pypoe.tui.manage import Manage, settings_rows
from pypoe.tui.preview import save_result
from pypoe.tui.reader_login import ReaderSetup
from pypoe.tui.readout import Readout, plain_text
from pypoe.tui.runner import Result, Runner, run_cli, run_publication
from pypoe.tui.session import PublisherLogin, Session
from pypoe.tui.wiki_card import GemRenderer
from pypoe.tui.wiki_updates import open_wiki, task_verb, wiki_destinations

if TYPE_CHECKING:
    from pathlib import Path

    from textual.app import ComposeResult
    from textual.binding import BindingType
    from textual_image.widget import AutoImage, SixelImage, TGPImage

    from pypoe.tui.review import ReviewScreen
    from pypoe.tui.save import SaveNew
    from pypoe.wiki.contract import ReleasePreview, ReleasePublication
    from pypoe.wiki.release.review import Decision, Review, SavedSelection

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
        if bool(current) and not bool(self.active_query):
            self.section = current.id or self.section
        options: list[Option] = []
        session = app_of(self).session
        if bool(query):
            for key, label, aliases in ranked_choices(destinations(session, query), query):
                if matches_query(query, label, aliases):
                    kind = destination_kind(key)
                    options.append(Option(navigation_label(kind, label), id=key))
            if not any(option.id == "all" for option in options):
                options.append(Option(navigation_label("all", ALL_RESOURCES), id="all"))
            selected = current.id if bool(query == self.active_query and current) else None
        else:
            for key, (title, description, _) in HOME.items():
                hint = description if self.size.width >= _MIN_HINT_WIDTH else ""
                options.append(Option(navigation_label(key, title.ljust(15), hint), id=key))
            selected = self.section
        self.active_query = query
        require_scheduled(self.set_options(options), "option update")
        self.restore(selected)


def _ioctl_cell_size(fd: int) -> tuple[int, int] | None:
    if sys.platform == "win32":
        return None
    from array import array
    from fcntl import ioctl
    from termios import TIOCGWINSZ

    buffer = array("H", [0, 0, 0, 0])
    ioctl(fd, TIOCGWINSZ, buffer)
    rows, columns, screen_width, screen_height = buffer
    if bool(bool(rows) and columns):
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


def _owner(widget: object) -> Shell:
    if not isinstance(widget, Shell):
        raise TypeError("Expected a Shell host.")
    return widget


class _ShellHomeMixin:
    """Cohesive screen behavior extracted from Shell."""

    def prepare_graphics(self) -> None:
        """Probe before Textual takes over stdin; never display text as pixel art."""
        owner = _owner(self)
        if owner.session.offline:
            return
        try:
            from textual_image import renderable, widget
        except ImportError, OSError:
            return
        if renderable.Image in {renderable.SixelImage, renderable.TGPImage}:
            cell_width, cell_height = _terminal_cell_size()
            owner.cell_pixels = max(1, cell_width)
            owner.cell_height = max(1, cell_height)
            if renderable.Image is renderable.SixelImage:
                owner.sixel_height = owner.cell_height
            owner.image_widget = widget.Image

    def update_home(self, notice: str = "") -> None:
        owner = _owner(self)
        source = owner.session.source
        owner.filter_home()
        owner.context.update(source.summary)
        warning = owner.session.warning
        if not bool(warning) or warning.startswith("No game data found."):
            warning = "Choose Game data for setup" if not bool(source.root) else ""
        owner.notice.display = bool(notice)
        owner.notice.show(notice, "success")
        owner.warning.display = bool(warning)
        owner.warning.show(plain_text(warning), "warning")

    def filter_home(self) -> None:
        owner = _owner(self)
        owner.home.populate()
        owner.home_keys()

    def on_descendant_focus(self, event: events.DescendantFocus) -> None:
        owner = _owner(self)
        if event.widget in {owner.home, owner.search}:
            owner.home_keys()

    def on_option_list_option_highlighted(self, event: OptionList.OptionHighlighted) -> None:
        owner = _owner(self)
        if event.option_list is owner.home:
            owner.home_keys()

    def home_keys(self) -> None:
        owner = _owner(self)
        if bool(owner.search.value):
            move = "↓ Results" if owner.search.has_focus else "↑↓ Move"
            option = owner.home.highlighted_option
            verb = task_verb(option.id or "") if bool(option) else "Open"
            owner.row_actions.update(f"Enter {verb}")
            owner.keys.update(f"{move}  Esc Clear  {GLOBAL_KEYS}")
        elif owner.search.has_focus:
            owner.row_actions.update("")
            owner.keys.update(f"Enter Open  ↓ List  Esc Back  {GLOBAL_KEYS}")
        else:
            owner.row_actions.update("Enter Open")
            owner.keys.update(f"↑↓ Move  {GLOBAL_KEYS}")

    def on_input_changed(self, event: Input.Changed) -> None:
        owner = _owner(self)
        if event.input is owner.search and event.value == owner.search.value:
            owner.filter_home()

    def on_key(self, event: events.Key) -> None:
        owner = _owner(self)
        if owner.screen is not owner.home.screen:
            return
        if owner.search.has_focus and event.key in {"up", "down"}:
            owner.home = owner.home.focus()
            stop_event(event)
        elif (bool(owner.search.has_focus or owner.search.value)) and event.key == "escape":
            owner.search.value = ""
            owner.home = owner.home.focus()
            stop_event(event)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        owner = _owner(self)
        if event.input is owner.search and owner.screen is owner.home.screen:
            if event.value != owner.search.value:
                return
            if bool(owner.home.highlighted_option):
                owner.open_home(owner.home.highlighted_option.id)

    def open_home(self, key: str | None) -> None:
        owner = _owner(self)
        if key == "all":
            term = owner.search.value.strip()
            if term.casefold() in {"all", "resources", ALL_RESOURCES.casefold(), "search all"}:
                term = ""
            owner.session.positions[owner.session.source, "all"] = (term, 0)
        if key in HOME:
            owner.home.section = key
        elif bool(key) and key.startswith(("draft:", "module:")):
            owner.home.section = "export"
        elif bool(key) and key.startswith("setting:"):
            owner.home.section = "settings"
        else:
            owner.home.section = "browse" if key in RESOURCES or key == "all" else "wiki"
        owner.home = owner.home.focus()
        owner.search.value = ""
        owner.navigate(key)

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        owner = _owner(self)
        if owner.home.accepts(event):
            owner.open_home(event.option.id)

    def action_context_help(self) -> None:
        owner = _owner(self)
        if bool(owner.write_task) or isinstance(owner.screen, Readout):
            return
        text = getattr(owner.screen, "save_error", "") or getattr(owner.screen, "help_text", None)
        if not bool(text):
            text = (
                "Type a name to search local resources, or a task such as “compare gems” to go straight to it. "
                "Open a result to see its actions beside the preview.\n\n"
                "Choose Game data to use a local folder or download a build. "
                "Bundled unique items and table names work without setup.\n\n"
                "Export saves local drafts. Wiki compares pages and opens reviews. Publishing needs separate approval. "
                "Settings includes the CLI reference."
            )
        require_scheduled(
            owner.push_screen(Readout("Help", shortcut_help(owner.screen, text), kind="help")),
            "screen change",
        )

    def action_open_settings(self) -> None:
        owner = _owner(self)
        current = owner.screen
        if bool(owner.write_task) or owner.settings_open or isinstance(current, ModalScreen):
            return
        if current is owner.home.screen:
            owner.home = owner.home.focus()
            owner.search.value = ""
            owner.home.section = "settings"
        menu = Manage(settings=True)
        require_scheduled(owner.push_screen(menu, lambda _: owner.managed(menu)), "screen change")

    def managed(self, menu: Manage | None = None) -> None:
        owner = _owner(self)
        if bool(owner.session.reader):
            owner.login_status.display = False
        owner.header.refresh_icon()
        if bool(owner.gems) and not bool(owner.session.names):
            owner.gems.invalidate()
        owner.update_home("Preferences saved." if (bool(menu) and menu.saved) else "")
        owner.notice = owner.notice.refresh()
        owner.warning = owner.warning.refresh()
        owner.login_status = owner.login_status.refresh()
        pending, owner.pending_resource = owner.pending_resource, None
        if bool(pending) and bool(owner.session.source.root) and owner.session.source.game == _POE2:
            owner.navigate(pending)


@final
class Shell(_ShellHomeMixin, TerminalApp):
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
        self.HORIZONTAL_BREAKPOINTS = [(0, "slim"), (56, "wide")]
        self.VERTICAL_BREAKPOINTS = [(0, "compact"), (19, "regular")]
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
        if bool(self.initial):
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
                not bool(pair)
                or self.session.offline
                or self.session.source.site != site
                or self.session.reader is not None
            ):
                return
            self.login_status.display = True
            try:
                with self.login_status.activity(f"Signing in to {site.label}", plain_text(pair[0])):
                    reader = await ReaderSetup.connect(*pair, site.game)
            except ValueError, KeyError, OSError:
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

    @property
    def settings_open(self) -> bool:
        return any(isinstance(screen, Manage) and screen.settings for screen in self.screen_stack)

    def navigate(self, key: object) -> None:
        if not isinstance(key, str) or not bool(key) or self.screen is not self.home.screen:
            return
        self.notice.display = False
        if key == "browse":
            rows = browse_rows()
            recent = self.session.recent
            require_scheduled(
                self.push_screen(
                    ActionMenu(
                        "Browse", rows, kind="browse", initial=recent[0] if bool(recent) else None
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
        if key in {"gem", "item"} and (not bool(source.root) or source.game != _POE2):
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

    def recheck(
        self, review: Review, topic: str, rows: tuple[Decision, ...], saved: SavedSelection | None
    ) -> None:
        from pypoe.tui.wiki_updates import Recheck, WikiTask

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
        from pypoe.tui.publish import PublishBatch, SharedIconPicker
        from pypoe.wiki.release.shared_icons import shared_icons

        if bool(groups := shared_icons(changes)):
            require_scheduled(
                self.push_screen(SharedIconPicker(preview, owner, changes, groups)), "screen change"
            )
        else:
            require_scheduled(
                self.push_screen(PublishBatch(preview, owner, changes)), "screen change"
            )

    def show_saved(self, owner: ReviewScreen, saved: SavedSelection) -> None:
        from pypoe.tui.publish import SavedReview

        require_scheduled(self.push_screen(SavedReview(saved, owner)), "screen change")

    def check_artwork(self, decisions: list[Decision], build: str) -> None:
        from pypoe.tui.artwork import Artwork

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
                    lambda yes: (
                        self.open_url(url) if (bool(yes) and not self.session.offline) else None
                    ),
                ),
                "screen change",
            )

    async def run_wiki_task(self, argv: tuple[str, ...]) -> Result:
        if self.session.offline and ("--live" in argv or argv[:2] == ("wiki", "verify")):
            raise ValueError("Wiki access is disabled offline.")
        if self.runner is run_cli and "--login-reader" in argv:
            return await run_cli(argv, durable=True, reader=self.session.reader)
        return await self.runner(argv, durable=True)

    async def publish_reviewed(
        self, request: ReleasePublication, publisher: PublisherLogin
    ) -> Result:
        if self.session.offline:
            raise ValueError("Publishing is disabled offline.")
        self.comparisons.clear()
        if self.runner is run_cli:
            return await run_publication(request, publisher)
        return await self.runner(request.argv, durable=True)

    def start_save(self, dialog: SaveNew, target: Path, argv: tuple[str, ...]) -> None:
        if bool(self.screen is not dialog or self.write_task):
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

    @override
    async def action_quit(self) -> None:
        if bool(self.write_task):
            return
        # Quitting leaves every stacked review, not just the visible one.
        warnings: list[str] = []
        for screen in reversed(self.screen_stack):
            if isinstance(screen, DiscardMarks):
                return
            if bool(message := getattr(screen, "unsaved_marks", "")):
                warnings.append(message)
            guard = getattr(screen, "guard_quit", None)
            if bool(bool(guard) and guard()):
                return
        if bool(warnings):
            require_scheduled(
                self.push_screen(
                    DiscardMarks("\n".join(warnings), quit_app=True),
                    lambda discard: self.exit() if bool(discard) else None,
                ),
                "screen change",
            )
            return
        await super().action_quit()

    async def on_unmount(self) -> None:
        try:
            if bool(self.gems):
                await self.gems.close()
            await self.renderer.close()
            if bool(self.write_task):
                await self.write_task
        finally:
            self.session.close_readers()
