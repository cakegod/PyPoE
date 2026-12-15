"""Review, revalidate and run one cancellable read from a terminal form."""

from __future__ import annotations

from contextlib import suppress
from typing import Generic, TypeVar

from textual import events
from textual.app import ComposeResult
from textual.containers import VerticalScroll
from textual.screen import ModalScreen
from textual.widget import Widget
from textual.widgets import Button, Static
from textual.worker import Worker, WorkerCancelled, WorkerFailed

from PyPoE.tui.app import Invocation, Runner, _literal
from PyPoE.tui.feedback import KeyBar, StatusLine
from PyPoE.tui.runner import Result, run_cli

Request = TypeVar("Request", bound=Invocation)


class ReadForm(ModalScreen[None], Generic[Request]):
    """Screens own input and presentation. Never dispatch a changed or unreviewed request."""

    EDIT_KEYS = "Tab Next  Enter Choose  Esc Back"
    default_status: str
    cancelled_message: str
    short_height: int
    status: StatusLine
    DEFAULT_CSS = """
    ReadForm { background: $surface; }
    ReadForm Horizontal { height: 3; align-vertical: middle; }
    ReadForm Horizontal Static { height: 100%; content-align: left middle; }
    ReadForm Horizontal Input { width: 1fr; }
    ReadForm RadioButton { width: auto; margin: 0 1 0 0; }
    ReadForm.short Horizontal, ReadForm.short Input { height: 1; border: none; }
    """

    def __init__(self, *, runner: Runner = run_cli) -> None:
        super().__init__()
        self._runner = runner
        self._phase = "edit"
        self._reviewed: Request | None = None
        self._job: Worker[Result] | None = None
        self._return_focus: Widget | None = None

    def _panels(self, prefix: str, editor: Widget, *results: Widget) -> ComposeResult:
        self.editor = editor
        self.text = Static(markup=False)
        self.details = VerticalScroll(self.text, id=f"{prefix}-details")
        self.details.display = False
        self._views = (editor, self.details, *results)
        yield self.details
        self.review_button = Button("Review…", compact=True)
        yield self.review_button
        self.keys = KeyBar(self.EDIT_KEYS, id=f"{prefix}-keys")
        yield self.keys

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button is self.review_button and self._phase == "edit":
            event.stop()
            self.action_review()

    def action_review(self) -> None:
        raise NotImplementedError

    def on_resize(self, event: events.Resize) -> None:
        self.set_class(event.size.height < self.short_height, "short")

    def _show(self, panel: Widget, title: str, keys: str, *, error: bool = False) -> None:
        self.status.set_class(error, "error")
        self.status.update(title)
        self.keys.update(keys)
        for widget in self._views:
            widget.display = widget is panel
        self.review_button.display = panel is self.editor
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
        self._show(self.editor, message or self.default_status, self.EDIT_KEYS, error=error)

    def _request(self) -> Request:
        raise NotImplementedError

    def _show_result(self, request: Request, job: Worker[Result]) -> None:
        raise NotImplementedError

    def _review_request(self) -> Request | None:
        try:
            request = self._request()
        except (ValueError, OSError) as exc:
            self._edit(_literal(str(exc).encode(errors="replace")), error=True)
            return None
        self._return_focus = self.focused
        self._reviewed = request
        self._phase = "review"
        return request

    def _run_reviewed(self, status: str) -> None:
        request = self._reviewed
        if self._phase != "review" or request is None:
            return
        try:
            current = self._request()
        except (ValueError, OSError):
            current = None
        if current != request:
            self._edit("Inputs changed. Review them again.", error=True)
            return
        self._phase = "running"
        self._show(self.details, status, "Esc Cancel  Ctrl+Q Quit")

        async def read() -> Result:
            with self.status.activity(status):
                return await self._runner(request.argv)

        self._job = self.run_worker(read, exit_on_error=False)

    def on_worker_state_changed(self, event: Worker.StateChanged) -> None:
        event.stop()
        job, request = self._job, self._reviewed
        if job is None or event.worker is not job or not job.is_finished or request is None:
            return
        self._job = None
        self._phase = "result"
        self._show_result(request, job)

    async def _stop(self) -> None:
        # Detach first: even a runner that returns after cancellation is stale.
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
            self._edit(self.cancelled_message)
        else:
            self._edit()

    async def on_unmount(self) -> None:
        await self._stop()
