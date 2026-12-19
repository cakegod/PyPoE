"""Local source selection, verification and explicit downloads."""

from __future__ import annotations

import asyncio
import shlex
from dataclasses import replace
from functools import partial
from typing import TYPE_CHECKING, ClassVar, cast, final

from textual.containers import VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Input, OptionList, Static
from textual.widgets.option_list import Option
from typing_extensions import override

from pypoe.game.source.builds import PatchVersion
from pypoe.game.source.discovery import cached_roots
from pypoe.support.arguments import single_value
from pypoe.support.settings import LANGUAGES, PREFERENCE_KEYS, SETTING_LABELS
from pypoe.tui.apptypes import app_node, app_of
from pypoe.tui.calls import cancel_workers, require_scheduled, stop_event
from pypoe.tui.choices import ActionMenu
from pypoe.tui.chrome import CommandLabel, HeaderLine, NavigationLabel, navigation_label
from pypoe.tui.controls import Confirm, Confirmation, Matches, SingleInput, command_option
from pypoe.tui.feedback import GLOBAL_KEYS, KeyBar, RowActions, StatusLine
from pypoe.tui.preview import literal
from pypoe.tui.reader_login import ReaderSetup
from pypoe.tui.readout import Readout, plain_text
from pypoe.tui.session import ICON_STYLES, Session, Source
from pypoe.wiki import contract

if TYPE_CHECKING:
    from pathlib import Path

    from textual.app import ComposeResult
    from textual.binding import BindingType

    from pypoe.tui.apptypes import CallbackFlag


PREFERENCES = (
    ("language", SETTING_LABELS["language"], "settings language locale translation"),
    ("theme", SETTING_LABELS["theme"], "settings appearance theme colors contrast"),
    ("icons", SETTING_LABELS["icons"], "settings unicode font symbols"),
    (
        "artwork_bundles",
        SETTING_LABELS["artwork_bundles"],
        "settings artwork downloads local cdn",
    ),
)
ACTIONS = (
    ("account", "Wiki account", "settings bot login credentials sign in"),
    ("reference", "CLI reference", "help guide commands manual"),
)
ACTION_KEYS = tuple(key for key, _, _ in ACTIONS)


_POE2 = 2


def settings_rows() -> list[tuple[str, str, str]]:
    """The settings menu and Home index share labels, order and availability.

    Returns:
        The computed value.
    """
    return [*PREFERENCES, *ACTIONS]


