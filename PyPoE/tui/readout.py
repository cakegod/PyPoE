"""One read-only view for text, diagnostics, article diffs and streamed reports."""

from __future__ import annotations

import json
from pathlib import Path

from rich.text import Text
from textual.app import ComposeResult
from textual.screen import ModalScreen
from textual.widgets import Static

from PyPoE.tui.chrome import HeaderLine, semantic_color
from PyPoE.tui.controls import Document
from PyPoE.tui.feedback import KeyBar
from PyPoE.tui.runner import LIMIT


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


class Readout(ModalScreen[None]):
    """Read one bounded page at a time, keeping file offsets safe for UTF-8."""

    AUTO_FOCUS = "#messages"
    BINDINGS = [
        ("escape", "dismiss", "Back"),
        ("enter", "report", "View report"),
        ("left", "page(-1)", "Previous page"),
        ("right", "page(1)", "Next page"),
    ]
    SIZE = 12000
    empty_text = "This file is empty."

    def __init__(
        self,
        title: str,
        data: str | Path,
        *,
        report: Path | None = None,
        outcome: str = "",
        diff: bool = False,
        kind: str = "file",
        pictures: list[tuple[Path, dict]] | None = None,
    ) -> None:
        super().__init__()
        self.heading = title
        self.kind = kind
        self.pictures = pictures
        self.data = data
        self.report = report
        self.outcome = outcome
        self.diff = diff
        self.offsets = [0]
        self.index = 0

    def compose(self) -> ComposeResult:
        self.heading_bar = HeaderLine(plain_text(self.heading), self.outcome or self.kind)
        yield self.heading_bar
        self.content_text = Static(markup=False)
        children = []
        if self.pictures:
            from PyPoE.tui.picture import Picture

            children.extend(Picture(folder, row) for folder, row in self.pictures)
        self.panel = Document(*children, self.content_text, id="messages")
        yield self.panel
        self.keys = KeyBar(id="keys")
        yield self.keys

    def on_mount(self) -> None:
        if self.outcome:
            self.heading_bar.query_one(".view", Static).styles.color = semantic_color(self.outcome)
        self.watch(self.panel, "virtual_size", self.update_keys, init=False)
        self.action_page(0)

    def on_resize(self) -> None:
        self.call_after_refresh(self.update_keys)

    def update_keys(self) -> None:
        keys = []
        if self.report:
            keys.append("Enter View report")
        if self.panel.max_scroll_y:
            keys.extend(("↑↓ Scroll", "Home/End"))
        if len(self.offsets) > 1:
            keys.append("←→ Page")
        keys.extend(("Esc Back", "Ctrl+Q Quit"))
        self.keys.update("  ".join(keys))

    def action_report(self) -> None:
        if self.report and not self.report.is_symlink():
            self.app.push_screen(Readout(self.report.name, self.report))

    def read_page(self, start: int) -> tuple[str, int, bool]:
        if isinstance(self.data, Path):
            with self.data.open(encoding="utf-8") as stream:
                stream.seek(start)
                text = stream.read(self.SIZE)
                end = stream.tell()
                return text, end, bool(stream.read(1))
        end = start + self.SIZE
        return self.data[start:end], end, end < len(self.data)

    def action_page(self, delta: int) -> None:
        index = self.index + delta
        if not 0 <= index < len(self.offsets):
            return
        try:
            text, end, more = self.read_page(self.offsets[index])
        except (OSError, UnicodeError) as exc:
            self.content_text.update(plain_text(str(exc)))
            self.update_keys()
            return
        self.index = index
        if more and len(self.offsets) == index + 1:
            self.offsets.append(end)
        page = ""
        if self.index or more:
            page = f"Page {index + 1}"
            if isinstance(self.data, str):
                total = (len(self.data) + self.SIZE - 1) // self.SIZE
                page += f" of {total}"
            elif not more:
                page += " · Last"
        self.panel.border_title = page
        content = Text(plain_text(text) or self.empty_text)
        if self.diff:
            content.highlight_regex(r"(?m)^\+.*$", "#99e6a3")
            content.highlight_regex(r"(?m)^-.*$", "#ffbfb4")
        self.content_text.update(content)
        self.panel.scroll_home(animate=False, immediate=True)
        self.update_keys()
