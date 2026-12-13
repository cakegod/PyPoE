"""Review and verify a local build without offering to download or repair it."""

from __future__ import annotations

import shlex
from contextlib import suppress
from typing import TYPE_CHECKING

from textual import events
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Input, RadioSet, Static, TextArea
from textual.worker import Worker, WorkerCancelled, WorkerFailed

from PyPoE.tui.app import Runner, _literal
from PyPoE.tui.runner import Result, run_cli

if TYPE_CHECKING:
    from textual.widget import Widget

    from PyPoE.cli.contract import BuildVerification


def _describe(request: BuildVerification) -> str:
    scope = (
        "Selected tables only:\n" + "\n".join(f"  {name!r}" for name in request.tables)
        if request.tables
        else "Whole build: required files only."
    )
    return (
        f"PoE {request.game} · Patch {request.patch}\n"
        "Checks use the local manifest. This does not prove authenticity. No downloads or repairs.\n\n"
        f"Cache parent: {request.cache_dir}\nBuild folder: {request.cache_dir / request.patch}\n"
        f"{scope}"
        f"\n\nRepeat in a POSIX shell:\n{shlex.join(('pypoe', *request.argv))}"
    )


class BuildVerify(ModalScreen[None]):
    """Require a scope and a separate review before invoking the typed request."""

    AUTO_FOCUS = "#verify-game"
    BINDINGS = [
        ("f5", "review", "Review"),
        ("enter", "verify", "Verify"),
        ("escape", "back", "Back"),
    ]
    DEFAULT_CSS = """
    BuildVerify { background: $surface; }
    BuildVerify #verify-title { background: $primary-background; padding: 0 1; text-style: bold; }
    BuildVerify #verify-status { color: $accent; padding: 0 1; max-height: 2; }
    BuildVerify #verify-status.error { color: $error; }
    BuildVerify #verify-form, BuildVerify #verify-details { padding: 0 1; }
    BuildVerify Horizontal { height: 3; align-vertical: middle; }
    BuildVerify Horizontal Static { width: 8; height: 100%; content-align: left middle; }
    BuildVerify Horizontal Input { width: 1fr; }
    BuildVerify #verify-scope { layout: horizontal; height: 1; }
    BuildVerify RadioButton { width: auto; margin: 0 1 0 0; }
    BuildVerify #verify-hint { color: $text-muted; }
    BuildVerify #verify-tables { height: 1fr; }
    BuildVerify #verify-keys { background: $panel; padding: 0 1; }
    BuildVerify.short Horizontal, BuildVerify.short Input { height: 1; border: none; }
    """

    def __init__(self, *, runner: Runner = run_cli) -> None:
        super().__init__()
        self._runner = runner
        self._phase = "edit"
        self._reviewed: BuildVerification | None = None
        self._job: Worker[Result] | None = None
        self._return_focus: Widget | None = None

    def compose(self) -> ComposeResult:
        yield Static("Verify a build · Offline · Read only", id="verify-title")
        self.status = Static(
            "Cache parent contains build folders.", id="verify-status", markup=False
        )
        yield self.status
        with Vertical(id="verify-form") as self.form:
            with Horizontal():
                yield Static("Game")
                self.game = Input(placeholder="1 or 2", id="verify-game")
                yield self.game
            with Horizontal():
                yield Static("Patch")
                self.patch = Input(placeholder="Exact dotted build number", id="verify-patch")
                yield self.patch
            with Horizontal():
                yield Static("Parent")
                self.parent_dir = Input(placeholder="Folder containing builds", id="verify-parent")
                yield self.parent_dir
            self.scope = RadioSet("Tables only", "Whole build", id="verify-scope", compact=True)
            yield self.scope
            self.hint = Static("←→ Choose scope  Space Select", id="verify-hint")
            yield self.hint
            self.tables = TextArea(
                placeholder="ItemClasses", tab_behavior="focus", compact=True, id="verify-tables"
            )
            self.tables.display = False
            yield self.tables
        self.text = Static(markup=False)
        self.details = VerticalScroll(self.text, id="verify-details")
        self.details.display = False
        yield self.details
        self.keys = Static("Tab Next  F5 Review  Esc Back", id="verify-keys")
        yield self.keys

    def on_resize(self, event: events.Resize) -> None:
        self.set_class(event.size.height < 19, "short")

    def on_input_changed(self, event: Input.Changed) -> None:
        event.stop()  # The underlying search field belongs to another screen.

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        if self._phase == "edit" and event.input.has_focus:
            self.focus_next()

    def on_radio_set_changed(self, event: RadioSet.Changed) -> None:
        event.stop()
        self.tables.display = self.scope.pressed_index == 0
        self.hint.update(
            "Tables only · Tab, one name per line."
            if self.tables.display
            else "Whole build · All required files."
        )

    def _request(self) -> BuildVerification:
        from PyPoE.cli.contract import build_verify

        if self.game.value not in {"1", "2"}:
            raise ValueError("Choose game 1 or 2.")
        parent = self.parent_dir.value.replace("\\", "/")
        if parent.startswith("//") or "://" in parent:
            raise ValueError("Choose a local cache parent, not a URL or network share.")
        if self.scope.pressed_index == -1:
            raise ValueError("Choose selected tables or the whole build.")
        tables = ()
        if self.scope.pressed_index == 0:
            if not self.tables.text.strip():
                raise ValueError("Give at least one table name.")
            tables = tuple(self.tables.text.removesuffix("\n").split("\n"))
        request = build_verify(
            game=int(self.game.value),
            patch=self.patch.value,
            cache_dir=self.parent_dir.value,
            tables=tables,
        )
        if str(request.cache_dir).replace("\\", "/").startswith("//"):
            raise ValueError("Choose a local cache parent, not a network share.")
        if sum(len(arg.encode()) + 1 for arg in request.argv) > 8192:
            raise ValueError(
                "Request too long for this form. Try fewer table names or a shorter path."
            )
        return request

    def _edit(self, message: str = "", *, error: bool = False) -> None:
        self._phase = "edit"
        self._reviewed = None
        self.status.set_class(error, "error")
        self.status.update(message or "Cache parent contains build folders.")
        self.details.display = False
        self.form.display = True
        self.keys.update("Tab Next  F5 Review  Esc Back")
        if self._return_focus is not None:
            self._return_focus.focus()
            self._return_focus = None

    def _show(self, title: str, message: str, keys: str, *, error: bool = False) -> None:
        self.status.set_class(error, "error")
        self.status.update(title)
        self.form.display = False
        self.details.display = True
        self.text.update(message)
        self.details.scroll_home(animate=False)
        self.details.focus()
        self.keys.update(keys)

    def action_review(self) -> None:
        if self._phase != "edit" or not self.is_current:
            return
        try:
            request = self._request()
        except (ValueError, OSError) as exc:
            self._edit(_literal(str(exc).encode(errors="replace")), error=True)
            return
        self._return_focus = self.focused
        self._reviewed = request
        self._phase = "review"
        scope = "Selected tables only" if request.tables else "Whole build"
        self._show(f"Review · {scope}", _describe(request), "Enter Verify  ↑↓ Scroll  Esc Edit")

    def action_verify(self) -> None:
        request = self._reviewed
        if not self.is_current or self._phase != "review" or request is None:
            return
        try:
            current = self._request()
        except (ValueError, OSError):
            current = None
        if current != request:
            self._edit("Inputs changed. Review them again.", error=True)
            return
        self._phase = "running"
        self._show("Checking local files…", _describe(request), "Esc Cancel  Ctrl+Q Quit")

        async def verify() -> Result:
            return await self._runner(request.argv)

        self._job = self.run_worker(verify, exit_on_error=False)

    def on_worker_state_changed(self, event: Worker.StateChanged) -> None:
        event.stop()
        job, request = self._job, self._reviewed
        if job is None or event.worker is not job or not job.is_finished or request is None:
            return
        self._job = None
        self._phase = "result"
        failed = True
        if job.is_cancelled:
            title, report = "Check cancelled", "No conclusion. Review and retry."
        elif isinstance(job.error, TimeoutError):
            title, report = "Check timed out", "No conclusion. Retry the check in a terminal."
        elif job.error:
            title = "Check could not finish"
            report = _literal(str(job.error).encode(errors="replace"))
        elif job.result is None or (not job.result.returncode and not job.result.stdout.strip()):
            title, report = "No verification result", "No conclusion. Review and retry."
        elif job.result.returncode:
            title = f"Check failed · CLI exit {job.result.returncode}"
            report = "No repair or download was attempted."
        else:
            failed = False
            title = "Selected tables verified" if request.tables else "Build cache checked"
            report = _literal(job.result.stdout).rstrip("\n")
        if job.result and job.result.stderr:
            report += f"\n\nCLI diagnostics only:\n{_literal(job.result.stderr)}"
        self._show(
            title,
            f"{report}\n\n{_describe(request)}",
            "↑↓ Scroll  Esc Edit  Ctrl+Q Quit",
            error=failed,
        )

    async def _stop(self) -> None:
        job, self._job = self._job, None
        if job is not None:
            job.cancel()
            with suppress(WorkerCancelled, WorkerFailed):
                await job.wait()

    async def action_back(self) -> None:
        if self._phase == "edit":
            self.dismiss()
        elif self._phase == "running":
            await self._stop()
            self._edit("Check cancelled. No conclusion.")
        else:
            self._edit()

    async def on_unmount(self) -> None:
        await self._stop()
