"""Check proposed artwork directly, or collect standalone artwork sources."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, ClassVar, NamedTuple, TypeGuard, final

import msgspec
from textual.containers import VerticalScroll
from textual.widgets import Input, Static
from typing_extensions import override

from PyPoE.support.arguments import single_value
from PyPoE.tui.appearance import AppearanceScreen
from PyPoE.tui.apptypes import app_of
from PyPoE.tui.calls import focus_widget, require_scheduled
from PyPoE.tui.choices import LocalPath
from PyPoE.tui.chrome import HeaderLine
from PyPoE.tui.controls import Matches, SingleInput, command_option
from PyPoE.tui.errors import raise_error
from PyPoE.tui.feedback import GLOBAL_KEYS, KeyBar, RowActions, StatusLine, usable
from PyPoE.tui.readout import plain_text
from PyPoE.tui.review import ReviewScreen
from PyPoE.tui.runner import stop_progress
from PyPoE.wiki.contract import local_path, release_preview
from PyPoE.wiki.release.review import Decision, Review
from PyPoE.wiki.sites import POE2

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator

    from textual.app import ComposeResult
    from textual.binding import BindingType
    from textual.widget import Widget
    from textual.widgets.option_list import Option

    from PyPoE.wiki.sites import Site


_MAX_LISTED_ARTICLES = 5


class _ArtworkCheck(NamedTuple):
    root: Path
    build: str
    titles: list[str]
    drafts: list[Path]
    mappings: list[Path]


def _is_dict(value: object) -> TypeGuard[dict[str, object]]:
    return isinstance(value, dict)


def _proposal_text(decisions: Iterable[Decision]) -> Iterator[tuple[str, object]]:
    for decision in decisions:
        with decision.path.open("rb") as stream:
            raw = msgspec.json.decode(decision.line(stream), type=object)
        if not _is_dict(raw):
            msg = "Expected a JSON object in the review log"
            raise ValueError(msg)
        yield decision.title, raw.get("after")


@final
class Artwork(AppearanceScreen[None]):
    header: HeaderLine
    site: Site
    form: VerticalScroll
    policy: Static
    output: SingleInput
    titles: SingleInput
    files: SingleInput
    mappings: SingleInput
    controls: Matches
    status: StatusLine
    hint: RowActions
    keys: KeyBar
    BINDINGS: ClassVar[list[BindingType]] = [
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
        "Checking reads live wiki filenames and compares them with English client PNGs. Settings → Game bundles controls downloads from the game CDN. "
        "Each check appears in Review history. Open saved to browse an older plan.json offline. No uploads happen here."
    )

    def __init__(
        self,
        *,
        title: str = "",
        draft: str = "",
        decisions: Iterable[Decision] = (),
        build: str | None = None,
    ) -> None:
        super().__init__()
        self.initial_title = title
        self.draft = draft
        self.decisions = tuple(decisions)
        self.proposed = bool(self.decisions or draft)
        self.build = build
        self.busy = False

        self.site = POE2
        self.controls = Matches(markup=False)
        self.files = SingleInput()
        self.form = VerticalScroll()
        self.hint = RowActions()
        self.keys = KeyBar("")
        self.mappings = SingleInput()
        self.output = SingleInput()
        self.policy = Static(markup=False)
        self.titles = SingleInput()

    @override
    def compose(self) -> ComposeResult:
        offline = app_of(self).session.offline
        self.site = app_of(self).session.source.site
        if self.proposed:
            self.help_text = f"Check artwork reads {self.site.label} for the listed drafts. No uploads. If the check fails, retry here or return to change the selection. Settings → Game bundles controls downloads."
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
                        "\n".join(articles[:_MAX_LISTED_ARTICLES])
                        + (
                            f"\nand {len(articles) - _MAX_LISTED_ARTICLES:,} more"
                            if len(articles) > _MAX_LISTED_ARTICLES
                            else ""
                        )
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
                    placeholder=".wiki or exported .txt drafts, folder or unheld .jsonl",
                    id="art-drafts",
                )
                self.mappings = SingleInput(
                    placeholder="Path to JSON file mapping PNG filenames to client textures",
                    id="art-mapping",
                )
                yield Static("Wiki titles · separate with |")
                yield self.titles
                yield Static("Local drafts · optional")
                yield self.files
                yield Static("Custom mappings · optional")
                yield self.mappings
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

    @override
    def resumed(self, *, appearance_changed: bool) -> None:
        if not app_of(self).session.offline:
            self.refresh_actions()
        if (
            self.proposed
            and not self.busy
            and not self.controls.option_count
            and not self.status.has_class("error")
            and not self.status.has_class("success")
        ):
            require_scheduled(self.call_after_refresh(self.action_check), "refresh callback")

    @override
    def on_mount(self) -> None:
        self.refresh_actions()
        if self.proposed:
            # The originating action already named the scope and online read.
            return
        if app_of(self).session.offline:
            self.output = self.output.focus()
            self.status.show("Offline · Preview saved PNGs without wiki access.")
        else:
            self.titles = self.titles.focus()
            self.status.show(f"Read {self.site.label} and save a local preview. No uploads.")
        self.update_keys()

    def on_descendant_focus(self) -> None:
        self.update_keys()

    def on_option_list_option_highlighted(self) -> None:
        self.update_keys()

    def update_keys(self) -> None:
        if self.busy:
            self.hint.update("")
            return
        if self.proposed:
            self.hint.update("Enter Choose" if self.controls.display else "")
            self.keys.update(f"Esc Back  {GLOBAL_KEYS}")
            return
        if app_of(self).session.offline:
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
        return command_option("check", "Retry artwork check online", "run")

    def refresh_actions(self) -> None:
        session = app_of(self).session
        if self.proposed:
            self.policy.update(f"{self.site.label} · {session.artwork_bundle_label} · No uploads")
            if self.controls.option_count:
                self.controls = self.controls.set_options([self._retry_option()])
                self.controls.restore("check")
        elif not session.offline:
            current = self.controls.highlighted_option
            self.controls = self.controls.set_options(
                [
                    command_option("check", session.artwork_action, "run"),
                    command_option("open", "Open saved artwork…", "folder"),
                ]
            )
            self.controls.restore(current.id if current else "check")

    def on_option_list_option_selected(self, event: Matches.OptionSelected) -> None:
        if self.busy or not self.controls.accepts(event):
            return
        if event.option_id == "open":
            self.action_open()
        elif event.option_id == "check":
            self.action_check()

    def on_input_submitted(self, _event: Input.Submitted) -> None:
        if app_of(self).session.offline:
            self.action_open()
        else:
            self.action_check()

    def action_open(self) -> None:
        if self.proposed or self.busy or not self.is_active:
            return
        if not app_of(self).session.offline:
            require_scheduled(
                app_of(self).push_screen(
                    LocalPath(
                        "Open saved artwork", "Enter a preview folder or its plan.json file."
                    ),
                    self.open_saved,
                ),
                "screen change",
            )
            return
        try:
            if self.output.rejected is not None:
                msg = "Enter one folder or plan.json file."
                raise_error(ValueError(msg))
            folder = local_path(single_value(self.output.value), "preview folder or plan.json file")
        except ValueError as exc:
            self.status.show(plain_text(str(exc)), "error")
            return
        self.open_saved(folder)

    def open_saved(self, folder: Path | None) -> None:
        if folder is None:
            return
        try:
            if folder.name == "plan.json" and folder.is_file():
                folder = folder.parent
            review = Review(folder, report={"game": app_of(self).session.source.game})
            review.load_artwork(folder, saved=True)
            require_scheduled(
                app_of(self).push_screen(ReviewScreen(review, 0, history=True)), "screen change"
            )
        except (ValueError, TypeError, KeyError, OSError, RuntimeError) as exc:
            self.status.show(plain_text(f"Cannot open artwork: {exc}"), "error")

    def check_failed(self, message: str) -> None:
        self.status.show(plain_text(message), "error")
        if self.proposed and not app_of(self).session.offline:
            self.controls = self.controls.set_options([self._retry_option()])
            self.controls.display = True
            self.controls.restore("check")
            if not self.busy:
                self.controls = self.controls.focus()
                self.update_keys()

    def _check_input(self) -> _ArtworkCheck:
        session = app_of(self).session
        source = session.source
        build = source.build
        if session.offline:
            raise_error(
                ValueError(
                    "Offline · Enable online access to check artwork."
                    if self.proposed
                    else "Offline · Open a saved artwork folder instead."
                )
            )
        if source.site != self.site or not build or not source.root:
            msg = f"Select a local PoE {self.site.game} build in Game data first."
            raise_error(ValueError(msg))
        if self.build and build != self.build:
            msg = f"Select the matching PoE {self.site.game} build {self.build} first."
            raise_error(ValueError(msg))
        if any(field.rejected is not None for field in self.query(SingleInput)):
            msg = "Enter one line per field."
            raise_error(ValueError(msg))
        titles: list[str] = []
        drafts: list[Path] = []
        maps: list[Path] = []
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
                msg = "Enter a wiki title, draft path or mapping file."
                raise_error(ValueError(msg))
        return _ArtworkCheck(source.directory(), build, titles, drafts, maps)

    def action_check(self) -> None:
        if (
            self.busy
            or not self.is_active
            or app_of(self).write_task
            or not usable(app_of(self).size)
        ):
            return
        try:
            check = self._check_input()
        except (OSError, ValueError, RuntimeError) as exc:
            self.check_failed(str(exc))
            return
        self.busy = True
        if self.proposed:
            self.controls.display = False
        self.update_keys()
        self.keys.update("Esc Stop")
        previous = self.focused
        self.form.disabled = self.controls.disabled = True
        app_of(self).write_task = asyncio.create_task(self.run_check(previous, check))

    def write_drafts(self, path: Path, build: str) -> None:
        proposals = (
            _proposal_text(self.decisions)
            if self.decisions
            else [(self.initial_title or "Local draft", self.draft)]
        )
        with path.open("x", encoding="utf-8") as file:
            for title, text in proposals:
                print(
                    json.dumps({"build": build, "title": title, "text": text, "status": "unheld"}),
                    file=file,
                )

    async def run_check(self, previous: Widget | None, check: _ArtworkCheck) -> None:
        try:
            await self._run_check(check)
        except asyncio.CancelledError:
            self.check_failed("Artwork check stopped.")
        except (OSError, ValueError, KeyError, RuntimeError, TypeError) as exc:
            self.check_failed(f"Check failed: {exc}")
        finally:
            self.form.disabled = self.controls.disabled = False
            if not self.proposed:
                focus_widget(previous or self.titles)
            elif self.controls.display:
                self.controls = self.controls.focus()
            self.keys.display = True
            self.busy = False
            self.update_keys()
            app_of(self).write_task = None

    async def _run_check(self, check: _ArtworkCheck) -> None:
        session = app_of(self).session
        drafts = list(check.drafts)
        with (
            self.status.activity("Checking artwork and preparing PNGs", keys=self.keys),
            TemporaryDirectory() as temp,
        ):
            if self.proposed:
                path = Path(temp) / "drafts.jsonl"
                await asyncio.to_thread(self.write_drafts, path, check.build)
                drafts.append(path)
            request = release_preview(
                "artwork",
                patch=check.build,
                data_dir=check.root,
                state_dir=session.reports,
                game=self.site.game,
                live=True,
                login_reader=session.reader is not None,
                allow_download=session.artwork_download,
                titles=tuple(check.titles),
                drafts=tuple(drafts),
                mappings=tuple(check.mappings),
            )
            screen = await ReviewScreen.compare(app_of(self), request)
        self.status.show(plain_text(f"Saved in Review history · {request.directory}"), "success")
        if self.is_active:
            if self.proposed:
                require_scheduled(app_of(self).switch_screen(screen), "screen switch")
            else:
                require_scheduled(app_of(self).push_screen(screen), "screen change")

    def action_back(self) -> None:
        if not self.busy:
            require_scheduled(self.dismiss(), "screen dismissal")
        else:
            task = app_of(self).write_task
            if task:
                self.keys.update("Stopping…")
                stop_progress(task)
