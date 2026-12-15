"""Local source selection, verification and explicit downloads."""

from __future__ import annotations

import asyncio
import shlex
from dataclasses import replace
from typing import TYPE_CHECKING

from textual.app import ComposeResult
from textual.containers import VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Input, OptionList, Static
from textual.widgets.option_list import Option

from PyPoE.cli import contract
from PyPoE.game.source.builds import PatchVersion
from PyPoE.game.source.discovery import cached_roots
from PyPoE.support.settings import LANGUAGES
from PyPoE.tui.app import Readout, _literal, plain_text
from PyPoE.tui.choices import ActionMenu
from PyPoE.tui.chrome import HeaderLine, navigation_label
from PyPoE.tui.controls import Confirm, Confirmation, Matches, SingleInput, single_value
from PyPoE.tui.feedback import KeyBar, StatusLine
from PyPoE.tui.icons import icon_slot
from PyPoE.tui.reader_login import ReaderSetup

if TYPE_CHECKING:
    from PyPoE.tui.shell import Shell


class Manage(ModalScreen[None]):
    app: Shell
    BINDINGS = [
        ("escape", "back", "Back"),
        ("f1", "help", "Help"),
        ("space", "toggle_card_preference", "Toggle"),
    ]
    AUTO_FOCUS = "#actions"
    DEFAULT_CSS = """
    Manage #summary { height: auto; max-height: 5; }
    Manage.compact #summary { max-height: 2; }
    Manage.compact #status { max-height: 2; }
    Manage.confirming #summary { height: 1fr; max-height: 100%; }
    Manage #summary:focus { border-left: solid $accent; }
    Manage #status.working { max-height: 5; }
    """
    help_text = (
        "Choose a cached build or add a local folder. Identifying a build does not verify its files. "
        "Verification checks the local manifest. Review the destination before confirming a download. "
        "Load cards loads cached and online cards automatically in graphics terminals. "
        "Choose Save changes to keep preferences. Esc discards unsaved display and language changes."
    )

    def __init__(self, settings: bool = False) -> None:
        super().__init__()
        self.settings = settings
        self.mode = "menu"
        self.pending = ""
        self.saved = False
        self.repair_language = False
        self.save_error = ""

    def compose(self) -> ComposeResult:
        self.header = HeaderLine(
            "Settings" if self.settings else "Game data", "settings" if self.settings else "data"
        )
        yield self.header
        self.actions = Matches(id="actions", markup=False)
        self.actions.border_title = "" if self.settings else "Builds and actions"
        yield self.actions
        self.info = Static(markup=False, id="info")
        self.summary = VerticalScroll(self.info, id="summary")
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
        self.keys = KeyBar(id="keys")
        yield self.keys

    def on_mount(self) -> None:
        self.session = self.app.session
        self.original_source = self.session.source
        self.original_theme = self.session.theme
        self.original_icons = self.session.icons
        self.original_cards = self.session.load_cards
        warning = self.session.language_warning if self.settings else self.session.source_warning
        if warning.startswith("No game data found."):
            warning = ""  # The folder action is already the first option.
        self.refresh_menu(warning, "warning")

    def action_help(self) -> None:
        if self.mode not in {"busy", "download"}:
            self.app.action_context_help()

    def refresh_menu(self, message: str = "", kind: str = "info", *, selected: str = "") -> None:
        self.save_error = ""
        self.remove_class("confirming")
        self.mode = "menu"
        self.summary.scroll_home(animate=False)
        self.confirmation.display = False
        self.actions.display = True
        self.field.display = False
        source = self.session.source
        self.header.context.update(source.summary)
        info = source.label
        options = []
        if self.settings:
            dirty = (
                self.repair_language
                or source.language != self.original_source.language
                or self.session.theme != self.original_theme
                or self.session.icons != self.original_icons
                or self.session.load_cards != self.original_cards
            )
            info = "Changes not saved" if dirty else ""
            self.summary.display = False
            self.actions.border_title = info

            def setting(key: str, label: str, value: str, *, link: bool = False) -> Option:
                return Option(navigation_label(key, label.ljust(14), value, link=link), id=key)

            options = [
                setting("language", "Language", source.language, link=True),
                setting("theme", "Appearance", self.session.theme.title()),
            ]
            if not self.session.offline:
                account = self.session.reader.user if self.session.reader else "Signed out"
                options.append(setting("account", "Wiki account", plain_text(account), link=True))
            icon_name = "Nerd Font" if self.session.icons == "nerd" else "Unicode"
            options.append(setting("icons", "Icons", icon_name))
            cards = self.session.load_cards
            options.append(
                Option(
                    navigation_label(
                        "on" if cards else "off", "Load cards".ljust(14), "On" if cards else "Off"
                    ),
                    id="cards",
                )
            )
            if source.game == 2:
                options.append(
                    Option(navigation_label("wiki", "Wiki preferences", link=True), id="wiki")
                )
            if dirty:
                options.append(Option(navigation_label("save", "Save changes"), id="save"))
            options.append(
                Option(navigation_label("back", "Cancel" if dirty else "Back"), id="cancel")
            )
            self.keys.update(
                "↑↓ Move  Enter Choose  F1 Help  " + ("Esc Cancel" if dirty else "Esc Back")
            )
        else:
            self.summary.display = True
            self.actions.border_title = "Builds and actions"
            try:
                self.roots = cached_roots(poe2=source.game == 2)
            except OSError as exc:
                self.roots = ()
                message = str(exc)
            info = f"Active: {source.root or 'No local folder'}\nDefault: {self.session.default}  ·  Cached: {len(self.roots)}"
            if self.session.offline:
                info += " · Offline"
            for i, root in enumerate(self.roots):
                active = root == source.selected
                if active:
                    selected = f"cache{i}"
                options.append(
                    Option(
                        navigation_label(
                            "active" if active else "pending",
                            plain_text(root.name),
                            plain_text(f"  {'Active' if active else 'Cached'}  {root.parent}"),
                        ),
                        id=f"cache{i}",
                    )
                )
            if options:
                options.append(None)
            options.append(
                Option(navigation_label("edit", "Add game or build folder…"), id="folder")
            )
            if source.root and not source.build:
                options.append(
                    Option(navigation_label("edit", "Identify unknown build…"), id="identify")
                )
            if source.root and source.build == source.root.name:
                options.extend(
                    [
                        Option(navigation_label("run", "Verify active build"), id="verify"),
                        Option(navigation_label("table", "Verify selected tables…"), id="tables"),
                    ]
                )
            options.append(
                Option(
                    navigation_label("switch", f"Switch to PoE {3 - source.game}"),
                    id="switch",
                )
            )
            if not self.session.offline:
                options.append(None)
                options.extend(
                    [
                        Option(navigation_label("data", "Check latest build online…"), id="latest"),
                        Option(
                            navigation_label("download", "Download specific build…"), id="specific"
                        ),
                    ]
                )
            self.keys.update("Enter Select  Tab Source  F1 Help  Esc Back")
        self.info.update(plain_text(info))
        self.actions.set_options(options)
        self.actions.highlighted = self.actions.get_option_index(selected) if selected else 0
        self.actions.focus()
        self.message.show(plain_text(message), kind)

    def prompt(self, mode: str, hint: str, value: str = "") -> None:
        self.mode = mode
        self.actions.display = False
        self.field.rejected = None
        self.field.value = value
        self.field.placeholder = hint
        self.field.display = True
        self.field.focus()
        self.message.show(hint)
        self.keys.update("Enter Apply  Esc Back")

    def action_toggle_card_preference(self) -> None:
        row = self.actions.highlighted_option
        if self.settings and self.actions.has_focus and row and row.id == "cards":
            self.actions.action_select()

    def on_option_list_option_highlighted(self) -> None:
        if self.settings and self.mode == "menu":
            row = self.actions.highlighted_option
            hint = "Space Toggle" if row and row.id == "cards" else "Enter Choose"
            back = "Cancel" if any(o.id == "save" for o in self.actions.options) else "Back"
            self.keys.update(f"↑↓ Move  {hint}  F1 Help  Esc {back}")

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        if (
            self.mode == "confirm"
            and self.is_active
            and event.option is self.confirmation.highlighted_option
        ):
            if event.option_id == "confirm":
                self.action_download()
            else:
                self.action_back()
            return
        if (
            self.mode != "menu"
            or not self.is_active
            or event.option is not self.actions.highlighted_option
        ):
            return
        action = event.option.id or ""
        source = self.session.source
        try:
            if self.settings:
                if action == "cancel":
                    self.action_back()
                    return
                if action == "save":
                    self.action_save()
                    return
                if action == "account":
                    self.open_account()
                elif action == "wiki":
                    from PyPoE.tui.wiki_updates import WikiUpdates

                    self.app.push_screen(WikiUpdates("preferences"))
                elif action == "language":
                    rows = [
                        (lang, lang + (" · Current" if lang == source.language else ""), "")
                        for lang in LANGUAGES
                    ]
                    self.app.push_screen(
                        ActionMenu("Language", rows, kind="language", initial=source.language),
                        self.set_language,
                    )
                elif action == "cards":
                    self.session.load_cards = not self.session.load_cards
                    self.refresh_menu(selected=action)
                elif action == "icons":
                    self.session.icons = "unicode" if self.session.icons == "nerd" else "nerd"
                    self.header.refresh_icon()
                    self.refresh_menu(selected=action)
                elif action == "theme":
                    self.app.theme = self.session.theme = (
                        "contrast" if self.session.theme == "wraeclast" else "wraeclast"
                    )
                    self.refresh_menu(selected=action)
            elif action.startswith("cache"):
                self.session.select(str(self.roots[event.option_index]))
                self.dismiss()
            elif action == "switch":
                self.session.discover(3 - source.game)
                self.refresh_menu(self.session.warning, "warning")
            elif action == "verify":
                self.verify(())
            elif action == "latest":
                self.app.push_screen(
                    Confirm(
                        "Check latest build?",
                        f"Ask data.exiledata.dev for the latest PoE {source.game} version. Downloading files requires separate approval.",
                        "Check version online",
                    ),
                    self.check_latest,
                )
            elif action == "specific":
                self.prompt(action, "Build number", self.session.default)
            elif action == "folder":
                self.prompt(action, "Game or build folder")
            elif action == "identify":
                self.prompt(action, "Exact build for this folder (not verified)")
            elif action == "tables":
                self.prompt(action, "Comma-separated table names")
        except (ValueError, RuntimeError, OSError) as exc:
            self.refresh_menu(str(exc), "error")

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        if not self.is_active or not self.field.has_focus:
            return
        try:
            value = single_value(event.value)
            if self.mode == "folder":
                self.session.select(value)
                self.refresh_menu("Selected folder.", "success")
            elif self.mode == "identify":
                self.session.select(str(self.session.source.directory()), PatchVersion(value).value)
                self.refresh_menu("User-specified build · Not verified", "warning")
            elif self.mode == "specific":
                self.confirm(PatchVersion(value).value)
            elif self.mode == "tables":
                self.verify(tuple(part.strip() for part in value.split(",")))
        except (ValueError, RuntimeError, OSError) as exc:
            self.message.show(plain_text(str(exc)), "error")

    def busy(self, message: str) -> None:
        self.mode = "busy"
        self.actions.display = self.field.display = False
        self.message.show(message, "working")
        self.keys.update("Esc Cancel")

    def verify(self, tables: tuple[str, ...]) -> None:
        source = self.session.source
        root = source.directory()
        if source.build != root.name:
            raise ValueError("Verify requires a versioned cache folder.")
        argv = contract.build_verify(
            game=source.game, patch=root.name, cache_dir=root.parent, tables=tables
        ).argv
        self.busy("Checking against the local manifest…")
        self.run_worker(
            self.run_build(argv, retry_tables=self.field.value if tables else ""), group="check"
        )

    def check_latest(self, approved: bool | None) -> None:
        if approved and self.is_active and not self.session.offline:
            self.busy("Looking up the live build…")
            self.run_worker(self.latest, group="check")

    async def latest(self) -> None:
        from PyPoE.game.source.fetch import FetchGame, latest_build

        try:
            with self.message.activity("Looking up the live build"):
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
            if self.session.source.game == 2
            else "Size varies by build and is not known in advance."
        )
        self.info.update(
            plain_text(
                f"Download PoE {self.session.source.game} build {build} from poecdn.com?\n{size}\n\nDownload missing or damaged files to:\n{self.session.cache / build}\n\nThis may replace damaged cache files."
            )
        )
        self.add_class("confirming")
        self.confirmation.display = True
        self.confirmation.offer("Download build")
        self.summary.scroll_home(animate=False)
        self.message.show("May replace damaged files. Not started.", "warning")
        self.keys.update(Confirmation.HINT)

    def action_download(self) -> None:
        if self.mode != "confirm" or self.session.offline or not self.is_active:
            return
        self.mode = "download"
        self.confirmation.display = False
        self.remove_class("confirming")
        self.info.update(
            f"PoE {self.session.source.game} · Installing {self.pending}\nDownload missing files and verify integrity"
        )
        self.summary.scroll_home(animate=False)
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
        self.app.write_task = asyncio.create_task(self.run_build(argv, download=True))

    async def run_build(
        self, argv: tuple[str, ...], download: bool = False, *, retry_tables: str = ""
    ) -> None:
        try:
            with self.message.activity("Resolving build" if download else "Checking manifest"):
                result = await self.app.runner(argv, durable=download)
            text = _literal(result.stdout) + "\n" + _literal(result.stderr)
            if result.returncode or not result.stdout.strip():
                title = "No successful result"
            elif download:
                self.session.select(str(self.session.cache / self.pending))
                self.session.names.clear()
                title = "Download complete"
            else:
                title = "Checked against the local manifest"
        except (RuntimeError, ValueError, OSError) as exc:
            title, text = "Could not finish", str(exc) or "Timed out"
        finally:
            if download:
                self.app.write_task = None
        success = title in {"Download complete", "Checked against the local manifest"}
        if retry_tables and not success:
            self.prompt("tables", "Comma-separated table names", retry_tables)
        else:
            self.refresh_menu(title, "success" if success else "error")
        title = icon_slot("success" if success else "error") + " " + title
        self.app.push_screen(
            Readout(title, plain_text(text + "\n\n" + shlex.join(("pypoe", *argv))))
        )

    def locate(self, key: str) -> None:
        """Home shortcuts may open a picker, never toggle a setting."""
        self.actions.restore(key)
        if key in {"language", "account", "wiki"}:
            self.actions.action_select()

    def set_language(self, language: str | None) -> None:
        if language:
            self.repair_language = bool(self.session.language_warning)
            self.session.source = replace(self.session.source, language=language)
            self.refresh_menu(selected="language")

    def open_account(self) -> None:
        if self.is_active and self.settings and not self.session.offline:
            self.actions.highlighted = self.actions.get_option_index("account")
            self.app.push_screen(ReaderSetup(), self.account_changed)

    def account_changed(self, changed: bool | None) -> None:
        if changed:
            reader = self.session.reader
            message = (
                f"Signed in as {reader.user}" if reader else "Signed out. Reading anonymously."
            )
            self.refresh_menu(message, "success", selected="account")

    def action_save(self) -> None:
        if self.settings and self.mode == "menu":
            try:
                self.session.persist(appearance_only=True, repair_language=self.repair_language)
                self.saved = True
                self.dismiss()
            except (ValueError, RuntimeError, OSError) as exc:
                self.save_error = plain_text(str(exc))
                self.message.show("Save failed · F1 Details\nEnter to retry", "error")
                self.actions.restore("save")

    def action_back(self) -> None:
        if self.mode == "menu":
            if self.settings:
                self.session.source = self.original_source
                self.session.theme = self.original_theme
                self.session.icons = self.original_icons
                self.session.load_cards = self.original_cards
                self.app.theme = self.session.theme
            self.dismiss()
        elif self.mode != "download":
            self.workers.cancel_group(self, "check")
            self.refresh_menu()
