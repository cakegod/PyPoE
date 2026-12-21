"""Responsive shortcuts, semantic status and task-local activity feedback."""

from __future__ import annotations

import re
from contextlib import contextmanager
from dataclasses import replace
from time import monotonic
from typing import TYPE_CHECKING, final, override

from rich.cells import cell_len
from textual.content import Content
from textual.geometry import Size
from textual.widgets import OptionList, Static

from pypoe.support.progress import Progress
from pypoe.tui.apptypes import app_of
from pypoe.tui.calls import require_scheduled
from pypoe.tui.chrome import CommandLabel, NavigationLabel
from pypoe.tui.icons import icon_slot
from pypoe.tui.runner import progress_listener

if TYPE_CHECKING:
    from collections.abc import Generator

    from textual.screen import Screen
    from textual.visual import VisualType


MINIMUM = Size(102, 30)


_MIN_ACTIVITY_WIDTH = 90
_MIN_RESIZE_WIDTH = 18
_WIDE_RESIZE_WIDTH = 60
_MAX_GROUP_WORDS = 4
_COMPACT_WIDTH = 68
_KEY_GAP = 2
_MAX_HELP_LINES = 2
_KIB = 1024
_IDLE_SECONDS = 10
_STALE_SECONDS = 15
_PERCENT_STEP = 10


def usable(size: Size, minimum: Size = MINIMUM) -> bool:
    return size.width >= minimum.width and size.height >= minimum.height


GLOBAL_KEYS = "F1 Help  F2 Settings  Ctrl+Q Quit"


def _split_groups(text: str) -> list[str]:
    return [group for group in re.split(r" {2,}|\n", text.strip()) if bool(group)]


def _action(key: str, label: str, accent: str | None) -> Content:
    return Content.assemble((key, f"bold {accent or ''}"), f" {label}" if bool(label) else "")


@final
class KeyBar(Static):
    """Keep whole key/action pairs, prioritizing escape and quit on overflow."""

    actions: RowActions | None = None
    activity: StatusLine | None = None
    content_width: int = 0

    DEFAULT_CSS = """
    KeyBar { height: 2; max-height: 2; background: $panel; color: $foreground; }
    KeyBar.too-small { dock: bottom; color: $warning; }
    """

    def on_mount(self) -> None:
        require_scheduled(
            self.set_class(not usable(app_of(self).size, app_of(self).minimum_size), "too-small"),
            "class update",
        )
        self.actions = next(iter(self.screen.query(RowActions)), None)
        if self.actions is not None:
            self.actions.bar = self
        self.sync_height()

    def activity_hint(self) -> str:
        # Keep a cancel or lock message next to the operation when it fits.
        if self.activity is None or self.activity.content_size.width < _MIN_ACTIVITY_WIDTH:
            return ""
        return str(self.content).partition("  ")[0]

    def navigation(self) -> list[str]:
        groups = _split_groups(str(self.content))
        if getattr(app_of(self), "settings_open", False):
            groups = [group for group in groups if not group.startswith("F2 ")]
        return groups

    def groups(self) -> list[str]:
        groups = self.navigation()
        if bool(self.activity_hint()):
            groups = groups[1:]
        if self.actions is not None and not self.actions.has_class("inlined"):
            groups = _split_groups(self.actions.current()) + groups
        return list(dict.fromkeys(groups))

    def sync_height(self) -> None:
        width = self.content_size.width or app_of(self).size.width - 4
        # Do not pull a button out from under the pointer between mouse-down
        # and click when focusing it shortens the command list.
        self.content_width = max(self.content_width, cell_len("  ".join(self.groups())))
        self.styles.height = 2 if width < max(76, self.content_width) else 1

    @override
    def update(self, content: VisualType = "", *, layout: bool = False) -> None:
        super().update(content, layout=layout)
        if self.is_mounted:
            self.sync_height()

    def _too_small_text(self, width: int) -> Content | None:
        if not self.has_class("too-small"):
            return None
        minimum = app_of(self).minimum_size
        target = f"{minimum.width}x{minimum.height}"
        if width < _MIN_RESIZE_WIDTH:
            return Content(f"Resize\n{target}")
        text = f"Resize to {target}"
        if width >= _WIDE_RESIZE_WIDTH:
            text += f" or larger · Now {app_of(self).size.width}x{app_of(self).size.height} · Esc Back  Ctrl+Q Quit"
        return Content(text)

    @override
    def render(self) -> Content:
        width = self.content_size.width or self.screen.size.width - 4
        small = self._too_small_text(width)
        if small is not None:
            return small
        groups = self.groups()
        if len(groups) == 1 and len(groups[0].split()) > _MAX_GROUP_WORDS:
            return Content(groups[0])
        # Avoid splitting an action at a line break even with wide key glyphs.
        lines: list[list[Content]] = [[]]
        used = 0
        compact = width < _COMPACT_WIDTH
        if cell_len("  ".join(groups)) > 2 * width - 12:
            priority = {"Esc": 0, "Ctrl+Q": 1, "Enter": 2, "Tab": 3, "F1": 4}
            groups.sort(key=lambda group: priority.get(group.partition(" ")[0], 5))
        for group in groups:
            key, _, label = group.partition(" ")
            if not bool(key):
                continue
            if compact:
                label = {
                    "Game data": "Data",
                    "Search all": "Search",
                    "Save preferences": "Save",
                    "Use language": "Use",
                }.get(label, label)
            action = _action(key, label, app_of(self).current_theme.accent)
            size = cell_len(str(action))
            if size > width:
                continue
            if bool(used) and used + _KEY_GAP + size > width:
                if len(lines) == _MAX_HELP_LINES:
                    continue
                lines.append([])
                used = 0
            lines[-1].append(action)
            used += (2 if bool(used) else 0) + size
        return Content("\n").join(Content("  ").join(line) for line in lines)

    def on_resize(self) -> None:
        self.sync_height()
        require_scheduled(self.refresh(layout=True), "refresh")


