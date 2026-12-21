"""Shared list navigation, search routing and cancel-first confirmations."""

from collections import deque
from typing import TYPE_CHECKING, ClassVar, Literal, final, override

from rich.cells import cell_len
from rich.segment import Segment
from rich.style import Style
from textual import events
from textual.app import App, ComposeResult
from textual.containers import VerticalScroll
from textual.content import Content
from textual.screen import ModalScreen, Screen
from textual.strip import Strip
from textual.style import Style as TextStyle
from textual.widgets import Input, OptionList, Static
from textual.widgets.option_list import Option
lazy from textual.binding import BindingType
lazy from textual.geometry import Size
lazy from textual.reactive import reactive

from pypoe.tui.apptypes import CallbackFlag, app_of
from pypoe.tui.calls import (
    focus_widget,
    prevent_event,
    refresh_widget,
    require_scheduled,
    stop_event,
)
from pypoe.tui.chrome import CommandLabel, HeaderLine
from pypoe.tui.feedback import GLOBAL_KEYS, MINIMUM, KeyBar, RowActions, StatusLine, usable
from pypoe.tui.icons import icon

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable


def command_option(key: str, label: str, icon: str | None = None) -> Option:
    return Option(CommandLabel(icon or key, label), id=key)


@final
class SingleInput(Input):
    """Reject multi-line pastes instead of submitting their first or previous value."""

    rejected: str | None = None

    def watch_value(self) -> None:
        # A fresh edit makes the value deliberate again, even if the user
        # eventually types back the same text that preceded the bad paste.
        self.rejected = None

    def on_paste(self, event: events.Paste) -> None:
        prevent_event(event)
        stop_event(event)
        self.paste_value(event.text)

    @override
    def action_paste(self) -> None:
        self.paste_value(app_of(self).clipboard)

    def paste_value(self, text: str) -> None:
        lines = text.splitlines()
        if len(lines) != 1 or not bool(lines[0].strip()):
            self.rejected = self.value
            self.screen.query_one("#status", StatusLine).show("Paste one value at a time.", "error")
            return
        self.rejected = None
        self.replace(lines[0], *self.selection)

    @override
    async def action_submit(self) -> None:
        if self.value != self.rejected:
            await super().action_submit()


@final
class Document(VerticalScroll):
    """Keep the end of a readout visible when its lines reflow."""

    @override
    def action_scroll_end(self) -> None:
        self.anchor()

    @override
    def scroll_home(
        self,
        *,
        animate: bool = True,
        speed: float | None = None,
        duration: float | None = None,
        easing: Callable[[float], float] | str | None = None,
        force: bool = False,
        on_complete: Callable[[], Awaitable[None]] | Callable[[], None] | None = None,
        level: Literal["none", "basic", "full"] = "basic",
        immediate: bool = False,
        x_axis: bool = True,
        y_axis: bool = True,
    ) -> None:
        self.anchor(anchor=False)
        super().scroll_home(
            animate=animate,
            speed=speed,
            duration=duration,
            easing=easing,
            force=force,
            on_complete=on_complete,
            level=level,
            immediate=immediate,
            x_axis=x_axis,
            y_axis=y_axis,
        )


