"""A keyboard-first find/preview flow for local CLI requests."""

import asyncio
import json
import shlex
import stat
from collections.abc import Awaitable, Callable
from contextlib import suppress
from functools import partial
from pathlib import Path
from typing import Literal, NamedTuple, Protocol

from textual import events
from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.geometry import Size
from textual.screen import ModalScreen
from textual.widgets import Button, Input, OptionList, Static
from textual.widgets.option_list import Option
from textual.worker import Worker, WorkerCancelled, WorkerFailed

from PyPoE.tui.chrome import POE_THEME, ResourceName
from PyPoE.tui.controls import Document, Matches, TerminalApp
from PyPoE.tui.feedback import KeyBar, StatusLine
from PyPoE.tui.runner import LIMIT, Result, run_cli
from PyPoE.tui.save import SaveNew, SaveSpec
from PyPoE.tui.task_browser import BrowserState, TaskBrowser, TaskChoice


class Invocation(Protocol):
    @property
    def argv(self) -> tuple[str, ...]: ...


class ExportCommand(Protocol):
    def __call__(self, name: str, /, *, output: Path | None = None) -> Invocation: ...


class UniqueCommands(Protocol):
    def unique_find(self, query: str, /) -> Invocation: ...
    def unique_export(self, name: str, /, *, output: Path | None = None) -> Invocation: ...


class Reply(NamedTuple):
    argv: tuple[str, ...]
    result: Result


class Runner(Protocol):
    def __call__(self, argv: tuple[str, ...], /, *, durable: bool = False) -> Awaitable[Result]: ...


def plain_text(text: str) -> str:
    """Escape nonprinting code points without changing accents or JSON string values."""
    if type(text) is str:
        if text.isprintable():
            return text
        # Bound the fallback's per-character list without clipping the report.
        if len(text) > LIMIT:
            return "".join(plain_text(text[i : i + LIMIT]) for i in range(0, len(text), LIMIT))
        # The only nonprinting characters allowed in local names are French spaces.
        shown = text.replace("\u00a0", r"\u00a0").replace("\u202f", r"\u202f")
        if shown.replace("\n", "").replace("\t", "").isprintable():
            return shown
    return "".join(c if c.isprintable() or c in "\n\t" else json.dumps(c)[1:-1] for c in text)


def _literal(data: bytes) -> str:
    # Bound costly terminal layout separately from the captured CLI streams.
    limit = 16384
    text = data[:limit].decode("utf-8", "backslashreplace").replace("\r\n", "\n")
    clean = plain_text(text)
    truncated = len(data) > limit or len(clean) > limit
    return clean[:limit] + ("\n[Preview truncated]" if truncated else "")


def _names(data: bytes, limit: int, *, valid: Callable[[str], bool] = str.isprintable) -> list[str]:
    if len(data) <= LIMIT:
        names = data.decode().replace("\r\n", "\n").removesuffix("\n").split("\n") if data else []
        if len(names) <= limit and all(s.strip() and len(s) <= 256 and valid(s) for s in names):
            return names
    raise ValueError("Invalid or oversized name list. Try a narrower search.")


class Readout(ModalScreen[None]):
    AUTO_FOCUS = "#messages"
    BINDINGS = [("escape", "dismiss", "Back")]

    def __init__(self, source: str, text: str) -> None:
        super().__init__()
        self._source = source
        self._text = text

    def compose(self) -> ComposeResult:
        yield Static(self._source, id="source", markup=False)
        yield Document(Static(self._text, markup=False), id="messages")
        yield KeyBar("↑↓ Scroll  Home/End  Esc Back  Ctrl+Q Quit", id="keys")


