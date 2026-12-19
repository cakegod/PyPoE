"""Review a new local file destination separately from committing the write."""

from collections.abc import Callable
from contextlib import suppress
from pathlib import Path
from typing import ClassVar, NamedTuple, final

from textual.app import ComposeResult
from textual.binding import BindingType
from textual.screen import ModalScreen
from textual.widgets import Input, Static
from typing_extensions import override

from PyPoE.support.arguments import single_value, suggested_file
from PyPoE.tui.calls import require_scheduled, stop_event
from PyPoE.tui.chrome import HeaderLine
from PyPoE.tui.controls import Confirmation, Document, SingleInput
from PyPoE.tui.feedback import KeyBar, RowActions, StatusLine


def _destination(value: str) -> Path:
    value = single_value(value)
    portable = value.replace("\\", "/")
    if (
        not value.strip()
        or not value.isprintable()
        or portable.startswith("//")
        or "://" in portable
    ):
        msg = "Choose a local file name, not a directory, URL or stdout."
        raise ValueError(msg)
    if portable.rsplit("/", 1)[-1] in {"", ".", ".."} or Path(value) == Path("-"):
        msg = "Choose a local file name, not a directory, URL or stdout."
        raise ValueError(msg)
    path = Path(value).expanduser()
    # Never follow an occupied leaf. The CLI repeats its own check at creation.
    if path.exists() or path.is_symlink():
        msg = "That name already exists. Choose a new file."
        raise ValueError(msg)
    for parent in path.parents:
        if parent.exists() or parent.is_symlink():
            if not parent.is_dir():
                msg = "A parent is not a folder. Choose a different path."
                raise ValueError(msg)
            break
    target = path.parent.resolve() / path.name
    if not str(target).isprintable():
        msg = "Choose a folder without control characters."
        raise ValueError(msg)
    return target


def review_warning(diagnostics: str) -> str:
    """Summarize holds; the complete diagnostic is still available in Details.

    Returns:
        The computed value.
    """
    return "\n".join(
        line.partition(" · ")[2] or line.removeprefix("Review ")
        for line in diagnostics.splitlines()
        if line.startswith("Review ")
    )


class SaveSpec(NamedTuple):
    title: str
    subject: str
    effect: str
    required_suffix: str = ""
    name: str = ""


def _toggle_error(status: StatusLine, *, enabled: bool) -> StatusLine:
    return status.set_class(enabled, "error")


def _checked_destination(value: str, suffix: str) -> Path:
    target = _destination(value)
    if suffix and target.suffix.lower() != suffix:
        msg = f"Choose a new {suffix} file."
        raise ValueError(msg)
    return target


def _checked_same_target(value: str, target: Path) -> Path:
    current = _destination(value)
    if current != target:
        msg = "The destination changed. Review it again."
        raise ValueError(msg)
    return current