class Matches(OptionList):
    """Keep the current option in view when the pane changes size."""

    highlighted: reactive[int | None]

    search_field: Input | None = None
    preview_on_click: bool = False

    @override
    async def _on_click(self, event: events.Click) -> None:
        # Textual also dispatches to OptionList. A preview click must not
        # run its action, and a normal click must be dispatched exactly once.
        if self.preview_on_click:
            prevent_event(event)
            index = event.style.meta.get("option")
            if (
                isinstance(index, int)
                and 0 <= index < self.option_count
                and not self.get_option_at_index(index).disabled
            ):
                focus_widget(self)
                self.highlighted = index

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

    @override
    def action_cursor_up(self) -> None:
        self._step(-1)

    @override
    def action_cursor_down(self) -> None:
        self._step(1)

    hints: RowActions | None = None

    @override
    def on_mount(self) -> None:
        if self.has_class("inline-actions") and app_of(self).minimum_size == MINIMUM:
            self.hints = self.screen.query_one(RowActions)
            self.watch(self, "highlighted", self.hints.place_hint, init=False)

    def with_hint(self, line: Strip, base: Style) -> Strip:
        if (
            not self.has_focus
            or self.hints is None
            or not self.hints.has_class("inlined")
            or self.disabled
        ):
            return line
        # The option padding reserves this column before wrapping, so even
        # long or double-width titles keep every cell and their mouse target.
        text = self.hints.current(inline=True)
        padding = self.get_component_styles("option-list--option").padding.right
        start = line.cell_length - padding + 2
        if self.has_class("article-list"):
            # Keep short titles and their actions together on wide review pages.
            start = min(start, max(52, cell_len(line.text.rstrip()) + 3))
        if start < 1 or start + cell_len(text) > line.cell_length:
            return line
        accent = base + Style(color=app_of(self).current_theme.accent, bold=True)
        label = base + Style(bold=False)
        segments: list[Segment] = []
        for group in text.split("  "):
            if bool(segments):
                segments.append(Segment("  ", label))
            key, space, verb = group.partition(" ")
            segments.extend([Segment(key, accent), Segment(space + verb, label)])
        return Strip.join([line.crop(0, start), Strip(segments), line.crop(start + cell_len(text))])

    @override
    def render_line(self, y: int) -> Strip:
        line = super().render_line(y)
        # Textual maps wrapped option lines to (index, offset). Replace just
        # the leading padding cell, keeping the prompt and mouse metadata intact.
        row = y + self.scroll_offset.y
        if bool(
            self.highlighted is not None
            and row < len(self._lines)
            and self._lines[row] == (self.highlighted, 0)
            and line.cell_length
        ):
            first = next(iter(line))
            if first.text.startswith(" "):
                if not self.has_focus and self.has_class("commands"):
                    return line
                cursor = icon("focus" if self.has_focus else "selected")
                style = (first.style or Style()) + Style(
                    color=app_of(self).current_theme.accent
                    if self.has_focus
                    else app_of(self).current_theme.secondary,
                    bold=False,
                )
                line = Strip.join([Strip([Segment(cursor, style)]), line.crop(1)])
                return self.with_hint(line, first.style or Style())
        return line

    def on_resize(self) -> None:
        require_scheduled(self.call_after_refresh(self.scroll_to_highlight), "refresh callback")

    def reveal_highlight(self) -> bool:
        # The mouse wheel can scroll away from the highlight. Reveal it first.
        if not usable(app_of(self).size, app_of(self).minimum_size) or not bool(
            self.scrollable_content_region
        ):
            return False
        previous = self.scroll_offset
        self.scroll_to_highlight()
        return self.scroll_offset == previous

    def accepts(self, event: OptionList.OptionSelected) -> bool:
        """A queued selection is valid only while that same row is active.

        Returns:
            The computed value.
        """
        return (
            event.option_list is self
            and self.is_attached
            and self.screen.is_active
            and self.display
            and self.visible
            and not self.is_disabled
            and not event.option.disabled
            and event.option is self.highlighted_option
        )

    @override
    def action_select(self) -> None:
        if self.reveal_highlight():
            super().action_select()

    def restore(self, key: str | None) -> None:
        self.highlighted = next(
            (i for i, option in enumerate(self.options) if option.id == key),
            0 if bool(self.option_count) else None,
        )
        require_scheduled(self.call_after_refresh(self.scroll_to_highlight), "refresh callback")


