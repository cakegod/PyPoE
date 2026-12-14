"""Responsive shortcuts, semantic status and task-local activity feedback."""

from __future__ import annotations

import os
import re
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import replace
from time import monotonic

from rich.cells import cell_len
from textual._context import active_app
from textual.content import Content
from textual.widgets import Static

from PyPoE.support.progress import Progress
from PyPoE.tui.runner import progress_listener

ICONS = {
    "gem": ("◆", "G"),
    "item": ("◇", "I"),
    "unique": ("★", "*"),
    "table": ("▦", "#"),
    "all": ("⌕", "/"),
    "wiki": ("✎", "W"),
    "history": ("◷", "H"),
    "copies": ("▣", "C"),
    "data": ("↓", "D"),
    "settings": ("≡", "S"),
    "mod": ("±", "M"),
    "passive": ("◉", "P"),
    "area": ("△", "A"),
    "ascendancy": ("▲", "^"),
    "module": ("λ", "L"),
    "compare": ("≠", "~"),
    "draft": ("✎", "D"),
    "folder": ("▱", "F"),
    "file": ("▤", "F"),
    "back": ("←", "<"),
    "scope": ("◎", "O"),
    "import": ("→", ">"),
    "help": ("?", "?"),
    "success": ("✓", "+"),
    "error": ("✗", "x"),
    "warning": ("⚠", "!"),
    "working": ("⟳", "~"),
    "info": ("·", "-"),
    "active": ("●", "*"),
    "pending": ("○", "o"),
    "focus": ("▶", ">"),
    "selected": ("▷", ":"),
    "changed": ("≠", "~"),
    "new": ("+", "+"),
    "live": ("↑", "^"),
    "switch": ("⇄", "/"),
}


def ascii_icons() -> bool:
    session = getattr(active_app.get(None), "session", None)
    return os.getenv("PYPOE_ICONS", getattr(session, "icons", "unicode")) == "ascii"


def icon(name: str) -> str:
    return ICONS.get(name, ICONS["info"])[int(ascii_icons())]


class KeyBar(Static):
    """Keep whole key/action pairs; prioritize the primary action and escape."""

    DEFAULT_CSS = "KeyBar { height: auto; max-height: 2; background: $panel; color: $foreground; }"

    def render(self) -> Content:
        width = self.content_size.width or self.screen.size.width - 4
        groups = re.split(r" {2,}|\n", str(self.content).strip())
        if len(groups) == 1 and len(groups[0].split()) > 4:
            return Content(groups[0])
        # Avoid splitting an action at a line break even with wide key glyphs.
        lines: list[list[Content]] = [[]]
        used = 0
        compact = width < 68
        if compact:
            groups.sort(
                key=lambda group: (
                    0
                    if group.startswith(("Enter ", "F5 ", "F9 ", "Ctrl+D ", "Ctrl+S "))
                    else 1
                    if group.startswith("Esc ")
                    else 2
                )
            )
        for group in groups:
            key, _, label = group.partition(" ")
            if not key:
                continue
            if ascii_icons():
                key = {"↑↓": "Up/Dn", "←→": "L/R"}.get(key, key)
            if compact:
                label = {
                    "Game Data": "Data",
                    "Search all": "Search",
                    "Save preferences": "Save",
                    "Use language": "Use",
                }.get(label, label)
            action = Content.assemble((key, "bold #80def0"), f" {label}" if label else "")
            size = cell_len(str(action))
            if size > width:
                continue
            if used and used + 2 + size > width:
                if len(lines) == 2:
                    continue
                lines.append([])
                used = 0
            lines[-1].append(action)
            used += (2 if used else 0) + size
        return Content("\n").join(Content("  ").join(line) for line in lines)

    def on_resize(self) -> None:
        self.refresh(layout=True)


def activity_text(event: Progress, elapsed: int, idle: int, width: int) -> str:
    """Use determinate progress only for counts with a known denominator."""
    phase = event.phase
    timer = f"{elapsed // 60:02}:{elapsed % 60:02}"
    parts = []
    if event.unit == "bytes":

        def size(n: float) -> str:
            if n < 1024:
                return f"{n:.0f} B"
            if n < 1024**2:
                return f"{n / 1024:.1f} KiB"
            return f"{n / 1024**2:.1f} MiB"

        parts.append(size(event.done) + (f"/{size(event.total)}" if event.total else ""))
        if event.rate and idle < 10:
            parts.append(f"{size(event.rate)}/s")
            if event.total > event.done:
                parts.append(f"ETA {int((event.total - event.done) / event.rate)}s")
    elif event.unit:
        count = f"{event.done:,}" + (f"/{event.total:,}" if event.total else "")
        parts.append(f"{count} {event.unit}")
    if event.total and event.done <= event.total:
        percent = event.done * 100 // event.total
        parts.insert(0, f"{percent}%")
        if width >= 68:
            cells = percent // 10
            parts.insert(0, "[" + "#" * cells + "-" * (10 - cells) + "]")
    if idle >= 15:
        parts.insert(0, f"No update for {idle}s")
    if event.detail:
        parts.append(event.detail)
    return f"{timer}  {phase}" + ("\n" + "  ".join(parts) if parts else "")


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

    def render(self) -> Content:
        if not self.content:
            return Content("")
        kind = next((name for name in self.kinds if self.has_class(name)), "info")
        symbol = icon(kind)
        if kind == "working":
            symbol = "|/-\\"[self.frame % 4]
        body = self.content if isinstance(self.content, Content) else Content(str(self.content))
        return Content.assemble(f"{symbol} ", body)

    def show(self, text: str | Content, kind: str = "info") -> None:
        self.remove_class(*self.kinds)
        self.add_class(kind)
        self.update(text)

    @contextmanager
    def activity(self, phase: str, detail: str = "") -> Generator[None, None, None]:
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
            elif event.unit == "bytes" and file_position:
                event = replace(event, phase=f"{event.phase} {file_position}")
            else:
                file_position = ""
            current, last = event, monotonic()
            tick()

        self.show("", "working")
        tick()
        timer = self.set_interval(0.25, tick)
        token = progress_listener.set(receive)
        try:
            yield
        finally:
            progress_listener.reset(token)
            timer.stop()
            self.remove_class("working")
