"""Typed view of the terminal application shared by its screens."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, cast

if TYPE_CHECKING:
    import asyncio
    from collections.abc import Awaitable
    from typing import TypeAlias

    from textual.app import App
    from textual.await_complete import AwaitComplete
    from textual.dom import DOMNode
    from textual.geometry import Size
    from textual.screen import Screen
    from textual.theme import Theme
    from textual.widget import Widget
    from textual.widgets import Input
    from textual_image.widget import AutoImage, SixelImage, TGPImage

    from pypoe.tui.comparison_cache import ComparisonCache
    from pypoe.tui.gem_reader import GemReader
    from pypoe.tui.runner import Result, Runner
    from pypoe.tui.session import Session
    from pypoe.tui.wiki_card import GemRenderer


# Textual callbacks pass positional flags; keep the boolean type for type checkers.
CallbackFlag: TypeAlias = bool


class TuiApp(Protocol):
    """The terminal application members that screens and widgets use."""

    session: Session
    comparisons: ComparisonCache
    write_task: asyncio.Task[None] | None
    gems: GemReader | None
    runner: Runner
    renderer: GemRenderer
    restoring_reader: bool
    cell_pixels: int
    cell_height: int
    sixel_height: int
    image_widget: type[AutoImage | SixelImage | TGPImage] | None
    wiki_cards: dict[str, bytes]
    minimum_size: Size
    size: Size
    clipboard: str
    current_theme: Theme
    theme: str
    search: Input
    screen: object

    def push_screen(self, *args: object, **kwargs: object) -> AwaitComplete: ...

    def switch_screen(self, *args: object, **kwargs: object) -> AwaitComplete: ...

    def run_action(self, *args: object, **kwargs: object) -> Awaitable[bool]: ...

    def notify(self, *args: object, **kwargs: object) -> None: ...

    def action_context_help(self) -> None: ...

    def confirm_browser(self, url: str) -> None: ...

    def start_save(self, *args: object) -> None: ...

    def managed(self, menu: object = None) -> None: ...

    def recheck(self, *args: object) -> None: ...

    def confirm_changes(self, *args: object) -> None: ...

    def show_saved(self, *args: object) -> None: ...

    def check_artwork(self, *args: object) -> None: ...

    def update_home(self, notice: str = "") -> None: ...

    def publish_reviewed(self, *args: object) -> Awaitable[Result]: ...

    def run_wiki_task(self, argv: tuple[str, ...]) -> Awaitable[Result]: ...


def app_of(node: Widget | Screen[object] | App[object] | App[None]) -> TuiApp:
    """Return the active terminal application from the typed view.

    Returns:
        The active terminal application.
    """
    return cast(
        "TuiApp", cast("object", node.app)
    )  # cast: Textual exposes the mounted Shell as an unparameterized App.


def app_node(node: Widget | Screen[object] | App[object] | App[None]) -> DOMNode:
    """Return the active application node for reactive watches.

    Returns:
        The active application node.
    """
    return cast("DOMNode", node.app)
