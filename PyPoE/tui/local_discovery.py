"""Review explicit local PoE 2 name searches and gem source inspections."""

from __future__ import annotations

import json
import re
import shlex
from typing import TYPE_CHECKING, Literal, Protocol

from textual import on
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Input, OptionList, RadioSet, Select, Static
from textual.widgets.option_list import Option
from textual.worker import Worker

from PyPoE.cli.contract import is_local_label
from PyPoE.tui.app import Invocation, Matches, Readout, Runner, _literal, _names, plain_text
from PyPoE.tui.chrome import ResourceName
from PyPoE.tui.feedback import StatusLine
from PyPoE.tui.read_form import ReadForm
from PyPoE.tui.runner import LIMIT, Result, run_cli

if TYPE_CHECKING:
    from pathlib import Path


class LocalRead(Invocation, Protocol):
    @property
    def data_dir(self) -> Path: ...
    @property
    def language(self) -> str: ...
    @property
    def patch(self) -> str | None: ...


class _Name(Option):
    """Distinguish spaces and literal escapes on screen. Never parse the label back."""

    def __init__(self, kind: str, value: str) -> None:
        super().__init__(ResourceName(kind, plain_text(value.replace("\\", "\\\\"))))
        self.value = value


def _description(request: LocalRead, target: str) -> str:
    return (
        f"{target}\nRead only. No downloads or writes.\n\n"
        f"Requested language: {request.language}\n"
        "Missing translations may use English.\n"
        f"Requested schema: {request.patch or 'no override'}\nBuild not verified.\n"
        f"Directory: {str(request.data_dir)!r}\n\n"
        f"Repeat in a POSIX shell:\n{shlex.join(('pypoe', *request.argv))}"
    )


def _invalid_constant(value: str) -> None:
    # Python's JSON decoder also accepts NaN and Infinity. The CLI never emits them.
    raise ValueError(value)


def _inspect(
    data: bytes, request: LocalRead, gem_id: str | None, *, limit: int = LIMIT, full: bool = False
) -> str:
    """Validate a complete report, then return its original JSON or a bounded summary."""
    from PyPoE.game.source.builds import PatchVersion
    from PyPoE.tui.tables import _object

    if len(data) > limit:
        raise ValueError(
            f"Over the {limit // 1024} KiB limit. No partial report shown. F2 for CLI."
        )
    try:
        text = data.decode()
        report = json.loads(text, object_pairs_hook=_object, parse_constant=_invalid_constant)
        patch = report["patch"]
        source = report["source"]
        item = source["item"]["Id"]
        tables = source["tables"]
        hashes = (report["bundle_index_sha256"], report["source_sha256"])
        if (
            type(report["report_version"]) is not int
            or report["report_version"] != 1
            or "article" in report
            or report["language"] != request.language
            or (request.patch is not None and request.patch != patch)
            or not isinstance(item, str)
            or not item.isprintable()
            or not item.startswith("Metadata/")
            or (gem_id is not None and item != gem_id)
            or not isinstance(tables, dict)
            or not tables
            or not all(
                isinstance(rows, list) and rows and all(isinstance(row, dict) for row in rows)
                for rows in tables.values()
            )
            or not all(re.fullmatch("[0-9a-f]{64}", digest) for digest in hashes)
        ):
            raise ValueError
        PatchVersion(patch)
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        raise ValueError("Expected one complete gem source report for this request.") from exc
    if full:
        return text
    # Release the decoded report and its rows before escaping a separate preview.
    del text, report, source, tables
    return (
        f"{item}\nCLI patch: {patch} · Requested language: {request.language}\n"
        "CLI SHA-256 digests do not verify the build.\n"
        f"Index: {hashes[0]}\nSource: {hashes[1]}\n\n"
        f"JSON preview · F2 for the command\n{_literal(data)}"
    )