@final
class ReviewActions(Matches):
    """Reserve rows for commands that appear as the selection changes."""

    DEFAULT_CLASSES = "inline-actions commands"
    BORDER_TITLE = "Actions"

    def offer(self, slots: list[Option | None]) -> None:
        selected = self.highlighted_option if self.has_focus else None
        commands = [option for option in slots if option is not None]
        self.styles.height = len(slots) + 1
        self.display = bool(slots)
        self.visible = self.can_focus = bool(commands)
        require_scheduled(self.set_options(commands), "option update")
        self.restore(selected.id if bool(selected) else None)


@final
class MarkableMatches(Matches):
    """Only a click on the visible mark should act like Space."""

    @staticmethod
    def checkbox(*, marked: bool | None, shared: bool = False) -> Content:
        """Use a stable, clickable target in every icon mode. None reserves an empty column.

        Returns:
            The computed value.
        """
        if marked is None:
            return Content("    ")
        left, right = ("(", ")") if shared else ("[", "]")
        symbol = ("*" if shared else "x") if marked else " "
        return Content.assemble(
            (left + symbol + right, TextStyle.from_meta({"toggle_mark": True})), " "
        )

    def bulk_action(self, verb: str, count: int, *, skip_duplicates: bool = False) -> Option | None:
        # A single row already has a checkbox and Space. Only expose batch operations here.
        if count <= 1:
            return None
        label = f"{verb} all"
        if bool(bool(self.search_field) and self.search_field.value.strip()):
            label += " matches"
        if skip_duplicates:
            label += " except duplicates"
        return command_option("toggle", label)

    @staticmethod
    def _actions_focus_hints(
        actions: Matches, search: Input, *, has_row: bool
    ) -> tuple[str, list[str]]:
        movement: list[str] = []
        if actions.option_count > 1:
            movement.append("↑↓ Move")
        if has_row:
            movement.append("Shift+Tab Results")
        elif search.display:
            movement.append("Shift+Tab Filter")
        return "Enter Choose", movement

    def _list_focus_hints(
        self, search: Input, *, has_row: bool, action_count: bool, mark: str, paged: bool
    ) -> tuple[str, list[str]]:
        primary = ""
        movement: list[str] = []
        if search.has_focus:
            if has_row:
                movement.append("↓ Results")
        elif has_row:
            if bool(mark):
                primary = f"  Space {mark}"
            if self.option_count > 1:
                movement.append("↑↓ Move")
            if paged:
                movement.append("←→ Page")
        if action_count:
            movement.append("Tab Actions")
        return primary, movement

    def _control_hints(
        self,
        actions: Matches,
        search: Input,
        *,
        detail: str,
        mark: str,
        paged: bool,
    ) -> tuple[str, list[str]]:
        has_row = self.highlighted_option is not None
        if actions.has_focus:
            primary, movement = self._actions_focus_hints(actions, search, has_row=has_row)
        else:
            primary = f"Enter {detail}" if has_row else ""
            extra, movement = self._list_focus_hints(
                search,
                has_row=has_row,
                action_count=actions.option_count > 0,
                mark=mark,
                paged=paged,
            )
            primary += extra
        if bool(not search.display and (has_row or self.option_count)):
            movement.append("Type to filter")
        return primary, movement

    def show_controls(
        self, actions: Matches, *, detail: str = "Details", mark: str = "", paged: bool = False
    ) -> None:
        search = self.search_field
        if search is None:
            return
        primary, movement = self._control_hints(
            actions, search, detail=detail, mark=mark, paged=paged
        )
        movement.extend(["Esc Clear" if search.display else "Esc Back", GLOBAL_KEYS])
        self.screen.query_one(RowActions).update(primary)
        self.screen.query_one(KeyBar).update("  ".join(movement))

    def navigate(self, event: events.Key, actions: Matches) -> None:
        """Use the same routes between the filter, results and actions in both reviews."""
        if not bool(actions.option_count):
            return
        if event.key == "tab" and bool(self.search_field) and self.search_field.has_focus:
            actions = actions.focus()
        elif (
            event.key == "down"
            and self.has_focus
            and (not bool(self.option_count) or self.highlighted == self.option_count - 1)
        ):
            actions.action_first()
            actions = actions.focus()
        elif (
            event.key == "up"
            and actions.has_focus
            and actions.highlighted is not None
            and all(option.disabled for option in actions.options[: actions.highlighted])
        ):
            if bool(self.option_count):
                focus_widget(self)
            elif bool(self.search_field) and self.search_field.display:
                self.search_field = self.search_field.focus()
        else:
            return
        stop_event(event)
        prevent_event(event)

    @override
    async def _on_click(self, event: events.Click) -> None:
        toggle = event.style.meta.get("toggle_mark")
        if not bool(toggle):
            return
        stop_event(event)
        prevent_event(event)
        index = event.style.meta.get("option")
        if index is None or self.disabled or not self.screen.is_active:
            return
        focus_widget(self)
        self.highlighted = index
        if toggle and not await app_of(self).run_action("mark", self.screen):
            return


