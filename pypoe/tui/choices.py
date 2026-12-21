"""Shared keyboard navigation for editor menus and local path prompts."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, ClassVar, final, override

from textual.screen import ModalScreen
from textual.widgets import Input, OptionList, Static
from textual.widgets.option_list import Option

from pypoe.support.arguments import single_value
from pypoe.support.settings import PREFERENCE_KEYS
from pypoe.tui.appearance import AppearanceScreen
from pypoe.tui.apptypes import app_of
from pypoe.tui.calls import require_scheduled, set_border_title, stop_event
from pypoe.tui.chrome import CommandLabel, HeaderLine, NavigationLabel, navigation_label
from pypoe.tui.controls import Matches, SingleInput
from pypoe.tui.feedback import GLOBAL_KEYS, KeyBar, RowActions, StatusLine
from pypoe.tui.icons import ALIASES, ICONS
from pypoe.tui.readout import plain_text
from pypoe.wiki import contract

if TYPE_CHECKING:
    from textual.app import ComposeResult
    from textual.binding import BindingType


def matches_query(query: str, label: str, aliases: str) -> bool:
    """Match all words in any order. Keep short aliases from matching mid-word.

    Returns:
        The computed value.
    """
    name = label.casefold()
    words = aliases.casefold().split()
    return all(
        term in name or any(word.startswith(term) for word in words)
        for term in query.casefold().split()
    )


def ranked_choices(rows: list[tuple[str, str, str]], query: str) -> list[tuple[str, str, str]]:
    """Prefer a title to an alias, keeping the menu order within each group.

    Returns:
        The computed value.
    """
    if not bool(query.strip()):
        return rows
    return sorted(
        rows,
        key=lambda row: (
            row[1].casefold() != query.strip().casefold(),
            not matches_query(query, row[1], ""),
        ),
    )


def _choice_path(value: str, label: str, *, new_folder: bool) -> Path:
    path = contract.local_path(single_value(value), label)
    if new_folder:
        if path.exists() or path.is_symlink():
            raise ValueError("That name is taken. Enter a new folder name.")
        if path.parent.exists() and not path.parent.is_dir():
            raise ValueError("The parent path is a file. Choose a folder.")
    return path


@final
class LocalPath(ModalScreen[Path | None]):
    BINDINGS: ClassVar[list[BindingType]] = [("escape", "dismiss", "Cancel")]
    AUTO_FOCUS = "Input"
    DEFAULT_CSS = "LocalPath.compact #info { max-height: 2; }"

    status: StatusLine

    def __init__(self, label: str, hint: str, value: str = "", *, new_folder: bool = False) -> None:
        super().__init__()
        self.label, self.hint, self.value = label, hint, value
        self.new_folder = new_folder
        self.status = StatusLine(id="status", markup=False, classes="error")

    @override
    def compose(self) -> ComposeResult:
        yield HeaderLine(self.label, "edit")
        yield Static(self.hint, id="info", markup=False)
        yield SingleInput(self.value, placeholder=self.label)
        yield self.status
        yield KeyBar("Enter Use path  Esc Cancel  Ctrl+Q Quit", id="keys")

    def on_input_submitted(self, event: Input.Submitted) -> None:
        stop_event(event)
        try:
            path = _choice_path(event.value, self.label.lower(), new_folder=self.new_folder)
            require_scheduled(self.dismiss(path), "screen dismissal")
        except (ValueError, OSError, RuntimeError) as exc:
            self.status.update(plain_text(str(exc)))


@final
@final
class ChoiceList(Matches):
    """Filtered commands keep their selection across edits and resets."""

    before_search: str | None = None
    movement_label = "Results"

    def populate(self, options: list[Option], title: str = "", initial: str | None = None) -> None:
        search = self.search_field
        current = self.highlighted_option
        key = current.id if bool(current) else initial
        if bool(bool(search) and search.value):
            self.before_search = self.before_search or key
            if search.has_focus:
                key = None
        elif bool(self.before_search):
            key, self.before_search = self.before_search, None
        require_scheduled(self.set_options(options), "option update")
        self.restore(key)
        set_border_title(
            self,
            title
            if bool(options)
            else "No matches"
            if bool(bool(search) and search.value)
            else "No entries",
        )

    def shortcuts(self, verb: str = "Open") -> tuple[str, str]:
        search = self.search_field
        if not bool(self.option_count):
            return "", ""
        move = (
            f"↓ {self.movement_label}"
            if (bool(search) and search.has_focus)
            else "↑↓ Move"
            if self.option_count > 1
            else ""
        )
        if bool(search) and not search.display:
            move += "  Type to filter"
        option = self.highlighted_option
        if bool(option) and isinstance(option.prompt, CommandLabel):
            hint = "Enter"
        else:
            hint = f"Enter {verb}" if bool(option) else ""
        return hint, move.strip()


def _owner(widget: object) -> Choices:
    if not isinstance(widget, Choices):
        raise TypeError("Expected a Choices host.")
    return widget


class _ChoiceSelectionMixin:
    """Cohesive screen behavior extracted from Choices."""

    def problem(self, message: str) -> None:
        owner = _owner(self)
        owner.status.show(plain_text(message), "error")

    def choose(self, key: str) -> None:
        owner = _owner(self)
        del owner, key
        raise NotImplementedError


class Choices(_ChoiceSelectionMixin, AppearanceScreen[object]):
    """A searchable list. Labels and aliases are both searchable, IDs are not."""

    header: HeaderLine
    actions: ChoiceList
    info: Static
    search: Input
    status: StatusLine
    row_actions: RowActions
    keys: KeyBar
    AUTO_FOCUS: ClassVar[str | None] = "#actions"
    BINDINGS: ClassVar[list[BindingType]] = [
        ("slash", "search", "Find"),
        ("down", "browse", "Browse"),
        ("escape", "back", "Back"),
    ]
    DEFAULT_CSS: ClassVar[str] = """
    Choices #info { max-height: 3; }
    Choices #status { max-height: 3; }
    ActionMenu #info, ActionMenu #status { display: none; }
    """
    heading: str = "Choose"
    kind: str = "wiki"
    prompt: str = "Type to filter"
    initial: str | None = None
    help_text: str = "A filter can match several words in any order. Clearing it restores the previous selection."

    def __init__(self) -> None:
        super().__init__()
        self.actions = ChoiceList(id="actions", classes="inline-actions", markup=False)
        self.info = Static(id="info", markup=False)
        self.search = Input(id="query", select_on_focus=False, max_length=512)
        self.search.display = False
        self.actions.search_field = self.search
        self.row_actions = RowActions(id="row-actions")
        self.keys = KeyBar(id="keys")

    @override
    def compose(self) -> ComposeResult:
        self.header = HeaderLine(self.heading, self.kind)
        yield self.header
        self.search.placeholder = self.prompt
        yield self.info
        yield self.actions
        yield self.search
        yield self.status
        yield self.row_actions
        yield self.keys

    def matches(self, label: str, aliases: str) -> bool:
        return matches_query(self.search.value, label, aliases)

    def choice_kind(self, key: str) -> str:
        kind = {
            "root": "folder",
            "cancel": "back",
            "download": "download",
            "start": "run",
            "prepare": "live",
            "recheck": "compare",
        }.get(key, key)
        return kind if kind in ICONS or kind in ALIASES else self.kind

    def choice_label(self, key: str, label: str) -> NavigationLabel:
        kind = self.choice_kind(key)
        if key in {
            "root",
            "download",
            "import",
            "live",
            "prepare",
            "recheck",
            "back",
            "start",
            "file",
        }:
            return CommandLabel(kind, plain_text(label))
        return navigation_label(kind, plain_text(label))

    def render_choices(self, rows: list[tuple[str, str, str]], title: str = "") -> None:
        options = [
            Option(self.choice_label(key, label), id=key)
            for key, label, aliases in rows
            if self.matches(label, aliases)
        ]
        self.actions.populate(options, title, self.initial)
        self.update_keys()

    def on_descendant_focus(self) -> None:
        self.update_keys()

    def on_option_list_option_highlighted(self) -> None:
        self.update_keys()

    def enter_verb(self, key: str) -> str:
        del key
        if self.kind in PREFERENCE_KEYS or self.kind in {"module", "area"}:
            return "Select"
        return {
            "history": "Resume",
            "file": "View",
            "copies": "Use copy",
        }.get(self.kind, "Open")

    def update_keys(self) -> None:
        if self.actions.disabled:
            self.row_actions.update("")
            return
        back = "Esc Clear" if self.search.display else "Esc Back"
        option = self.actions.highlighted_option
        hint, movement = self.actions.shortcuts(
            self.enter_verb(option.id or "") if bool(option) else ""
        )
        self.row_actions.update(hint)
        self.keys.update(f"{movement}  {back}  {GLOBAL_KEYS}".strip())

    def refresh_choices(self) -> None:
        raise NotImplementedError

    @override
    def on_mount(self) -> None:
        self.refresh_choices()

    @override
    def resumed(self, *, appearance_changed: bool) -> None:
        if appearance_changed:
            self.refresh_choices()

    def action_search(self) -> None:
        if not self.actions.disabled:
            self.search.display = True
            self.search = self.search.focus()

    def action_browse(self) -> None:
        if bool(self.actions.option_count):
            self.actions = self.actions.focus()

    def action_back(self) -> None:
        if bool(app_of(self).write_task):
            return
        if self.search.display:
            self.search.value = ""
            self.search.display = False
            self.actions = self.actions.focus()
        else:
            require_scheduled(self.dismiss(), "screen dismissal")

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.value == self.search.value:
            self.refresh_choices()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        stop_event(event)
        if bool(self.actions.option_count) and event.value == self.search.value:
            self.actions = self.actions.focus()
            self.actions.action_select()

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        if bool(
            not bool(app_of(self).write_task) and self.actions.accepts(event) and event.option_id
        ):
            self.choose(event.option_id)


class ActionMenu(Choices):
    """Choose an action without replacing or rebuilding the underlying view."""

    actions: ChoiceList
    heading: str
    kind: str
    rows: list[tuple[str, str, str]]
    initial: str | None

    def __init__(
        self,
        heading: str,
        rows: list[tuple[str, str, str]],
        *,
        kind: str = "action",
        initial: str | None = None,
    ) -> None:
        super().__init__()
        self.heading, self.kind = heading, kind
        self.rows = rows
        self.initial = initial

    @override
    def refresh_choices(self) -> None:
        self.actions = self.actions.set_class(self.kind == "action", "commands")
        self.render_choices(self.rows)

    @override
    def choice_label(self, key: str, label: str) -> NavigationLabel:
        if self.kind != "action":
            return super().choice_label(key, label)
        kind = "external" if key == "wiki" else self.choice_kind(key)
        return CommandLabel(kind, plain_text(label))

    @override
    def choose(self, key: str) -> None:
        require_scheduled(self.dismiss(key), "screen dismissal")