class PreviewApp(TerminalApp):
    """Only explicit submissions run a command; navigation never does."""

    # Standalone preview hosts use a separate, single-pane layout.
    minimum_size = Size(34, 10)
    heading: str
    prompt: str
    intro: str
    pick: str
    kind: str
    find_mode: TaskChoice
    preview_mode: TaskChoice
    max_matches = 1024
    has_source = False

    AUTO_FOCUS = "#query"
    BINDINGS = [
        ("escape", "back", "Back"),
        ("enter", "actions", "Actions"),
    ]
    CSS = """
    #toolbar { height: auto; background: $primary-background; }
    #toolbar #source { width: 1fr; }
    #tasks-key { width: auto; padding: 0 1; text-style: bold; color: $accent; }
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

    def __init__(
        self,
        find: Callable[[str], Invocation],
        export: ExportCommand,
        runner: Runner,
    ) -> None:
        super().__init__()
        self.register_theme(POE_THEME)
        self.theme = POE_THEME.name
        self._find = find
        self._export = export
        self._runner = runner
        self._task_state = BrowserState(highlighted=self.find_mode)
        self._picker: TaskBrowser | None = None
        self._task_views: dict[TaskChoice, Callable[[], None]] = {
            self.find_mode: self._focus_search,
            self.preview_mode: self._focus_preview,
            TaskChoice("build-verify", "verify"): self._open_verify,
            TaskChoice("item-find", "search"): partial(self._open_discovery, "item-find"),
            TaskChoice("gem-find", "search"): partial(self._open_discovery, "gem-find"),
            TaskChoice("gem-inspect", "print"): partial(self._open_discovery, "gem-inspect"),
        }
        self._job: Worker[Reply] | None = None
        self._saving: asyncio.Task[None] | None = None
        self._preview: str | None = None
        self._submitted = ""
        self._search_stderr = ""
        self._stderr = ""

    def compose(self) -> ComposeResult:
        with Horizontal(id="toolbar"):
            yield Static(self.heading, id="source", markup=False)
            self.task_hint = Button("Actions…", id="tasks-key", compact=True)
            yield self.task_hint
        self.search_box = Input(placeholder="Name or part of a name", id="query")
        yield self.search_box
        self.status = StatusLine(self.prompt, id="status", markup=False)
        yield self.status
        self.diagnostics = Static(id="diagnostics", markup=False)
        yield self.diagnostics
        with Horizontal():
            self.matches = Matches(id="matches", markup=False)
            self.matches.search_field = self.search_box
            yield self.matches
            self.body = Static(self.intro, id="body", markup=False)
            self.replay = Static(id="replay", markup=False)
            self.details = Document(self.body, self.replay, id="details", can_focus=False)
            yield self.details
        self.keys = KeyBar(id="keys")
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
        self.task_hint.display = self._job is None
        if self._job:
            hint = "Esc Cancel"
        elif self.task_hint.has_focus:
            hint = "Enter Actions"
        elif self.matches.has_focus:
            hint = "↑↓ Move  Enter Preview  Esc Back"
        elif self.details.has_focus:
            hint = self._preview_keys() if self.replay.content else "↑↓ Scroll  Esc Back"
        else:
            hint = "Enter Search  Tab Actions"
        self.keys.update(f"{hint}  Ctrl+Q Quit")

    def _preview_keys(self) -> str:
        return "↑↓ Scroll  End Commands  Esc Back"

    def _host_ready(self) -> bool:
        return (
            self.is_running
            and self.screen is self.search_box.screen
            and self._job is None
            and self._saving is None
            and self._picker is None
        )

    @property
    def write_task(self) -> asyncio.Task[None] | None:
        return self._saving

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button is self.task_hint:
            self.show_actions()

    def action_actions(self) -> None:
        if self.details.has_focus:
            self.show_actions()

    def show_actions(self) -> None:
        from PyPoE.tui.choices import ActionMenu

        if not self._host_ready():
            return
        rows = []
        option = self._current_option()
        if option and self._save_spec(str(option.prompt)):
            rows.append(("save", "Save as…", "export"))
        if self._stderr:
            rows.append(("diagnostics", "Diagnostics", "warnings"))
        if self.has_source:
            rows.append(("source", "Table source", ""))
        rows.append(("tasks", "All tasks", ""))
        self.push_screen(ActionMenu("Actions", rows), self.choose_action)

    def choose_action(self, action: str | None) -> None:
        if not self._host_ready():
            return
        if action == "save":
            self.screen.set_focus(self.details)
            self.action_save_new()
        elif action == "diagnostics":
            self.action_diagnostics()
        elif action == "source":
            self.action_source()
        elif action == "tasks":
            self.action_all_tasks()

    def action_source(self) -> None:
        """Overridden by previews with a local source."""

    def action_all_tasks(self) -> None:
        if self._host_ready():
            self._picker = TaskBrowser(self._task_state, available=self._task_views.keys())
            self.push_screen(self._picker, partial(self._open_task, self._picker))

    def _open_task(self, picker: TaskBrowser, choice: TaskChoice | None) -> None:
        # A late dismissal must not reuse a newer picker or a revoked view.
        if self._picker is not picker:
            return
        self._picker = None
        if choice and choice == self._task_state.highlighted and self._host_ready():
            view = self._task_views.get(choice)
            if view:
                view()

    def _open_verify(self) -> None:
        from PyPoE.tui.build_verify import BuildVerify

        self.push_screen(BuildVerify(runner=self._runner))

    def _open_discovery(self, task: Literal["item-find", "gem-find", "gem-inspect"]) -> None:
        from PyPoE.tui.local_discovery import LocalDiscovery

        self.push_screen(LocalDiscovery(task, runner=self._runner))

    def _focus_search(self) -> None:
        self.search_box.focus()

    def _focus_preview(self) -> None:
        if self._current_option() is not None:
            self.details.focus()
        elif (
            self.matches.display
            and self.matches.option_count
            and self.search_box.value == self._submitted
        ):
            self.matches.focus()
        else:
            self.search_box.focus()

    def action_diagnostics(self) -> None:
        if self._host_ready() and self._stderr:
            source = self.kind if self._preview else "Search"
            self.push_screen(Readout(f"{source} diagnostics · stderr", self._stderr))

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
            source = self.kind.lower() if preview else "search"
            first_line = stderr.partition("\n")[0]
            self.diagnostics.update(f"Actions → Diagnostics · {source}: {first_line}")
        self.body.update(text)
        self.replay.update("")
        self.details.scroll_home(animate=False)
        self._layout_panes()

    def _show_matches(self) -> None:
        count = self.matches.option_count
        self._show(
            f"{count} match" if count == 1 else f"{count} matches",
            self.pick,
            stderr=self._search_stderr,
        )
        self.matches.focus()

    def on_input_changed(self, event: Input.Changed) -> None:
        if (
            event.input is self.search_box
            and not self._job
            and event.value == self.search_box.value
        ):
            self._reset_search()

    def _reset_search(self) -> None:
        self._search_stderr = ""
        self.matches.clear_options()
        self._show(self.prompt, self.intro)
        self.search_box.focus()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if (
            event.input is self.search_box
            and self._host_ready()
            and self.search_box.has_focus
            and event.value == self.search_box.value
        ):
            self.matches.clear_options()
            self._start(None)

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        # A queued event from an old list must never preview a new row at the same index.
        if (
            event.option_list is self.matches
            and self._host_ready()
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
        request = self._export(name) if name is not None else self._find(query)
        argv = request.argv
        with self.status.activity("Preparing preview" if name else "Searching"):
            return Reply(argv, await self._runner(argv))

    def _preview_content(self, name: str, data: bytes) -> tuple[str, str]:
        raise NotImplementedError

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
            if name:
                title, body = self._preview_content(name, result.stdout)
            else:
                names = _names(result.stdout, self.max_matches)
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
            self._show(title, body, preview=name, stderr=stderr)
            command = shlex.join(("pypoe", *argv))
            self.replay.update(
                "\nPrint again (POSIX shell examples)\n"
                f"Matching install on PATH:\n{command}\n\n"
                f"From the checkout root:\nuv run --locked --no-dev {command}"
            )
            self.details.focus()
        elif names:
            self._search_stderr = stderr
            kind = self.find_mode.task_id.partition("-")[0]
            self.matches.add_options(ResourceName(kind, name) for name in names)
            self.matches.highlighted = 0
            self._show_matches()
        else:
            self._show(
                "No matches",
                "Try a shorter name or clear the search to browse all names.",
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
        if self._saving:
            await asyncio.shield(self._saving)

    def _save_spec(self, name: str) -> SaveSpec | None:
        raise NotImplementedError

    def _current_option(self) -> Option | None:
        index = self.matches.highlighted
        if (
            self._job
            or not self.replay.content
            or not self._preview
            or self.search_box.value != self._submitted
            or index is None
            or not 0 <= index < self.matches.option_count
        ):
            return None
        option = self.matches.get_option_at_index(index)
        return option if str(option.prompt) == self._preview else None

    def action_save_new(self) -> None:
        if not self._host_ready() or not self.details.has_focus:
            return
        option = self._current_option()
        if option is not None:
            spec = self._save_spec(str(option.prompt))
            if spec:
                self.push_screen(SaveNew(spec, partial(self._begin_save, option)))

    def _begin_save(self, option: Option, target: Path) -> None:
        dialog = self.screen
        name = str(option.prompt)
        if (
            not isinstance(dialog, SaveNew)
            or self._saving
            or self._current_option() is not option
            or self._save_spec(name) != dialog.spec
        ):
            raise ValueError("This selection changed. Go back and preview it again.")
        argv = self._export(name, output=target).argv
        # Textual cancels screen workers on dismissal and shutdown. Own a durable
        # export separately so normal navigation cannot leave an unfinished file.
        self._saving = asyncio.create_task(self._save(dialog, target, argv))

    async def _save(self, dialog: SaveNew, target: Path, argv: tuple[str, ...]) -> None:
        try:
            with dialog.status.activity("Creating local file", target.name):
                error, diagnostics = await save_result(self._runner, target, argv)
            if self.is_running and dialog.is_mounted:
                dialog.finish(error, diagnostics)
        finally:
            self._saving = None

    async def action_quit(self) -> None:
        if not self._saving:
            await super().action_quit()


class UniqueApp(PreviewApp):
    """Search the included PoE 2 uniques and preview one wiki draft at a time."""

    find_mode = TaskChoice("unique-find", "bundled")
    preview_mode = TaskChoice("unique-export", "draft")
    heading = "PoE 2 uniques · Included unique item database"
    prompt = "Preview a wiki draft"
    intro = (
        "Type a name or leave blank for all."
        "\nPreview only. No wiki edits."
        "\n\nLocal tables: pypoe tui table --help"
    )
    pick = "Preview a draft without saving it. Enter in the preview opens Actions."
    kind = "Draft"

    def __init__(self, commands: UniqueCommands, runner: Runner = run_cli) -> None:
        super().__init__(commands.unique_find, commands.unique_export, runner)

    def _preview_content(self, name: str, data: bytes) -> tuple[str, str]:
        if not data.strip():
            raise ValueError("The export returned an empty draft.")
        return f"Draft: {name}", _literal(data)

    def _preview_keys(self) -> str:
        return "↑↓ Scroll  Enter Actions  Esc Back"

    def _save_spec(self, name: str) -> SaveSpec:
        return SaveSpec(
            "PoE 2 wikitext",
            f"Draft: {name}",
            "Export again from the included unique item database.",
            name=name,
        )


async def save_result(runner: Runner, target: Path, argv: tuple[str, ...]) -> tuple[str, str]:
    error = "Save interrupted. Check the destination before retrying."
    diagnostics = ""
    try:
        result = await runner(argv, durable=True)
        diagnostics = _literal(result.stderr)
        if result.returncode:
            error = f"{diagnostics.strip()}\nCLI exit {result.returncode}.".strip()
        else:
            info = target.stat(follow_symlinks=False)
            if result.stdout or not stat.S_ISREG(info.st_mode) or not info.st_size:
                raise ValueError("No new file was verified. Check the destination before retrying.")
            error = ""
    except asyncio.CancelledError:
        return error, diagnostics
    except (ValueError, OSError, RuntimeError) as exc:
        error = _literal(str(exc).encode(errors="replace")) or "Check the destination."
    return error, diagnostics
