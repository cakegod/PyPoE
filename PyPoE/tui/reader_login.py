"""Configure and verify a PoE2Wiki reader account."""

from __future__ import annotations

import asyncio
import os
from typing import TYPE_CHECKING

from textual import work
from textual.app import ComposeResult
from textual.screen import ModalScreen
from textual.widgets import Input, Static

from PyPoE.support.bot_login import BotLogin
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
        ("f5", "reuse", "Use saved login"),
        ("f7", "save", "Verify and save login"),
        ("f8", "forget", "Forget saved login"),
        ("f6", "anonymous", "Use anonymous reads"),
    ]
    SHORTCUTS = "Enter Verify  F7 Save  F5 Reuse  F8 Forget  F2 Create  F6 Anonymous  Esc Cancel"
    DEFAULT_CSS = """
    ReaderSetup #info { height: auto; max-height: 4; }
    ReaderSetup #status { height: auto; max-height: 3; }
    """
    help_text = (
        "Press F2 to open Special:BotPasswords on PoE2Wiki. Sign in there and create a Bot Password named Preview. "
        "Grant basic access and high-volume API access if available. No edit rights are needed.\n\n"
        "Enter the full login (Account@Preview) and the generated password here. "
        "Never enter your regular wiki password. Enter verifies the login with PoE2Wiki. "
        "F7 verifies and saves the login in your OS keyring. F5 signs in with it. "
        "F6 switches to anonymous reads without deleting it. F8 deletes it and signs out. "
        "To publish with this login, also grant edit rights and creation rights for new pages. A configured PYPOE_BOT login takes precedence."
    )

    def __init__(self, *, error: str = "") -> None:
        super().__init__()
        self.error = error
        self.busy = False
        self.writing = False

    def compose(self) -> ComposeResult:
        yield HeaderLine("Bot login", "live")
        yield Static(
            "F2 opens Bot Passwords. For comparisons use basic access. To publish, grant edit rights. "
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
        self.password.border_title = "Bot Password · F7 saves locally"
        yield self.password
        self.status = StatusLine(id="status", markup=False)
        yield self.status
        self.keys = KeyBar(self.SHORTCUTS, id="keys")
        yield self.keys

    def on_mount(self) -> None:
        if self.error:
            self.status.show(self.error, "error")
        elif self.saved_password():
            self.status.show("Leave password blank to reuse the configured Bot Password.")
        else:
            self.status.show("Enter: session only · F7: save in OS keyring.")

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
        if self.writing:
            return
        self.workers.cancel_group(self, "verify")
        self.password.value = ""
        self.dismiss(False)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        self.submit(event.input is self.user, save=False)

    def action_save(self) -> None:
        self.submit(False, save=True)

    def action_reuse(self) -> None:
        if not self.busy and not self.app.session.offline:
            self.busy = True
            self.verify()

    def action_forget(self) -> None:
        if not self.busy:
            self.busy = True
            self.forget()

    @work(description="Forget saved reader login")
    async def forget(self) -> None:
        self.writing = True
        self.keys.update("Deleting saved reader login…")
        try:
            await asyncio.to_thread(BotLogin.READER.forget)
        except ValueError as exc:
            self.status.show(str(exc), "error")
        else:
            self.app.session.reader = None
            self.password.value = ""
            self.dismiss(True)
        finally:
            self.writing = self.busy = False
            self.keys.update(self.SHORTCUTS)

    def submit(self, focus_password: bool, *, save: bool) -> None:
        if self.busy or self.app.session.offline:
            return
        user = self.user.value.strip()
        if user.count("@") != 1 or not all(part.strip() for part in user.split("@")):
            self.status.show("Use the full bot login, e.g. Account@Preview.", "error")
            self.user.focus()
        elif focus_password:
            self.password.focus()
        elif not (password := self.password.value.strip() or self.saved_password()):
            self.status.show("Enter the generated Bot Password. F2 opens setup.", "error")
            self.password.focus()
        else:
            self.busy = True
            self.verify((user, password), save=save)

    @staticmethod
    def check(user: str, password: str) -> ReaderLogin:
        api = WikiAPI()
        with api.session:
            rights = api.login_reader(user, password)
            return ReaderLogin(user, password, api.title_limit, rights)

    @work(group="verify", exclusive=True, description="Verify PoE2Wiki reader")
    async def verify(self, login: tuple[str, str] | None = None, *, save: bool = False) -> None:
        self.user.disabled = self.password.disabled = True
        self.keys.update("Esc Cancel")
        try:
            if login is None:
                with self.status.activity("Reading OS keyring"):
                    login = await asyncio.to_thread(BotLogin.READER.load)
                if not login:
                    self.status.show("No saved reader login. Use F7 to save one.", "error")
                    return
                self.user.value = login[0]
            try:
                with self.status.activity("Verifying reader login"):
                    verified = await asyncio.to_thread(self.check, *login)
            except (ValueError, KeyError, OSError):
                self.status.show(
                    "Login failed. Check Account@Bot, the generated password and your connection.",
                    "error",
                )
                return
            if save:
                self.writing = True
                self.keys.update("Saving reader login…")
                await asyncio.to_thread(BotLogin.READER.save, *login)
            self.app.session.reader = verified
            self.dismiss(True)
        except ValueError as exc:
            self.status.show(str(exc), "error")
        finally:
            self.user.disabled = self.password.disabled = False
            self.password.value = ""
            self.keys.update(self.SHORTCUTS)
            self.password.focus()
            self.writing = self.busy = False