class _ManageInteractionMixin:
    """Cohesive screen behavior extracted from Manage."""

    def edited_settings(self) -> set[str]:
        owner = cast("Manage", cast("object", self))
        settings = owner.session.settings()
        changed = {key for key, value in settings.items() if value != owner.original_settings[key]}
        changed.update(owner.session.repair_settings.intersection(settings))
        return changed

    def update_account(self) -> None:
        owner = cast("Manage", cast("object", self))
        owner.actions = owner.actions.replace_option_prompt(
            "account", owner.setting_label("account")
        )

    def setting_value(self, key: str) -> str:
        owner = cast("Manage", cast("object", self))
        reader = owner.session.reader
        return {
            "language": owner.session.source.language,
            "theme": "On" if owner.session.theme == "contrast" else "Off",
            "account": "Unavailable offline"
            if owner.session.offline
            else reader.user
            if reader
            else "Signing in…"
            if app_of(owner).restoring_reader
            else "Signed out",
            "icons": ICON_STYLES[owner.session.icons],
            "artwork_bundles": owner.session.artwork_bundle_label,
            "reference": "Commands and examples",
        }[key]

    def setting_label(self, key: str) -> CommandLabel | NavigationLabel:
        owner = cast("Manage", cast("object", self))
        value = plain_text(owner.setting_value(key))
        title = owner.labels[key].ljust(owner.column)
        if key in ACTION_KEYS:
            return CommandLabel(key, title, hint=value)
        return navigation_label(key, title, value)

    def action_help(self) -> None:
        owner = cast("Manage", cast("object", self))
        if owner.mode not in {"busy", "download"}:
            app_of(owner).action_context_help()

    def on_resize(self) -> None:
        owner = cast("Manage", cast("object", self))
        require_scheduled(owner.call_after_refresh(owner.update_source_keys), "refresh callback")

    def on_descendant_focus(self) -> None:
        owner = cast("Manage", cast("object", self))
        owner.update_source_keys()

    def update_source_keys(self) -> None:
        owner = cast("Manage", cast("object", self))
        if owner.settings or owner.mode != "menu":
            return
        owner.summary.can_focus = bool(owner.summary.max_scroll_y)
        if owner.summary.has_focus and not owner.summary.can_focus:
            owner.actions = owner.actions.focus()
        if owner.summary.has_focus:
            move = "↑↓ Scroll  Tab Actions"
        else:
            move = "↑↓ Move" + ("  Tab Source" if owner.summary.can_focus else "")
        owner.keys.update(f"{move}  Esc Back  F1 Help  Ctrl+Q Quit")
        owner.update_row_actions()

    def update_row_actions(self) -> None:
        owner = cast("Manage", cast("object", self))
        if owner.mode == "confirm":
            owner.row_actions.update(Confirmation.ROW)
            return
        if owner.mode != "menu":
            owner.row_actions.update("")
            return
        option = owner.actions.highlighted_option
        if not owner.settings:
            if owner.summary.has_focus or option is None:
                owner.row_actions.update("")
            elif isinstance(option.prompt, CommandLabel):
                owner.row_actions.update("Enter")
            else:
                owner.row_actions.update("Enter Select")
            return
        verb = (
            "Save"
            if option and option.id == "save"
            else "Change"
            if option and option.id in PREFERENCE_KEYS
            else "Open"
        )
        owner.row_actions.update(f"Enter {verb}")

    def prompt(self, mode: str, hint: str, value: str = "") -> None:
        owner = cast("Manage", cast("object", self))
        owner.mode = mode
        owner.actions.display = False
        owner.field.rejected = None
        owner.field.value = value
        owner.summary.can_focus = False
        owner.field.border_title = hint
        owner.field.display = True
        owner.field = owner.field.focus()
        owner.message.show("")
        owner.row_actions.update("")
        verb = {
            "folder": "Use folder",
            "identify": "Use build",
            "specific": "Review download",
            "tables": "Verify tables",
        }[mode]
        owner.keys.update(f"Enter {verb}  Esc Cancel  F1 Help  Ctrl+Q Quit")

    def on_option_list_option_highlighted(self) -> None:
        owner = cast("Manage", cast("object", self))
        if owner.mode == "menu":
            owner.update_row_actions()

    def busy(self, message: str) -> None:
        owner = cast("Manage", cast("object", self))
        owner.mode = "busy"
        owner.actions.display = owner.field.display = False
        owner.message.show(message, "working")
        owner.row_actions.update("")
        owner.keys.update("Esc Cancel")


