"""Search the included PoE 2 uniques and preview one wiki draft at a time."""

import shlex
from collections.abc import Awaitable, Callable
from contextlib import suppress
from functools import partial
from typing import NamedTuple, Protocol

from textual import events
from textual.app import App, ComposeResult
from textual.containers import Horizontal, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Input, OptionList, Static
from textual.worker import Worker, WorkerCancelled, WorkerFailed

from PyPoE.tui.runner import LIMIT, Result, run_cli


class Invocation(Protocol):
    @property
    def argv(self) -> tuple[str, ...]: ...


class Commands(Protocol):
    def unique_find(self, query: str, /) -> Invocation: ...
    def unique_export(self, name: str, /) -> Invocation: ...


class Reply(NamedTuple):
    argv: tuple[str, ...]
    result: Result


Runner = Callable[[tuple[str, ...]], Awaitable[Result]]
INTRO = (
    "Search for part of a name, like hail, or press Enter with a blank search to browse all."
    "\n\nChoose an item to preview its wiki draft. Nothing is saved or published."
)
PICK = "Select a match to preview its wiki draft. Nothing is saved or published."


def _literal(data: bytes) -> str:
    # Bound costly terminal layout separately from the captured CLI streams.
    prefix = data[:16384]
    text = prefix.decode("utf-8", "replace").replace("\r\n", "\n")
    clean = "".join(c if c.isprintable() or c in "\n\t" else "�" for c in text)
    return clean + ("\n[Preview truncated]" if len(data) > len(prefix) else "")


def _names(data: bytes) -> list[str]:
    if len(data) <= LIMIT:
        names = data.decode().replace("\r\n", "\n").removesuffix("\n").split("\n") if data else []
        if len(names) <= 1024 and all(
            s.strip() and s.isprintable() and len(s) <= 256 for s in names
        ):
            return names
    raise ValueError("Invalid or oversized name list. Try a narrower search.")


class Matches(OptionList):
    """Keep the current option in view when the pane changes size."""

    def on_resize(self) -> None:
        self.call_after_refresh(self.scroll_to_highlight)

    def action_select(self) -> None:
        # The mouse wheel can scroll away from the highlight. Reveal it first.
        previous = self.scroll_offset
        self.scroll_to_highlight()
        if self.scroll_offset == previous and self.scrollable_content_region:
            super().action_select()


class Diagnostics(ModalScreen[None]):
    AUTO_FOCUS = "#messages"
    BINDINGS = [("escape,f2", "dismiss", "Back")]

    def __init__(self, source: str, text: str) -> None:
        super().__init__()
        self._source = source
        self._text = text

    def compose(self) -> ComposeResult:
        yield Static(f"{self._source} diagnostics · stderr", id="source")
        yield VerticalScroll(Static(self._text, markup=False), id="messages")
        yield Static("↑↓ Scroll  Home/End  Esc Back  Ctrl+Q Quit", id="keys")


