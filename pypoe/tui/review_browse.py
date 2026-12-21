"""Filtering, paging and row labels for one review screen."""

from __future__ import annotations

from typing import TYPE_CHECKING

from textual.content import Content

from pypoe.tui.calls import require_scheduled
from pypoe.tui.chrome import NavigationLabel, semantic_color
from pypoe.tui.icons import icon_slot
from pypoe.tui.readout import plain_text
from pypoe.tui.review_host import review_host
from pypoe.tui.review_presentation import (
    SUMMARY_WIDTH,
    count_text,
    is_sequence,
    row_glyph,
)

if TYPE_CHECKING:
    from pypoe.wiki.release.review import Decision


class ReviewBrowseMixin:
    """Cohesive browsing behavior extracted from ReviewScreen."""

    def remember_position(self) -> None:
        owner = review_host(self)
        index = owner.results.highlighted
        if not bool(owner.query_text) and index is not None:
            owner.positions[owner.mode] = owner.entries[owner.start + index]

    def switch(self, mode: str, target: Decision | None = None) -> None:
        owner = review_host(self)
        owner.remember_position()
        owner.mode = mode
        owner.search_index.clear()
        if target is not None:
            owner.positions[mode] = target
        owner.search.value = ""
        owner.search.display = False
        owner.filter(remember=False)
        owner.results = owner.results.focus()

    def display_status(self, entry: Decision) -> str:
        owner = review_host(self)
        if entry.status == "artwork_needed":
            return "Needs art"
        if entry.topic == "artwork" and entry.status == "review":
            art = {"pixel_mismatch": "Art differs", "different": "Check art"}.get(
                entry.reason_code or ""
            )
            if art is not None:
                return art
        if (
            entry.status == "current"
            and entry.path.name == "coverage.jsonl"
            and not owner.publication
        ):
            return "Text OK"
        if entry.topic == "items" and entry.summary.startswith("No matching QuestItems.dat64"):
            return "Quest data"
        return (
            entry.status.replace("_", " ").capitalize()
            if not (owner.artwork and entry.status == "Artwork")
            else "Missing"
        )

    def label(self, entry: Decision) -> str:
        owner = review_host(self)
        return f"{owner.display_status(entry):<10} {entry.title}{owner.artwork_label(entry)}"

    def searchable(self, entry: Decision) -> str:
        owner = review_host(self)
        images = owner.review.images.get(entry.title)
        targets: object = []
        if isinstance(images, dict):
            targets = images.get("targets", images.get("owners", []))
        joined = " ".join(str(term) for term in targets) if is_sequence(targets) else ""
        return f"{owner.label(entry)} {entry.summary} {entry.search} {joined}".casefold()

    def _rows_for_mode(self, *, searching: bool) -> list[Decision]:
        owner = review_host(self)
        review = owner.review
        if owner.outcomes is not None:
            return owner.outcomes.copy()
        if owner.mode == "changes":
            return [*owner.art_changes, *owner.remaining, *(review.matched if searching else ())]
        rows = (owner.art_changes if owner.mode == "images" else owner.problems).copy()
        if owner.mode not in {"images", "warnings"}:
            rows.extend((*owner.remaining, *review.references, *review.matched))
        if bool(order := owner.art_order):
            rows.sort(key=lambda row: order.get(row, len(order)))
        return rows

    def filter(self, *, remember: bool = True) -> None:
        owner = review_host(self)
        if remember:
            owner.remember_position()
        owner.query_text = owner.search.value
        position = 0
        if bool(terms := owner.query_text.casefold().split()):
            if not bool(owner.search_index):
                rows = self._rows_for_mode(searching=True)
                owner.search_index = [(entry, owner.searchable(entry)) for entry in rows]
            index = owner.search_index
            for term in terms:
                index = [row for row in index if term in row[1]]
            owner.entries = [entry for entry, _ in index]
        else:
            owner.entries = self._rows_for_mode(searching=False)
            if (bool(previous := owner.positions.get(owner.mode))) and previous in owner.entries:
                position = owner.entries.index(previous)
        owner.total = len(owner.search_index if bool(terms) else owner.entries)
        if owner.selectable:
            owner.bulk_rows = {r for r in owner.entries if r.selectable and not owner.duplicate(r)}
        owner.start = position - position % owner.SIZE
        owner.action_page(0, index=position % owner.SIZE)

    def action_page(self, delta: int, *, index: int = 0) -> None:
        owner = review_host(self)
        if bool(delta) and not owner.results.has_focus:
            return
        start = owner.start + owner.SIZE * delta
        if start < 0 or (bool(start) and start >= len(owner.entries)):
            return
        owner.start = start
        visible = owner.entries[start : start + owner.SIZE]
        options: list[NavigationLabel] = []
        for row in visible:
            status = owner.display_status(row)
            mark = (
                owner.results.checkbox(marked=(row in owner.chosen if row.selectable else None))
                if owner.selectable
                else Content("")
            )
            glyph = row_glyph(status)
            color = semantic_color(glyph)
            options.append(
                NavigationLabel(
                    Content.assemble(
                        mark,
                        (icon_slot(glyph), f"not bold {color}"),
                        (f" {plain_text(status):<10}", color),
                    ),
                    Content.assemble(
                        plain_text(row.title) + owner.artwork_label(row),
                        (
                            " · "
                            + plain_text(row.summary[:SUMMARY_WIDTH])
                            + ("…" if len(row.summary) > SUMMARY_WIDTH else "")
                            if bool(row.summary)
                            else "",
                            semantic_color("secondary"),
                        ),
                    ),
                )
            )
        owner.results = owner.results.set_options(options)
        owner.results.highlighted = index if bool(visible) else None
        require_scheduled(
            owner.results.call_after_refresh(owner.results.scroll_to_highlight), "refresh callback"
        )
        hidden = len(owner.chosen.difference(owner.entries)) if bool(owner.chosen) else 0
        noun = {"warnings": "warning", "all": owner.noun, "changes": "change", "images": "image"}[
            owner.mode
        ]
        title = count_text(owner.total, noun)
        if len(visible) < len(owner.entries):
            page = f"{start + 1:,}-{start + len(visible):,} of {len(owner.entries):,}"
            title = (
                f"{page} matches · {title}"
                if owner.total != len(owner.entries)
                else f"{page} {noun}s"
            )
        elif owner.total != len(owner.entries):
            title = f"{len(owner.entries):,} of {title}"
        if owner.selectable:
            title += f" · {len(owner.chosen):,} marked"
        owner.results.border_title = title
        owner.results.display = bool(visible or owner.search.value)
        owner.results.can_focus = bool(visible)
        owner.refresh_actions(hidden)

    def highlighted_entry(self) -> Decision | None:
        owner = review_host(self)
        index = owner.results.highlighted
        if index is not None and owner.start + index < len(owner.entries):
            return owner.entries[owner.start + index]
        return None

    def highlighted_change(self) -> Decision | None:
        owner = review_host(self)
        row = owner.highlighted_entry()
        return row if (bool(row) and row.selectable) else None
