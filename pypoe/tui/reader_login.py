"""Configure and verify the selected wiki account."""

from __future__ import annotations

import asyncio
import os
from typing import TYPE_CHECKING, ClassVar, cast, final

from textual import events, work
from textual.screen import ModalScreen
from textual.widgets import Input
from textual.widgets.option_list import Option
from typing_extensions import override

from pypoe.support.bot_login import BotLogin
from pypoe.tui.apptypes import app_node, app_of
from pypoe.tui.calls import cancel_workers, focus_widget, require_scheduled, stop_event
from pypoe.tui.chrome import HeaderLine, NavigationLabel, navigation_label
from pypoe.tui.controls import Confirm, Matches, command_option
from pypoe.tui.feedback import KeyBar, RowActions, StatusLine
from pypoe.tui.readout import plain_text
from pypoe.tui.session import ReaderLogin
from pypoe.wiki.sites import POE2

if TYPE_CHECKING:
    from textual.app import ComposeResult
    from textual.binding import BindingType

    from pypoe.tui.apptypes import CallbackFlag
    from pypoe.wiki.sites import Site


class _ReaderAccountMixin:
    """Cohesive screen behavior extracted from ReaderSetup."""

    def action_help(self) -> None:
        owner = cast("ReaderSetup", cast("object", self))
        if not owner.busy:
            app_of(owner).action_context_help()

    async def restore_finished(self, pending: CallbackFlag) -> None:
        owner = cast("ReaderSetup", cast("object", self))
        if not pending and owner.is_active:
            owner.busy = False
            owner.actions.display = True
            await owner.load_account()

    async def load_account(self) -> None:
        owner = cast("ReaderSetup", cast("object", self))
        if not app_of(owner).session.reader:
            try:
                with owner.status.activity("Checking OS keyring"):
                    pair = await asyncio.to_thread(owner.keyring.load)
                    owner.saved_user = pair[0] if pair else ""
            except ValueError:
                # Session sign-in also works without a native keyring.
                pass
        owner.show_account()
        if owner.error:
            owner.status.show(owner.error, "error")

    def on_descendant_focus(self) -> None:
        owner = cast("ReaderSetup", cast("object", self))
        owner.update_keys()

    def on_option_list_option_highlighted(self) -> None:
        owner = cast("ReaderSetup", cast("object", self))
        owner.update_keys()

    def restore_keys(self) -> None:
        owner = cast("ReaderSetup", cast("object", self))
        owner.keys.update(owner.SHORTCUTS if owner.password.display else owner.ACCOUNT_KEYS)
        owner.update_keys()

    def remember_label(self) -> NavigationLabel:
        owner = cast("ReaderSetup", cast("object", self))
        return navigation_label(
            "on" if owner.remember else "off",
            "Remember login in OS keyring",
            "  On" if owner.remember else "  Off",
        )

    def toggle_remember(self) -> None:
        owner = cast("ReaderSetup", cast("object", self))
        owner.remember = not owner.remember
        owner.actions = owner.actions.replace_option_prompt("remember", owner.remember_label())

    def on_key(self, event: events.Key) -> None:
        owner = cast("ReaderSetup", cast("object", self))
        if owner.busy or not owner.user.display:
            return
        if event.key == "down" and (owner.user.has_focus or owner.password.has_focus):
            focus_widget(owner.password if owner.user.has_focus else owner.actions)
        elif event.key == "up" and owner.password.has_focus:
            owner.user = owner.user.focus()
        elif event.key == "up" and owner.actions.has_focus and owner.actions.highlighted == 0:
            owner.password = owner.password.focus()
        else:
            return
        stop_event(event)

    def guard_quit(self) -> bool:
        owner = cast("ReaderSetup", cast("object", self))
        return owner.writing

    def action_create_password(self) -> None:
        owner = cast("ReaderSetup", cast("object", self))
        if not owner.busy and not app_of(owner).session.offline:
            app_of(owner).confirm_browser(owner.site.origin + "/wiki/Special:BotPasswords")

    def action_anonymous(self) -> None:
        owner = cast("ReaderSetup", cast("object", self))
        if not owner.busy:
            app_of(owner).session.reader = None
            owner.password.value = ""
            require_scheduled(owner.dismiss(result=True), "screen dismissal")

    def action_back(self) -> None:
        owner = cast("ReaderSetup", cast("object", self))
        if owner.writing:
            return
        if (
            owner.user.display
            and not owner.busy
            and (app_of(owner).session.reader or owner.saved_user)
        ):
            owner.password.value = ""
            owner.show_account()
            return
        cancel_workers(owner, "verify")
        owner.password.value = ""
        require_scheduled(owner.dismiss(result=False), "screen dismissal")

    def action_reuse(self) -> None:
        owner = cast("ReaderSetup", cast("object", self))
        if not owner.busy and not app_of(owner).session.offline:
            owner.confirm_login(owner.saved_user)