class TerminalApp(App[None]):
    minimum_size: Size = MINIMUM
    TITLE: str | None = "PyPoE"
    ENABLE_COMMAND_PALETTE: ClassVar[bool] = False

    def __init__(self) -> None:
        super().__init__()
        self._keys: deque[events.Key | events.Paste] = deque()
        self._editing: Screen[object] | None = None

    async def _flush_keys(self, screen: Screen[object]) -> None:
        # A filter change travels through the input and back to the screen.
        # Let that round trip finish before navigation or submission. Never
        # replay buffered commands into a newly opened prompt.
        if screen is not self._editing:
            return
        if screen is not self.screen or not usable(self.size, self.minimum_size):
            self._keys.clear()
        if not bool(self._keys):
            self._editing = None
            return
        while bool(self._keys):
            next_event = self._keys.popleft()
            await self._route(next_event)
            if not isinstance(next_event, events.Key) or not next_event.is_printable:
                break
            if bool(self._keys) and not (
                isinstance(self._keys[0], events.Key) and self._keys[0].is_printable
            ):
                break
        if bool(self._keys):
            require_scheduled(self.call_after_refresh(self._flush_keys, screen), "refresh callback")
        else:
            self._editing = None

    def _apply_resize(self, event: events.Resize) -> None:
        small = not usable(event.size, self.minimum_size)
        for screen in self.screen_stack:
            for widget in screen.query(KeyBar):
                bar = widget.set_class(small, "too-small")
                refresh_widget(bar)
            if small:
                for choices in screen.query(Confirmation):
                    if bool(choices.option_count):
                        choices.highlighted = 0

    @override
    async def on_event(self, event: events.Event) -> None:
        if isinstance(event, events.Resize):
            self._apply_resize(event)
        elif (
            isinstance(event, (events.InputEvent, events.Paste))
            and not usable(self.size, self.minimum_size)
            and (not isinstance(event, events.Key) or event.key not in {"escape", "ctrl+q"})
        ):
            return

        if isinstance(event, (events.Key, events.Paste)) and not event.is_forwarded:
            if self._editing is self.screen:
                self._keys.append(event)
                return
            self._keys.clear()
            self._editing = None
            if isinstance(self.focused, Input) or (
                isinstance(self.focused, Matches)
                and bool(self.focused.search_field)
                and (isinstance(event, events.Paste) or event.is_printable)
            ):
                self._editing = self.screen
                require_scheduled(
                    self.call_after_refresh(self._flush_keys, self.screen), "refresh callback"
                )
        await self._route(event)

    async def _route(self, event: events.Event) -> None:
        # Route input before Textual queues it on the list. With buffered keys,
        # waiting for the first character to bubble can lose spaces or select
        # the previous row when the final Enter is already in the queue.
        typing = isinstance(event, events.Key) and event.is_printable and event.character != " "
        if (typing or isinstance(event, events.Paste)) and not event.is_forwarded:
            row = self.focused
            field = row.search_field if isinstance(row, Matches) and not row.disabled else None
            if bool(field) and not field.disabled:
                field.display = True
                self.screen.set_focus(field, scroll_visible=False)
                if isinstance(event, events.Key) and event.key == "slash":
                    return
        if (
            isinstance(event, events.Key)
            and not event.is_forwarded
            and isinstance(self.focused, Input)
        ):
            # Editing bindings normally bubble back via App while typed characters
            # act immediately. Resolve both in order, even in a single packet.
            field = self.focused
            if event.is_printable:
                if event.character is not None:
                    selection = field.selection
                    if selection.is_empty:
                        field.insert_text_at_cursor(event.character)
                    else:
                        field.replace(event.character, *selection)
                    stop_event(event)
                    prevent_event(event)
                return
            if event.key != "enter":
                active = self.screen.active_bindings.get(event.key)
                if (
                    active is not None
                    and active.node is field
                    and active.enabled
                    and await self.run_action(active.binding.action, field)
                ):
                    return
        await super().on_event(event)


