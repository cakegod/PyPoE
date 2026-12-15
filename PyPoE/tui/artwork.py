"""Collect artwork sources and confirm live reads before creating a preview."""

from __future__ import annotations

import asyncio
import json
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from textual.app import ComposeResult
from textual.containers import Horizontal, VerticalScroll
from textual.screen import Screen
from textual.widgets import Button, Checkbox, Static

from PyPoE.cli.commands.wiki_assets import stage_assets
from PyPoE.game.formats.common import ParserError
from PyPoE.game.source.builds import PatchVersion
from PyPoE.tui.app import plain_text
from PyPoE.tui.asset_review import AssetReview
from PyPoE.tui.chrome import HeaderLine
from PyPoE.tui.controls import Confirm, SingleInput
from PyPoE.tui.feedback import KeyBar, StatusLine, usable
from PyPoE.wiki.poe2.publishing.update_api import WikiAPI

if TYPE_CHECKING:
    from PyPoE.tui.shell import Shell


@contextmanager
def _connection(reader):
    if reader:
        with reader.asset_session() as api:
            yield api
    else:
        api = WikiAPI()
        with api.session:
            yield api


def _proposal_text(decisions):
    for decision in decisions:
        with decision.path.open("rb") as stream:
            row = json.loads(decision.line(stream))
        yield decision.title, row["after"]