@final
class RowActions(Static):
    """Show an action once, either on its row or in the fixed footer."""

    bar: KeyBar | None = None
    DEFAULT_CSS = "RowActions { display: none; }"

    def on_mount(self) -> None:
        self.watch(self.screen, "focused", self.place_hint)

    def current(self, *, inline: bool = False) -> str:
        text = str(self.content)
        target = self.screen.focused
        if bool(isinstance(target, OptionList) and target.highlighted_option):
            prompt = target.highlighted_option.prompt
            if isinstance(prompt, CommandLabel) and text.partition(" ")[0] == "Enter":
                label = f"Enter {prompt.label.strip()}"
                if text in {"Enter", "Enter Choose", label}:
                    return "Enter" if inline else label
        return text

    def place_hint(self) -> None:
        target = self.screen.focused
        inline = (
            app_of(self).minimum_size == MINIMUM
            and isinstance(target, OptionList)
            and target.has_class("inline-actions")
            and not target.disabled
            and target.highlighted_option is not None
            and bool(self.content)
            and cell_len(self.current(inline=True)) + 2
            <= target.get_component_styles("option-list--option").padding.right
        )
        require_scheduled(self.set_class(inline, "inlined"), "class update")
        if inline and isinstance(target, OptionList):
            target = target.refresh()
        if self.bar is not None:
            self.bar.sync_height()
            self.bar = self.bar.refresh()

    @override
    def update(self, content: VisualType = "", *, layout: bool = False) -> None:
        super().update(content, layout=layout)
        if self.is_mounted:
            self.place_hint()


def shortcut_help(screen: Screen[object], description: str = "") -> str:
    """Group the visible controls for F1 Help without a second key map.

    Returns:
        The computed value.
    """
    selected: list[str] = []
    for widget in screen.query(RowActions):
        selected.extend(_split_groups(widget.current()))
    navigation: list[str] = []
    global_keys: list[str] = []
    for bar in screen.query(KeyBar):
        if not bar.display:
            continue
        for group in bar.navigation():
            key = group.split(" ", 1)[0]
            if key in {"F1", "F2", "Ctrl+Q"}:
                global_keys.append(group)
            else:
                navigation.append(group)
    if not any(group.startswith("F1 ") for group in global_keys):
        global_keys.insert(0, "F1 Help")

    sections: list[str] = []
    for heading, items in (
        ("Navigation", navigation),
        ("Selected item", selected),
        ("Global", global_keys),
    ):
        entries = list(dict.fromkeys(items))
        if bool(entries):
            sections.append(heading + "\n" + "\n".join(entries))
    if bool(description):
        sections.append(description)
    return "\n\n".join(sections)


def _byte_size(n: float) -> str:
    if n < _KIB:
        return f"{n:.0f} B"
    if n < 1024**2:
        return f"{n / 1024:.1f} KiB"
    return f"{n / 1024**2:.1f} MiB"


