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
from PyPoE.cli.arguments import single_value
from PyPoE.game.source.builds import PatchVersion
from PyPoE.game.source.discovery import cached_roots
from PyPoE.support.settings import LANGUAGES
from PyPoE.tui.choices import ActionMenu
from PyPoE.tui.chrome import CommandLabel, HeaderLine, navigation_label
from PyPoE.tui.controls import Confirm, Confirmation, Matches, SingleInput
from PyPoE.tui.feedback import KeyBar, RowActions, StatusLine
from PyPoE.tui.preview import _literal
from PyPoE.tui.reader_login import ReaderSetup
from PyPoE.tui.readout import Readout, plain_text
from PyPoE.tui.session import ICON_STYLES

if TYPE_CHECKING:
    from PyPoE.tui.shell import Shell


def settings_rows(offline: bool) -> list[tuple[str, str, str]]:
    """The settings menu and Home index share labels, order and availability."""
    rows = [
        ("language", "Language", "settings"),
        ("theme", "High contrast", "settings appearance theme colors contrast"),
        ("account", "Wiki account", "settings bot login credentials sign in"),
        ("icons", "Icons", "settings unicode font symbols"),
        ("artwork_bundles", "Game bundles", "settings artwork downloads local cdn"),
        ("reference", "CLI reference", "help guide commands manual"),
    ]
    return [row for row in rows if not offline or row[0] not in {"account", "artwork_bundles"}]


