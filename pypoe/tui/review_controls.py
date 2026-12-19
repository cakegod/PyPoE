"""Action-row and key-bar construction for one review screen."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from pypoe.tui.controls import Matches, command_option
from pypoe.tui.review_presentation import count_text, publish_label
from pypoe.wiki.release.shared_icons import shared_icons

if TYPE_CHECKING:
    from textual.widgets.option_list import Option

    from pypoe.tui.review_host import ReviewHost


class ReviewControlsMixin:
    """Cohesive control-bar behavior extracted from ReviewScreen."""

    def add_done_actions(self, actions: list[Option | None]) -> None:
        owner = cast("ReviewHost", cast("object", self))
        actions.append(
            command_option("back", "Back to review" if owner.outcomes is not None else "Done")
        )
        if owner.can_verify:
            actions.append(command_option("verify", "Verify saved changes…"))

    def add_chosen_actions(self, actions: list[Option | None], hidden: int) -> None:
        owner = cast("ReviewHost", cast("object", self))
        if hidden:
            actions.append(command_option("show", f"Show {count_text(hidden, 'hidden mark')}"))
            return
        if not owner.chosen:
            return
        label = count_text(len(owner.chosen), owner.noun)
        if owner.can_publish:
            if groups := shared_icons(owner.chosen):
                label = (
                    "Choose shared icon name"
                    if len(groups) == 1
                    else f"Name {len(groups)} shared icons"
                )
                actions.append(command_option("publish", label + "…"))
            else:
                actions.append(command_option("publish", publish_label(owner.chosen) + "…"))
        elif owner.can_resume:
            actions.append(command_option("resume", f"Compare {label} online…"))
        actions.append(command_option("save", "Save review"))

    def add_filter_actions(self, actions: list[Option | None]) -> None:
        owner = cast("ReviewHost", cast("object", self))
        if owner.selectable:
            capacity = 1 if owner.app.session.offline else 2
            actions.extend([None] * (capacity - len(actions)))
        if owner.art_changes and not owner.artwork and owner.mode == owner.initial_mode:
            actions.append(command_option("images", f"Artwork ({len(owner.art_changes):,})"))
        if owner.remaining and owner.mode == owner.initial_mode:
            if owner.problems:
                actions.append(command_option("warnings", f"Warnings ({len(owner.problems):,})"))
            if owner.mode != "all" and (
                owner.problems or owner.review.references or owner.review.matched
            ):
                actions.append(command_option("all", f"All {owner.noun}s"))

    def add_bulk_actions(self, actions: list[Option | None]) -> None:
        owner = cast("ReviewHost", cast("object", self))
        if not owner.selectable:
            return
        rows = owner.bulk_rows()
        verb = "Unmark" if rows <= owner.chosen else "Mark"
        duplicates = owner.artwork and any(count > 1 for count in owner.duplicates.values())
        if bulk := owner.results.bulk_action(verb, len(rows), skip_duplicates=duplicates):
            actions.append(bulk)
        if owner.legacy_artwork and not owner.app.session.offline:
            if owner.chosen or owner.highlighted_change():
                scope = "all marks" if owner.chosen else "highlighted change"
                actions.append(
                    command_option("artwork", f"{owner.app.session.artwork_action} · {scope}")
                )
            else:
                actions.append(None)

    def refresh_actions(self, hidden: int) -> None:
        owner = cast("ReviewHost", cast("object", self))
        actions: list[Option | None] = []
        if owner.publication or (not owner.remaining and not owner.problems):
            owner.add_done_actions(actions)
        else:
            owner.add_chosen_actions(actions, hidden)
            owner.add_filter_actions(actions)
            owner.add_bulk_actions(actions)
        actions.append(command_option("files", "View reports"))
        owner.bundle_policy = owner.app.session.artwork_download
        owner.batch_actions.offer(actions)
        owner.update_keys()

    def on_descendant_focus(self) -> None:
        owner = cast("ReviewHost", cast("object", self))
        owner.update_keys()

    def legacy_artwork_active(self) -> bool:
        owner = cast("ReviewHost", cast("object", self))
        return bool(
            owner.selectable and not owner.chosen and owner.legacy_artwork and owner.mode == "all"
        )

    def on_option_list_option_highlighted(self, event: Matches.OptionHighlighted) -> None:
        owner = cast("ReviewHost", cast("object", self))
        if event.option_list is not owner.results:
            owner.update_keys()
            return
        if (
            not owner.legacy_artwork_active()
            or owner.publication
            or owner.app.session.offline
            or not owner.remaining
        ):
            owner.update_keys()
            return
        if any(o.id == "artwork" for o in owner.batch_actions.options) != bool(
            owner.highlighted_change()
        ):
            owner.refresh_actions(0)
        owner.update_keys()

    def update_keys(self) -> None:
        owner = cast("ReviewHost", cast("object", self))
        change = owner.highlighted_change()
        row = owner.highlighted_entry()
        mark = ""
        if owner.selectable and change:
            mark = "Unmark" if change in owner.chosen else "Mark"
        detail = "Details"
        if change:
            detail = "Review" if change.uploads else "View diff"
        elif row and owner.review.pictures(row):
            detail = "Preview artwork"
        elif row and row.status in {"conflict", "review"} and not owner.publication:
            detail = "How to resolve"
        owner.results.show_controls(
            owner.batch_actions,
            detail=detail,
            mark=mark,
            paged=len(owner.entries) > owner.SIZE,
        )

    def action_artwork(self) -> None:
        owner = cast("ReviewHost", cast("object", self))
        if owner.selectable and not owner.app.write_task:
            # Filters change the visible rows, not the scope of a marked artwork check.
            decisions = [row for row in owner.remaining if row in owner.chosen]
            if not owner.chosen and (row := owner.highlighted_change()):
                decisions.append(row)
            build = owner.review.report.get("build")
            if decisions and isinstance(build, str):
                owner.app.check_artwork(decisions, build)
