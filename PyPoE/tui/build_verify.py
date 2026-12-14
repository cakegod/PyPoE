"""Review and verify a local build without offering to download or repair it."""

from __future__ import annotations

import shlex

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Input, RadioSet, Static, TextArea
from textual.worker import Worker

from PyPoE.cli.contract import BuildVerification
from PyPoE.tui.app import _literal
from PyPoE.tui.feedback import StatusLine
from PyPoE.tui.read_form import ReadForm
from PyPoE.tui.runner import Result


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


class BuildVerify(ReadForm[BuildVerification]):
    """Require a scope and a separate review before invoking the typed request."""

    short_height = 19
    default_status = "Cache parent contains build folders."
    cancelled_message = "Check cancelled. No conclusion."
    AUTO_FOCUS = "#verify-game"
    BINDINGS = [
        ("f5", "review", "Review"),
        ("enter", "verify", "Verify"),
        ("escape", "back", "Back"),
    ]
    DEFAULT_CSS = """
    BuildVerify #verify-title { background: $primary-background; padding: 0 1; text-style: bold; }
    BuildVerify #verify-status { color: $accent; padding: 0 1; max-height: 2; }
    BuildVerify #verify-status.error { color: $error; }
    BuildVerify #verify-form, BuildVerify #verify-details { padding: 0 1; }
    BuildVerify Horizontal Static { width: 8; }
    BuildVerify #verify-scope { layout: horizontal; height: 1; }
    BuildVerify #verify-hint { color: $text-muted; }
    BuildVerify #verify-tables { height: 1fr; }
    BuildVerify #verify-keys { background: $panel; padding: 0 1; }
    """

    def compose(self) -> ComposeResult:
        yield Static("Verify a build · Offline · Read only", id="verify-title")
        self.status = StatusLine(self.default_status, id="verify-status", markup=False)
        yield self.status
        with Vertical(id="verify-form") as self.form:
            self.game = Input(placeholder="1 or 2", id="verify-game")
            self.patch = Input(placeholder="Exact dotted build number", id="verify-patch")
            self.parent_dir = Input(placeholder="Folder containing builds", id="verify-parent")
            for label, field in (
                ("Game", self.game),
                ("Patch", self.patch),
                ("Parent", self.parent_dir),
            ):
                yield Horizontal(Static(label), field)
            self.scope = RadioSet("Tables only", "Whole build", id="verify-scope", compact=True)
            yield self.scope
            self.hint = Static("←→ Choose scope  Space Select", id="verify-hint")
            yield self.hint
            self.tables = TextArea(
                placeholder="ItemClasses", tab_behavior="focus", compact=True, id="verify-tables"
            )
            self.tables.display = False
            yield self.tables
        yield from self._panels("verify", self.form)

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

    def action_review(self) -> None:
        if self._phase != "edit" or not self.is_current:
            return
        request = self._review_request()
        if request is None:
            return
        scope = "Selected tables only" if request.tables else "Whole build"
        self.text.update(_describe(request))
        self._show(self.details, f"Review · {scope}", "Enter Verify  ↑↓ Scroll  Esc Edit")

    def action_verify(self) -> None:
        if self.is_current:
            self._run_reviewed("Checking local files…")

    def _show_result(self, request: BuildVerification, job: Worker[Result]) -> None:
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
        self.text.update(f"{report}\n\n{_describe(request)}")
        self._show(self.details, title, "↑↓ Scroll  Esc Edit  Ctrl+Q Quit", error=failed)
