"""One read-only view for text, diagnostics, article diffs and streamed reports."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, ClassVar

from rich.text import Text
from textual.app import ComposeResult
from textual.binding import BindingType
from textual.containers import Horizontal
from textual.screen import ModalScreen
from textual.widget import Widget
from textual.widgets import Static
from typing_extensions import override

from PyPoE.tui.chrome import HeaderLine, semantic_color
from PyPoE.tui.controls import Document
from PyPoE.tui.feedback import KeyBar
from PyPoE.tui.runner import plain_text

__all__ = ["Readout", "plain_text"]

if TYPE_CHECKING:
    from PyPoE.tui.shell import Shell


class Readout(ModalScreen[None]):
    """Read one bounded page at a time, keeping file offsets safe for UTF-8."""

    if TYPE_CHECKING:

        @property
        @override
        def app(self) -> Shell: ...

    AUTO_FOCUS: ClassVar[str | None] = "#messages"
    BINDINGS: ClassVar[list[BindingType]] = [
        ("escape", "dismiss", "Back"),
        ("enter", "report", "View report"),
        ("left", "page(-1)", "Previous page"),
        ("right", "page(1)", "Next page"),
    ]
    SIZE: ClassVar[int] = 12000
    empty_text: ClassVar[str] = "This file is empty."
    heading: str
    kind: str
    pictures: list[tuple[Path, dict[str, object]]] | None
    data: str | Path
    report: Path | None
    outcome: str
    diff: bool
    offsets: list[int]
    index: int
    heading_bar: HeaderLine
    content_text: Static
    panel: Document
    keys: KeyBar

    def __init__(
        self,
        title: str,
        data: str | Path,
        *,
        report: Path | None = None,
        outcome: str = "",
        diff: bool = False,
        kind: str = "file",
        pictures: list[tuple[Path, dict[str, object]]] | None = None,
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
        self.heading_bar = HeaderLine(plain_text(self.heading), self.outcome or self.kind)
        self.content_text = Static(markup=False)
        children: list[Widget] = []
        if self.pictures:
            from PyPoE.tui.picture import Picture

            for folder, row in self.pictures:
                picture = Picture(folder, row)
                if row.get("original") and children:
                    client = children.pop()
                    client.styles.width = picture.styles.width = "1fr"
                    pair = Horizontal(client, picture)
                    pair.styles.height = "auto"
                    children.append(pair)
                else:
                    children.append(picture)
        self.panel = Document(*children, self.content_text, id="messages")
        self.keys = KeyBar(id="keys")

    @override
    def compose(self) -> ComposeResult:
        yield self.heading_bar
        yield self.panel
        yield self.keys

    def on_mount(self) -> None:
        if self.outcome:
            self.heading_bar.query_one(".view", Static).styles.color = semantic_color(self.outcome)
        self.watch(self.panel, "virtual_size", self.update_keys, init=False)
        self.action_page(0)

    def on_resize(self) -> None:
        _ = self.call_after_refresh(self.update_keys)

    def update_keys(self) -> None:
        keys = self.detail_keys()
        if self.report:
            keys.append("Enter View report")
        if self.panel.max_scroll_y:
            keys.extend(("↑↓ Scroll", "Home/End"))
        if len(self.offsets) > 1:
            keys.append("←→ Page")
        keys.extend(("Esc Back", "Ctrl+Q Quit"))
        self.keys.update("  ".join(keys))

    def detail_keys(self) -> list[str]:
        return []

    def action_report(self) -> None:
        if self.report and not self.report.is_symlink():
            _ = self.app.push_screen(Readout(self.report.name, self.report))

    def read_page(self, start: int) -> tuple[str, int, bool]:
        if isinstance(self.data, Path):
            with self.data.open(encoding="utf-8") as stream:
                _ = stream.seek(start)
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
        self.content_text.update(self.format_page(plain_text(text) or self.empty_text))
        self.panel.scroll_home(animate=False, immediate=True)
        self.update_keys()

    def format_page(self, text: str) -> Text:
        content = Text(text)
        if self.diff:
            _ = content.highlight_regex(r"(?m)^\+.*$", "#99e6a3")
            _ = content.highlight_regex(r"(?m)^-.*$", "#ffbfb4")
        return content
