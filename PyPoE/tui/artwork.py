"""Check proposed artwork directly, or collect standalone artwork sources."""

from __future__ import annotations

import asyncio
import json
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from textual.app import ComposeResult
from textual.containers import VerticalScroll
from textual.widgets import Static
from textual.widgets.option_list import Option

from PyPoE.cli.arguments import single_value
from PyPoE.cli.commands.wiki_assets import stage_assets
from PyPoE.cli.contract import local_path
from PyPoE.game.formats.common import ParserError
from PyPoE.game.source.builds import PatchVersion
from PyPoE.tui.appearance import AppearanceScreen
from PyPoE.tui.asset_review import AssetReview
from PyPoE.tui.choices import LocalPath
from PyPoE.tui.chrome import CommandLabel, HeaderLine
from PyPoE.tui.controls import Matches, SingleInput
from PyPoE.tui.feedback import GLOBAL_KEYS, KeyBar, RowActions, StatusLine, usable
from PyPoE.tui.readout import plain_text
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


class Artwork(AppearanceScreen):
    app: Shell
    BINDINGS = [
        ("escape", "back", "Back"),
    ]
    DEFAULT_CSS = """
    Artwork #art-form { padding: 0 2; height: 1fr; }
    Artwork #art-form Static { height: auto; }
    Artwork #art-form Input { width: 100%; margin-bottom: 1; }
    Artwork #art-controls { height: auto; }
    """
    help_text = (
        "Supply one or more wiki titles separated by |, a draft file or folder, or a JSON object mapping PNG filenames to Art/...dds paths. "
        "Checking reads live wiki filenames and compares them with English client PNGs. Settings → Game bundles controls downloads from the PoE 2 CDN. "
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
        offline = self.app.session.offline
        if self.proposed:
            self.help_text = "Check artwork reads PoE2Wiki for the listed drafts. No uploads. If the check fails, retry here or return to change the selection. Settings → Game bundles controls downloads."
        elif offline:
            self.help_text = "Enter a saved artwork folder or its plan.json file to preview local PNGs. No wiki access or uploads offline."
        self.header = HeaderLine("Open saved artwork" if offline else "Check artwork", "wiki")
        yield self.header
        with VerticalScroll(id="art-form", can_focus=False) as self.form:
            if self.proposed:
                articles = [row.title for row in self.decisions] or [
                    self.initial_title or "Local draft"
                ]
                self.policy = Static(markup=False)
                yield self.policy
                yield Static(
                    plain_text(
                        "\n".join(articles[:5])
                        + (f"\nand {len(articles) - 5:,} more" if len(articles) > 5 else "")
                    ),
                    markup=False,
                )
            elif offline:
                self.output = SingleInput(placeholder="Folder or plan.json", id="art-folder")
                yield Static("Saved artwork preview")
                yield self.output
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
                yield Static("New preview folder")
                yield self.output
        self.controls = Matches(id="art-controls", classes="inline-actions commands", markup=False)
        self.controls.border_title = "Actions"
        self.controls.display = not (self.proposed or offline)
        yield self.controls
        self.status = StatusLine(id="status", markup=False)
        yield self.status
        self.hint = RowActions(id="row-actions")
        yield self.hint
        self.keys = KeyBar("Esc Back", id="keys")
        yield self.keys

    def next_folder(self):
        return str(
            self.app.session.reports / datetime.now(UTC).strftime("Artwork %Y-%m-%d %H%M%S-%f")
        )

    def on_screen_resume(self):
        super().on_screen_resume()
        if not self.is_mounted:
            return
        if not self.app.session.offline:
            self.refresh_actions()
        if (
            self.proposed
            and not self.busy
            and not self.controls.option_count
            and not self.status.has_class("error")
            and not self.status.has_class("success")
        ):
            self.call_after_refresh(self.action_check)

    def on_mount(self):
        self.remember_appearance()
        self.refresh_actions()
        if self.proposed:
            # The originating action already named the scope and online read.
            return
        if self.app.session.offline:
            self.output.focus()
            self.status.show("Offline · Preview saved PNGs without wiki access.")
        else:
            self.titles.focus()
            self.status.show("Read PoE2Wiki and save a local preview. No uploads.")
        self.update_keys()

    def on_descendant_focus(self):
        self.update_keys()

    def on_option_list_option_highlighted(self):
        self.update_keys()

    def update_keys(self):
        if self.busy:
            self.hint.update("")
            return
        if self.proposed:
            self.hint.update("Enter Choose" if self.controls.display else "")
            self.keys.update(f"Esc Back  {GLOBAL_KEYS}")
            return
        if self.app.session.offline:
            self.hint.update("Enter Open saved")
            self.keys.update(f"Esc Back  {GLOBAL_KEYS}")
            return
        if self.controls.has_focus:
            verb = "Choose"
            move = "↑↓ Move  Tab Fields"
        else:
            verb = "Check artwork online"
            move = "Tab Next  Shift+Tab Previous"
        self.hint.update(f"Enter {verb}")
        self.keys.update(f"{move}  Esc Back  {GLOBAL_KEYS}")

    @staticmethod
    def _retry_option() -> Option:
        return Option(CommandLabel("run", "Retry artwork check online"), id="check")

    def refresh_actions(self):
        session = self.app.session
        if self.proposed:
            self.policy.update(f"PoE2Wiki · {session.artwork_bundle_label} · No uploads")
            if self.controls.option_count:
                self.controls.set_options([self._retry_option()])
                self.controls.restore("check")
        elif not session.offline:
            current = self.controls.highlighted_option
            self.controls.set_options(
                [
                    Option(CommandLabel("run", session.artwork_action), id="check"),
                    Option(CommandLabel("folder", "Open saved artwork…"), id="open"),
                ]
            )
            self.controls.restore(current.id if current else "check")

    def on_option_list_option_selected(self, event):
        if self.busy or not self.is_active or event.option is not self.controls.highlighted_option:
            return
        if event.option_id == "open":
            self.action_open()
        elif event.option_id == "check":
            self.action_check()

    def on_input_submitted(self, event):
        if self.app.session.offline:
            self.action_open()
        else:
            self.action_check()

    def action_open(self):
        if self.proposed or self.busy or not self.is_active:
            return
        if not self.app.session.offline:
            self.app.push_screen(
                LocalPath("Open saved artwork", "Enter a preview folder or its plan.json file."),
                self.open_saved,
            )
            return
        try:
            if self.output.rejected is not None:
                raise ValueError("Enter one folder or plan.json file.")
            folder = local_path(single_value(self.output.value), "preview folder or plan.json file")
        except ValueError as exc:
            self.status.show(plain_text(str(exc)), "error")
            return
        self.open_saved(folder)

    def open_saved(self, folder):
        if folder is None:
            return
        try:
            if folder.name == "plan.json" and folder.is_file():
                folder = folder.parent
            self.app.push_screen(AssetReview(folder, saved=True))
        except (ValueError, TypeError, KeyError, OSError, RuntimeError) as exc:
            self.status.show(plain_text(f"Cannot open artwork: {exc}"), "error")

    def check_failed(self, message):
        self.status.show(plain_text(message), "error")
        if self.proposed and not self.app.session.offline:
            self.controls.set_options([self._retry_option()])
            self.controls.display = True
            self.controls.restore("check")
            if not self.busy:
                self.controls.focus()
                self.update_keys()

    def action_check(self):
        if self.busy or not self.is_active or self.app.write_task or not usable(self.app.size):
            return
        session = self.app.session
        source = session.source
        try:
            if session.offline:
                raise ValueError(
                    "Offline · Enable online access to check artwork."
                    if self.proposed
                    else "Offline · Open a saved artwork folder instead."
                )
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
                    [local_path(single_value(self.files.value), "draft path")]
                    if self.files.value.strip()
                    else []
                )
                maps = (
                    [local_path(single_value(self.mappings.value), "mapping file")]
                    if self.mappings.value.strip()
                    else []
                )
                if not (titles or drafts or maps):
                    raise ValueError("Enter a wiki title, draft path or mapping file.")
            output = (
                Path(self.next_folder())
                if self.proposed
                else local_path(single_value(self.output.value), "new preview folder")
            )
            if output.exists() or output.is_symlink():
                raise ValueError("Use a new preview folder or choose Open saved.")
            root = source.directory()
            patch = PatchVersion(source.build)
        except (OSError, ValueError, RuntimeError) as exc:
            self.check_failed(str(exc))
            return
        reader = session.reader
        download = session.artwork_download

        def check():
            proposals = list(_proposal_text(self.decisions))
            if self.draft:
                proposals.append((self.initial_title or "Local draft", self.draft))
            with _connection(reader) as api:
                pages = []
                links = set()
                if titles:
                    for title, page in api.snapshots(titles, images=links).items():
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
                    links=links,
                    drafts=drafts,
                    mappings=maps,
                    proposals=proposals,
                    allow_download=download,
                    check_existing=True,
                    keep_identical=True,
                    log=lambda _: None,
                )

        self.busy = True
        if self.proposed:
            self.controls.display = False
        self.update_keys()
        self.keys.display = False
        previous = self.focused
        self.form.disabled = self.controls.disabled = True
        self.app.write_task = asyncio.create_task(self.run_check(check, output, previous))

    async def run_check(self, check, output, previous):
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
            if self.is_active:
                if self.proposed:
                    self.app.switch_screen(review)
                else:
                    self.app.push_screen(review)
        except (OSError, ValueError, KeyError, RuntimeError, TypeError, ParserError) as exc:
            self.check_failed(f"Check failed: {exc}")
        finally:
            self.form.disabled = self.controls.disabled = False
            if not self.proposed:
                (previous or self.titles).focus()
            elif self.controls.display:
                self.controls.focus()
            self.keys.display = True
            self.busy = False
            self.update_keys()
            self.app.write_task = None

    def action_back(self):
        if not self.busy:
            self.dismiss()
