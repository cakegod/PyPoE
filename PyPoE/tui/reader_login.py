"""Configure and verify a PoE2Wiki reader account."""

from __future__ import annotations

import asyncio
import os
from typing import TYPE_CHECKING

from textual import events, work
from textual.app import ComposeResult
from textual.screen import ModalScreen
from textual.widgets import Input
from textual.widgets.option_list import Option

from PyPoE.support.bot_login import BotLogin
from PyPoE.tui.app import plain_text
from PyPoE.tui.chrome import CommandLabel, HeaderLine, navigation_label
from PyPoE.tui.controls import Confirm, Matches
from PyPoE.tui.feedback import KeyBar, RowActions, StatusLine
from PyPoE.tui.session import ReaderLogin

if TYPE_CHECKING:
    from PyPoE.tui.shell import Shell


class ReaderSetup(ModalScreen[bool]):
    app: Shell
    AUTO_FOCUS = "#actions"
    BINDINGS = [("escape", "back", "Cancel"), ("f1", "help", "Help")]
    ACCOUNT_KEYS = "↑↓ Move  Esc Back  F1 Help"
    SHORTCUTS = "↑↓ Move  Tab Next  Esc Cancel  F1 Help"
    DEFAULT_CSS = """
    ReaderSetup HeaderLine { margin: 0; }
    ReaderSetup #status { height: auto; max-height: 2; }
    """
    help_text = (
        "Choose Create Bot Password to open Special:BotPasswords. For comparisons use basic access "
        "and high-volume API access if available. To publish, also grant edit rights and creation rights for new pages. "
        "Comparisons and edits use this same verified account.\n\n"
        "Use the generated password, never your regular wiki password. Review the account before signing in. "
        "Remember login saves it in your OS keyring and signs in on future online launches. Signing out lasts for this session."
    )

    def __init__(self, *, error: str = "") -> None:
        super().__init__()
        self.error = error
        self.busy = False
        self.writing = False

    def action_help(self) -> None:
        if not self.busy:
            self.app.action_context_help()

    def compose(self) -> ComposeResult:
        yield HeaderLine("Wiki account", "reader")
        current = self.app.session.reader
        user = current.user if current else ""
        self.user = Input(user, placeholder="Account@Preview", id="reader-user")
        self.user.border_title = "Bot username · Account@Bot"
        yield self.user
        self.password = Input(
            placeholder="Generated Bot Password", password=True, id="reader-password"
        )
        self.password.border_title = "Bot Password · not your account password"
        yield self.password
        self.actions = Matches(id="actions", classes="inline-actions", markup=False)
        self.actions.border_title = "Actions"
        yield self.actions
        self.status = StatusLine(id="status", markup=False)
        yield self.status
        self.row_actions = RowActions(id="row-actions")
        yield self.row_actions
        self.keys = KeyBar(self.SHORTCUTS, id="keys")
        yield self.keys

    async def on_mount(self) -> None:
        self.remember = False
        self.saved_user = ""
        self.user.display = self.password.display = False
        if self.app.restoring_reader:
            self.busy = True
            self.actions.display = False
            self.keys.update("Esc Back")
            self.status.show("Restoring saved Wiki account…", "working")
            self.watch(self.app, "restoring_reader", self.restore_finished, init=False)
            return
        await self.load_account()

    async def restore_finished(self, pending: bool) -> None:
        if not pending and self.is_active:
            self.busy = False
            self.actions.display = True
            await self.load_account()

    async def load_account(self) -> None:
        if not self.app.session.reader:
            try:
                with self.status.activity("Checking OS keyring"):
                    pair = await asyncio.to_thread(BotLogin.READER.load)
                    self.saved_user = pair[0] if pair else ""
            except ValueError:
                # Session sign-in also works without a native keyring.
                pass
        self.show_account()
        if self.error:
            self.status.show(self.error, "error")

    def show_account(self) -> None:
        self.user.display = self.password.display = False
        current = self.app.session.reader
        if current:
            rights = ["Read"]
            if "edit" in current.rights:
                rights.append("Edit")
            if "createpage" in current.rights:
                rights.append("Create pages")
            self.status.show(plain_text(f"{current.user} · {' · '.join(rights)}"))
            options = [
                Option(CommandLabel("back", "Done"), id="back"),
                Option(CommandLabel("switch", "Switch account…"), id="switch"),
                Option(CommandLabel("back", "Sign out"), id="anonymous"),
            ]
        elif self.saved_user:
            self.status.show(plain_text(f"Saved account: {self.saved_user}"))
            options = [
                Option(CommandLabel("live", "Sign in…"), id="reuse"),
                Option(CommandLabel("switch", "Use another account…"), id="switch"),
            ]
        else:
            self.show_form()
            return
        options.append(Option(CommandLabel("settings", "Manage saved login…"), id="manage"))
        self.actions.set_options(options)
        self.actions.highlighted = 0
        self.actions.focus()
        self.keys.update(self.ACCOUNT_KEYS)
        self.update_keys()

    def show_form(self) -> None:
        self.user.display = self.password.display = True
        self.status.show("Use a generated Bot Password. Editing requires edit rights.")
        options = [
            Option(CommandLabel("live", "Sign in…"), id="session"),
            Option(self.remember_label(), id="remember"),
        ]
        for role in ("BOT", "READ"):
            if user := os.getenv(f"PYPOE_{role}_USER"):
                if os.getenv(f"PYPOE_{role}_PASSWORD"):
                    options.append(
                        Option(
                            CommandLabel("reader", plain_text(f"Use {user} · PYPOE_{role}…")),
                            id=role,
                        )
                    )
        options.extend(
            [
                Option(CommandLabel("external", "Create Bot Password in browser…"), id="create"),
                Option(CommandLabel("back", "Cancel"), id="back"),
            ]
        )
        self.actions.set_options(options)
        self.actions.highlighted = 0
        self.user.focus()
        self.keys.update(self.SHORTCUTS)
        self.update_keys()

    def on_descendant_focus(self) -> None:
        self.update_keys()

    def on_option_list_option_highlighted(self) -> None:
        self.update_keys()

    def update_keys(self) -> None:
        if self.busy:
            self.row_actions.update("")
            return
        if not self.user.display:
            self.row_actions.update("Enter Choose")
            return
        option = self.actions.highlighted_option
        if self.user.has_focus:
            hint = "Enter Password"
        elif self.password.has_focus:
            hint = "Enter Review"
        elif option and option.id == "remember":
            hint = "Enter Toggle  Space Toggle"
        else:
            hint = "Enter Choose"
        self.row_actions.update(hint)

    def restore_keys(self) -> None:
        self.keys.update(self.SHORTCUTS if self.password.display else self.ACCOUNT_KEYS)
        self.update_keys()

    def remember_label(self):
        return navigation_label(
            "on" if self.remember else "off",
            "Remember login in OS keyring",
            "  On" if self.remember else "  Off",
        )

    def toggle_remember(self) -> None:
        self.remember = not self.remember
        self.actions.replace_option_prompt("remember", self.remember_label())

    def on_key(self, event: events.Key) -> None:
        if self.busy or not self.user.display:
            return
        if event.key == "down" and (self.user.has_focus or self.password.has_focus):
            (self.password if self.user.has_focus else self.actions).focus()
        elif event.key == "up" and self.password.has_focus:
            self.user.focus()
        elif event.key == "up" and self.actions.has_focus and self.actions.highlighted == 0:
            self.password.focus()
        elif (
            event.key == "space"
            and self.actions.has_focus
            and self.actions.highlighted_option
            and self.actions.highlighted_option.id == "remember"
        ):
            self.toggle_remember()
        else:
            return
        event.stop()

    def on_option_list_option_selected(self, event: Matches.OptionSelected) -> None:
        if self.busy or not self.is_active or event.option is not self.actions.highlighted_option:
            return
        if event.option_id == "session":
            self.submit(False, save=self.remember)
        elif event.option_id in {"BOT", "READ"}:
            role = event.option_id
            user = os.getenv(f"PYPOE_{role}_USER")
            password = os.getenv(f"PYPOE_{role}_PASSWORD")
            if user and password:
                self.confirm_login(user, password)
            else:
                self.status.show("Environment login no longer available.", "error")
        elif event.option_id == "remember":
            self.toggle_remember()
        elif event.option_id == "switch":
            self.show_form()
        elif event.option_id == "reuse":
            self.action_reuse()
        elif event.option_id == "create":
            self.action_create_password()
        elif event.option_id == "anonymous":
            self.action_anonymous()
        elif event.option_id == "manage":
            self.check_saved()
        else:
            self.action_back()

    @work(exclusive=True, group="verify")
    async def check_saved(self) -> None:
        self.busy = True
        try:
            pair = await asyncio.to_thread(BotLogin.READER.load)
            if not pair:
                self.status.show("No login saved in the OS keyring.")
                return

            def answer(confirmed: bool | None) -> None:
                if confirmed and self.is_active and not self.busy:
                    self.writing = self.busy = True
                    self.run_worker(self.forget(pair), description="Forget saved reader login")

            self.app.push_screen(
                Confirm(
                    "Delete saved login?",
                    plain_text(f"Remove {pair[0]} from the OS keyring and sign out?"),
                    "Delete saved login and sign out",
                    kind="delete",
                ),
                answer,
            )
        except ValueError as exc:
            self.status.show(str(exc), "error")
        finally:
            self.busy = False

    def guard_quit(self) -> bool:
        return self.writing

    def action_create_password(self) -> None:
        if not self.busy and not self.app.session.offline:
            self.app.confirm_browser("https://www.poe2wiki.net/wiki/Special:BotPasswords")

    def action_anonymous(self) -> None:
        if not self.busy:
            self.app.session.reader = None
            self.password.value = ""
            self.dismiss(True)

    def action_back(self) -> None:
        if self.writing:
            return
        if self.user.display and not self.busy and (self.app.session.reader or self.saved_user):
            self.password.value = ""
            self.show_account()
            return
        self.workers.cancel_group(self, "verify")
        self.password.value = ""
        self.dismiss(False)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        self.submit(event.input is self.user, save=self.remember)

    def action_reuse(self) -> None:
        if not self.busy and not self.app.session.offline:
            self.confirm_login(self.saved_user)

    async def forget(self, expected: tuple[str, str]) -> None:
        self.row_actions.update("")
        self.keys.update("Deleting saved login…")
        try:
            if not await asyncio.to_thread(BotLogin.READER.forget, expected=expected):
                self.status.show(
                    "Saved login changed. Nothing deleted. Review it again.", "warning"
                )
                return
        except ValueError as exc:
            self.status.show(str(exc), "error")
        else:
            self.app.session.reader = None
            self.password.value = ""
            self.dismiss(True)
        finally:
            self.writing = self.busy = False
            self.restore_keys()

    def submit(self, focus_password: bool, *, save: bool) -> None:
        if self.busy or self.app.session.offline:
            return
        user = self.user.value.strip()
        if user.count("@") != 1 or not all(part.strip() for part in user.split("@")):
            self.status.show("Use the full bot login, e.g. Account@Preview.", "error")
            self.user.focus()
        elif focus_password:
            self.password.focus()
        elif not (password := self.password.value.strip()):
            self.status.show("Enter the generated Bot Password.", "error")
            self.password.focus()
        else:
            self.confirm_login(user, password, save=save)

    def confirm_login(self, user: str, password: str | None = None, *, save: bool = False) -> None:
        def answer(approved: bool | None) -> None:
            if approved and self.is_active and not self.app.session.offline and not self.busy:
                self.busy = True
                self.verify(user, password, save=save)

        self.app.push_screen(
            Confirm(
                "Sign in to PoE2Wiki?",
                plain_text(
                    f"Account: {user}\nSend this Bot Password to www.poe2wiki.net to check permissions. "
                    + (
                        "Save in the OS keyring and sign in automatically on future online launches."
                        if save
                        else "No change to the OS keyring."
                    )
                ),
                "Sign in",
            ),
            answer,
        )

    @staticmethod
    def check(user: str, password: str) -> ReaderLogin:
        return ReaderLogin.connect(user, password)

    @classmethod
    async def connect(cls, user: str, password: str) -> ReaderLogin:
        # Cancelling the UI does not stop a synchronous login already in flight.
        pending = asyncio.get_running_loop().run_in_executor(None, cls.check, user, password)
        try:
            return await asyncio.shield(pending)
        except asyncio.CancelledError:

            def discard(result: asyncio.Future[ReaderLogin]) -> None:
                if not result.cancelled() and result.exception() is None:
                    result.result().close()

            pending.add_done_callback(discard)
            raise

    @work(group="verify", exclusive=True, description="Verify PoE2Wiki reader")
    async def verify(self, user: str, password: str | None, *, save: bool) -> None:
        verified = None
        editing = self.password.display
        self.actions.display = self.user.display = self.password.display = False
        self.password.value = ""
        self.row_actions.update("")
        self.keys.update("Esc Cancel")
        try:
            if password is None:
                with self.status.activity("Reading OS keyring", keys=self.keys):
                    login = await asyncio.to_thread(BotLogin.READER.load)
                if not login or login[0] != user:
                    self.status.show("Saved login unavailable. Use another account.", "error")
                    return
                password = login[1]
            try:
                with self.status.activity(
                    "Signing in to PoE2Wiki", plain_text(user), keys=self.keys
                ):
                    verified = await self.connect(user, password)
            except (ValueError, KeyError, OSError):
                self.status.show(
                    "Login failed. Check Account@Bot, the generated password and your connection.",
                    "error",
                )
                return
            if save:
                self.writing = True
                self.keys.update("Saving login…")
                with self.status.activity("Saving login in OS keyring", plain_text(user)):
                    await asyncio.to_thread(BotLogin.READER.save, user, password)
            self.app.session.reader = verified
            verified = None
            self.dismiss(True)
        except ValueError as exc:
            self.status.show(str(exc), "error")
        finally:
            if verified is not None:
                verified.close()
            self.writing = self.busy = False
            if self.is_active:
                self.actions.display = True
                self.user.display = self.password.display = editing
                (self.password if editing else self.actions).focus()
                self.restore_keys()