class Artwork(Screen):
    app: Shell
    BINDINGS = [
        ("escape", "back", "Back"),
        ("ctrl+r", "check", "Check artwork"),
        ("ctrl+o", "open", "Open saved"),
    ]
    DEFAULT_CSS = """
    Artwork #art-form { padding: 0 2; height: 1fr; }
    Artwork #art-form Static { height: auto; }
    Artwork #art-form Input { width: 100%; margin-bottom: 1; }
    Artwork #art-controls { height: auto; padding: 0 2; }
    Artwork Button { margin-right: 1; }
    """
    help_text = (
        "Supply one or more wiki titles separated by |, a draft file or folder, or a JSON object mapping PNG filenames to Art/...dds paths. "
        "Checking reads live wiki filenames and compares them with English client PNGs. Game bundle downloads are optional. "
        "The preview folder must be new. Open saved instead to browse a plan.json folder without network access. No uploads happen here."
    )

    def __init__(self, *, title="", draft="", decisions=(), build=None):
        super().__init__()
        self.initial_title = title
        self.draft = draft
        self.decisions = decisions
        self.build = build
        self.busy = False

    def compose(self) -> ComposeResult:
        yield HeaderLine("Check artwork", "wiki")
        with VerticalScroll(id="art-form") as self.form:
            if self.decisions or self.draft:
                count = len(self.decisions) or 1
                yield Static(f"Including {count:,} proposed article(s) · PoE 2 {self.build or ''}")
            yield Static("Wiki titles · separate with |")
            self.titles = SingleInput(
                value=self.initial_title,
                placeholder="Morukoa Vault Key | Ice Nova",
                id="art-titles",
            )
            yield self.titles
            yield Static("Local drafts · optional")
            self.files = SingleInput(
                placeholder=".wiki file, folder or unheld .jsonl batch", id="art-drafts"
            )
            yield self.files
            yield Static("Custom mappings · optional")
            self.mappings = SingleInput(
                placeholder="Path to JSON file mapping PNG filenames to client textures",
                id="art-mapping",
            )
            yield self.mappings
            yield Static("Preview folder · new for checks, existing to open")
            self.output = SingleInput(value=self.next_folder(), id="art-folder")
            yield self.output
            self.download = Checkbox(
                "Allow missing game bundles from the PoE 2 CDN", id="art-download"
            )
            yield self.download
        with Horizontal(id="art-controls") as self.controls:
            yield Button("Check artwork…", id="art-check", variant="primary")
            yield Button("Open saved", id="art-open")
        self.status = StatusLine(id="status", markup=False)
        yield self.status
        yield KeyBar("Tab Fields  Ctrl+R Check  Ctrl+O Open saved  Esc Back  F1 Help", id="keys")

    @staticmethod
    def next_folder():
        return datetime.now(UTC).strftime("Artwork %Y-%m-%d %H%M%S")

    def on_mount(self):
        if self.app.session.offline:
            self.output.focus()
            self.status.show("Offline · Enter a saved folder and press Ctrl+O.", "warning")
        else:
            self.status.show("Check the live wiki and save a local preview. No uploads.")

    def on_button_pressed(self, event):
        if event.button.id == "art-open":
            self.action_open()
        else:
            self.action_check()

    def on_input_submitted(self, event):
        if event.input is self.output and self.path().is_dir():
            self.action_open()
        else:
            self.action_check()

    def path(self):
        return Path(self.output.value.strip()).expanduser().absolute()

    def action_open(self):
        if self.busy or not self.is_active:
            return
        try:
            folder = self.path()
            if folder.name == "plan.json" and folder.is_file():
                folder = folder.parent
            self.app.push_screen(AssetReview(folder))
        except (ValueError, TypeError, KeyError, OSError, RuntimeError) as exc:
            self.status.show(plain_text(f"Cannot open artwork: {exc}"), "error")

    def action_check(self):
        if self.busy or not self.is_active or self.app.write_task:
            return
        session = self.app.session
        source = session.source
        try:
            if session.offline:
                raise ValueError("Offline · Open a saved artwork folder instead.")
            if source.game != 2 or not source.build or not source.root:
                raise ValueError("Select a local PoE 2 build in Game data first.")
            if self.build and source.build != self.build:
                raise ValueError(f"Select the matching PoE 2 build {self.build} first.")
            if any(field.rejected is not None for field in self.query(SingleInput)):
                raise ValueError("Enter one line per field.")
            titles = list(
                dict.fromkeys(t.strip() for t in self.titles.value.split("|") if t.strip())
            )
            drafts = (
                [Path(self.files.value.strip()).expanduser()] if self.files.value.strip() else []
            )
            maps = (
                [Path(self.mappings.value.strip()).expanduser()]
                if self.mappings.value.strip()
                else []
            )
            if not (titles or drafts or maps or self.decisions or self.draft):
                raise ValueError("Enter a wiki title, draft path or mapping file.")
            output = self.path()
            if output.exists() or output.is_symlink():
                raise ValueError("Use a new preview folder or Ctrl+O to open a saved one.")
            root = source.directory()
            patch = PatchVersion(source.build)
        except (OSError, ValueError, RuntimeError) as exc:
            self.status.show(plain_text(str(exc)), "error")
            return
        reader = session.reader
        download = self.download.value
        account = reader.user if reader else "Anonymous"
        message = (
            f"www.poe2wiki.net · {account} · PoE 2 {source.build}\n"
            "Read article and file information from the live wiki. No uploads.\n"
            + (
                "Download missing game bundles from the CDN.\n"
                if download
                else "Local game bundles only.\n"
            )
            + f"Preview folder: {output}\n"
            + "\n".join(titles)
        )

        def check():
            proposals = list(_proposal_text(self.decisions))
            if self.draft:
                proposals.append((self.initial_title or "Local draft", self.draft))
            with _connection(reader) as api:
                pages = []
                if titles:
                    for title, page in api.snapshots(titles).items():
                        if not page or page.missing:
                            raise ValueError(
                                f"{title} is missing. Clear its title and use a local draft instead."
                            )
                        pages.append(page)
                stage_assets(
                    api,
                    root,
                    patch,
                    output,
                    pages,
                    drafts=drafts,
                    mappings=maps,
                    proposals=proposals,
                    allow_download=download,
                    check_existing=True,
                    keep_identical=True,
                    log=lambda _: None,
                )

        def accept(ok):
            if not ok or not usable(self.app.size) or self.app.write_task:
                return
            if session.offline or session.reader is not reader or session.source != source:
                self.status.show("Account or source changed. Check again.", "error")
                return
            self.busy = True
            self.form.disabled = self.controls.disabled = True
            self.app.write_task = asyncio.create_task(self.run_check(check, output))

        self.app.push_screen(
            Confirm("Check artwork online?", plain_text(message), "Check artwork"), accept
        )

    async def run_check(self, check, output):
        try:
            with self.status.activity("Checking artwork and preparing PNGs"):
                await asyncio.to_thread(check)
            review = AssetReview(output)
            self.status.show(plain_text(f"Saved preview: {output}"), "success")
            if self.output.value.startswith("Artwork "):
                self.output.value = self.next_folder()
            self.app.push_screen(review)
        except (OSError, ValueError, KeyError, RuntimeError, TypeError, ParserError) as exc:
            self.status.show(plain_text(f"Check failed: {exc}"), "error")
        finally:
            self.form.disabled = self.controls.disabled = False
            self.busy = False
            self.app.write_task = None

    def action_back(self):
        if not self.busy:
            self.dismiss()
