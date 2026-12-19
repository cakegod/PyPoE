"""A single visual language for article, file and publication decisions."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, final

from rich.text import Text
from typing_extensions import override

from PyPoE.tui.chrome import semantic_color
from PyPoE.tui.icons import icon_slot
from PyPoE.tui.readout import Readout

if TYPE_CHECKING:
    from pathlib import Path
    from typing import Protocol

    from PyPoE.wiki.release.review import Decision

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
    for i, line in enumerate(lines):
        if i:
            result = result.append("\n")
        if not line:
            continue
        if line.startswith(("--- ", "+++ ", "@@ ")):
            in_diff = True
            result = result.append(line, semantic_color("secondary"))
        elif line.startswith(("+", "-")):
            result = result.append(line, semantic_color("success" if line[0] == "+" else "error"))
        elif in_diff:
            result = result.append(line)
        elif heading := _SECTIONS.get(line):
            result = result.append(
                icon_slot(heading) + " " + line, f"bold {semantic_color('active')}"
            )
            in_diff = heading == "edit"
        elif match := re.match(r"^  (Confirmed|Wiki|Proposed|Client)  +(.+)$", line):
            icon, tint = _VALUES[match[1]]
            result = result.append(
                f"   {icon_slot(icon)} {match[1]:<11}", f"bold {semantic_color(tint)}"
            )
            result = result.append(
                match[2], semantic_color("secondary") if match[2].startswith("(") else ""
            )
        elif i + 1 < len(lines) and lines[i + 1].startswith(("  Confirmed ", "  Wiki ")):
            result = result.append(
                icon_slot("compare") + " " + line, f"bold {semantic_color('changed')}"
            )
        elif match := _SOURCE.fullmatch(line):
            label, _, value = match.groups()
            label = {"Game id": "Game ID", "Class id": "Class ID"}.get(label, label)
            result = result.append(f"   {label:<20}", semantic_color("secondary"))
            result = result.append(value)
        elif i == 0:
            result = result.append(icon_slot(kind) + " " + line, f"bold {semantic_color(kind)}")
        elif line.startswith("File:"):
            result = result.append(
                icon_slot("artwork") + " " + line, f"bold {semantic_color('active')}"
            )
        else:
            result = result.append(line)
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