@final
class Confirmation(Matches):
    DEFAULT_CLASSES = "inline-actions commands"
    BORDER_TITLE = "Confirm"
    DEFAULT_CSS = "Confirmation, Confirmation:focus { height: auto; max-height: 6; border: none; padding: 0; }"
    ROW = "Enter Choose"
    HINT = "↑↓ Move  Esc Cancel  PgUp/PgDn Details"
    details: VerticalScroll | None = None

    # OptionList normally pages the highlight. Reading a long list of titles
    # must never arm the confirmation, even when everything fits on screen.
    @override
    def action_page_up(self) -> None:
        if bool(self.details):
            self.details.scroll_page_up()

    @override
    def action_page_down(self) -> None:
        if bool(self.details):
            self.details.scroll_page_down()

    def offer(self, action: str, kind: str = "live", *, cancel: str = "Cancel") -> None:
        require_scheduled(
            self.set_options(
                [
                    command_option("cancel", cancel, "back"),
                    command_option("confirm", action, kind),
                ]
            ),
            "option update",
        )
        self.highlighted = 0
        focus_widget(self)


class Confirm(ModalScreen[bool]):
    BINDINGS: ClassVar[list[BindingType]] = [("escape", "dismiss(False)", "Cancel")]
    AUTO_FOCUS: ClassVar[str | None] = "Confirmation"
    kind: str
    title_text: str
    message: str
    label: str
    actions: Confirmation

    def __init__(self, title: str, message: str, action: str, *, kind: str = "live") -> None:
        super().__init__()
        self.kind = kind
        self.title_text, self.message, self.label = title, message, action
        self.actions = Confirmation(markup=False)
        details = Document(Static(self.message, markup=False), id="messages", can_focus=False)
        self.actions.details = details

    @override
    def compose(self) -> ComposeResult:
        yield HeaderLine(self.title_text, "warning")
        details = self.actions.details
        if details is not None:
            yield details
        yield self.actions
        yield RowActions(Confirmation.ROW, id="row-actions")
        yield KeyBar(Confirmation.HINT, id="keys")

    def on_mount(self) -> None:
        self.actions.offer(self.label, self.kind)

    def on_option_list_option_selected(self, event: Matches.OptionSelected) -> None:
        if self.actions.accepts(event):
            require_scheduled(self.dismiss(event.option_id == "confirm"), "screen dismissal")


@final
class DiscardMarks(Confirm):
    @classmethod
    def leave(cls, review: Screen[None], message: str) -> None:
        def finish(discard: CallbackFlag | None) -> None:
            if bool(discard):
                require_scheduled(review.dismiss(), "screen dismissal")

        require_scheduled(app_of(review).push_screen(cls(message), finish), "screen change")

    def __init__(self, message: str, *, quit_app: bool = False) -> None:
        super().__init__(
            "Quit PyPoE?" if quit_app else "Leave review?",
            message + "\nSaved files will not change.",
            "Discard and quit" if quit_app else "Discard and leave",
            kind="delete",
        )
