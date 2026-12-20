"""Typed interface of the review screen used by its behavior mixins."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, cast, runtime_checkable

if TYPE_CHECKING:
    from collections import Counter
    from collections.abc import Callable, Coroutine

    from textual.screen import Screen
    from textual.widgets import Input

    from pypoe.tui.apptypes import TuiApp
    from pypoe.tui.chrome import HeaderLine
    from pypoe.tui.controls import MarkableMatches, ReviewActions
    from pypoe.tui.feedback import KeyBar, RowActions, StatusLine
    from pypoe.tui.review_selection import SelectionReader
    from pypoe.wiki.contract import ReleasePreview
    from pypoe.wiki.release.review import Decision, Review, SavedSelection


@runtime_checkable
class ReviewHost(Protocol):
    """Review screen state and methods shared by extracted behavior mixins."""

    app: TuiApp
    review: Review
    results: MarkableMatches
    batch_actions: ReviewActions
    status: StatusLine
    search: Input
    keys: KeyBar
    row_actions: RowActions
    chosen: set[Decision]
    original_marks: frozenset[Decision]
    saved: SavedSelection | None
    remaining: list[Decision]
    problems: list[Decision]
    art_changes: list[Decision]
    shared: dict[str, tuple[str, ...]]
    duplicates: Counter[str]
    art_counts: Counter[str]
    art_order: dict[Decision, int]
    positions: dict[str, Decision]
    entries: list[Decision]
    uncertain: set[tuple[str, str]]
    outcomes: list[Decision] | None
    preview: ReleasePreview | None
    cached_age: int | None
    artwork: bool
    publication: bool
    history: bool
    legacy_artwork: bool
    selectable: bool
    verifying: bool
    refreshing: bool
    return_to_articles: bool
    bundle_policy: bool
    exit_code: int
    error: str
    run_mode: object
    mode: str
    initial_mode: str
    noun: str
    query_text: str
    total: int
    start: int
    header: HeaderLine
    reader: SelectionReader | None
    SIZE: int

    action_browse: Callable[[], None]
    action_back: Callable[[], None]
    action_files: Callable[[], None]
    action_page: Callable[..., None]
    bulk_rows: Callable[[], set[Decision]]
    duplicate: Callable[[Decision], bool]
    redraw_selection: Callable[[], None]
    reveal_hidden: Callable[[], bool]
    remember_position: Callable[[], None]
    switch: Callable[..., None]
    display_status: Callable[[Decision], str]
    label: Callable[[Decision], str]
    searchable: Callable[[Decision], str]
    filter: Callable[..., None]
    highlighted_entry: Callable[[], Decision | None]
    highlighted_change: Callable[[], Decision | None]
    artwork_label: Callable[[Decision], str]
    refresh_actions: Callable[[int], None]
    update_keys: Callable[[], None]
    legacy_artwork_active: Callable[[], bool]
    add_done_actions: Callable[..., None]
    add_chosen_actions: Callable[..., None]
    add_filter_actions: Callable[..., None]
    add_bulk_actions: Callable[..., None]
    publication_status: Callable[[], tuple[str, str]]
    comparison_incomplete: Callable[[], bool]
    conflict_status: Callable[[], tuple[str, str]]
    current_status: Callable[[], tuple[str, str]]
    save_selection: Callable[[], Coroutine[object, object, None]]
    compare_again: Callable[[ReleasePreview], Coroutine[object, object, None]]
    verify: Callable[..., Coroutine[object, object, None]]

    @property
    def unsaved_marks(self) -> str: ...

    @property
    def can_publish(self) -> bool: ...

    @property
    def can_resume(self) -> bool: ...

    @property
    def can_verify(self) -> bool: ...


def screen_host(host: ReviewHost) -> Screen[None]:
    """Return the review screen as a Textual screen for modal callbacks.

    Returns:
        The review screen.
    """
    return cast("Screen[None]", cast("object", host))  # cast: only ReviewScreen hosts these mixins.


def review_host(widget: object) -> ReviewHost:
    # Textual installs the behavior mixins on ReviewScreen; check the shared contract.
    if not isinstance(widget, ReviewHost):
        raise TypeError("Expected a review host.")
    return widget