def _byte_parts(event: Progress, idle: int) -> list[str]:
    parts = [_byte_size(event.done) + (f"/{_byte_size(event.total)}" if bool(event.total) else "")]
    if bool(event.rate) and idle < _IDLE_SECONDS:
        parts.append(f"{_byte_size(event.rate)}/s")
        if event.total > event.done:
            parts.append(f"ETA {int((event.total - event.done) / event.rate)}s")
    return parts


def activity_text(event: Progress, elapsed: int, idle: int, width: int) -> str:
    """Use determinate progress only for counts with a known denominator.

    Returns:
        The computed value.
    """
    phase = event.phase
    timer = f"{elapsed // 60:02}:{elapsed % 60:02}"
    parts: list[str] = []
    if event.unit == "bytes":
        parts.extend(_byte_parts(event, idle))
    elif bool(event.unit):
        count = f"{event.done:,}" + (f"/{event.total:,}" if bool(event.total) else "")
        parts.append(f"{count} {event.unit}")
    if bool(event.total) and event.done <= event.total:
        percent = event.done * 100 // event.total
        parts.insert(0, f"{percent}%")
        if width >= _COMPACT_WIDTH:
            cells = percent // _PERCENT_STEP
            parts.insert(0, "[" + "#" * cells + "-" * (_PERCENT_STEP - cells) + "]")
    if idle >= _STALE_SECONDS:
        parts.insert(0, f"No update for {idle}s")
    if bool(event.detail):
        parts.append(event.detail)
    return f"{timer}  {phase}" + ("\n" + "  ".join(parts) if bool(parts) else "")


@final
class StatusLine(Static):
    DEFAULT_CSS = """
    StatusLine { height: auto; max-height: 3; }
    StatusLine.working { color: #c9abff; }
    StatusLine.success { color: $success; }
    StatusLine.warning { color: $warning; }
    StatusLine.error { color: $error; }
    """
    kinds = ("error", "warning", "working", "success", "info")
    frame = 0
    activity_keys: KeyBar | None = None

    @override
    def render(self) -> Content | NavigationLabel:
        if not bool(self.content):
            return Content("")
        kind = next((name for name in self.kinds if self.has_class(name)), "info")
        symbol = icon_slot(kind)
        if bool(kind == "working" and self.frame):
            symbol = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"[self.frame % 10] + " "
        body = self.content if isinstance(self.content, Content) else Content(str(self.content))
        hint = None
        if bool(self.activity_keys is not None and (label := self.activity_keys.activity_hint())):
            hint = Content.styled(label, f"bold {app_of(self).current_theme.accent}")
        return NavigationLabel(Content.styled(symbol, "not bold"), body, hint)

    def show(self, text: str | Content, kind: str = "info") -> None:
        if not self.has_class(kind):
            require_scheduled(self.remove_class(*self.kinds), "class update")
            require_scheduled(self.add_class(kind), "class update")
        if self.content != text:
            self.update(text)

    @contextmanager
    def activity(
        self, phase: str, detail: str = "", *, keys: KeyBar | None = None
    ) -> Generator[None]:
        start = last = monotonic()
        current = Progress(phase, detail=detail)
        file_position = ""

        def tick() -> None:
            now = monotonic()
            self.frame += 1
            self.update(activity_text(current, int(now - start), int(now - last), self.size.width))

        def receive(event: Progress) -> None:
            nonlocal current, last, file_position
            # A transfer percentage belongs to a single file, not the build.
            if event.unit == "files" and event.total > event.done:
                file_position = f"file {event.done + 1}/{event.total}"
            elif bool(event.unit == "bytes" and file_position):
                event = replace(event, phase=f"{event.phase} {file_position}")
            else:
                file_position = ""
            current, last = event, monotonic()
            tick()

        self.activity_keys = keys
        if keys is not None:
            keys.activity = self
            keys = keys.refresh()
        require_scheduled(self.add_class("activity"), "class update")
        self.show("", "working")
        tick()
        timer = self.set_interval(0.25, tick)
        token = progress_listener.set(receive)
        try:
            yield
        finally:
            progress_listener.reset(token)
            timer.stop()
            self.activity_keys = None
            if keys is not None:
                keys.activity = None
                keys = keys.refresh()
            self.frame = 0
            require_scheduled(self.remove_class("working", "activity"), "class update")
