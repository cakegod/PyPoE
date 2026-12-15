"""Confirm a limited live batch and follow the existing release CLI through verification."""

from __future__ import annotations

import asyncio
from hashlib import sha256
from typing import TYPE_CHECKING

from textual.app import ComposeResult
from textual.screen import ModalScreen
from textual.widgets import Static

from PyPoE.cli import contract
from PyPoE.tui.app import _literal
from PyPoE.tui.choices import Choices
from PyPoE.tui.chrome import CommandLabel, HeaderLine
from PyPoE.tui.controls import Confirmation, Document, Matches
from PyPoE.tui.feedback import KeyBar, RowActions, StatusLine, usable
from PyPoE.tui.readout import Readout, plain_text
from PyPoE.tui.review import ReviewScreen, SelectionReader, count_text, publish_label
from PyPoE.tui.session import PublisherLogin
from PyPoE.wiki.poe2.publishing.release.review import Decision, Review, SavedSelection
from PyPoE.wiki.poe2.publishing.release.selection import unique_uploads

if TYPE_CHECKING:
    from PyPoE.tui.shell import Shell


class PublishBatch(ModalScreen[None]):
    """Only a confirmed batch produces a selection file or starts a release."""

    app: Shell
    BINDINGS = [("escape", "back", "Cancel")]

    def __init__(
        self, preview: contract.ReleasePreview, owner: ReviewScreen, changes: list[Decision]
    ):
        super().__init__()
        self.preview = preview
        self.owner = owner
        self.changes = changes
        self.creates = sum(row.status == "Create" for row in changes)
        self.artwork_only = sum(row.status == "Artwork" for row in changes)
        self.files = sorted({file.name for row in changes for file in row.uploads})
        self.publisher: PublisherLogin | None = None

    def compose(self) -> ComposeResult:
        yield HeaderLine("Publish to PoE2Wiki", "live")
        self.status = StatusLine(id="status", markup=False)
        yield self.status
        yield Static(
            f"{self.preview.patch} · {count_text(len(self.changes), 'article')}", markup=False
        )
        details = [f"{row.status}   {row.title}" for row in self.changes]
        if self.files:
            details.extend(["", "Upload missing files only", *self.files])
        if self.artwork_only:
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
        self.actions.focus()
        self.row_actions.update(Confirmation.ROW)
        self.keys.update(Confirmation.HINT)
        self.publisher = None
        try:
            self.check_source()
        except (ValueError, OSError) as exc:
            self.status.show(plain_text(str(exc)), "error")
            self.actions.set_options([CommandLabel("back", "Back")])
            self.actions.highlighted = 0
            self.row_actions.update("Enter Back")
            return
        try:
            self.publisher = PublisherLogin.resolve(
                self.app.session.reader, create=bool(self.creates), upload=bool(self.files)
            )
        except (ValueError, OSError) as exc:
            self.status.show(plain_text(str(exc)), "error")
            self.actions.set_options([CommandLabel("back", "Back")])
            self.actions.highlighted = 0
            self.row_actions.update("Enter Back")
            return
        self.status.show(
            plain_text(f"www.poe2wiki.net · {self.publisher.user}"),
            "warning",
        )
        self.actions.offer(publish_label(self.changes))

    def on_option_list_option_selected(self, event: Matches.OptionSelected) -> None:
        if (
            not self.is_active
            or not usable(self.app.size)
            or self.app.write_task
            or event.option is not self.actions.highlighted_option
        ):
            return
        if self.publisher and event.option_index == 1:
            self.action_publish()
        else:
            self.action_back()

    def check_source(self) -> None:
        if self.app.session.offline or not self.preview.live:
            raise ValueError("Publishing requires a live comparison.")
        files = unique_uploads(file for row in self.changes for file in row.uploads)
        if len({file.sha256 for file in files.values()}) != len(files):
            raise ValueError("Identical PNGs have different names. Mark one filename at a time.")
        source = self.app.session.source
        if (
            source.game != 2
            or source.build != self.preview.patch
            or source.directory() != self.preview.data_dir
        ):
            raise ValueError("The game source changed. Compare again before publishing.")

    def action_publish(self) -> None:
        if not self.publisher or self.app.write_task or not usable(self.app.size):
            return
        self.actions.disabled = True
        self.row_actions.update("")
        self.keys.update("Publishing · Wait for verification before quitting")
        self.app.write_task = asyncio.create_task(self.publish(self.publisher))

    async def publish(self, publisher: PublisherLogin) -> None:
        try:
            self.check_source()
            if (
                PublisherLogin.resolve(
                    self.app.session.reader, create=bool(self.creates), upload=bool(self.files)
                )
                != publisher
            ):
                raise ValueError("The wiki account changed. Confirm again before publishing.")
            with self.status.activity("Checking selected changes", keys=self.keys):
                saved = await asyncio.to_thread(self.owner.review.save_selection, self.changes)
            if (
                saved.count != len(self.changes)
                or saved.creates != self.creates
                or saved.artwork_only != self.artwork_only
            ):
                raise ValueError("The selection changed. Compare again before publishing.")
            request = contract.release_publish(
                self.preview,
                reviewed=saved.path,
                digest=saved.digest,
                limit=saved.count - saved.artwork_only + len(self.files),
                create=bool(saved.creates),
            )
            # Once dispatched, an interrupted command is not proof that no edit
            # reached the wiki. Preserve verified saves and require a recheck
            # for any title without a final result, even if the runner failed.
            try:
                with self.status.activity("Checking revisions and publishing", keys=self.keys):
                    result = await self.app.publish_reviewed(request, publisher)
                code, error = result.returncode, _literal(result.stderr)
            except (OSError, RuntimeError) as exc:
                code, error = 1, str(exc) or "Connection lost during publication."
            report = await asyncio.to_thread(Review.read, request.directory, mode="publish")
            results = await asyncio.to_thread(report.publication_results, self.changes)
            self.owner.apply_publication(self.changes, results)
            self.app.switch_screen(ReviewScreen(report, code, error, outcomes=results))
        except (ValueError, RuntimeError, OSError) as exc:
            self.publisher = None
            self.actions.disabled = False
            self.actions.set_options([CommandLabel("back", "Back")])
            self.actions.highlighted = 0
            self.actions.focus()
            self.status.show(plain_text(str(exc)), "error")
            self.row_actions.update("Enter Back")
            self.keys.update("Esc Back · Check live pages before retrying")
        finally:
            self.app.write_task = None

    def action_back(self) -> None:
        if self.app.write_task:
            return
        self.dismiss()


class SavedReview(Choices):
    """The default action is always to return to the local review."""

    heading = "Review saved locally"
    kind = "success"
    help_text = "Saving a review never edits the wiki. Only a fresh live comparison can proceed to a separate publishing confirmation."

    def __init__(self, selection: SavedSelection, owner: ReviewScreen):
        super().__init__()
        self.selection = selection
        self.owner = owner

    def on_mount(self) -> None:
        self.reader = SelectionReader(self.actions, self.status)

    def refresh_choices(self) -> None:
        self.info.update(f"Saved {count_text(self.selection.count, 'change')}. No wiki edits.")
        rows = [("back", "Continue reviewing", ""), ("file", "Open saved review file", "selection")]
        self.render_choices(rows, "Next steps")

    def choose(self, key: str) -> None:
        if key == "back":
            self.dismiss()
        elif key == "file":
            self.reader.open(
                "Opening saved review…",
                self.read_file,
                lambda data: self.app.push_screen(Readout(self.selection.path.name, data)),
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
        raise ValueError("Saved review changed. Save it again.")
