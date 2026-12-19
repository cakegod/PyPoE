"""A single visual language for article, file and publication decisions."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, final

from rich.text import Text
from typing_extensions import override

from pypoe.tui.chrome import semantic_color
from pypoe.tui.icons import icon_slot
from pypoe.tui.readout import Readout

if TYPE_CHECKING:
    from pathlib import Path
    from typing import Protocol

    from pypoe.wiki.release.review import Decision

    class _PictureReview(Protocol):
        def pictures(self, entry: Decision) -> list[tuple[Path, dict[str, object]]]: ...

    class _ReviewSource(Protocol):
        @property
        def review(self) -> _PictureReview: ...

        def label(self, entry: Decision) -> str: ...


_SECTIONS = {
    "How to resolve": "help",
    "Field changes": "compare",
    "Full wikitext diff": "edit",
    "Full diff of the blocked update": "edit",
    "Field differences · for comparison only": "compare",
    "Availability on the wiki": "history",
    "Possible articles": "wiki",
    "Wiki excerpt": "wiki",
    "Client excerpt": "data",
    "Upload missing PNGs": "artwork",
    "Needs manual review": "warning",
}
_VALUES = {
    "Confirmed": ("history", "secondary"),
    "Wiki": ("wiki", "run"),
    "Proposed": ("edit", "active"),
    "Client": ("data", "active"),
}
_SOURCE = re.compile(
    r"^(Topic|Game ID|Game id|Wiki revision|Confirmed revision|Revision|Class id|Page ID|Article|File|Inventory icon|Saved artwork check|Skill icon|Passive icon)(  +| · )(.+)$"
)
_VALUE_ROW = re.compile(r"^  (Confirmed|Wiki|Proposed|Client)  +(.+)$")


def _diff_marker(line: str) -> Text | None:
    if line.startswith(("--- ", "+++ ", "@@ ")):
        return Text(line, style=semantic_color("secondary"))
    return None


def _change_line(line: str) -> Text | None:
    if line.startswith(("+", "-")):
        return Text(line, style=semantic_color("success" if line[0] == "+" else "error"))
    return None


def _section_line(line: str) -> tuple[Text, bool] | None:
    heading = _SECTIONS.get(line)
    if heading is None:
        return None
    styled = Text(
        icon_slot(heading) + " " + line,
        style=f"bold {semantic_color('active')}",
    )
    return styled, heading == "edit"


def _value_line(line: str, next_line: str) -> Text | None:
    if match := _VALUE_ROW.match(line):
        icon, tint = _VALUES[match[1]]
        style = semantic_color("secondary") if match[2].startswith("(") else ""
        return Text.assemble(
            (f"   {icon_slot(icon)} {match[1]:<11}", f"bold {semantic_color(tint)}"),
            (match[2], style),
        )
    if next_line.startswith(("  Confirmed ", "  Wiki ")):
        return Text(
            icon_slot("compare") + " " + line,
            style=f"bold {semantic_color('changed')}",
        )
    return None


def _metadata_line(line: str, index: int, kind: str) -> Text | None:
    if match := _SOURCE.fullmatch(line):
        label, _, value = match.groups()
        label = {"Game id": "Game ID", "Class id": "Class ID"}.get(label, label)
        return Text.assemble(
            (f"   {label:<20}", semantic_color("secondary")),
            (value, ""),
        )
    if index == 0:
        return Text(
            icon_slot(kind) + " " + line,
            style=f"bold {semantic_color(kind)}",
        )
    if line.startswith("File:"):
        return Text(
            icon_slot("artwork") + " " + line,
            style=f"bold {semantic_color('active')}",
        )
    return None


def review_text(text: str, kind: str, *, first: bool = True) -> Text:
    """Style plain text. Never interpret markup from article values or error messages.

    Returns:
        The computed value.
    """
    del first
    result = Text()
    lines = text.split("\n")
    # Each page starts outside a diff. Diff markers on the page re-enter it;
    # later pages must keep headings, icons and value styling.
    in_diff = False
    for index, line in enumerate(lines):
        if index:
            result = result.append("\n")
        if not line:
            continue
        if marker := _diff_marker(line):
            in_diff = True
            result = result.append_text(marker)
            continue
        if change := _change_line(line):
            result = result.append_text(change)
            continue
        if in_diff:
            result = result.append_text(Text(line))
            continue
        section = _section_line(line)
        if section is not None:
            styled, enters_diff = section
            in_diff = enters_diff
            result = result.append_text(styled)
            continue
        next_line = lines[index + 1] if index + 1 < len(lines) else ""
        if value := _value_line(line, next_line):
            result = result.append_text(value)
            continue
        metadata = _metadata_line(line, index, kind)
        result = result.append_text(metadata if metadata is not None else Text(line))
    return result


@final
class ReviewDetail(Readout):
    def __init__(self, screen: _ReviewSource, entry: Decision, text: str, kind: str) -> None:
        super().__init__(
            screen.label(entry),
            text,
            outcome=kind,
            diff=entry.selectable or entry.has_diff,
            pictures=screen.review.pictures(entry),
        )
        self.results_screen = screen
        self.entry = entry

    @override
    def format_page(self, text: str) -> Text:
        return review_text(text, self.outcome, first=self.index == 0)
