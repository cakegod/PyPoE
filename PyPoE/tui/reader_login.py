"""Configure and verify a PoE2Wiki reader account."""

from __future__ import annotations

import asyncio
import os
from typing import TYPE_CHECKING

from textual import work
from textual.app import ComposeResult
from textual.screen import ModalScreen
from textual.widgets import Input
from textual.widgets.option_list import Option

from PyPoE.support.bot_login import BotLogin
from PyPoE.tui.app import Matches
from PyPoE.tui.chrome import HeaderLine
from PyPoE.tui.feedback import KeyBar, StatusLine
from PyPoE.tui.session import ReaderLogin
from PyPoE.wiki.poe2.publishing.update_api import WikiAPI

if TYPE_CHECKING:
    from PyPoE.tui.shell import Shell


class ReaderSetup(ModalScreen[bool]):
    app: Shell
    AUTO_FOCUS = "#reader-user"
    BINDINGS = [("escape", "back", "Cancel")]
    SHORTCUTS = "Tab Next  ↑↓ Move  Enter Choose  Esc Cancel"
    DEFAULT_CSS = """
    ReaderSetup HeaderLine { margin: 0; }
    ReaderSetup #status { height: auto; max-height: 2; }
    """
    help_text = (
        "Choose Create Bot Password to open Special:BotPasswords. For comparisons use basic access "
        "and high-volume API access if available. To publish, also grant edit rights and creation rights for new pages. "
        "A configured PYPOE_BOT login takes precedence for publishing.\n\n"
        "Use the generated password, never your regular wiki password. Enter verifies the login for this session. "
        "Choose Sign in and save to keep it in your OS keyring. Signing out leaves the saved login intact."
    )

    def __init__(self, *, error: str = "") -> None:
        super().__init__()
        self.error = error
        self.busy = False
        self.writing = False

    def compose(self) -> ComposeResult:
        yield HeaderLine("Bot login", "live")
        current = self.app.session.reader
        user = current.user if current else os.getenv("PYPOE_READ_USER", "")
        self.user = Input(user, placeholder="Account@Preview", id="reader-user")
        self.user.border_title = "Bot login · Account@Preview"
        yield self.user
        self.password = Input(
            placeholder="Generated Bot Password", password=True, id="reader-password"
        )
        self.password.border_title = "Bot Password · not your account password"
        yield self.password
        self.actions = Matches(
            Option("Sign in for this session", id="session"),
            Option("Sign in and save in OS keyring", id="save"),
            Option("Use saved login", id="reuse"),
            Option("Create Bot Password in browser…", id="create"),
            Option("Sign out · read anonymously", id="anonymous"),
            Option("Delete saved login and sign out", id="forget"),
            id="actions",
            markup=False,
        )
        yield self.actions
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
            self.status.show("Publishing requires edit rights.")

    def on_option_list_option_selected(self, event: Matches.OptionSelected) -> None:
        if self.busy or event.option is not self.actions.highlighted_option:
            return
        if event.option_id in {"session", "save"}:
            self.submit(False, save=event.option_id == "save")
        elif event.option_id == "reuse":
            self.action_reuse()
        elif event.option_id == "create":
            self.action_create_password()
        elif event.option_id == "anonymous":
            self.action_anonymous()
        elif event.option_id == "forget":
            self.action_forget()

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
            self.status.show("Enter the generated Bot Password.", "error")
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
                    self.status.show("No saved login. Choose Sign in and save.", "error")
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