class UniqueApp(App[None]):
    """Only explicit submissions run a command; navigation never does."""

    ENABLE_COMMAND_PALETTE = False
    AUTO_FOCUS = "#query"
    BINDINGS = [("escape", "back", "Back"), ("f2", "diagnostics", "Diagnostics")]
    CSS = """
    #source { background: $primary-background; color: $text; text-style: bold; padding: 0 1; }
    #status { color: $accent; padding: 0 1; max-height: 2; }
    #status.error { color: $error; }
    #matches { width: 32; height: 1fr; }
    #details { padding: 0 1; border: tall $border-blurred; }
    #details:focus { border: tall $border; }
    #diagnostics { color: $warning; padding: 0 1; height: 1; display: none; }
    #messages { background: $surface; padding: 0 1; }
    #replay { color: $accent; }
    #keys { background: $panel; padding: 0 1; }
    Screen.narrow #matches { width: 1fr; }
    Screen.short Input, Screen.short #matches, Screen.short #details { border: none; }
    Screen.short Input { height: 1; }
    """

    def __init__(self, commands: Commands, runner: Runner = run_cli) -> None:
        super().__init__()
        self._commands = commands
        self._runner = runner
        self._job: Worker[Reply] | None = None
        self._preview: str | None = None
        self._submitted = ""
        self._search_stderr = ""
        self._stderr = ""

    def compose(self) -> ComposeResult:
        yield Static("PoE 2 uniques · Bundled snapshot · Read only", id="source")
        self.search_box = Input(placeholder="Name or part of a name", id="query")
        yield self.search_box
        self.status = Static("Preview a wiki draft", id="status", markup=False)
        yield self.status
        self.diagnostics = Static(id="diagnostics", markup=False)
        yield self.diagnostics
        with Horizontal():
            self.matches = Matches(id="matches", markup=False)
            yield self.matches
            self.body = Static(INTRO, id="body", markup=False)
            self.replay = Static(id="replay", markup=False)
            self.details = VerticalScroll(self.body, self.replay, id="details", can_focus=False)
            yield self.details
        self.keys = Static(id="keys")
        yield self.keys

    def on_resize(self, event: events.Resize) -> None:
        self.matches.screen.set_class(event.size.height < 14, "short")
        self.matches.screen.set_class(event.size.width < 76, "narrow")
        self._layout_panes()

    def _layout_panes(self) -> None:
        narrow = self.matches.screen.has_class("narrow")
        self.matches.display = bool(self.matches.option_count) and not (narrow and self._preview)
        self.details.display = not self.matches.display or not narrow
        self.details.can_focus = self._preview is not None or self.status.has_class("error")
        self._hints()

    def on_descendant_focus(self, event: events.DescendantFocus) -> None:
        if (
            event.widget is self.matches
            and self.matches.has_focus
            and self._preview
            and not self._job
        ):
            self._show_matches()
        self._hints()

    def _hints(self) -> None:
        if self._job:
            hint = "Esc Cancel"
        elif self.matches.has_focus:
            hint = "↑↓ Move  Enter Preview  Esc Back"
        elif self.details.has_focus:
            hint = (
                "↑↓ Scroll  End Commands  Esc Back"
                if self.replay.content
                else "↑↓ Scroll  Esc Back"
            )
        else:
            hint = "Enter Search"
        self.keys.update(f"{hint}  Ctrl+Q Quit")

    def action_diagnostics(self) -> None:
        if self._stderr:
            source = "Draft" if self._preview else "Search"
            self.push_screen(Diagnostics(source, self._stderr))

    def _show(
        self,
        title: str,
        text: str,
        *,
        preview: str | None = None,
        error: bool = False,
        stderr: str = "",
    ) -> None:
        self._preview = preview
        self.status.set_class(error, "error")
        self.status.update(title)
        self._stderr = stderr
        self.diagnostics.display = bool(stderr)
        if stderr:
            source = "draft" if preview else "search"
            first_line = stderr.partition("\n")[0]
            self.diagnostics.update(f"F2 Show {source} stderr: {first_line}")
        self.body.update(text)
        self.replay.update("")
        self.details.scroll_home(animate=False)
        self._layout_panes()

    def _show_matches(self) -> None:
        count = self.matches.option_count
        self._show(
            f"{count} match" if count == 1 else f"{count} matches", PICK, stderr=self._search_stderr
        )
        self.matches.focus()

    def on_input_changed(self, event: Input.Changed) -> None:
        if not self._job and event.value == self.search_box.value:
            self._reset_search()

    def _reset_search(self) -> None:
        self._search_stderr = ""
        self.matches.clear_options()
        self._show("Preview a wiki draft", INTRO)
        self.search_box.focus()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if not self._job and self.search_box.has_focus and event.value == self.search_box.value:
            self.matches.clear_options()
            self._start(None)

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        # A queued event from an old list must never preview a new row at the same index.
        if (
            not self._job
            and self.matches.has_focus
            and self.search_box.value == self._submitted
            and self.matches.highlighted == event.option_index
            and self.matches.get_option_at_index(event.option_index) is event.option
        ):
            self._start(str(event.option.prompt))

    def _start(self, name: str | None) -> None:
        self.search_box.disabled = self.matches.disabled = True
        self._submitted = self.search_box.value
        self._job = self.run_worker(partial(self._load, self._submitted, name), exit_on_error=False)
        self._show("Searching…" if name is None else f"Preparing {name}…", "", preview=name)

    async def _load(self, query: str, name: str | None) -> Reply:
        request = (
            self._commands.unique_export(name)
            if name is not None
            else self._commands.unique_find(query)
        )
        argv = request.argv
        return Reply(argv, await self._runner(argv))

    def on_worker_state_changed(self, event: Worker.StateChanged) -> None:
        job = self._job
        if not job or event.worker is not job or not job.is_finished or job.is_cancelled:
            return
        self._finish_job()
        if self.search_box.value != self._submitted:
            self._reset_search()
            return
        name = self._preview
        stderr = ""
        try:
            if job.error:
                raise job.error
            if job.result is None:
                return
            argv, result = job.result
            stderr = _literal(result.stderr)
            if result.returncode:
                raise ValueError(f"{stderr.strip()}\nCLI exit {result.returncode}.".strip())
            if name and not result.stdout.strip():
                raise ValueError("The export returned an empty draft.")
            names = [] if name else _names(result.stdout)
        except (ValueError, OSError) as exc:
            title = "Preview failed" if name else "Search failed"
            detail = "The command timed out." if isinstance(exc, TimeoutError) else str(exc)
            self._show(
                title,
                _literal(detail.encode(errors="replace")),
                preview=name,
                error=True,
                stderr=stderr,
            )
            (self.details if name else self.search_box).focus()
            return

        if name:
            self._show(f"Draft: {name}", _literal(result.stdout), preview=name, stderr=stderr)
            command = shlex.join(("pypoe", *argv))
            self.replay.update(
                "\nPrint again (POSIX shell examples)\n"
                f"Matching install on PATH:\n{command}\n\n"
                f"From the checkout root:\nuv run --locked --no-dev {command}"
            )
            self.details.focus()
        elif names:
            self._search_stderr = stderr
            self.matches.add_options(names)
            self.matches.highlighted = 0
            self._show_matches()
        else:
            self._show(
                "No matches",
                "Try a shorter name or clear the search to browse all items.",
                stderr=stderr,
            )
            self.search_box.focus()

    def _finish_job(self) -> None:
        self._job = None
        self.search_box.disabled = self.matches.disabled = False

    async def action_back(self) -> None:
        if self._job:
            self._job.cancel()
            with suppress(WorkerCancelled, WorkerFailed):
                await self._job.wait()
            self._finish_job()
        if self._preview and self.matches.option_count:
            self._show_matches()
        else:
            self._reset_search()

    async def on_unmount(self) -> None:
        if self._job:
            with suppress(WorkerCancelled, WorkerFailed):
                await self._job.wait()
