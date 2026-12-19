"""Confirm a limited live batch and follow the existing release CLI through verification."""

from __future__ import annotations

import asyncio
from hashlib import sha256
from typing import TYPE_CHECKING, ClassVar, final

from textual.screen import ModalScreen
from textual.widgets import Input, Static
from textual.widgets.option_list import Option
from typing_extensions import override

from PyPoE.tui.apptypes import app_of
from PyPoE.tui.calls import focus_widget, require_scheduled, stop_event
from PyPoE.tui.choices import Choices
from PyPoE.tui.chrome import CommandLabel, HeaderLine, navigation_label
from PyPoE.tui.controls import Confirmation, Document, Matches, SingleInput
from PyPoE.tui.errors import raise_error
from PyPoE.tui.feedback import KeyBar, RowActions, StatusLine, usable
from PyPoE.tui.preview import literal
from PyPoE.tui.readout import Readout, plain_text
from PyPoE.tui.review import ReviewScreen, SelectionReader, count_text, publish_label
from PyPoE.tui.session import PublisherLogin
from PyPoE.wiki import contract
from PyPoE.wiki.release.approval import approve
from PyPoE.wiki.release.review import Decision, Review, SavedSelection
from PyPoE.wiki.release.shared_icons import SUFFIX, icon_filename, unique_uploads
from PyPoE.wiki.sites import SITES

if TYPE_CHECKING:
    from textual.app import ComposeResult
    from textual.binding import BindingType


@final
class SharedIconPicker(ModalScreen[None]):
    """Choose one filename per shared PNG before the normal publication review."""

    header: HeaderLine
    status: StatusLine
    actions: Matches
    custom: SingleInput
    row_actions: RowActions
    keys: KeyBar
    AUTO_FOCUS = "#actions"
    BINDINGS: ClassVar[list[BindingType]] = [
        ("escape", "back", "Back"),
        ("down", "names", "Names"),
        ("f1", "help", "Help"),
    ]
    DEFAULT_CSS = """
    SharedIconPicker #status { height: 2; }
    SharedIconPicker #actions { width: 100%; max-width: 100%; }
    SharedIconPicker KeyBar { min-height: 2; }
    """
    help_text = (
        "Choose a proposed filename or type a custom name. PyPoE adds the inventory icon "
        "suffix and shows the article links before you confirm. Only marked articles are included."
    )

    def __init__(
        self,
        preview: contract.ReleasePreview,
        owner: ReviewScreen,
        changes: list[Decision],
        groups: dict[str, tuple[str, ...]],
    ) -> None:
        super().__init__()
        self.preview, self.owner, self.changes = preview, owner, changes
        self.groups = list(groups.items())
        self.index = 0
        self.names: dict[str, str] = {}
        self.actions = Matches(markup=False)
        self.custom = SingleInput()
        self.header = HeaderLine("", "")
        self.keys = KeyBar("")
        self.row_actions = RowActions()
        self.status = StatusLine(markup=False)

    @override
    def compose(self) -> ComposeResult:
        self.header = HeaderLine("Choose shared icon name", "artwork")
        yield self.header
        self.status = StatusLine(id="status", markup=False)
        yield self.status
        self.actions = Matches(id="actions", classes="inline-actions", markup=False)
        self.actions.border_title = "Proposed filenames"
        yield self.actions
        self.custom = SingleInput(
            id="custom-name", placeholder="Type a name such as Vault Key", select_on_focus=False
        )
        self.custom.border_title = "Custom name"
        self.actions.search_field = self.custom
        yield self.custom
        self.row_actions = RowActions(id="row-actions")
        yield self.row_actions
        self.keys = KeyBar(id="keys")
        yield self.keys

    def on_mount(self) -> None:
        self.show_group()

    def action_help(self) -> None:
        app_of(self).action_context_help()

    def show_group(self) -> None:
        digest, names = self.groups[self.index]
        if len(self.groups) > 1:
            self.header.context.update(f"Icon {self.index + 1} of {len(self.groups)}")
        selected = self.names.get(digest, "")
        self.actions = self.actions.set_options(
            Option(navigation_label("file", name), id=str(i)) for i, name in enumerate(names)
        )
        self.actions.highlighted = names.index(selected) if selected in names else 0
        self.custom.value = selected.removesuffix(SUFFIX) if selected not in names else ""
        focus_widget(self.custom if self.custom.value else self.actions)
        self.update_choice()

    def update_choice(self) -> None:
        digest, _ = self.groups[self.index]
        count = sum(any(f.sha256 == digest for f in row.uploads) for row in self.changes)
        message = f"One PNG for {count_text(count, 'marked article')}."
        primary = "Enter Use name"
        movement = "↑↓ Move"
        back = "Esc Back"
        level = "info"
        if self.custom.has_focus:
            movement = "↓ Names"
            primary = ""
            if self.custom.value:
                back = "Esc Clear"
                try:
                    message = icon_filename(self.custom.value)
                    primary = "Enter Use name"
                except ValueError as exc:
                    message, level = str(exc), "error"
        self.status.show(plain_text(message), level)
        self.row_actions.update(primary)
        self.keys.update(f"{movement}  {back}  F1 Help  Ctrl+Q Quit")

    def on_descendant_focus(self) -> None:
        self.update_choice()

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.value == self.custom.value:
            self.update_choice()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        stop_event(event)
        if event.value and event.value == self.custom.value and self.custom.has_focus:
            self.choose(event.value)

    def action_names(self) -> None:
        self.actions = self.actions.focus()

    def on_option_list_option_selected(self, event: Matches.OptionSelected) -> None:
        stop_event(event)
        if self.actions.accepts(event):
            self.choose(self.groups[self.index][1][event.option_index])

    def choose(self, value: str) -> None:
        if not self.is_active or app_of(self).write_task or not usable(app_of(self).size):
            return
        digest, _ = self.groups[self.index]
        try:
            target = _validated_icon_name(value, digest, self.names, self.changes)
            self.names[digest] = target
            dialog = self._next_dialog()
        except (ValueError, OSError, TypeError, KeyError) as exc:
            self.status.show(plain_text(str(exc)), "error")
            return
        if dialog is not None:
            require_scheduled(app_of(self).switch_screen(dialog), "screen switch")

    def _next_dialog(self) -> PublishBatch | None:
        if self.index + 1 < len(self.groups):
            self.index += 1
            self.show_group()
            return None
        return PublishBatch(self.preview, self.owner, self.changes, icons=self.names)

    def action_back(self) -> None:
        if self.custom.has_focus and self.custom.value:
            self.custom.value = ""
            self.actions = self.actions.focus()
        elif self.index:
            self.index -= 1
            self.show_group()
        else:
            require_scheduled(self.dismiss(), "screen dismissal")


