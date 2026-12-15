"""Shared keyboard navigation for editor menus and local path prompts."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from textual import events
from textual.app import ComposeResult
from textual.screen import ModalScreen, Screen
from textual.widgets import Input, OptionList, Static
from textual.widgets.option_list import Option

from PyPoE.cli import contract
from PyPoE.tui.app import Matches, plain_text
from PyPoE.tui.chrome import HeaderLine, NavigationLabel, navigation_label
from PyPoE.tui.feedback import KeyBar, StatusLine

if TYPE_CHECKING:
    from PyPoE.tui.shell import Shell


class LocalPath(ModalScreen[Path | None]):
    BINDINGS = [("escape", "dismiss", "Cancel")]
    AUTO_FOCUS = "Input"

    def __init__(self, label: str, hint: str, value: str = ""):
        super().__init__()
        self.label, self.hint, self.value = label, hint, value

    def compose(self) -> ComposeResult:
        yield HeaderLine(self.label, "edit")
        yield Static(self.hint, id="info", markup=False)
        yield Input(self.value, placeholder=self.label)
        self.status = StatusLine(id="status", markup=False, classes="error")
        yield self.status
        yield KeyBar("Enter Use path   Esc Cancel", id="keys")

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        try:
            self.dismiss(contract.local_path(event.value, self.label.lower()))
        except (ValueError, OSError, RuntimeError) as exc:
            self.status.update(plain_text(str(exc)))


class Choices(Screen):
    """A searchable list. Labels and aliases are both searchable, IDs are not."""

    app: Shell
    AUTO_FOCUS = "#actions"
    BINDINGS = [
        ("slash", "search", "Find"),
        ("down", "browse", "Browse"),
        ("escape", "back", "Back"),
    ]
    DEFAULT_CSS = """
    Choices #info { max-height: 3; }
    Choices #status { max-height: 3; }
    Choices.compact HeaderLine { margin: 0; }
    """
    heading = "Choose"
    kind = "wiki"
    prompt = "Type to filter"
    help_text = "Type to filter the list. Enter opens the selected row. Esc clears the filter, then goes back."

    def compose(self) -> ComposeResult:
        self.header = HeaderLine(self.heading, self.kind)
        yield self.header
        self.info = Static(id="info", markup=False)
        yield self.info
        self.actions = Matches(id="actions", markup=False)
        yield self.actions
        self.search = Input(placeholder=self.prompt, id="query", select_on_focus=False)
        self.search.display = False
        yield self.search
        self.status = StatusLine(id="status", markup=False)
        yield self.status
        self.keys = KeyBar("Type to filter  Enter Choose  F1 Help  Esc Back", id="keys")
        yield self.keys

    def on_resize(self, event: events.Resize) -> None:
        self.set_class(event.size.height < 19, "compact")

    def matches(self, label: str, aliases: str) -> bool:
        words = aliases.casefold().split()
        return all(
            term in label.casefold() or any(word.startswith(term) for word in words)
            for term in self.search.value.casefold().split()
        )

    def choice_kind(self, key: str) -> str:
        return {
            "root": "folder",
            "cancel": "back",
            "download": "data",
            "start": "data",
            "prepare": "live",
            "recheck": "compare",
        }.get(key, self.kind if key.isdigit() else key)

    def choice_label(self, key: str, label: str) -> NavigationLabel:
        return navigation_label(self.choice_kind(key), plain_text(label))

    def render_choices(self, rows: list[tuple[str, str, str]], title: str = "") -> None:
        options = [
            Option(self.choice_label(key, label), id=key)
            for key, label, aliases in rows
            if self.matches(label, aliases)
        ]
        self.actions.set_options(options)
        self.actions.highlighted = 0 if options else None
        self.actions.border_title = (
            title if options else "No matches · Esc to clear" if self.search.value else "No entries"
        )
        if not self.actions.disabled:
            self.keys.update(
                "/ Filter  Enter Choose  F1 Help  Esc Back"
                if options
                else "Esc Clear search  F1 Help"
                if self.search.value
                else "F1 Help  Esc Back"
            )

    def refresh_choices(self) -> None:
        raise NotImplementedError

    def on_mount(self) -> None:
        self.refresh_choices()

    def action_search(self) -> None:
        if not self.actions.disabled:
            self.search.display = True
            self.search.focus()

    def on_key(self, event: events.Key) -> None:
        if (
            self.actions.has_focus
            and event.is_printable
            and event.character
            and event.character not in "/ "
        ):
            self.action_search()
            self.search.insert_text_at_cursor(event.character)
            event.stop()

    def action_browse(self) -> None:
        self.actions.focus()

    def action_back(self) -> None:
        if self.app.write_task:
            return
        if self.search.display:
            self.search.value = ""
            self.search.display = False
            self.actions.focus()
        else:
            self.dismiss()

    def on_input_changed(self) -> None:
        self.refresh_choices()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        self.actions.focus()
        self.actions.action_select()

    def problem(self, message: str) -> None:
        self.status.show(plain_text(message), "error")

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        if (
            self.is_active
            and not self.app.write_task
            and event.option is self.actions.highlighted_option
            and event.option.id
        ):
            self.choose(event.option.id)

    def choose(self, key: str) -> None:
        raise NotImplementedError


class ActionMenu(Choices):
    """Choose an action without replacing or rebuilding the underlying view."""

    def __init__(self, heading: str, rows: list[tuple[str, str, str]]) -> None:
        super().__init__()
        self.heading = heading
        self.rows = rows

    def refresh_choices(self) -> None:
        self.render_choices(self.rows, self.heading)

    def choose(self, key: str) -> None:
        self.dismiss(key)