class Manage(ModalScreen[None]):
    app: Shell
    BINDINGS = [
        ("escape", "back", "Back"),
        ("f1", "help", "Help"),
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
        "Your game and folder selection apply to this session."
    )

    def __init__(self, settings: bool = False) -> None:
        super().__init__()
        self.settings = settings
        if settings:
            self.help_text = "Changes are previewed until you choose Save changes."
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
        self.session = self.app.session
        self.original_source = self.session.source
        self.original_settings = self.session.settings()
        if self.settings and not self.session.offline:
            self.help_text += (
                " Game bundles controls whether artwork checks may download missing files from the PoE 2 CDN. "
                "Wiki account changes take effect immediately."
            )
        warning = self.session.language_warning if self.settings else self.session.source_warning
        if warning.startswith("No game data found."):
            warning = ""  # The folder action is already the first option.
        self.refresh_menu(warning, "warning")
        if not self.settings:
            self.watch(self.summary, "virtual_size", self.update_source_keys, init=False)

        if self.settings and not self.session.offline and self.app.restoring_reader:
            self.watch(self.app, "restoring_reader", self.update_account, init=False)

    def edited_settings(self) -> set[str]:
        changed = {
            key
            for key, value in self.session.settings().items()
            if value != self.original_settings[key]
        }
        if self.repair_language:
            changed.add("language")
        return changed

    def update_account(self) -> None:
        self.actions.replace_option_prompt("account", self.setting_label("account"))

    def setting_label(self, key: str):
        reader = self.session.reader
        value = {
            "language": self.session.source.language,
            "theme": "On" if self.session.theme == "contrast" else "Off",
            "account": reader.user
            if reader
            else "Signing in…"
            if self.app.restoring_reader
            else "Signed out",
            "icons": ICON_STYLES[self.session.icons],
            "artwork_bundles": self.session.artwork_bundle_label,
            "reference": "Commands and examples",
        }[key]
        return navigation_label(key, self.labels[key].ljust(self.column), plain_text(value))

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
        self.header.context.update(source.build_label if self.settings else source.summary)
        options: list[Option | None] = []
        if self.settings:
            dirty = bool(self.edited_settings())
            info = "Unsaved changes" if dirty else ""
            self.summary.display = False
            self.actions.border_title = info

            self.labels = {key: title for key, title, _ in settings_rows(self.session.offline)}
            self.column = max(map(len, self.labels.values())) + 2
            options = [Option(self.setting_label(key), id=key) for key in self.labels]
            if dirty:
                options.append(None)
                options.append(Option(CommandLabel("save", "Save changes"), id="save"))
            back = "Esc Discard changes" if dirty else "Esc Back"
            self.keys.update(f"↑↓ Move  {back}  F1 Help")
        else:
            self.summary.display = True
            self.actions.border_title = "Builds and actions"
            try:
                self.roots = cached_roots(poe2=source.game == 2)
            except OSError as exc:
                self.roots = ()
                message = str(exc)
            info = f"Folder: {source.root}\n" if source.root else ""
            info += f"Default build {self.session.default} · {len(self.roots)} cached"
            if self.session.offline:
                info += " · Offline"
            for i, root in enumerate(self.roots):
                active = root == source.selected
                if active and not selected:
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
            options.append(Option(CommandLabel("edit", "Add game or build folder…"), id="folder"))
            if source.root and not source.build:
                options.append(
                    Option(CommandLabel("edit", "Identify unknown build…"), id="identify")
                )
            if source.root and source.build == source.root.name:
                options.extend(
                    [
                        Option(CommandLabel("run", "Verify active build"), id="verify"),
                        Option(CommandLabel("table", "Verify selected tables…"), id="tables"),
                    ]
                )
            options.append(
                Option(
                    CommandLabel("switch", f"Switch to PoE {3 - source.game}"),
                    id="switch",
                )
            )
            if not self.session.offline:
                options.append(None)
                options.extend(
                    [
                        Option(CommandLabel("live", "Check latest build online…"), id="latest"),
                        Option(CommandLabel("download", "Download specific build…"), id="specific"),
                    ]
                )
            self.call_after_refresh(self.update_source_keys)
        self.info.update(plain_text(info))
        self.actions.set_options(options)
        self.actions.restore(selected or None)
        self.actions.focus()
        self.update_row_actions()
        self.message.show(plain_text(message), kind)

    def on_resize(self) -> None:
        self.call_after_refresh(self.update_source_keys)

    def on_descendant_focus(self) -> None:
        self.update_source_keys()

    def update_source_keys(self) -> None:
        if self.settings or self.mode != "menu":
            return
        self.summary.can_focus = bool(self.summary.max_scroll_y)
        if self.summary.has_focus and not self.summary.can_focus:
            self.actions.focus()
        if self.summary.has_focus:
            move = "↑↓ Scroll  Tab Actions"
        else:
            move = "↑↓ Move" + ("  Tab Source" if self.summary.can_focus else "")
        self.keys.update(f"{move}  Esc Back  F1 Help")
        self.update_row_actions()

    def update_row_actions(self) -> None:
        if self.mode == "confirm":
            self.row_actions.update(Confirmation.ROW)
            return
        if self.mode != "menu":
            self.row_actions.update("")
            return
        if not self.settings:
            self.row_actions.update("" if self.summary.has_focus else "Enter Select")
            return
        option = self.actions.highlighted_option
        verb = {
            "language": "Change",
            "theme": "Toggle",
            "icons": "Change",
            "artwork_bundles": "Toggle",
        }.get(option.id if option else None, "Open")
        self.row_actions.update(f"Enter {verb}")

    def prompt(self, mode: str, hint: str, value: str = "") -> None:
        self.mode = mode
        self.actions.display = False
        self.field.rejected = None
        self.field.value = value
        self.summary.can_focus = False
        self.field.border_title = hint
        self.field.display = True
        self.field.focus()
        self.message.show("")
        self.row_actions.update("")
        verb = {
            "folder": "Use folder",
            "identify": "Use build",
            "specific": "Review download",
            "tables": "Verify tables",
        }[mode]
        self.keys.update(f"Enter {verb}  Esc Cancel  F1 Help")

    def on_option_list_option_highlighted(self) -> None:
        if self.mode == "menu":
            self.update_row_actions()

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
                if action == "save":
                    self.action_save()
                    return
                if action == "reference":
                    from PyPoE.tui.reference import CLIReference

                    self.app.push_screen(CLIReference())
                elif action == "account":
                    self.open_account()
                elif action == "artwork_bundles":
                    self.session.artwork_download = not self.session.artwork_download
                    self.refresh_menu(selected=action)
                elif action == "language":
                    rows = [
                        (lang, lang + (" · Current" if lang == source.language else ""), "")
                        for lang in LANGUAGES
                    ]
                    self.app.push_screen(
                        ActionMenu("Language", rows, kind="language", initial=source.language),
                        self.set_language,
                    )
                elif action == "icons":
                    styles = list(ICON_STYLES)
                    self.session.icons = styles[
                        (styles.index(self.session.icons) + 1) % len(styles)
                    ]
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
                warning = self.session.warning
                self.refresh_menu(
                    "" if warning.startswith("No game data found.") else warning, "warning"
                )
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
                if self.session.source.build:
                    self.dismiss()
                else:
                    self.refresh_menu(
                        "Folder selected. Build unknown.", "warning", selected="identify"
                    )
            elif self.mode == "identify":
                self.session.select(str(self.session.source.directory()), PatchVersion(value).value)
                self.dismiss()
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
        self.row_actions.update("")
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
            if self.session.source.game == 2
            else "Size varies by build and is not known in advance."
        )
        self.info.update(
            plain_text(
                f"Download PoE {self.session.source.game} build {build} from poecdn.com?\n{size}\n"
                f"Missing files will be added and damaged files may be replaced.\n\n{self.session.cache / build}"
            )
        )
        self.add_class("confirming")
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
        self.remove_class("confirming")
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
        self.app.write_task = asyncio.create_task(self.run_build(argv, download=True))

    async def run_build(
        self, argv: tuple[str, ...], download: bool = False, *, retry_tables: str = ""
    ) -> None:
        try:
            with self.message.activity(
                "Resolving build" if download else "Checking manifest", keys=self.keys
            ):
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
        self.app.push_screen(
            Readout(
                title,
                plain_text(text + "\n\n" + shlex.join(("pypoe", *argv))),
                outcome="success" if success else "error",
            )
        )

    def locate(self, key: str) -> None:
        """Home shortcuts may open a picker, never toggle a setting."""
        self.actions.restore(key)
        if key in {"language", "account"}:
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
                self.session.persist(only=self.edited_settings())
                self.saved = True
                self.dismiss()
            except (ValueError, RuntimeError, OSError) as exc:
                self.save_error = plain_text(str(exc))
                self.message.show("Save failed. Your changes are still here.", "error")
                self.keys.update("↑↓ Move  Esc Discard changes  F1 Details")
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
                self.app.theme = self.session.theme
            self.dismiss()
        elif self.mode != "download":
            self.workers.cancel_group(self, "check")
            previous = self.actions.highlighted_option
            self.refresh_menu(selected=previous.id if previous and previous.id else "")
