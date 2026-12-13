"""Review explicit local PoE 2 name searches and gem source inspections."""

from __future__ import annotations

import json
import re
import shlex
from contextlib import suppress
from typing import TYPE_CHECKING, Literal, Protocol

from textual import events, on
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Input, OptionList, RadioSet, Select, Static
from textual.widgets.option_list import Option
from textual.worker import Worker, WorkerCancelled, WorkerFailed

from PyPoE.cli.contract import is_local_label
from PyPoE.tui.app import Invocation, Matches, Readout, Runner, _literal, _names, plain_text
from PyPoE.tui.runner import LIMIT, Result, run_cli

if TYPE_CHECKING:
    from pathlib import Path

    from textual.widget import Widget


class LocalRead(Invocation, Protocol):
    @property
    def data_dir(self) -> Path: ...
    @property
    def language(self) -> str: ...
    @property
    def patch(self) -> str | None: ...


class _Name(Option):
    """Distinguish spaces and literal escapes on screen. Never parse the label back."""

    def __init__(self, value: str) -> None:
        super().__init__(plain_text(value.replace("\\", "\\\\")))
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


def _inspect(data: bytes, request: LocalRead, gem_id: str | None, *, limit: int = LIMIT) -> str:
    """Summarize only a complete CLI report. Digests are reported, not attested."""
    from PyPoE.game.source.builds import PatchVersion
    from PyPoE.tui.tables import _object

    if len(data) > limit:
        raise ValueError(
            f"Over the {limit // 1024} KiB limit. No partial report shown. F2 for CLI."
        )
    try:
        report = json.loads(
            data.decode(), object_pairs_hook=_object, parse_constant=_invalid_constant
        )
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
    return (
        f"{item}\nCLI patch: {patch} · Requested language: {request.language}\n"
        "CLI SHA-256 digests do not verify the build.\n"
        f"Index: {hashes[0]}\nSource: {hashes[1]}\n\n"
        f"JSON preview · F2 for the command\n{_literal(data)}"
    )


