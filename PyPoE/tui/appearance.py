"""Shared icon and theme resume refresh for screens that can open Settings."""

from typing import TypeVar

from textual.screen import Screen

from PyPoE.tui.chrome import HeaderLine
from PyPoE.tui.feedback import StatusLine
from PyPoE.tui.icons import icon_style

ScreenResult = TypeVar("ScreenResult")


class AppearanceScreen(Screen[ScreenResult]):
    """Refresh screen chrome and content after a Settings appearance change."""

    icons: str
    theme: str
    header: HeaderLine
    status: StatusLine

    def remember_appearance(self) -> None:
        self.icons = icon_style()
        self.theme = self.app.theme

    def appearance_changed(self) -> bool:
        if self.icons == icon_style() and self.theme == self.app.theme:
            return False
        self.remember_appearance()
        return True

    def refresh_chrome(self) -> None:
        self.header.refresh_icon()
        self.status.refresh()

    def refresh_appearance(self) -> None:
        """Rebuild content that depends on icons or theme."""

    def refresh_appearance_if_changed(self) -> bool:
        if not self.is_mounted or not self.appearance_changed():
            return False
        self.refresh_chrome()
        self.refresh_appearance()
        return True

    def on_screen_resume(self) -> None:
        self.refresh_appearance_if_changed()
