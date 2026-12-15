"""Collect artwork sources and confirm live reads before creating a preview."""

from __future__ import annotations

import asyncio
import json
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from textual.app import ComposeResult
from textual.containers import VerticalScroll
from textual.screen import Screen
from textual.widgets import Static
from textual.widgets.option_list import Option

from PyPoE.cli.commands.wiki_assets import stage_assets
from PyPoE.game.formats.common import ParserError
from PyPoE.game.source.builds import PatchVersion
from PyPoE.tui.app import plain_text
from PyPoE.tui.asset_review import AssetReview
from PyPoE.tui.chrome import CommandLabel, HeaderLine, navigation_label
from PyPoE.tui.controls import Confirm, Matches, SingleInput
from PyPoE.tui.feedback import KeyBar, RowActions, StatusLine, usable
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
    Artwork #art-controls { height: auto; }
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
        self.proposed = bool(decisions or draft)
        self.build = build
        self.busy = False

    def compose(self) -> ComposeResult:
        yield HeaderLine("Check artwork", "wiki")
        with VerticalScroll(id="art-form", can_focus=False) as self.form:
            if self.proposed:
                articles = [row.title for row in self.decisions] or [
                    self.initial_title or "Local draft"
                ]
                yield Static("Check proposed artwork against PoE2Wiki", markup=False)
                yield Static(
                    plain_text(
                        "\n".join(articles[:5])
                        + (f"\nand {len(articles) - 5:,} more" if len(articles) > 5 else "")
                    ),
                    markup=False,
                )
                yield Static(
                    "\nThis reads the wiki only. Choose missing files on the next screen.\nArticle edits are published separately.\n"
                )
            else:
                self.titles = SingleInput(
                    value=self.initial_title,
                    placeholder="Morukoa Vault Key | Ice Nova",
                    id="art-titles",
                )
                self.files = SingleInput(
                    placeholder=".wiki file, folder or unheld .jsonl batch", id="art-drafts"
                )
                self.mappings = SingleInput(
                    placeholder="Path to JSON file mapping PNG filenames to client textures",
                    id="art-mapping",
                )
                self.output = SingleInput(value=self.next_folder(), id="art-folder")
                yield Static("Wiki titles · separate with |")
                yield self.titles
                yield Static("Local drafts · optional")
                yield self.files
                yield Static("Custom mappings · optional")
                yield self.mappings
                yield Static("Preview folder · new for checks, existing to open")
                yield self.output
        self.controls = Matches(id="art-controls", classes="inline-actions commands", markup=False)
        self.controls.border_title = "Actions" if self.proposed else "Actions · Tab"
        yield self.controls
        self.status = StatusLine(id="status", markup=False)
        yield self.status
        yield RowActions("Enter Choose", id="row-actions")
        fields = "" if self.proposed else "  Tab Fields"
        yield KeyBar(f"↑↓ Move{fields}  Esc Back  F1 Help", id="keys")

    def next_folder(self):
        return str(
            self.app.session.reports / datetime.now(UTC).strftime("Artwork %Y-%m-%d %H%M%S-%f")
        )

    def on_mount(self):
        self.refresh_actions()
        if self.proposed:
            self.controls.focus()
        if self.app.session.offline:
            if not self.proposed:
                self.output.focus()
            self.status.show(
                "Offline · Enable online access to check artwork."
                if self.proposed
                else "Offline · Enter a folder and choose Open saved.",
                "warning",
            )
        else:
            self.status.show("Check the live wiki and save a local preview. No uploads.")

    def refresh_actions(self, focus="check"):
        actions = []
        if not self.app.session.offline:
            actions.append(Option(CommandLabel("run", "Check artwork…"), id="check"))
            mode = self.app.session.artwork_bundle_label
            actions.append(
                Option(navigation_label("switch", "Game bundles   ", mode), id="bundles")
            )
        if not self.proposed:
            actions.append(Option(CommandLabel("folder", "Open saved"), id="open"))
        elif not actions:
            actions.append(Option(CommandLabel("back", "Back"), id="back"))
        self.controls.set_options(actions)
        self.controls.restore(focus)

    def on_option_list_option_selected(self, event):
        if self.busy or not self.is_active or event.option is not self.controls.highlighted_option:
            return
        if event.option_id == "bundles":
            try:
                self.app.session.toggle_artwork_bundles()
            except (OSError, ValueError, RuntimeError) as exc:
                self.status.show(plain_text(f"Cannot save game bundle preference: {exc}"), "error")
                return
            self.refresh_actions("bundles")
        elif event.option_id == "open":
            self.action_open()
        elif event.option_id == "check":
            self.action_check()
        elif event.option_id == "back":
            self.action_back()

    def on_input_submitted(self, event):
        if not self.proposed and event.input is self.output and self.path().is_dir():
            self.action_open()
        else:
            self.action_check()

    def path(self):
        if self.proposed:
            return Path(self.next_folder())
        return Path(self.output.value.strip()).expanduser().absolute()

    def action_open(self):
        if self.proposed or self.busy or not self.is_active:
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
            titles, drafts, maps = [], [], []
            if not self.proposed:
                titles = list(
                    dict.fromkeys(t.strip() for t in self.titles.value.split("|") if t.strip())
                )
                drafts = (
                    [Path(self.files.value.strip()).expanduser()]
                    if self.files.value.strip()
                    else []
                )
                maps = (
                    [Path(self.mappings.value.strip()).expanduser()]
                    if self.mappings.value.strip()
                    else []
                )
                if not (titles or drafts or maps):
                    raise ValueError("Enter a wiki title, draft path or mapping file.")
            output = self.path()
            if output.exists() or output.is_symlink():
                raise ValueError("Use a new preview folder or choose Open saved.")
            root = source.directory()
            patch = PatchVersion(source.build)
        except (OSError, ValueError, RuntimeError) as exc:
            self.status.show(plain_text(str(exc)), "error")
            return
        reader = session.reader
        download = session.artwork_download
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
            if (
                not self.proposed
                and output.parent == self.app.session.reports
                and output.name.startswith("Artwork ")
            ):
                self.output.value = self.next_folder()
            self.app.push_screen(review)
        except (OSError, ValueError, KeyError, RuntimeError, TypeError, ParserError) as exc:
            self.status.show(plain_text(f"Check failed: {exc}"), "error")
        finally:
            self.form.disabled = self.controls.disabled = False
            self.controls.focus()
            self.busy = False
            self.app.write_task = None

    def action_back(self):
        if not self.busy:
            self.dismiss()
