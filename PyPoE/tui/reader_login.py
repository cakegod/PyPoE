"""Configure and verify a session-only PoE2Wiki reader account."""

from __future__ import annotations

import asyncio
import os
from typing import TYPE_CHECKING

from textual import work
from textual.app import ComposeResult
from textual.screen import ModalScreen
from textual.widgets import Input, Static

from PyPoE.tui.chrome import HeaderLine
from PyPoE.tui.feedback import KeyBar, StatusLine
from PyPoE.tui.session import ReaderLogin
from PyPoE.wiki.poe2.publishing.update_api import WikiAPI

if TYPE_CHECKING:
    from PyPoE.tui.shell import Shell


class ReaderSetup(ModalScreen[bool]):
    app: Shell
    AUTO_FOCUS = "#reader-user"
    BINDINGS = [
        ("escape", "back", "Cancel"),
        ("f2", "create_password", "Create Bot Password"),
        ("f6", "anonymous", "Use anonymous reads"),
    ]
    DEFAULT_CSS = """
    ReaderSetup #info { height: auto; max-height: 4; }
    ReaderSetup #status { height: auto; max-height: 3; }
    """
    help_text = (
        "Press F2 to open Special:BotPasswords on PoE2Wiki. Sign in there and create a Bot Password named Preview. "
        "Grant basic access and high-volume API access if available. No edit rights are needed.\n\n"
        "Enter the full login (Account@Preview) and the generated password here. "
        "Never enter your regular wiki password. Enter verifies the login with PoE2Wiki. "
        "The TUI keeps it only until exit or F6. Publishing uses separate credentials."
    )

    def __init__(self, *, error: str = "") -> None:
        super().__init__()
        self.error = error
        self.busy = False

    def compose(self) -> ComposeResult:
        yield HeaderLine("Reader login", "live")
        yield Static(
            "F2 opens PoE2Wiki Bot Passwords. Choose basic and high-volume access, not edits. "
            "Use the generated password, not your account password.",
            id="info",
        )
        current = self.app.session.reader
        user = current.user if current else os.getenv("PYPOE_READ_USER", "")
        self.user = Input(user, placeholder="Account@Preview", id="reader-user")
        self.user.border_title = "Bot login · Account@Preview"
        yield self.user
        self.password = Input(
            placeholder="Generated Bot Password", password=True, id="reader-password"
        )
        self.password.border_title = "Bot Password · This session only"
        yield self.password
        self.status = StatusLine(id="status", markup=False)
        yield self.status
        self.keys = KeyBar("Enter Verify  F2 Create  F6 Anonymous  Esc Cancel", id="keys")
        yield self.keys

    def on_mount(self) -> None:
        if self.error:
            self.status.show(self.error, "error")
        elif self.saved_password():
            self.status.show("Leave password blank to reuse the configured Bot Password.")
        else:
            self.status.show("Session only · Enter to verify with PoE2Wiki.")

    def saved_password(self) -> str:
        current = self.app.session.reader
        user = self.user.value.strip()
        if current and current.user == user:
            return current.password
        if os.getenv("PYPOE_READ_USER") == user:
            return os.getenv("PYPOE_READ_PASSWORD", "")
        return ""

    def action_create_password(self) -> None:
        if not self.busy and not self.app.session.offline:
            self.app.open_url("https://www.poe2wiki.net/wiki/Special:BotPasswords")

    def action_anonymous(self) -> None:
        if not self.busy:
            self.app.session.reader = None
            self.password.value = ""
            self.dismiss(True)

    def action_back(self) -> None:
        self.workers.cancel_group(self, "verify")
        self.password.value = ""
        self.dismiss(False)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        if self.busy or self.app.session.offline:
            return
        user = self.user.value.strip()
        if user.count("@") != 1 or not all(part.strip() for part in user.split("@")):
            self.status.show("Use the full bot login, e.g. Account@Preview.", "error")
            self.user.focus()
        elif event.input is self.user:
            self.password.focus()
        elif not (password := self.password.value.strip() or self.saved_password()):
            self.status.show("Enter the generated Bot Password. F2 opens setup.", "error")
            self.password.focus()
        else:
            self.busy = True
            self.verify(user, password)

    @staticmethod
    def check(user: str, password: str) -> int:
        api = WikiAPI()
        with api.session:
            api.login_reader(user, password)
            return api.title_limit

    @work(group="verify", exclusive=True, description="Verify PoE2Wiki reader")
    async def verify(self, user: str, password: str) -> None:
        self.user.disabled = self.password.disabled = True
        self.keys.update("Esc Cancel")
        try:
            with self.status.activity("Verifying reader login"):
                limit = await asyncio.to_thread(self.check, user, password)
        except (ValueError, KeyError, OSError):
            self.user.disabled = self.password.disabled = False
            self.status.show(
                "Login failed. Check Account@Bot, the generated password and your connection.",
                "error",
            )
            self.keys.update("Enter Retry  F2 Create  F6 Anonymous  Esc Cancel")
            self.password.focus()
        else:
            self.app.session.reader = ReaderLogin(user, password, limit)
            self.dismiss(True)
        finally:
            self.password.value = ""
            self.busy = False
