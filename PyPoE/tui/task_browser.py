"""A searchable guide. Its only result is a request to open a local view."""

from collections.abc import Set
from dataclasses import dataclass

from textual import events
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Input, OptionList, Static
from textual.widgets.option_list import Option

from PyPoE.tui.chrome import RESOURCE_COLORS, navigation_label
from PyPoE.tui.controls import Matches
from PyPoE.tui.feedback import KeyBar, RowActions
from PyPoE.tui.task_catalog import Capability, Effect, Mode, Task, find_tasks


@dataclass(frozen=True, slots=True)
class TaskChoice:
    task_id: str
    mode_id: str


@dataclass(slots=True)
class BrowserState:
    """The host keeps this in memory across visits, never in the settings file."""

    query: str = ""
    highlighted: TaskChoice | None = None


def _task_kind(task: Task) -> str:
    family = task.id.partition("-")[0]
    if family in RESOURCE_COLORS:
        return family
    return {
        "build": "data",
        "config": "settings",
        "schema": "table",
        "wiki": "wiki",
        "release": "compare",
        "site": "wiki",
        "skill": "gem",
        "mastery": "passive",
        "map": "area",
        "incursion": "area",
        "batch": "draft",
    }.get(family, "help")


def _can_open(task: Task, mode: Mode, available: Set[TaskChoice]) -> bool:
    # The catalog describes support, not permission. Even a registered view
    # cannot cross an effect boundary from this picker.
    return (
        mode.effect is Effect.LOCAL_READ
        and mode.capability in {Capability.NATIVE, Capability.VALIDATED_FORM}
        and TaskChoice(task.id, mode.id) in available
    )


def _reason(mode: Mode) -> str:
    if mode.effect in {Effect.PUBLISH, Effect.PUBLISH_LOG}:
        return "CLI only. No publishing here."
    if mode.effect in {Effect.CDN, Effect.REMOTE_READ, Effect.REMOTE_SAVE}:
        return "CLI only. This browser is offline."
    if mode.capability is Capability.PENDING:
        return "No form yet. Use the CLI help above."
    if mode.effect is Effect.LOCAL_WRITE:
        return "File changes need separate review."
    if mode.capability is Capability.CLI_ONLY:
        return "CLI only. No form for this mode."
    return "No view in this session."


