"""Small menus, with a consistent, non-filterable confirmation step."""

from textual.app import ComposeResult
from textual.containers import VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Static
from textual.widgets.option_list import Option

from PyPoE.tui.chrome import HeaderLine
from PyPoE.tui.feedback import KeyBar
from PyPoE.tui.task_browser import Matches


class Confirmation(Matches):
    DEFAULT_CSS = "Confirmation, Confirmation:focus { height: 2; border: none; padding: 0; }"
    HINT = "↑↓ Move  Enter Choose  Esc Cancel  PgUp/PgDn Details"
    details: VerticalScroll | None = None

    # OptionList normally pages the highlight. Reading a long list of titles
    # must never arm the confirmation, even when everything fits on screen.
    def action_page_up(self) -> None:
        if self.details:
            self.details.scroll_page_up()

    def action_page_down(self) -> None:
        if self.details:
            self.details.scroll_page_down()

    def offer(self, action: str) -> None:
        self.set_options([Option("Cancel", id="cancel"), Option(action, id="confirm")])
        self.highlighted = 0
        self.focus()


class Confirm(ModalScreen[bool]):
    BINDINGS = [("escape", "dismiss(False)", "Cancel")]
    AUTO_FOCUS = "Confirmation"

    def __init__(self, title: str, message: str, action: str):
        super().__init__()
        self.title_text, self.message, self.label = title, message, action

    def compose(self) -> ComposeResult:
        yield HeaderLine(self.title_text, "warning")
        self.actions = Confirmation(markup=False)
        self.actions.details = VerticalScroll(
            Static(self.message, markup=False), id="messages", can_focus=False
        )
        yield self.actions.details
        yield self.actions
        yield KeyBar(Confirmation.HINT, id="keys")

    def on_mount(self) -> None:
        self.actions.offer(self.label)

    def on_option_list_option_selected(self, event: Matches.OptionSelected) -> None:
        if self.is_active and event.option is self.actions.highlighted_option:
            self.dismiss(event.option_id == "confirm")