def _validated_icon_name(
    value: str, digest: str, names: dict[str, str], changes: list[Decision]
) -> str:
    target = icon_filename(value)
    if any(name == target and key != digest for key, name in names.items()) or any(
        f.name == target and f.sha256 != digest for row in changes for f in row.uploads
    ):
        msg = "Another image already uses this name. Choose a different name."
        raise ValueError(msg)
    return target


@final
class PublishBatch(ModalScreen[None]):
    """Only a confirmed batch produces a selection file or starts a release."""

    status: StatusLine
    messages: Document
    actions: Confirmation
    row_actions: RowActions
    keys: KeyBar
    BINDINGS: ClassVar[list[BindingType]] = [("escape", "back", "Cancel")]

    def __init__(
        self,
        preview: contract.ReleasePreview,
        owner: ReviewScreen,
        changes: list[Decision],
        *,
        icons: dict[str, str] | None = None,
    ) -> None:
        super().__init__()
        self.preview = preview
        self.site = SITES[preview.game]
        self.owner = owner
        self.originals = changes
        self.icons = dict(icons or {})
        if self.icons:
            changes = owner.review.with_shared_icons(changes, self.icons)
        self.changes = changes
        self.creates = sum(row.status == "Create" for row in changes)
        self.artwork_only = sum(row.status == "Artwork" for row in changes)
        self.files = sorted({file.name for row in changes for file in row.uploads})
        self.publisher: PublisherLogin | None = None
        self.actions = Confirmation()
        self.keys = KeyBar("")
        self.messages = Document()
        self.row_actions = RowActions()
        self.status = StatusLine(markup=False)

    @override
    def compose(self) -> ComposeResult:
        yield HeaderLine(f"Publish to {self.site.label}", "live")
        self.status = StatusLine(id="status", markup=False)
        yield self.status
        yield Static(
            f"{self.preview.patch} · {count_text(len(self.changes), self.owner.noun)}", markup=False
        )
        details: list[str] = []
        for original, row in zip(self.originals, self.changes, strict=True):
            link = ""
            if row.reuse_icon:
                link = f" · Use existing {row.reuse_icon.name}"
            elif row.shared_icon and row.uploads != original.uploads:
                link = f" · inventory_icon = {row.shared_icon.removesuffix(SUFFIX)}"
            details.append(f"{self.owner.display_status(row)}   {row.title}{link}")
        if self.files:
            details.extend(["", "Upload missing files only", *self.files])
        if self.artwork_only and not self.owner.artwork:
            details.append("Artwork-only rows leave the article text unchanged.")
        if any(row.artwork_notes for row in self.changes):
            details.append("Files identified for manual review will not be uploaded.")
        details.extend(["", "Rechecks the selected pages and verifies each wiki write."])
        if self.preview.topic in {"gem", "item"}:
            details.append("Also checks the item index for duplicate game IDs.")
        # Keep the target and scope pinned.
        self.messages = Document(
            Static(plain_text("\n".join(details)), markup=False), can_focus=False
        )
        yield self.messages
        self.actions = Confirmation(id="confirm", markup=False)
        self.actions.details = self.messages
        yield self.actions
        self.row_actions = RowActions(id="row-actions")
        yield self.row_actions
        self.keys = KeyBar(id="keys")
        yield self.keys

    def on_mount(self) -> None:
        self.configure()

    def configure(self) -> None:
        self.actions = self.actions.focus()
        self.row_actions.update(Confirmation.ROW)
        self.keys.update(Confirmation.HINT)
        self.publisher = None
        try:
            self.check_source()
            self.publisher = PublisherLogin.resolve(
                app_of(self).session.reader, create=bool(self.creates), upload=bool(self.files)
            )
        except (ValueError, OSError) as exc:
            self.blocked(str(exc))
            return
        self.status.show(
            plain_text(f"www.{self.site.domain} · {self.publisher.user}"),
            "warning",
        )
        self.actions.offer(publish_label(self.changes))

    def on_option_list_option_selected(self, event: Matches.OptionSelected) -> None:
        if (
            app_of(self).write_task
            or not usable(app_of(self).size)
            or not self.actions.accepts(event)
        ):
            return
        if self.publisher and event.option_index == 1:
            self.action_publish()
        else:
            self.action_back()

    def blocked(self, reason: str) -> None:
        self.status.show(plain_text(reason), "error")
        self.actions = self.actions.set_options([CommandLabel("back", "Back")])
        self.actions.highlighted = 0
        self.row_actions.update("Enter Back")
        self.keys.update(
            "Esc Back  PgUp/PgDn Details" if self.messages.max_scroll_y else "Esc Back"
        )

    def check_source(self) -> None:
        if app_of(self).session.offline:
            msg = "Publishing is disabled offline."
            raise ValueError(msg)
        if not self.preview.live:
            msg = "Publishing requires a live comparison."
            raise ValueError(msg)
        if set(self.originals) != self.owner.chosen:
            msg = "The marks changed. Review them again before publishing."
            raise ValueError(msg)
        files = unique_uploads(file for row in self.changes for file in row.uploads)
        if len({file.sha256 for file in files.values()}) != len(files):
            msg = "These identical PNGs cannot share an inventory icon link. Return to the results and unmark the conflicting articles with Space."
            raise ValueError(msg)
        source = app_of(self).session.source
        if (
            source.site != self.site
            or not self.site.owns_report(self.owner.review.report)
            or source.build != self.preview.patch
            or source.directory() != self.preview.data_dir
        ):
            msg = "The game source changed. Compare again before publishing."
            raise ValueError(msg)

    def action_publish(self) -> None:
        if not self.publisher or app_of(self).write_task or not usable(app_of(self).size):
            return
        self.actions.disabled = True
        self.row_actions.update("")
        self.keys.update("Publishing · Wait for verification before quitting")
        app_of(self).write_task = asyncio.create_task(self.publish(self.publisher))

    async def publish(self, publisher: PublisherLogin) -> None:
        try:
            await self._publish_work(publisher)
        except (ValueError, RuntimeError, OSError) as exc:
            self.publisher = None
            self.actions.disabled = False
            self.actions = self.actions.set_options([CommandLabel("back", "Back")])
            self.actions.highlighted = 0
            self.actions = self.actions.focus()
            self.status.show(plain_text(str(exc)), "error")
            self.row_actions.update("Enter Back")
            self.keys.update("Esc Back · Check live pages before retrying")
        finally:
            app_of(self).write_task = None

    async def _publish_work(self, publisher: PublisherLogin) -> None:
        self.check_source()
        if (
            PublisherLogin.resolve(
                app_of(self).session.reader, create=bool(self.creates), upload=bool(self.files)
            )
            != publisher
        ):
            msg = "The wiki account changed. Confirm again before publishing."
            raise_error(ValueError(msg))
        with self.status.activity("Checking selected changes", keys=self.keys):
            saved = await asyncio.to_thread(
                approve, self.owner.review, self.originals, icons=self.icons
            )
        if (
            saved.selection.site != self.site
            or len(saved.selection.pending) != len(self.changes)
            or saved.creates != self.creates
            or saved.selection.edit_count != len(self.changes) - self.artwork_only
        ):
            msg = "The selection changed. Compare again before publishing."
            raise_error(ValueError(msg))
        request = contract.release_publish(
            self.preview,
            approval=saved.path,
            digest=saved.digest,
            limit=saved.limit,
            create=bool(saved.creates),
        )
        # Once dispatched, an interrupted command is not proof that no edit
        # reached the wiki. Preserve verified saves and require a recheck
        # for any title without a final result, even if the runner failed.
        try:
            with self.status.activity("Checking revisions and publishing", keys=self.keys):
                result = await app_of(self).publish_reviewed(request, publisher)
            code, error = result.returncode, literal(result.stderr)
        except (OSError, RuntimeError) as exc:
            code, error = 1, str(exc) or "Connection lost during publication."
        report = await asyncio.to_thread(Review.read, request.directory, mode="publish")
        if report.report and not saved.matches(report.report):
            error, code = "The publishing report does not match this approval.", 1
            report = Review(request.directory, errors=[error])
        results = await asyncio.to_thread(report.publication_results, self.changes)
        self.owner.apply_publication(self.originals, results)
        require_scheduled(
            app_of(self).switch_screen(ReviewScreen(report, code, error, outcomes=results)),
            "screen switch",
        )

    def action_back(self) -> None:
        if app_of(self).write_task:
            return
        require_scheduled(self.dismiss(), "screen dismissal")


