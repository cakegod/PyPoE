"""Shared keyboard navigation for editor menus and local path prompts."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from textual.app import ComposeResult
from textual.screen import ModalScreen, Screen
from textual.widgets import Input, OptionList, Static
from textual.widgets.option_list import Option

from PyPoE.cli import contract
from PyPoE.cli.arguments import single_value
from PyPoE.tui.chrome import CommandLabel, HeaderLine, NavigationLabel, navigation_label
from PyPoE.tui.controls import Matches, SingleInput
from PyPoE.tui.feedback import GLOBAL_KEYS, KeyBar, RowActions, StatusLine
from PyPoE.tui.readout import plain_text

if TYPE_CHECKING:
    from PyPoE.tui.shell import Shell


def matches_query(query: str, label: str, aliases: str) -> bool:
    """Match all words in any order. Keep short aliases from matching mid-word."""
    name = label.casefold()
    words = aliases.casefold().split()
    return all(
        term in name or any(word.startswith(term) for word in words)
        for term in query.casefold().split()
    )


def ranked_choices(rows: list[tuple[str, str, str]], query: str) -> list[tuple[str, str, str]]:
    """Prefer a title to an alias, keeping the menu order within each group."""
    if not query.strip():
        return rows
    return sorted(
        rows,
        key=lambda row: (
            row[1].casefold() != query.strip().casefold(),
            not matches_query(query, row[1], ""),
        ),
    )


class LocalPath(ModalScreen[Path | None]):
    BINDINGS = [("escape", "dismiss", "Cancel")]
    AUTO_FOCUS = "Input"
    DEFAULT_CSS = "LocalPath.compact #info { max-height: 2; }"

    def __init__(self, label: str, hint: str, value: str = "", *, new_folder: bool = False):
        super().__init__()
        self.label, self.hint, self.value = label, hint, value
        self.new_folder = new_folder

    def compose(self) -> ComposeResult:
        yield HeaderLine(self.label, "edit")
        yield Static(self.hint, id="info", markup=False)
        yield SingleInput(self.value, placeholder=self.label)
        self.status = StatusLine(id="status", markup=False, classes="error")
        yield self.status
        yield KeyBar("Enter Use path   Esc Cancel", id="keys")

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        try:
            value = single_value(event.value)
            path = contract.local_path(value, self.label.lower())
            if self.new_folder:
                if path.exists() or path.is_symlink():
                    raise ValueError("That name is taken. Enter a new folder name.")
                if path.parent.exists() and not path.parent.is_dir():
                    raise ValueError("The parent path is a file. Choose a folder.")
            self.dismiss(path)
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
    ActionMenu #info, ActionMenu #status { display: none; }
    """
    heading = "Choose"
    kind = "wiki"
    prompt = "Type to filter"
    initial: str | None = None
    before_search: str | None = None
    help_text = "A filter can match several words in any order. Clearing it restores the previous selection."

    def compose(self) -> ComposeResult:
        self.header = HeaderLine(self.heading, self.kind)
        yield self.header
        self.actions = Matches(id="actions", classes="inline-actions", markup=False)
        self.info = Static(id="info", markup=False)
        yield self.info
        yield self.actions
        self.search = Input(
            placeholder=self.prompt, id="query", select_on_focus=False, max_length=512
        )
        self.search.display = False
        self.actions.search_field = self.search
        yield self.search
        self.status = StatusLine(id="status", markup=False)
        yield self.status
        self.row_actions = RowActions(id="row-actions")
        yield self.row_actions
        self.keys = KeyBar(id="keys")
        yield self.keys

    def matches(self, label: str, aliases: str) -> bool:
        return matches_query(self.search.value, label, aliases)

    def choice_kind(self, key: str) -> str:
        return {
            "root": "folder",
            "cancel": "back",
            "download": "download",
            "start": "run",
            "prepare": "live",
            "recheck": "compare",
        }.get(key, self.kind if key.isdigit() else key)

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
        current = self.actions.highlighted_option
        key = current.id if current else self.initial
        if self.search.value:
            self.before_search = self.before_search or key
            if self.search.has_focus:
                key = None
        elif self.before_search:
            key, self.before_search = self.before_search, None
        self.actions.set_options(options)
        self.actions.restore(key)
        self.actions.border_title = (
            title if options else "No matches" if self.search.value else "No entries"
        )
        self.update_keys()

    def on_descendant_focus(self) -> None:
        self.update_keys()

    def on_option_list_option_highlighted(self) -> None:
        self.update_keys()

    def enter_verb(self, key: str) -> str:
        return {
            "history": "Resume",
            "file": "View",
            "language": "Select",
            "copies": "Use copy",
        }.get(self.kind, "Open")

    def update_keys(self) -> None:
        if self.actions.disabled:
            self.row_actions.update("")
            return
        back = "Esc Clear" if self.search.display else "Esc Back"
        if not self.actions.option_count:
            self.row_actions.update("")
            self.keys.update(f"{back}  {GLOBAL_KEYS}")
            return
        move = "↓ Results" if self.search.has_focus else "↑↓ Move"
        filter_hint = "" if self.search.display else "  Type to filter"
        option = self.actions.highlighted_option
        if option and isinstance(option.prompt, CommandLabel):
            hint = f"Enter {option.prompt.label}" if self.search.has_focus else "Enter"
        else:
            hint = f"Enter {self.enter_verb(option.id or '')}" if option else ""
        self.row_actions.update(hint)
        self.keys.update(f"{move}{filter_hint}  {back}  {GLOBAL_KEYS}")

    def refresh_choices(self) -> None:
        raise NotImplementedError

    def on_mount(self) -> None:
        self.refresh_choices()

    def action_search(self) -> None:
        if not self.actions.disabled:
            self.search.display = True
            self.search.focus()

    def action_browse(self) -> None:
        if self.actions.option_count:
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

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.value == self.search.value:
            self.refresh_choices()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        if self.actions.option_count and event.value == self.search.value:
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

    def refresh_choices(self) -> None:
        self.actions.set_class(self.kind == "action", "commands")
        self.render_choices(self.rows)

    def choice_label(self, key: str, label: str) -> NavigationLabel:
        if self.kind != "action":
            return super().choice_label(key, label)
        kind = "external" if key == "wiki" else self.choice_kind(key)
        return CommandLabel(kind, plain_text(label))

    def choose(self, key: str) -> None:
        self.dismiss(key)
