"""Local source selection, verification and explicit downloads."""

from __future__ import annotations

import asyncio
import shlex
from dataclasses import replace
from typing import TYPE_CHECKING

from textual.app import ComposeResult
from textual.screen import ModalScreen
from textual.widgets import Input, OptionList, Static
from textual.widgets.option_list import Option

from PyPoE.cli import contract
from PyPoE.game.source.builds import PatchVersion
from PyPoE.game.source.discovery import cached_roots
from PyPoE.support.settings import LANGUAGES, default_path
from PyPoE.tui.app import Matches, Readout, _literal, plain_text
from PyPoE.tui.feedback import KeyBar, StatusLine

if TYPE_CHECKING:
    from PyPoE.tui.shell import Shell


class Manage(ModalScreen[None]):
    app: Shell
    BINDINGS = [
        ("escape", "back", "Back"),
        ("ctrl+d", "download", "Download"),
        ("ctrl+s", "save", "Save preferences"),
    ]
    AUTO_FOCUS = "#actions"

    def __init__(self, settings: bool = False) -> None:
        super().__init__()
        self.settings = settings
        self.mode = "menu"
        self.pending = ""

    def compose(self) -> ComposeResult:
        yield Static("PyPoE / " + ("Settings" if self.settings else "Game Data"), id="source")
        self.info = Static(markup=False, id="info")
        yield self.info
        self.actions = Matches(id="actions", markup=False)
        self.actions.border_title = "Language" if self.settings else "Builds and actions"
        yield self.actions
        self.field = Input(select_on_focus=True)
        self.field.display = False
        yield self.field
        self.message = StatusLine(markup=False, id="status")
        yield self.message
        self.keys = KeyBar(id="keys")
        yield self.keys

    def on_mount(self) -> None:
        self.session = self.app.session
        self.refresh_menu(self.session.warning)

    def refresh_menu(self, message: str = "") -> None:
        self.mode = "menu"
        self.actions.display = True
        self.field.display = False
        source = self.session.source
        info = source.label
        options = []
        if self.settings:
            info += f"\nPreferences: {self.session.path or default_path()}\nCtrl+S saves game, folder, build, language and recent resources."
            options = [
                Option(("● " if name == source.language else "  ") + name, id=name)
                for name in LANGUAGES
            ]
            self.keys.update("Enter Use language  Ctrl+S Save preferences  Esc Back")
        else:
            try:
                self.roots = cached_roots(poe2=source.game == 2)
            except OSError as exc:
                self.roots = ()
                message = str(exc)
            info += f"\nDefault build: {self.session.default} · Newest cached: {self.roots[0].name if self.roots else 'none'}"
            for i, root in enumerate(self.roots):
                prefix = "●" if root == source.selected else " "
                options.append(
                    Option(plain_text(f"{prefix} {root.name}   {root.parent}"), id=f"cache{i}")
                )
            options.append(Option("Add game or build folder", id="folder"))
            if source.root and not source.build:
                options.append(Option("Identify unknown build", id="identify"))
            if source.root and source.build == source.root.name:
                options.extend(
                    [
                        Option("Verify active build", id="verify"),
                        Option("Verify selected tables…", id="tables"),
                    ]
                )
            options.append(Option(f"Switch to PoE {3 - source.game}", id="switch"))
            if not self.session.offline:
                options.extend(
                    [
                        Option("Download latest build…", id="latest"),
                        Option("Download specific build…", id="specific"),
                    ]
                )
            else:
                info += " · Offline"
            self.keys.update("Enter Select  Esc Back")
        self.info.update(plain_text(info))
        self.actions.set_options(options)
        self.actions.highlighted = next(
            (i for i, opt in enumerate(options) if str(opt.prompt).startswith("●")), 0
        )
        self.actions.focus()
        self.message.update(plain_text(message))

    def prompt(self, mode: str, hint: str, value: str = "") -> None:
        self.mode = mode
        self.actions.display = False
        self.field.value = value
        self.field.placeholder = hint
        self.field.display = True
        self.field.focus()
        self.message.update(hint)
        self.keys.update("Enter Apply  Esc Back")

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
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
                self.session.source = replace(source, language=action)
                self.refresh_menu("Language changed for this session.")
            elif action.startswith("cache"):
                self.session.select(str(self.roots[event.option_index]))
                self.dismiss()
            elif action == "switch":
                self.session.discover(3 - source.game)
                self.refresh_menu(self.session.warning)
            elif action == "verify":
                self.verify(())
            elif action == "latest":
                self.busy("Looking up the live build…")
                self.run_worker(self.latest, group="check")
            elif action == "specific":
                self.prompt(action, "Build number", self.session.default)
            elif action == "folder":
                self.prompt(action, "Game or build folder")
            elif action == "identify":
                self.prompt(action, "Exact build for this folder (not verified)")
            elif action == "tables":
                self.prompt(action, "Comma-separated table names")
        except (ValueError, RuntimeError, OSError) as exc:
            self.refresh_menu(str(exc))

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        if not self.is_active or not self.field.has_focus:
            return
        try:
            value = event.value.strip()
            if self.mode == "folder":
                self.session.select(value)
                self.refresh_menu("Selected folder.")
            elif self.mode == "identify":
                self.session.select(str(self.session.source.directory()), PatchVersion(value).value)
                self.refresh_menu("Using user-specified build.")
            elif self.mode == "specific":
                self.confirm(PatchVersion(value).value)
            elif self.mode == "tables":
                self.verify(tuple(part.strip() for part in value.split(",")))
        except (ValueError, RuntimeError, OSError) as exc:
            self.message.update(plain_text(str(exc)))

    def busy(self, message: str) -> None:
        self.mode = "busy"
        self.actions.display = self.field.display = False
        self.message.update(message)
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
        self.run_worker(self.run_build(argv), group="check")

    async def latest(self) -> None:
        from PyPoE.game.source.fetch import FetchGame, latest_build

        try:
            patch = await asyncio.to_thread(latest_build, FetchGame(self.session.source.game))
            self.confirm(patch.value)
        except (RuntimeError, ValueError, OSError) as exc:
            self.refresh_menu(str(exc))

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
                f"Download PoE {self.session.source.game} build {build}?\n{size}\n\nDownload missing or damaged files to:\n{self.session.cache / build}\n\nThis may replace damaged cache files."
            )
        )
        self.message.update("No download started.")
        self.keys.update("Ctrl+D Download  Esc Cancel")

    def action_download(self) -> None:
        if self.mode != "confirm" or self.session.offline or not self.is_active:
            return
        self.mode = "download"
        self.message.update("Downloading and verifying…")
        self.keys.update("Please wait. Quit and Back are disabled during the download.")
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

    async def run_build(self, argv: tuple[str, ...], download: bool = False) -> None:
        try:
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
        self.refresh_menu()
        self.app.push_screen(
            Readout(title, plain_text(text + "\n\n" + shlex.join(("pypoe", *argv))))
        )

    def action_save(self) -> None:
        if self.settings and self.mode == "menu":
            try:
                self.session.persist()
                self.message.update("Preferences saved.")
            except (ValueError, RuntimeError, OSError) as exc:
                self.message.update(plain_text(str(exc)))

    def action_back(self) -> None:
        if self.mode == "menu":
            self.dismiss()
        elif self.mode != "download":
            self.workers.cancel_group(self, "check")
            self.refresh_menu()