@final
class SavedReview(Choices):
    """The default action is always to return to the local review."""

    reader: SelectionReader | None
    heading = "Review saved locally"
    kind = "success"
    help_text = "Saving a review never edits the wiki. Only a fresh live comparison can proceed to a separate publishing confirmation."

    def __init__(self, selection: SavedSelection, owner: ReviewScreen) -> None:
        super().__init__()
        self.selection = selection
        self.owner = owner
        self.reader = None

    @override
    def on_mount(self) -> None:
        self.reader = SelectionReader(self.actions, self.status)

    @override
    def refresh_choices(self) -> None:
        self.info.update(f"Saved {count_text(self.selection.count, 'change')}. No wiki edits.")
        rows = [("back", "Continue reviewing", ""), ("file", "Open saved review file", "selection")]
        self.render_choices(rows, "Next steps")

    @override
    def choose(self, key: str) -> None:
        if key == "back":
            require_scheduled(self.dismiss(), "screen dismissal")
        elif key == "file" and self.reader is not None:
            self.reader.open(
                "Opening saved review…",
                self.read_file,
                lambda data: app_of(self).push_screen(Readout(self.selection.path.name, data)),
                self.invalid_file,
            )

    def invalid_file(self, error: str) -> None:
        self.owner.saved = None
        self.owner.original_marks = frozenset()
        self.owner.status.show("File changed. Save again.", "warning")
        self.problem(error)

    def read_file(self) -> str:
        # Page the exact bytes that passed validation, never reopen a replacement.
        path = self.selection.path
        if not path.is_symlink() and path.is_file():
            data = path.read_bytes()
            if sha256(data).hexdigest() == self.selection.digest:
                return data.decode("utf-8")
        msg = "Saved review changed. Save it again."
        raise ValueError(msg)
