"""Shared icon and theme resume refresh for screens that can open Settings."""

from typing import TypeVar

from textual.screen import Screen

from PyPoE.tui.apptypes import app_of
from PyPoE.tui.chrome import HeaderLine
from PyPoE.tui.feedback import StatusLine
from PyPoE.tui.icons import icon_style

ScreenResult = TypeVar("ScreenResult")


class AppearanceScreen(Screen[ScreenResult]):
    """Refresh screen chrome and content after a Settings appearance change."""

    header: HeaderLine
    status: StatusLine
    _appearance: tuple[str, str]

    def __init__(self) -> None:
        super().__init__()
        self.header = HeaderLine("", "")
        self.status = StatusLine(id="status", markup=False)
        self._appearance = ("", "")

    def on_mount(self) -> None:
        self._appearance = icon_style(), app_of(self).theme

    def on_screen_resume(self) -> None:
        if not self.is_mounted:
            return
        current = icon_style(), app_of(self).theme
        changed = current != self._appearance
        if changed:
            self._appearance = current
            self.header.refresh_icon()
            self.status = self.status.refresh()
        self.resumed(appearance_changed=changed)

    def resumed(self, *, appearance_changed: bool) -> None:
        """Refresh any screen-specific content once after returning from another screen."""
        del self, appearance_changed