class LocalDiscovery(ReadForm[LocalRead]):
    """Opening a task or selecting a gem opens an editor, never a process."""

    short_height = 20
    default_status = "Read only · No saved settings"
    cancelled_message = "Read cancelled. No result."
    AUTO_FOCUS = "#local-directory"
    BINDINGS = [
        ("f5", "review", "Review"),
        ("enter", "read", "Run"),
        ("f2", "source", "Source"),
        ("escape", "back", "Back"),
    ]
    DEFAULT_CSS = """
    LocalDiscovery #local-title { background: $primary-background; padding: 0 1; text-style: bold; }
    LocalDiscovery #local-status { color: $accent; padding: 0 1; max-height: 2; }
    LocalDiscovery #local-status.error { color: $error; }
    LocalDiscovery #local-editor, LocalDiscovery #local-details { padding: 0 1; }
    LocalDiscovery Horizontal Static { width: 10; }
    LocalDiscovery Select { width: 1fr; }
    LocalDiscovery RadioSet { layout: horizontal; height: 1; }
    LocalDiscovery #local-names { height: 1fr; }
    LocalDiscovery #local-hint { color: $text-muted; }
    LocalDiscovery #local-keys { background: $panel; padding: 0 1; }
    """

    def __init__(
        self,
        task_id: Literal["item-find", "gem-find", "gem-inspect"],
        *,
        runner: Runner = run_cli,
        selection: tuple[LocalRead, str] | None = None,
    ) -> None:
        super().__init__(runner=runner)
        self._action_label = {
            "item-find": "Find base items",
            "gem-find": "Find gems",
            "gem-inspect": "Inspect a gem",
        }[task_id]
        self._task_id = task_id
        self._prefill = selection
        self._covered = False
        self._gem_id: str | None = None
        self._review_text = ""
        self._stderr = ""

    def compose(self) -> ComposeResult:
        from PyPoE.support.settings import LANGUAGES

        source, name = self._prefill or (None, "")
        yield Static(f"PoE 2 · {self._action_label} · Offline", id="local-title")
        self.status = StatusLine(self.default_status, id="local-status", markup=False)
        yield self.status
        with Vertical(id="local-editor") as self.editor:
            self.directory = Input(
                str(source.data_dir) if source else "",
                placeholder="Game or build folder",
                id="local-directory",
            )
            self.language = Select(
                ((label, label) for label in LANGUAGES),
                prompt="Choose a language",
                value=source.language if source else Select.NULL,
                compact=True,
            )
            self.patch = Input(
                source.patch if source else "", placeholder="Optional patch for layout"
            )
            self.term = Input(
                name,
                placeholder="Exact name or Metadata/… ID"
                if self._task_id == "gem-inspect"
                else "Blank lists all names",
            )
            for label, field in (
                ("Directory", self.directory),
                ("Language", self.language),
                ("Schema", self.patch),
                ("Gem" if self._task_id == "gem-inspect" else "Search", self.term),
            ):
                yield Horizontal(Static(label), field)
            self.selector = RadioSet("Name", "Metadata ID", compact=True)
            self.selector.display = self._task_id == "gem-inspect"
            yield self.selector
            hint = (
                "←→ Choose · Space Select\nNeeds a patch and local index."
                if self.selector.display
                else "Missing translations may use English."
            )
            yield Static(hint, id="local-hint")
        self.matches = Matches(markup=False, id="local-names")
        self.matches.display = False
        yield self.matches
        self.source_button = Button("Source and diagnostics", compact=True)
        self.source_button.display = False
        yield self.source_button
        yield from self._panels("local", self.editor, self.matches)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button is self.source_button:
            event.stop()
            self.action_source()

    def _edit(self, message: str = "", *, error: bool = False) -> None:
        self.source_button.display = False
        super()._edit(message, error=error)

    def on_mount(self) -> None:
        if self._prefill:
            self.selector.focus()

    @on(Input.Changed)
    @on(Select.Changed)
    @on(RadioSet.Changed)
    def clear_error(self) -> None:
        if self._phase == "edit" and self.status.has_class("error"):
            self._edit()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        if self._in_front() and self._phase == "edit" and event.input.has_focus:
            self.focus_next()

    def _request(self) -> LocalRead:
        from PyPoE.cli import contract

        path = self.directory.value
        portable = path.replace("\\", "/")
        if portable.startswith("//") or "://" in portable:
            raise ValueError("Choose a local directory, not a URL or network share.")
        language = self.language.value
        if not isinstance(language, str):
            raise ValueError("Choose a language.")
        patch = self.patch.value or None
        query = self.term.value
        if self._task_id == "gem-inspect":
            if self.selector.pressed_index < 0:
                raise ValueError("Select Name or Metadata ID.")
            by_id = self.selector.pressed_index == 1
            request = contract.gem_inspect(
                None if by_id else query,
                gem_id=query if by_id else None,
                data_dir=path,
                language=language,
                patch=patch,
            )
        else:
            find = contract.item_find if self._task_id == "item-find" else contract.gem_find
            request = find(query, data_dir=path, language=language, patch=patch)
        if str(request.data_dir).replace("\\", "/").startswith("//"):
            raise ValueError("Choose a local directory, not a network share.")
        if sum(len(arg.encode()) + 1 for arg in request.argv) > 8192:
            raise ValueError("Request too long. Use a shorter path or search.")
        return request

    def _edit(self, message: str = "", *, error: bool = False) -> None:
        self._gem_id = None
        self._review_text = ""
        self._stderr = ""
        self.matches.clear_options()
        super()._edit(message, error=error)

    def _in_front(self) -> bool:
        # Textual's is_current includes screens behind a modal.
        return self.is_active and not self._covered

    def _push_overlay(self, overlay: ModalScreen[None]) -> None:
        self._covered = True
        self.app.push_screen(overlay, self._restore)

    def _restore(self, _: None) -> None:
        # A queued Enter from before or during a modal belongs to the old list.
        # Give each choice a new identity while keeping the selected raw name.
        if self._task_id == "gem-find" and self.matches.display:
            selected = self.matches.highlighted
            self.matches.set_options(
                [_Name("gem", row.value) for row in self.matches.options if isinstance(row, _Name)]
            )
            self.matches.highlighted = selected
            self.matches.call_after_refresh(self.matches.scroll_to_highlight)
        self._covered = False

    def action_review(self) -> None:
        if self._phase != "edit" or not self._in_front() or self.language.expanded:
            return
        request = self._review_request()
        if request is None:
            return
        self._gem_id = self.term.value if self.selector.pressed_index == 1 else None
        term = self.term.value
        if self._task_id == "gem-inspect":
            target = f"Metadata ID: {term!r}" if self._gem_id else f"Gem name: {term!r}"
        else:
            target = f"Search: {term!r}" if term else "Search: all names"
        self._review_text = _description(request, target)
        self.text.update(self._review_text)
        self._show(self.details, f"Review · {self._action_label}", "Enter Run  ↑↓ Scroll  Esc Edit")

    def action_read(self) -> None:
        if self._in_front():
            self._run_reviewed("Reading local data…")

    def _show_result(self, request: LocalRead, job: Worker[Result]) -> None:
        result = job.result
        self.source_button.display = True
        keys = "↑↓ Scroll  Tab Source  Esc Edit"
        self._stderr = _literal(result.stderr) if result else ""
        if self._stderr:
            keys = "↑↓ Scroll  Tab Warnings  Esc Edit"
        try:
            if isinstance(job.error, TimeoutError):
                raise ValueError("Read timed out. F2 shows the command to retry in a terminal.")
            if job.error:
                raise ValueError(_literal(str(job.error).encode(errors="replace"))) from job.error
            if job.is_cancelled or result is None:
                raise ValueError("No result. Review and retry.")
            if result.returncode:
                raise ValueError(f"CLI exit {result.returncode}\n{self._stderr}")
            if self._task_id == "gem-inspect":
                self.text.update(_inspect(result.stdout, request, self._gem_id))
                self._show(self.details, "Gem source · JSON preview", keys)
                return
            names = _names(result.stdout, 2048, valid=is_local_label)
        except (ValueError, OSError) as exc:
            self.text.update(str(exc))
            title = "No preview" if result and result.returncode == 0 else "Read failed"
            self._show(self.details, title, "↑↓ Scroll  Tab Source  Esc Edit", error=True)
            return
        if not names:
            self.text.update("Try another search or leave it blank to list all names.")
            self._show(self.details, "No matches", keys)
            return
        kind = self._task_id.partition("-")[0]
        self.matches.set_options(_Name(kind, name) for name in names)
        self.matches.highlighted = 0
        if self._task_id == "gem-find":
            keys = "Enter Inspect form\n" + keys
        count = f"{len(names)} matches" if len(names) != 1 else "1 match"
        self._show(self.matches, f"{count} · Build not verified", keys)

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        event.stop()
        request = self._reviewed
        if (
            self._phase == "result"
            and self._task_id == "gem-find"
            and request is not None
            and self._in_front()
            and event.option_list is self.matches
            and self.matches.has_focus
            and event.option_index == self.matches.highlighted
            and self.matches.highlighted_option is event.option
            and isinstance(event.option, _Name)
        ):
            self._push_overlay(
                LocalDiscovery(
                    "gem-inspect",
                    runner=self._runner,
                    selection=(request, event.option.value),
                )
            )

    def action_source(self) -> None:
        if self._in_front() and self._phase == "result" and self._reviewed is not None:
            text = self._review_text
            if self._stderr:
                text += f"\n\nCLI diagnostics:\n{self._stderr}"
            self._push_overlay(Readout("Source and diagnostics", text))

    async def action_back(self) -> None:
        if self._in_front():
            await super().action_back()