@final
class Manage(_ManageInteractionMixin, ModalScreen[None]):
    header: HeaderLine
    actions: Matches
    info: Static
    summary: VerticalScroll
    confirmation: Confirmation
    field: SingleInput
    message: StatusLine
    row_actions: RowActions
    keys: KeyBar
    session: Session
    original_source: Source
    original_settings: dict[str, str]
    labels: dict[str, str]
    column: int
    roots: tuple[Path, ...]
    BINDINGS: ClassVar[list[BindingType]] = [
        ("escape", "back", "Back"),
        ("f1", "help", "Help"),
    ]
    AUTO_FOCUS = "#actions"
    DEFAULT_CSS = """
    Manage #summary { height: auto; max-height: 5; }
    Manage.compact #summary { max-height: 2; }
    Manage #status { max-height: 5; }
    Manage.compact #status { max-height: 2; }
    Manage.confirming #summary { height: 1fr; max-height: 100%; }
    Manage #summary:focus { border-left: solid $accent; }
    Manage #status.working { max-height: 5; }
    """
    help_text = (
        "Choose a cached build or add a local folder. Identifying a build does not verify its files. "
        "Verification checks the local manifest. Review the destination before confirming a download. "
        "Your game and folder selection apply to this session."
    )

    def __init__(self, *, settings: bool = False) -> None:
        super().__init__()
        self.session = Session()
        self.settings = settings
        if settings:
            self.help_text = (
                "Choose a preference to preview it. Save changes stores every pending preference; "
                "Esc restores the saved values. Wiki account actions apply immediately and are not "
                "part of Save changes; signing out lasts for this session. Game bundles controls "
                "whether artwork checks may download missing files from the PoE 2 CDN. "
                "CLI reference is read-only."
            )
        self.mode = "menu"
        self.pending = ""
        self.saved = False
        self.save_error = ""

        self.actions = Matches(markup=False)
        self.column = 0
        self.confirmation = Confirmation()
        self.field = SingleInput()
        self.header = HeaderLine("", "")
        self.info = Static(markup=False)
        self.keys = KeyBar("")
        self.labels = {}
        self.message = StatusLine(markup=False)
        self.original_settings = {}
        self.original_source = Source()
        self.roots = ()
        self.row_actions = RowActions()
        self.summary = VerticalScroll()

    @override
    def compose(self) -> ComposeResult:
        self.header = HeaderLine(
            "Settings" if self.settings else "Game data", "settings" if self.settings else "data"
        )
        yield self.header
        self.actions = Matches(id="actions", classes="inline-actions", markup=False)
        self.actions.border_title = "" if self.settings else "Builds and actions"
        yield self.actions
        self.info = Static(markup=False, id="info")
        self.summary = VerticalScroll(self.info, id="summary", can_focus=False)
        yield self.summary
        self.confirmation = Confirmation(markup=False)
        self.confirmation.display = False
        self.confirmation.details = self.summary
        yield self.confirmation
        self.field = SingleInput(select_on_focus=True)
        self.field.display = False
        yield self.field
        self.message = StatusLine(markup=False, id="status")
        yield self.message
        self.row_actions = RowActions(id="row-actions")
        yield self.row_actions
        self.keys = KeyBar(id="keys")
        yield self.keys

    def on_mount(self) -> None:
        self.session = app_of(self).session
        self.original_source = self.session.source
        self.original_settings = self.session.settings()
        warning = (
            self.session.settings_repair_warning if self.settings else self.session.source_warning
        )
        if warning.startswith("No game data found."):
            warning = ""  # The folder action is already the first option.
        self.refresh_menu(warning, "warning")
        if not self.settings:
            self.watch(self.summary, "virtual_size", self.update_source_keys, init=False)

        if self.settings and not self.session.offline and app_of(self).restoring_reader:
            self.watch(app_node(self), "restoring_reader", self.update_account, init=False)

    def refresh_menu(self, message: str = "", kind: str = "info", *, selected: str = "") -> None:
        self.save_error = ""
        require_scheduled(self.remove_class("confirming"), "class update")
        self.mode = "menu"
        self.summary.scroll_home(animate=False)
        self.confirmation.display = False
        self.actions.display = True
        self.field.display = False
        source = self.session.source
        self.header.context.update(source.build_label if self.settings else source.summary)
        if self.settings:
            options, info, message, kind = self._settings_menu_options(message, kind)
        else:
            options, info, message, kind, selected = self._source_menu_options(
                message, kind, selected
            )
        self.info.update(plain_text(info))
        self.actions = self.actions.set_options(options)
        self.actions.restore(selected or None)
        self.actions = self.actions.focus()
        self.update_row_actions()
        self.message.show(plain_text(message), kind)

    def _settings_menu_options(
        self, message: str, kind: str
    ) -> tuple[list[Option | None], str, str, str]:
        dirty = bool(self.edited_settings())
        info = "Unsaved changes" if dirty else ""
        self.summary.display = False
        self.actions.border_title = info
        rows = settings_rows()
        self.labels = {key: title for key, title, _ in rows}
        self.column = max(map(len, self.labels.values())) + 2
        options: list[Option | None] = [
            Option(self.setting_label(key), id=key) for key, _, _ in PREFERENCES
        ]
        options.append(None)
        options.extend(Option(self.setting_label(key), id=key) for key, _, _ in ACTIONS)
        if dirty:
            options.extend(
                (None, Option(CommandLabel("save", "Save changes".ljust(self.column)), id="save"))
            )
        back = "Esc Discard changes" if dirty else "Esc Back"
        self.keys.update(f"↑↓ Move  {back}  {GLOBAL_KEYS}")
        if not message:
            message = self.session.settings_repair_warning
            kind = "warning" if message else kind
        return options, info, message, kind

    def _source_cache_options(
        self, source: Source, selected: str
    ) -> tuple[list[Option | None], str]:
        options: list[Option | None] = []
        for index, root in enumerate(self.roots):
            active = root == source.selected
            if active and not selected:
                selected = f"cache{index}"
            options.append(
                Option(
                    navigation_label(
                        "active" if active else "pending",
                        plain_text(root.name),
                        plain_text(f"  {'Active' if active else 'Cached'}  {root.parent}"),
                    ),
                    id=f"cache{index}",
                )
            )
        return options, selected

    def _source_action_options(self, source: Source) -> list[Option | None]:
        options: list[Option | None] = [
            command_option("folder", "Add game or build folder…", "edit")
        ]
        if source.root and not source.build:
            options.append(command_option("identify", "Identify unknown build…", "edit"))
        if source.root and source.build == source.root.name:
            options.extend(
                (
                    command_option("verify", "Verify active build", "run"),
                    command_option("tables", "Verify selected tables…", "table"),
                )
            )
        options.append(command_option("switch", f"Switch to PoE {3 - source.game}"))
        if not self.session.offline:
            options.append(None)
            options.extend(
                (
                    command_option("latest", "Check latest build online…", "live"),
                    command_option("specific", "Download specific build…", "download"),
                )
            )
        return options

    def _source_menu_options(
        self, message: str, kind: str, selected: str
    ) -> tuple[list[Option | None], str, str, str, str]:
        source = self.session.source
        self.summary.display = True
        self.actions.border_title = "Builds and actions"
        try:
            self.roots = cached_roots(poe2=source.game == _POE2)
        except OSError as exc:
            self.roots = ()
            message = str(exc)
        info = f"Folder: {source.root}\n" if source.root else ""
        info += f"Default build {self.session.default} · {len(self.roots)} cached"
        if self.session.offline:
            info += " · Offline"
        options, selected = self._source_cache_options(source, selected)
        if options:
            options.append(None)
        options.extend(self._source_action_options(source))
        require_scheduled(self.call_after_refresh(self.update_source_keys), "refresh callback")
        return options, info, message, kind, selected

    def _perform_setting_action(self, action: str) -> None:
        if action == "save":
            self.action_save()
        elif action == "reference":
            from pypoe.tui.reference import CLIReference

            require_scheduled(app_of(self).push_screen(CLIReference()), "screen change")
        elif action == "account":
            self.open_account()
        elif action in PREFERENCE_KEYS:
            self.open_choice(action)

    def _perform_source_action(self, action: str, option_index: int) -> None:
        source = self.session.source
        if action.startswith("cache"):
            self.session.select(str(self.roots[option_index]))
            require_scheduled(self.dismiss(), "screen dismissal")
        elif action == "switch":
            self.session.discover(3 - source.game)
            warning = self.session.warning
            self.refresh_menu(
                "" if warning.startswith("No game data found.") else warning, "warning"
            )
        elif action == "verify":
            self.verify(())
        elif action == "latest":
            require_scheduled(
                app_of(self).push_screen(
                    Confirm(
                        "Check latest build?",
                        f"Ask data.exiledata.dev for the latest PoE {source.game} version. Downloading files requires separate approval.",
                        "Check version online",
                    ),
                    self.check_latest,
                ),
                "screen change",
            )
        elif action == "specific":
            self.prompt(action, "Build number", self.session.default)
        elif action == "folder":
            self.prompt(action, "Game or build folder")
        elif action == "identify":
            self.prompt(action, "Exact build for this folder (not verified)")
        elif action == "tables":
            self.prompt(action, "Comma-separated table names")

    def _perform_action(self, action: str, option_index: int) -> None:
        if self.settings:
            self._perform_setting_action(action)
        else:
            self._perform_source_action(action, option_index)

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        if self.mode == "confirm" and self.confirmation.accepts(event):
            if event.option_id == "confirm":
                self.action_download()
            else:
                self.action_back()
            return
        if self.mode != "menu" or not self.actions.accepts(event):
            return
        action = event.option.id or ""
        try:
            self._perform_action(action, event.option_index)
        except (ValueError, RuntimeError, OSError) as exc:
            self.refresh_menu(str(exc), "error")

    def on_input_submitted(self, event: Input.Submitted) -> None:
        stop_event(event)
        if not self.is_active or not self.field.has_focus:
            return
        try:
            self._submit_value(single_value(event.value))
        except (ValueError, RuntimeError, OSError) as exc:
            self.message.show(plain_text(str(exc)), "error")

    def _submit_value(self, value: str) -> None:
        if self.mode == "folder":
            self.session.select(value)
            if self.session.source.build:
                require_scheduled(self.dismiss(), "screen dismissal")
            else:
                self.refresh_menu("Folder selected. Build unknown.", "warning", selected="identify")
        elif self.mode == "identify":
            self.session.select(str(self.session.source.directory()), PatchVersion(value).value)
            require_scheduled(self.dismiss(), "screen dismissal")
        elif self.mode == "specific":
            self.confirm(PatchVersion(value).value)
        elif self.mode == "tables":
            self.verify(tuple(part.strip() for part in value.split(",")))

    def verify(self, tables: tuple[str, ...]) -> None:
        source = self.session.source
        root = source.directory()
        if source.build != root.name:
            raise ValueError("Verify requires a versioned cache folder.")
        argv = contract.build_verify(
            game=source.game, patch=root.name, cache_dir=root.parent, tables=tables
        ).argv
        self.busy("Checking against the local manifest…")
        require_scheduled(
            self.run_worker(
                self.run_build(argv, retry_tables=self.field.value if tables else ""), group="check"
            ),
            "background worker",
        )

    def check_latest(self, approved: CallbackFlag | None) -> None:
        if approved and self.is_active and not self.session.offline:
            self.busy("Looking up the live build…")
            require_scheduled(self.run_worker(self.latest, group="check"), "background worker")

    async def latest(self) -> None:
        from pypoe.game.source.fetch import FetchGame, latest_build

        try:
            with self.message.activity("Looking up the live build", keys=self.keys):
                patch = await asyncio.to_thread(latest_build, FetchGame(self.session.source.game))
            self.confirm(patch.value)
        except (RuntimeError, ValueError, OSError) as exc:
            self.refresh_menu(str(exc), "error")

    def confirm(self, build: str) -> None:
        self.pending = build
        self.mode = "confirm"
        self.actions.display = self.field.display = False
        size = (
            "About 710 MiB for the default PoE 2 build. Actual size varies."
            if self.session.source.game == _POE2
            else "Size varies by build and is not known in advance."
        )
        self.info.update(
            plain_text(
                f"Download PoE {self.session.source.game} build {build} from poecdn.com?\n{size}\nMissing files will be added and damaged files may be replaced.\n\n{self.session.cache / build}"
            )
        )
        require_scheduled(self.add_class("confirming"), "class update")
        self.summary.can_focus = False
        self.confirmation.display = True
        self.confirmation.offer("Download build")
        self.summary.scroll_home(animate=False)
        self.message.show("")
        self.row_actions.update(Confirmation.ROW)
        self.keys.update(Confirmation.HINT)

    def action_download(self) -> None:
        if self.mode != "confirm" or self.session.offline or not self.is_active:
            return
        self.mode = "download"
        self.confirmation.display = False
        require_scheduled(self.remove_class("confirming"), "class update")
        self.info.update(
            f"PoE {self.session.source.game} · Installing {self.pending}\nDownload missing files and verify integrity"
        )
        self.summary.scroll_home(animate=False)
        self.row_actions.update("")
        self.keys.update("Writing files. Back and quit locked.")
        argv = (
            "build",
            "download",
            "--game",
            str(self.session.source.game),
            "--patch",
            self.pending,
            "--cache-dir",
            str(self.session.cache),
        )
        app_of(self).write_task = asyncio.create_task(self.run_build(argv, download=True))

    async def _build_result(self, argv: tuple[str, ...], *, download: bool) -> tuple[str, str]:
        with self.message.activity(
            "Resolving build" if download else "Checking manifest", keys=self.keys
        ):
            result = await app_of(self).runner(argv, durable=download)
        text = literal(result.stdout) + "\n" + literal(result.stderr)
        if result.returncode or not result.stdout.strip():
            return "No successful result", text
        if download:
            self.session.select(str(self.session.cache / self.pending))
            self.session.names.clear()
            return "Download complete", text
        return "Checked against the local manifest", text

    async def run_build(
        self, argv: tuple[str, ...], *, download: bool = False, retry_tables: str = ""
    ) -> None:
        try:
            title, text = await self._build_result(argv, download=download)
        except (RuntimeError, ValueError, OSError) as exc:
            title, text = "Could not finish", str(exc) or "Timed out"
        finally:
            if download:
                app_of(self).write_task = None
        success = title in {"Download complete", "Checked against the local manifest"}
        if retry_tables and not success:
            self.prompt("tables", "Comma-separated table names", retry_tables)
        else:
            self.refresh_menu(title, "success" if success else "error")
        require_scheduled(
            app_of(self).push_screen(
                Readout(
                    title,
                    plain_text(text + "\n\n" + shlex.join(("pypoe", *argv))),
                    outcome="success" if success else "error",
                )
            ),
            "screen change",
        )

    def locate(self, key: str) -> None:
        """Home shortcuts land on the same Settings row everywhere."""
        self.actions.restore(key)

    def open_choice(self, key: str) -> None:
        current, options = {
            "language": (
                self.session.source.language,
                [(language, language) for language in LANGUAGES],
            ),
            "theme": (
                self.session.theme,
                [("wraeclast", "Off"), ("contrast", "On")],
            ),
            "icons": (
                self.session.icons,
                [(value, label) for value, label in ICON_STYLES.items()],
            ),
            "artwork_bundles": (
                "download" if self.session.artwork_download else "local",
                [
                    ("local", "Local bundles only"),
                    ("download", "Download missing bundles"),
                ],
            ),
        }[key]
        rows = [
            (value, label + (" · Current" if value == current else ""), "")
            for value, label in options
        ]
        require_scheduled(
            app_of(self).push_screen(
                ActionMenu(self.labels[key], rows, kind=key, initial=current),
                partial(self.set_choice, key),
            ),
            "screen change",
        )

    def set_choice(self, key: str, choice: object) -> None:
        if not isinstance(choice, str) or not choice:
            return
        if key == "language":
            self.session.source = replace(self.session.source, language=choice)
        elif key == "theme":
            app_of(self).theme = self.session.theme = choice
            self.header.refresh_icon()
        elif key == "icons":
            self.session.icons = choice
            self.header.refresh_icon()
        elif key == "artwork_bundles":
            self.session.artwork_download = choice == "download"
        self.refresh_menu(selected=key)

    def open_account(self) -> None:
        if not (self.is_active and self.settings):
            return
        self.actions.highlighted = self.actions.get_option_index("account")
        if self.session.offline:
            self.message.show("Wiki account setup is unavailable offline.", "warning")
            return
        require_scheduled(
            app_of(self).push_screen(ReaderSetup(), self.account_changed), "screen change"
        )

    def account_changed(self, changed: CallbackFlag | None) -> None:
        if changed:
            reader = self.session.reader
            message = (
                f"Signed in as {reader.user} · account applies immediately"
                if reader
                else "Signed out for this session · account applies immediately"
            )
            self.refresh_menu(message, "success", selected="account")

    @property
    def unsaved_marks(self) -> str:
        if self.settings and self.mode == "menu" and self.edited_settings():
            return "Unsaved preference changes."
        return ""

    def action_save(self) -> None:
        if self.settings and self.mode == "menu":
            try:
                self.session.persist(only=self.edited_settings())
                self.saved = True
                require_scheduled(self.dismiss(), "screen dismissal")
            except (ValueError, RuntimeError, OSError) as exc:
                self.save_error = plain_text(str(exc))
                self.message.show("Save failed. Your changes are still here.", "error")
                self.keys.update("↑↓ Move  Esc Discard changes  F1 Details  Ctrl+Q Quit")
                self.actions.restore("save")
                self.update_row_actions()

    def action_back(self) -> None:
        if self.mode == "menu":
            if self.settings:
                self.session.source = self.original_source
                self.session.theme = self.original_settings["theme"]
                self.session.icons = self.original_settings["icons"]
                self.session.artwork_download = (
                    self.original_settings["artwork_bundles"] == "download"
                )
                app_of(self).theme = self.session.theme
            require_scheduled(self.dismiss(), "screen dismissal")
        elif self.mode != "download":
            cancel_workers(self, "check")
            previous = self.actions.highlighted_option
            self.refresh_menu(selected=previous.id if previous and previous.id else "")