@final
class SaveNew(ModalScreen[None]):
    """The input, review and result live above an unchanged preview."""

    AUTO_FOCUS = "#destination"
    BINDINGS: ClassVar[list[BindingType]] = [("escape", "back", "Back")]

    def __init__(self, spec: SaveSpec, start: Callable[[Path], None]) -> None:
        super().__init__()
        self._start = start
        self.spec = spec
        self._target: Path | None = None
        self._phase = "edit"
        self.status = StatusLine("Choose a new local file", id="status", markup=False)
        suffix = self.spec.required_suffix or ".wiki"
        suggestion = ""
        if self.spec.name:
            with suppress(OSError):
                # A path elsewhere may still work in an inaccessible launch folder.
                suggestion = str(suggested_file(self.spec.name, suffix))
        self.destination = SingleInput(
            value=suggestion,
            placeholder=f"Path to a new {suffix} file",
            id="destination",
            select_on_focus=True,
        )
        self.destination.border_title = "File name or path"
        self.text = Static(self.spec.subject, markup=False)
        self.messages = Document(self.text, id="messages")
        self.confirmation = Confirmation(markup=False)
        self.confirmation.display = False
        self.confirmation.details = self.messages
        self.row_actions = RowActions(id="row-actions")
        self.keys = KeyBar(id="keys")

    @override
    def compose(self) -> ComposeResult:
        yield HeaderLine(f"Save as · {self.spec.title}", "save")
        yield self.status
        yield self.destination
        yield self.messages
        yield self.confirmation
        yield self.row_actions
        yield self.keys

    def on_descendant_focus(self) -> None:
        if self._phase == "edit":
            self._edit_keys()
        elif self._phase == "review":
            self._review_keys()

    def _review_keys(self) -> None:
        reading = self.messages.has_focus
        self.row_actions.update("" if reading else Confirmation.ROW)
        move = "↑↓ Scroll  Tab Actions" if reading else "↑↓ Move  Tab Details  PgUp/PgDn Details"
        self.keys.update(f"{move}  Esc Edit path  Ctrl+Q Quit")

    def _edit_keys(self) -> None:
        move = (
            "↑↓ Scroll  Tab File name" if self.messages.has_focus else "Enter Review  Tab Details"
        )
        self.keys.update(f"{move}  Esc Cancel  Ctrl+Q Quit")

    def _edit(self, error: str = "") -> None:
        self._phase = "edit"
        self._target = None
        self.status = _toggle_error(self.status, enabled=bool(error))
        self.status.update("Choose a different path" if error else "Choose a new local file")
        self.text.update(error or self.spec.subject)
        self.messages.scroll_home(animate=False)
        self.row_actions.update("")
        self._edit_keys()
        self.confirmation.display = False
        self.destination.display = True
        self.destination = self.destination.focus()

    def on_input_changed(self, event: Input.Changed) -> None:
        if (
            self._phase == "edit"
            and self.status.has_class("error")
            and event.value == self.destination.value
            and event.value != self.destination.rejected
        ):
            self._edit()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        stop_event(event)
        if self._phase != "edit" or event.value != self.destination.value:
            return
        try:
            self._target = _checked_destination(event.value, self.spec.required_suffix)
        except (ValueError, OSError, RuntimeError) as exc:
            self._edit(str(exc))
            return
        self._phase = "review"
        self.destination.display = False
        self.status = _toggle_error(self.status, enabled=False)
        self.status.update("Review · New file only")
        self.text.update(
            f"{self._target.name}\nCreate: {self._target}\n{self.spec.subject}\n\n{self.spec.effect} Changes since preview will be included.\nCreates missing folders. No wiki requests or downloads."
        )
        self.messages.scroll_home(animate=False)
        self.confirmation.display = True
        self.confirmation.offer("Create file", "save", cancel="Edit path")
        self._review_keys()

    def on_option_list_option_selected(self, event: Confirmation.OptionSelected) -> None:
        stop_event(event)
        if self._phase != "review" or not self.confirmation.accepts(event):
            return
        if event.option_id == "confirm":
            self.action_confirm()
        else:
            self._edit()

    def action_confirm(self) -> None:
        if self._phase != "review" or self._target is None:
            return
        try:
            self._start(_checked_same_target(self.destination.value, self._target))
        except (ValueError, OSError, RuntimeError) as exc:
            self._edit(str(exc))
            return
        self._phase = "saving"
        self.confirmation.display = False
        self.set_focus(self.messages)
        self.status.update("Saving new file…")
        self.row_actions.update("")
        self.keys.update("Please wait. Back and quit locked.")

    def finish(self, error: str, diagnostics: str) -> None:
        if error:
            self._edit(error)
            return
        self._phase = "saved"
        warning = review_warning(diagnostics)
        if warning:
            self.status.show("Saved · Needs review\n" + warning, "warning")
        else:
            self.status.show("New file saved", "success")
        log = f"\n\nCLI stderr:\n{diagnostics}" if diagnostics else ""
        self.text.update(f"Saved to: {self._target}\n{self.spec.subject}{log}")
        self.messages.scroll_home(animate=False)
        self.row_actions.update("")
        self.keys.update("↑↓ Scroll  Esc Back  Ctrl+Q Quit")

    def action_back(self) -> None:
        if self._phase == "review":
            self._edit()
        elif self._phase != "saving":
            require_scheduled(self.dismiss(), "screen dismissal")