@final
class ReaderSetup(_ReaderAccountMixin, ModalScreen[bool]):
    site: Site
    keyring: BotLogin
    user: Input
    password: Input
    actions: Matches
    status: StatusLine
    row_actions: RowActions
    keys: KeyBar
    remember: bool
    saved_user: str

    AUTO_FOCUS = "#actions"
    BINDINGS: ClassVar[list[BindingType]] = [("escape", "back", "Cancel"), ("f1", "help", "Help")]
    ACCOUNT_KEYS = "↑↓ Move  Esc Back  F1 Help  Ctrl+Q Quit"
    SHORTCUTS = "↑↓ Move  Tab Next  Esc Cancel  F1 Help  Ctrl+Q Quit"
    DEFAULT_CSS = """
    ReaderSetup HeaderLine { margin: 0; }
    ReaderSetup #status { height: auto; max-height: 2; }
    """
    help_text = (
        "Choose Create Bot Password to open Special:BotPasswords. For comparisons use basic access "
        "and high-volume API access if available. To publish pages, also grant edit rights and creation rights for new pages. "
        "To publish artwork, grant upload rights. "
        "Comparisons and edits use this same verified account.\n\n"
        "Use the generated password, never your regular wiki password. Review the account before signing in. "
        "Remember login saves it in your OS keyring and signs in on future online launches. Signing out lasts for this session."
    )

    def __init__(self, *, error: str = "") -> None:
        super().__init__()
        self.error = error
        self.busy = False
        self.writing = False
        self.actions = Matches(markup=False)
        self.keyring = BotLogin.READER
        self.keys = KeyBar("")
        self.password = Input()
        self.remember = False
        self.row_actions = RowActions()
        self.saved_user = ""
        self.site = POE2
        self.status = StatusLine(markup=False)
        self.user = Input()

    @override
    def compose(self) -> ComposeResult:
        self.site = app_of(self).session.source.site
        self.keyring = BotLogin.READER.for_game(self.site.game)
        yield HeaderLine(f"{self.site.label} account", "reader")
        current = app_of(self).session.reader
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
        if app_of(self).restoring_reader:
            self.busy = True
            self.actions.display = False
            self.keys.update("Esc Back")
            self.status.show("Restoring saved Wiki account…", "working")
            self.watch(app_node(self), "restoring_reader", self.restore_finished, init=False)
            return
        await self.load_account()

    def show_account(self) -> None:
        self.user.display = self.password.display = False
        current = app_of(self).session.reader
        if current:
            rights = ["Read"]
            if "edit" in current.rights:
                rights.append("Edit")
            if "createpage" in current.rights:
                rights.append("Create pages")
            if "upload" in current.rights:
                rights.append("Upload")
            self.status.show(plain_text(f"{current.user} · {' · '.join(rights)}"))
            options = [
                command_option("back", "Done"),
                command_option("switch", "Switch account…"),
                command_option("anonymous", "Sign out", "back"),
            ]
        elif self.saved_user:
            self.status.show(plain_text(f"Saved account: {self.saved_user}"))
            options = [
                command_option("reuse", "Sign in…", "live"),
                command_option("switch", "Use another account…"),
            ]
        else:
            self.show_form()
            return
        options.append(command_option("manage", "Manage saved login…", "settings"))
        self.actions = self.actions.set_options(options)
        self.actions.highlighted = 0
        self.actions = self.actions.focus()
        self.keys.update(self.ACCOUNT_KEYS)
        self.update_keys()

    def show_form(self) -> None:
        self.user.display = self.password.display = True
        self.status.show("Use a generated Bot Password. Editing requires edit rights.")
        options = [
            command_option("session", "Sign in…", "live"),
            Option(self.remember_label(), id="remember"),
        ]
        for role in ("BOT", "READ"):
            prefix = f"{self.site.env}_{role}"
            user = os.getenv(f"{prefix}_USER")
            if user and os.getenv(f"{prefix}_PASSWORD"):
                options.append(
                    command_option(role, plain_text(f"Use {user} · {prefix}…"), "reader")
                )
        options.extend(
            (
                command_option("create", "Create Bot Password in browser…", "external"),
                command_option("back", "Cancel"),
            )
        )
        self.actions = self.actions.set_options(options)
        self.actions.highlighted = 0
        self.user = self.user.focus()
        self.keys.update(self.SHORTCUTS)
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
            hint = "Enter Toggle"
        else:
            hint = "Enter Choose"
        self.row_actions.update(hint)

    def on_option_list_option_selected(self, event: Matches.OptionSelected) -> None:
        if self.busy or not self.actions.accepts(event):
            return
        self._handle_action(event.option_id or "")

    def _handle_env_login(self, role: str) -> None:
        user = os.getenv(f"{self.site.env}_{role}_USER")
        password = os.getenv(f"{self.site.env}_{role}_PASSWORD")
        if user and password:
            self.confirm_login(user, password)
        else:
            self.status.show("Environment login no longer available.", "error")

    def _handle_action(self, option_id: str) -> None:
        if option_id == "session":
            self.submit(focus_password=False, save=self.remember)
        elif option_id in {"BOT", "READ"}:
            self._handle_env_login(option_id)
        elif option_id == "remember":
            self.toggle_remember()
        elif option_id == "switch":
            self.show_form()
        elif option_id == "reuse":
            self.action_reuse()
        elif option_id == "create":
            self.action_create_password()
        elif option_id == "anonymous":
            self.action_anonymous()
        elif option_id == "manage":
            require_scheduled(self.check_saved(), "saved login check")
        else:
            self.action_back()

    @work(exclusive=True, group="verify")
    async def check_saved(self) -> None:
        self.busy = True
        try:
            pair = await asyncio.to_thread(self.keyring.load)
            if not pair:
                self.status.show("No login saved in the OS keyring.")
                return
            self._confirm_forget(pair)
        except ValueError as exc:
            self.status.show(str(exc), "error")
        finally:
            self.busy = False

    def _confirm_forget(self, pair: tuple[str, str]) -> None:
        def answer(confirmed: CallbackFlag | None) -> None:
            if confirmed and self.is_active and not self.busy:
                self.writing = self.busy = True
                require_scheduled(
                    self.run_worker(self.forget(pair), description="Forget saved reader login"),
                    "background worker",
                )

        require_scheduled(
            app_of(self).push_screen(
                Confirm(
                    "Delete saved login?",
                    plain_text(f"Remove {pair[0]} from the OS keyring and sign out?"),
                    "Delete saved login and sign out",
                    kind="delete",
                ),
                answer,
            ),
            "screen change",
        )

    def on_input_submitted(self, event: Input.Submitted) -> None:
        stop_event(event)
        self.submit(focus_password=event.input is self.user, save=self.remember)

    async def forget(self, expected: tuple[str, str]) -> None:
        self.row_actions.update("")
        self.keys.update("Deleting saved login…")
        try:
            if not await asyncio.to_thread(self.keyring.forget, expected=expected):
                self.status.show(
                    "Saved login changed. Nothing deleted. Review it again.", "warning"
                )
                return
        except ValueError as exc:
            self.status.show(str(exc), "error")
        else:
            app_of(self).session.reader = None
            self.password.value = ""
            require_scheduled(self.dismiss(result=True), "screen dismissal")
        finally:
            self.writing = self.busy = False
            self.restore_keys()

    def submit(self, *, focus_password: bool, save: bool) -> None:
        if self.busy or app_of(self).session.offline:
            return
        user = self.user.value.strip()
        if user.count("@") != 1 or not all(part.strip() for part in user.split("@")):
            self.status.show("Use the full bot login, e.g. Account@Preview.", "error")
            self.user = self.user.focus()
        elif focus_password:
            self.password = self.password.focus()
        elif not (password := self.password.value.strip()):
            self.status.show("Enter the generated Bot Password.", "error")
            self.password = self.password.focus()
        else:
            self.confirm_login(user, password, save=save)

    def confirm_login(self, user: str, password: str | None = None, *, save: bool = False) -> None:
        def answer(approved: CallbackFlag | None) -> None:
            if approved and self.is_active and not app_of(self).session.offline and not self.busy:
                self.busy = True
                require_scheduled(self.verify(user, password, save=save), "login verification")

        require_scheduled(
            app_of(self).push_screen(
                Confirm(
                    f"Sign in to {self.site.label}?",
                    plain_text(
                        f"Account: {user}\nSend this Bot Password to www.{self.site.domain} to check permissions. "
                        + (
                            "Save in the OS keyring and sign in automatically on future online launches."
                            if save
                            else "No change to the OS keyring."
                        )
                    ),
                    "Sign in",
                ),
                answer,
            ),
            "screen change",
        )

    @staticmethod
    async def connect(user: str, password: str, game: int) -> ReaderLogin:
        # Cancelling the UI does not stop a synchronous login already in flight.
        pending = asyncio.get_running_loop().run_in_executor(
            None, ReaderLogin.connect, user, password, game
        )
        try:
            return await asyncio.shield(pending)
        except asyncio.CancelledError:

            def discard(result: asyncio.Future[ReaderLogin]) -> None:
                if not result.cancelled() and result.exception() is None:
                    result.result().close()

            pending.add_done_callback(discard)
            raise

    @work(group="verify", exclusive=True, description="Verify wiki reader")
    async def verify(self, user: str, password: str | None, *, save: bool) -> None:
        verified: ReaderLogin | None = None
        editing = self.password.display
        self.actions.display = self.user.display = self.password.display = False
        self.password.value = ""
        self.row_actions.update("")
        self.keys.update("Esc Cancel")
        try:
            verified = await self._verify_password(user, password, save=save)
            if verified is None:
                return
            app_of(self).session.reader = verified
            verified = None
            require_scheduled(self.dismiss(result=True), "screen dismissal")
        except ValueError as exc:
            self.status.show(str(exc), "error")
        finally:
            if verified is not None:
                verified.close()
            self.writing = self.busy = False
            if self.is_active:
                self.actions.display = True
                self.user.display = self.password.display = editing
                focus_widget(self.password if editing else self.actions)
                self.restore_keys()

    async def _verify_password(
        self, user: str, password: str | None, *, save: bool
    ) -> ReaderLogin | None:
        if password is None:
            with self.status.activity("Reading OS keyring", keys=self.keys):
                login = await asyncio.to_thread(self.keyring.load)
            if not login or login[0] != user:
                self.status.show("Saved login unavailable. Use another account.", "error")
                return None
            password = login[1]
        verified = await self._connect_login(user, password)
        if verified is None:
            return None
        if save:
            self.writing = True
            self.keys.update("Saving login…")
            try:
                with self.status.activity("Saving login in OS keyring", plain_text(user)):
                    await asyncio.to_thread(self.keyring.save, user, password)
            except ValueError:
                verified.close()
                raise
        return verified

    async def _connect_login(self, user: str, password: str) -> ReaderLogin | None:
        try:
            with self.status.activity(
                f"Signing in to {self.site.label}", plain_text(user), keys=self.keys
            ):
                return await self.connect(user, password, self.site.game)
        except (ValueError, KeyError, OSError):
            self.status.show(
                "Login failed. Check Account@Bot, the generated password and your connection.",
                "error",
            )
            return None
