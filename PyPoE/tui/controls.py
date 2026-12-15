"""Shared list navigation, search routing and cancel-first confirmations."""

from rich.segment import Segment
from rich.style import Style
from textual import events
from textual.app import App, ComposeResult
from textual.containers import VerticalScroll
from textual.screen import ModalScreen
from textual.strip import Strip
from textual.widgets import Input, OptionList, Static
from textual.widgets.option_list import Option

from PyPoE.tui.chrome import HeaderLine
from PyPoE.tui.feedback import KeyBar, usable
from PyPoE.tui.icons import icon


class Document(VerticalScroll):
    """Keep the end of a readout visible when its lines reflow."""

    def action_scroll_end(self) -> None:
        self.anchor()

    def scroll_home(self, **kwargs) -> None:
        self.anchor(False)
        super().scroll_home(**kwargs)


class Matches(OptionList):
    """Keep the current option in view when the pane changes size."""

    search_field: Input | None = None

    def _step(self, direction: int) -> None:
        # Never wrap from a safe default to the last (possibly destructive) row.
        if self.highlighted is None:
            self.action_first()
            return
        index = self.highlighted + direction
        while 0 <= index < self.option_count:
            if not self.get_option_at_index(index).disabled:
                self.highlighted = index
                return
            index += direction

    def action_cursor_up(self) -> None:
        self._step(-1)

    def action_cursor_down(self) -> None:
        self._step(1)

    def render_line(self, y: int) -> Strip:
        line = super().render_line(y)
        # Textual maps wrapped option lines to (index, offset). Replace just
        # the leading padding cell, keeping the prompt and mouse metadata intact.
        row = y + self.scroll_offset.y
        if (
            self.highlighted is not None
            and row < len(self._lines)
            and self._lines[row] == (self.highlighted, 0)
            and line.cell_length
        ):
            first = next(iter(line))
            if first.text.startswith(" "):
                cursor = icon("focus" if self.has_focus else "selected")
                style = (first.style or Style()) + Style(
                    color=self.app.current_theme.accent
                    if self.has_focus
                    else self.app.current_theme.secondary,
                    bold=False,
                )
                return Strip.join([Strip([Segment(cursor, style)]), line.crop(1)])
        return line

    def on_resize(self) -> None:
        self.call_after_refresh(self.scroll_to_highlight)

    def reveal_highlight(self) -> bool:
        # The mouse wheel can scroll away from the highlight. Reveal it first.
        if not usable(self.app.size) or not self.scrollable_content_region:
            return False
        previous = self.scroll_offset
        self.scroll_to_highlight()
        return self.scroll_offset == previous

    def action_select(self) -> None:
        if self.reveal_highlight():
            super().action_select()

    def restore(self, key: str | None) -> None:
        self.highlighted = next(
            (i for i, option in enumerate(self.options) if option.id == key),
            0 if self.option_count else None,
        )
        self.call_after_refresh(self.scroll_to_highlight)


class TerminalApp(App[None]):
    TITLE = "PyPoE"
    ENABLE_COMMAND_PALETTE = False
    HORIZONTAL_BREAKPOINTS = [(0, "slim"), (56, "wide")]
    VERTICAL_BREAKPOINTS = [(0, "compact"), (19, "regular")]

    async def on_event(self, event: events.Event) -> None:
        if isinstance(event, events.Resize):
            small = not usable(event.size)
            for screen in self.screen_stack:
                for bar in screen.query(KeyBar):
                    bar.set_class(small, "too-small")
                if small:
                    for choices in screen.query(Confirmation):
                        if choices.option_count:
                            choices.highlighted = 0
        elif isinstance(event, (events.InputEvent, events.Paste)) and not usable(self.size):
            if not isinstance(event, events.Key) or event.key not in {"escape", "ctrl+q"}:
                return

        # Route input before Textual queues it on the list. With buffered keys,
        # waiting for the first character to bubble can lose spaces or select
        # the previous row when the final Enter is already in the queue.
        typing = isinstance(event, events.Key) and event.is_printable and event.character != " "
        if (typing or isinstance(event, events.Paste)) and not event.is_forwarded:
            row = self.focused
            field = row.search_field if isinstance(row, Matches) and not row.disabled else None
            if field and not field.disabled:
                field.display = True
                self.screen.set_focus(field, scroll_visible=False)
                if isinstance(event, events.Key) and event.key == "slash":
                    return
        await super().on_event(event)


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
        self.actions.details = Document(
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