class LocalDiscovery(ModalScreen[None]):
    """Opening a task or selecting a gem opens an editor, never a process."""

    AUTO_FOCUS = "#local-directory"
    BINDINGS = [
        ("f5", "review", "Review"),
        ("enter", "read", "Run"),
        ("f2", "source", "Source"),
        ("escape", "back", "Back"),
    ]
    DEFAULT_CSS = """
    LocalDiscovery { background: $surface; }
    LocalDiscovery #local-title { background: $primary-background; padding: 0 1; text-style: bold; }
    LocalDiscovery #local-status { color: $accent; padding: 0 1; max-height: 2; }
    LocalDiscovery #local-status.error { color: $error; }
    LocalDiscovery #local-editor, LocalDiscovery #local-details { padding: 0 1; }
    LocalDiscovery Horizontal { height: 3; align-vertical: middle; }
    LocalDiscovery Horizontal Static { width: 10; height: 100%; content-align: left middle; }
    LocalDiscovery Horizontal Input, LocalDiscovery Select { width: 1fr; }
    LocalDiscovery RadioSet { layout: horizontal; height: 1; }
    LocalDiscovery RadioButton { width: auto; margin: 0 1 0 0; }
    LocalDiscovery #local-names { height: 1fr; }
    LocalDiscovery #local-hint { color: $text-muted; }
    LocalDiscovery #local-keys { background: $panel; padding: 0 1; }
    LocalDiscovery.short Horizontal, LocalDiscovery.short Input { height: 1; border: none; }
    """

    def __init__(
        self,
        task_id: Literal["item-find", "gem-find", "gem-inspect"],
        *,
        runner: Runner = run_cli,
        selection: tuple[LocalRead, str] | None = None,
    ) -> None:
        super().__init__()
        self._action_label = {
            "item-find": "Find base items",
            "gem-find": "Find gems",
            "gem-inspect": "Inspect a gem",
        }[task_id]
        self._task_id = task_id
        self._runner = runner
        self._prefill = selection
        self._covered = False
        self._phase = "edit"
        self._reviewed: LocalRead | None = None
        self._job: Worker[Result] | None = None
        self._return_focus: Widget | None = None
        self._gem_id: str | None = None
        self._review_text = ""
        self._stderr = ""

    def compose(self) -> ComposeResult:
        from PyPoE.support.settings import LANGUAGES

        source, name = self._prefill or (None, "")
        yield Static(f"PoE 2 · {self._action_label} · Offline", id="local-title")
        self.status = Static("Read only · No saved settings", id="local-status", markup=False)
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
                with Horizontal():
                    yield Static(label)
                    yield field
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
        self.text = Static(markup=False)
        self.details = VerticalScroll(self.text, id="local-details")
        self.details.display = False
        yield self.details
        self.keys = Static("Tab Next  F5 Review  Esc Back", id="local-keys")
        yield self.keys

    def on_mount(self) -> None:
        if self._prefill:
            self.selector.focus()

    def on_resize(self, event: events.Resize) -> None:
        self.set_class(event.size.height < 20, "short")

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

    def _show(self, panel: Widget, title: str, keys: str, *, error: bool = False) -> None:
        self.status.set_class(error, "error")
        self.status.update(title)
        self.keys.update(keys)
        for widget in (self.editor, self.details, self.matches):
            widget.display = widget is panel
        if panel is self.editor:
            if self._return_focus is not None:
                self._return_focus.focus()
                self._return_focus = None
        else:
            panel.focus()
            panel.scroll_home(animate=False)

    def _edit(self, message: str = "", *, error: bool = False) -> None:
        self._phase = "edit"
        self._reviewed = None
        self._gem_id = None
        self._review_text = ""
        self._stderr = ""
        self.matches.clear_options()
        self._show(
            self.editor,
            message or "Read only · No saved settings",
            "Tab Next  F5 Review  Esc Back",
            error=error,
        )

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
                [_Name(row.value) for row in self.matches.options if isinstance(row, _Name)]
            )
            self.matches.highlighted = selected
            self.matches.call_after_refresh(self.matches.scroll_to_highlight)
        self._covered = False

    def action_review(self) -> None:
        if self._phase != "edit" or not self._in_front() or self.language.expanded:
            return
        try:
            request = self._request()
        except (ValueError, OSError) as exc:
            self._edit(_literal(str(exc).encode(errors="replace")), error=True)
            return
        self._reviewed = request
        self._gem_id = self.term.value if self.selector.pressed_index == 1 else None
        self._return_focus = self.focused
        self._phase = "review"
        term = self.term.value
        if self._task_id == "gem-inspect":
            target = f"Metadata ID: {term!r}" if self._gem_id else f"Gem name: {term!r}"
        else:
            target = f"Search: {term!r}" if term else "Search: all names"
        self._review_text = _description(request, target)
        self.text.update(self._review_text)
        self._show(self.details, f"Review · {self._action_label}", "Enter Run  ↑↓ Scroll  Esc Edit")

    def action_read(self) -> None:
        request = self._reviewed
        if self._phase != "review" or request is None or not self._in_front():
            return
        try:
            current = self._request()
        except (ValueError, OSError):
            current = None
        if current != request:
            self._edit("Inputs changed. Review them again.", error=True)
            return
        self._phase = "running"
        self._show(self.details, "Reading local data…", "Esc Cancel  Ctrl+Q Quit")

        async def read() -> Result:
            return await self._runner(request.argv)

        self._job = self.run_worker(read, exit_on_error=False)

    def on_worker_state_changed(self, event: Worker.StateChanged) -> None:
        event.stop()
        job, request = self._job, self._reviewed
        if job is None or event.worker is not job or not job.is_finished or request is None:
            return
        self._job = None
        self._phase = "result"
        result = job.result
        keys = "↑↓ Scroll  F2 Source  Esc Edit"
        self._stderr = _literal(result.stderr) if result else ""
        if self._stderr:
            keys = "↑↓ Scroll  F2 Warnings  Esc Edit"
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
            self._show(self.details, title, "↑↓ Scroll  F2 Source  Esc Edit", error=True)
            return
        if not names:
            self.text.update("Try another search or leave it blank to list all names.")
            self._show(self.details, "No matches", keys)
            return
        self.matches.set_options(_Name(name) for name in names)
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

    async def _stop(self) -> None:
        job, self._job = self._job, None
        if job is not None:
            job.cancel()
            with suppress(WorkerCancelled, WorkerFailed):
                await job.wait()

    async def action_back(self) -> None:
        if not self._in_front():
            return
        if self._phase == "edit":
            self.dismiss()
        elif self._phase == "running":
            await self._stop()
            self._edit("Read cancelled. No result.")
        else:
            self._edit()

    async def on_unmount(self) -> None:
        await self._stop()