class TaskBrowser(ModalScreen[TaskChoice | None]):
    """Show every task. Only registered local views can be requested, never run."""

    AUTO_FOCUS = "#task-filter"
    BINDINGS = [
        ("escape", "back", "Back"),
        ("slash", "filter", "Filter"),
        ("down", "browse", "Tasks"),
    ]
    DEFAULT_CSS = """
    TaskBrowser { background: $surface; }
    TaskBrowser #task-heading, TaskBrowser #task-label {
        padding: 0 1; background: $primary-background; color: $text; text-style: bold;
    }
    TaskBrowser #task-list { width: 33; height: 1fr; }
    TaskBrowser #task-modes { height: 1fr; }
    TaskBrowser #task-summary, TaskBrowser #task-help, TaskBrowser #task-note,
    TaskBrowser #task-brief { padding: 0 1; }
    TaskBrowser #task-help, TaskBrowser #task-brief { color: $accent; }
    TaskBrowser #task-note { color: $warning; }
    TaskBrowser #task-note.open { color: $success; }
    TaskBrowser #task-keys { background: $panel; padding: 0 1; }
    TaskBrowser.narrow #task-list { width: 1fr; }
    TaskBrowser.short Input, TaskBrowser.short OptionList { border: none; }
    TaskBrowser.short Input { height: 1; }
    TaskBrowser.short.in-reference #task-summary, TaskBrowser.short.in-reference #task-note {
        display: none;
    }
    """

    def __init__(
        self, state: BrowserState, *, available: Set[TaskChoice], reference: bool = False
    ) -> None:
        super().__init__()
        self.reference = reference
        self._state = state
        self._available = available
        self._shown: frozenset[TaskChoice] = frozenset()
        self._tasks: tuple[Task, ...] = ()
        self._selected_task: Task | None = None
        self._in_modes = False
        self._leaving = False

    def compose(self) -> ComposeResult:
        self.heading = Static(id="task-heading", markup=False)
        yield self.heading
        self.search = Input(
            self._state.query,
            placeholder="Filter by name or command",
            max_length=128,
            select_on_focus=False,
            id="task-filter",
        )
        self.search.border_title = "Search"
        with Horizontal(id="reference"):
            self.rows = Matches(id="task-list", markup=False)
            self.rows.search_field = self.search
            yield self.rows
            with Vertical(id="task-details") as self.details:
                self.label = Static(id="task-label", markup=False)
                yield self.label
                self.summary = Static(id="task-summary", markup=False)
                yield self.summary
                self.help_line = Static(id="task-help", markup=False)
                yield self.help_line
                self.modes = Matches(id="task-modes", markup=False)
                yield self.modes
                self.note = Static(id="task-note", markup=False)
                yield self.note
        self.brief = Static(id="task-brief", markup=False)
        yield self.brief
        yield self.search
        self.row_actions = RowActions(id="row-actions")
        yield self.row_actions
        self.keys = KeyBar(id="task-keys", markup=False)
        yield self.keys

    def on_mount(self) -> None:
        self._filter()

    def on_resize(self, event: events.Resize) -> None:
        self.set_class(event.size.height < 17, "short")
        self.set_class(event.size.width < 74, "narrow")
        self._layout()

    def _layout(self) -> None:
        narrow = self.has_class("narrow")
        self.set_class(self.reference and self._in_modes, "in-reference")
        self.search.display = not self._in_modes
        self.rows.display = bool(self._tasks) and not (self._in_modes and narrow)
        self.brief.display = self.rows.display and narrow
        self.details.display = not self.rows.display or not narrow
        self.rows.disabled = self._in_modes
        self.heading.display = not (self._in_modes and self.has_class("short"))
        self.modes.can_focus = self._in_modes
        self._hints()

    def _hints(self) -> None:
        global_keys = "F1 Help  Ctrl+Q Quit"
        actions = ""
        if self._in_modes:
            if self.reference:
                actions = "Enter Details"
            elif self.note.has_class("open"):
                actions = "Enter Open"
            hint = "↑↓ Mode  Esc Tasks"
        elif not self._tasks:
            hint = "Edit filter  Esc Close"
        elif self.rows.has_focus:
            actions = "Enter Modes"
            hint = "↑↓ Task  / Filter  Esc Close"
        else:
            actions = "Enter Modes"
            hint = "↓ Tasks  Esc Close"
        if self.search.value:
            hint = hint.replace("Esc Close", "Esc Clear")
        if self.size.width < 56:
            hint = hint.replace("  Esc ", "\nEsc ")
        self.row_actions.update(actions)
        self.keys.update(f"{hint}  {global_keys}")

    def on_descendant_focus(self, event: events.DescendantFocus) -> None:
        if event.widget is self.rows and self.rows.has_focus:
            self._describe()
        self._hints()

    def _filter(self) -> None:
        self._state.query = self.search.value
        tasks = find_tasks(self.search.value)
        self._shown = frozenset(self._available)
        first = {t.id for t in tasks if any(_can_open(t, m, self._shown) for m in t.modes)}
        exact = " ".join(self.search.value.casefold().split())
        self._tasks = tuple(
            sorted(tasks, key=lambda t: (t.label.casefold() != exact, t.id not in first))
        )
        self.heading.update(
            f"CLI reference · {len(tasks)} commands"
            if self.reference
            else f"All tasks · {len(tasks)} found · {len(first)} open here"
        )
        options: list[Option | None] = [
            Option(
                navigation_label(
                    _task_kind(task), f"{'Open' if task.id in first else 'Help'}  {task.label}"
                ),
                id=task.id,
            )
            for task in self._tasks
        ]
        if 0 < len(first) < len(options) and self._tasks[0].id in first:
            options.insert(len(first), None)
        self.rows.set_options(options)
        previous = self._state.highlighted
        pinned = self._tasks and self._tasks[0].label.casefold() == exact
        self.rows.restore(previous.task_id if previous and not pinned else None)
        self._details()
        self._layout()

    def _details(self) -> None:
        index = self.rows.highlighted
        self._selected_task = task = self._tasks[index] if index is not None else None
        self.modes.display = bool(task)
        if not task:
            self.label.update("No matches")
            self.summary.update("Try a shorter name or clear the filter to see every task.")
            self.help_line.update("")
            self.note.update("")
            self.modes.clear_options()
            return
        self.label.update(navigation_label(_task_kind(task), task.label))
        self.summary.update(task.purpose)
        self.help_line.update(task.help_command)
        self.brief.update(task.help_command)
        self.modes.set_options(
            Option(
                f"{'Open' if _can_open(task, mode, self._shown) else 'Help'} · {mode.effect}\n"
                f"{mode.scope}",
                id=mode.id,
            )
            for mode in task.modes
        )
        previous = self._state.highlighted
        self.modes.restore(previous.mode_id if previous and previous.task_id == task.id else None)
        self._describe()

    def _describe(self) -> None:
        task, index = self._selected_task, self.modes.highlighted
        if task is None or index is None:
            return
        mode = task.modes[index]
        if self._in_modes or self.rows.has_focus:
            self._state.highlighted = TaskChoice(task.id, mode.id)
        offered = _can_open(task, mode, self._shown)
        self.note.set_class(offered, "open")
        self.note.update(
            "Reference only · Run commands in a terminal."
            if self.reference
            else "Opens a view only. Nothing runs."
            if offered
            else _reason(mode)
        )
        self._hints()

    def on_input_changed(self, event: Input.Changed) -> None:
        event.stop()
        if event.value == self.search.value and event.value != self._state.query:
            self._in_modes = False
            self._filter()
            self.search.focus()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        if event.value == self.search.value == self._state.query and self._tasks:
            self.set_focus(self.rows)
            self.rows.action_select()

    def action_browse(self) -> None:
        if self.search.has_focus and self._tasks and not self._in_modes:
            self.rows.focus()

    def action_filter(self) -> None:
        self._in_modes = False
        self._layout()
        self.search.focus()

    def on_option_list_option_highlighted(self, event: OptionList.OptionHighlighted) -> None:
        event.stop()
        if event.option is not event.option_list.highlighted_option:
            return
        if event.option_list is self.rows and not self._in_modes:
            self._details()
        elif event.option_list is self.modes:
            self._describe()

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        event.stop()
        rows = self.modes if self._in_modes else self.rows
        if (
            self._leaving
            or not self.is_current
            or event.option_list is not rows
            or not rows.has_focus
            or event.option is not rows.highlighted_option
            or self.search.value != self._state.query
        ):
            return
        # A queued Enter must not inherit a filter change or newly registered mode.
        if self._shown != self._available:
            self._filter()
            return
        if not self._in_modes:
            self._in_modes = True
            self._details()
            self._layout()
            self.modes.focus()
            return
        task = self._selected_task
        if task and self.modes.highlighted is not None:
            mode = task.modes[self.modes.highlighted]
            choice = TaskChoice(task.id, mode.id)
            if self.reference and choice == self._state.highlighted:
                from PyPoE.tui.app import Readout

                self.app.push_screen(
                    Readout(
                        task.label,
                        f"{task.help_command}\n\n{task.purpose}\n\n{mode.effect}\n{mode.scope}",
                    )
                )
                return
            if choice == self._state.highlighted and _can_open(task, mode, self._available):
                self._leaving = True
                self.dismiss(choice)

    def action_back(self) -> None:
        if self._in_modes:
            self._in_modes = False
            self._layout()
            self.rows.focus()
        elif self.search.value:
            self.search.value = ""
            self.search.focus()
        elif not self._leaving:
            self._leaving = True
            self.dismiss(None)
