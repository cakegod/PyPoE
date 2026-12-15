"""Browse locally staged client PNGs and publish only explicitly marked missing files."""

from __future__ import annotations

import asyncio
import io
from collections import defaultdict
from pathlib import Path
from typing import TYPE_CHECKING

from PIL import Image
from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.screen import Screen
from textual.widgets import Input, Static
from textual.widgets.option_list import Option

from PyPoE.cli.commands.wiki_assets import apply_assets, load_plan, read_image
from PyPoE.tui.app import plain_text
from PyPoE.tui.chrome import HeaderLine
from PyPoE.tui.controls import Confirm, Document, Matches
from PyPoE.tui.feedback import KeyBar, RowActions, StatusLine, usable
from PyPoE.tui.review import Pages
from PyPoE.tui.session import PublisherLogin
from PyPoE.wiki.poe2.assets import file_name

if TYPE_CHECKING:
    from PyPoE.tui.shell import Shell


def _picture(folder, row, native):
    data = read_image(folder, row)
    with Image.open(io.BytesIO(data)) as image:
        width, height = image.size
        if native:
            return width, height, io.BytesIO(data)
        # Half cells preserve the aspect ratio without a terminal graphics protocol.
        image.thumbnail((42, 24))
        rgb = Image.new("RGB", image.size, "#161b23")
        rgba = image.convert("RGBA")
        rgb.paste(rgba, mask=rgba.getchannel("A"))
        result = Text(no_wrap=True)
        for y in range(0, rgb.height, 2):
            if y:
                result.append("\n")
            for x in range(rgb.width):
                top = "#%02x%02x%02x" % rgb.getpixel((x, y))
                bottom = "#%02x%02x%02x" % rgb.getpixel((x, min(y + 1, rgb.height - 1)))
                result.append("▀", f"{top} on {bottom}")
        return width, height, result


def _validate(plan):
    names = set()
    if not isinstance(plan["files"], list) or not isinstance(plan["revisions"], dict):
        raise ValueError("Invalid asset review")
    for row in plan["files"]:
        name = file_name(row["name"])
        if name != row["name"] or name in names:
            raise ValueError(f"Invalid or repeated filename {name}")
        names.add(name)
        if (
            not isinstance(row["status"], str)
            or not isinstance(row["owners"], list)
            or not isinstance(row["sources"], list)
        ):
            raise ValueError(f"Invalid asset details for {name}")
        for path, role in row["sources"]:
            if not isinstance(path, str) or not isinstance(role, str):
                raise ValueError("Invalid artwork source")
    return sorted(plan["files"], key=lambda row: row["status"] != "missing")


class AssetReview(Screen):
    app: Shell
    AUTO_FOCUS = "#matches"
    BINDINGS = [
        ("escape", "back", "Back"),
        ("space", "mark", "Mark"),
        ("ctrl+a", "mark_all", "Mark matches"),
        ("ctrl+u", "upload", "Review upload"),
        ("down", "browse", "Browse"),
    ]
    DEFAULT_CSS = """
    AssetReview #matches { width: 45%; height: 1fr; border: round $primary; }
    AssetReview #details { width: 1fr; border: round $primary; padding: 0 1; }
    AssetReview #image { width: auto; height: auto; }
    AssetReview #info { max-height: 2; }
    """
    help_text = (
        "The preview is the client PNG, not a download of the live wiki image. Different means the files do not have the same hash. Existing files are never overwritten. "
        "Filter by status, filename, article or shared. One filename may have many owners. Space marks one missing file; Ctrl+A skips shared PNGs with multiple filenames. Pick one with Space and review article links separately. Ctrl+U lists all marked files, including hidden ones. Uploads require separate approval and a signed-in account with upload rights. Esc returns without editing articles."
    )

    def __init__(self, folder: Path):
        super().__init__()
        self.folder = folder
        self.plan, self.digest = load_plan(folder)
        self.rows = _validate(self.plan)
        # Group rendered bytes, not DDS paths: composition may differ by role.
        self.aliases = defaultdict(set)
        self.live_names = defaultdict(set)
        for row in self.rows:
            if row.get("sha256"):
                self.aliases[row["sha256"]].add(row["name"])
            if row.get("remote_sha1"):
                self.live_names[row["remote_sha1"]].add(row["name"])
        self.notes = "\n".join(f"{owner}: {reason}" for owner, reason in self.plan["issues"])
        self.marked = set()
        self.verified = set()
        self.filtered = []
        self.sequence = 0

    def compose(self) -> ComposeResult:
        self.header = HeaderLine("Wiki artwork", "wiki")
        yield self.header
        yield Static(plain_text(str(self.folder)), id="info", markup=False)
        with Horizontal():
            self.matches = Matches(id="matches", markup=False)
            self.matches.click_selects = True
            yield self.matches
            with Document(id="details") as self.details:
                self.picture = (
                    self.app.image_widget(id="image")
                    if self.app.image_widget
                    else Static(id="image", markup=False)
                )
                self.picture.display = False
                yield self.picture
                self.body = Static(markup=False)
                yield self.body
        self.search = Input(
            placeholder="Filter filename, article or status", id="query", select_on_focus=False
        )
        self.matches.search_field = self.search
        yield self.search
        self.status = StatusLine(id="status", markup=False)
        yield self.status
        self.hint = RowActions(id="row-actions")
        yield self.hint
        self.keys = KeyBar(
            "↑↓ Move  Space Mark  Ctrl+A Mark matches  Ctrl+U Review upload  Esc Back  F1 Help",
            id="keys",
        )
        yield self.keys

    def on_mount(self):
        self.header.context.update(f"PoE 2 · {self.plan['build']}")
        self.filter()
        if self.notes:
            self.status.show(
                f"{len(self.plan['issues'])} source notes · Enter for details", "warning"
            )

    def state(self, row):
        return "verified" if row["name"] in self.verified else row["status"]

    def shared(self, row):
        return len(self.aliases.get(row.get("sha256"), ())) > 1

    def reusable(self, row):
        return self.live_names.get(row.get("sha1"), set()) - {row["name"]}

    def filter(self):
        terms = self.search.value.casefold().split()
        selected = self.matches.highlighted_option
        self.filtered = []
        options = []
        for row in self.rows:
            state = self.state(row)
            name = row["name"]
            label = state
            if state == "missing":
                if self.reusable(row):
                    label = "reuse"
                elif self.shared(row):
                    label = "shared"
            shared = "shared" if self.shared(row) or len(row["owners"]) > 1 else ""
            haystack = f"{name} {state} {label} {shared} {row['owners']}".casefold()
            if not all(term in haystack for term in terms):
                continue
            mark = (
                "[x]"
                if name in self.marked
                else "[ ]"
                if state == "missing" and label != "reuse"
                else "   "
            )
            options.append(Option(plain_text(f"{mark} {label.title():11} {name}"), id=name))
            self.filtered.append(row)
        self.matches.set_options(options)
        self.matches.restore(selected.id if selected else None)
        self.matches.border_title = (
            f"{len(options):,} of {len(self.rows):,} files · {len(self.marked):,} marked"
        )
        self.preview()

    def on_input_changed(self):
        self.filter()

    def on_input_submitted(self):
        self.matches.focus()

    def action_browse(self):
        self.matches.focus()

    @property
    def current(self):
        i = self.matches.highlighted
        return self.filtered[i] if i is not None and i < len(self.filtered) else None

    def on_option_list_option_highlighted(self):
        self.preview()

    def description(self, row):
        notes = []
        if len(row["owners"]) > 1:
            notes.append(f"One filename · {len(row['owners'])} references in this check")
        if self.state(row) == "missing" and self.reusable(row):
            notes.append("Reuse existing File:" + sorted(self.reusable(row))[0])
        elif self.shared(row):
            notes.append("Shared PNG · choose one filename. Article links are separate.")
        aliases = sorted(self.aliases.get(row.get("sha256"), set()) - {row["name"]})
        return plain_text(
            "\n".join(
                [
                    row["name"],
                    self.state(row).title(),
                    *notes,
                    *(str(x) for x in row["owners"]),
                    *(f"{role}: {path}" for path, role in row["sources"]),
                    *(f"Same PNG: {x}" for x in aliases),
                    str(row.get("error", "")),
                ]
            ).strip()
        )

    def preview(self):
        self.sequence += 1
        self.picture.display = False
        self.details.scroll_home(animate=False)
        row = self.current
        self.hint.update("Enter File details" if row else "")
        self.details.border_title = "Client artwork"
        if not row:
            self.body.update(plain_text(self.notes or "No matching files."))
            return
        self.body.update(self.description(row))
        if row.get("sha256") and (
            row["status"] != "identical" or (self.folder / "images" / row["name"]).is_file()
        ):
            self.run_worker(self.show_png(row, self.sequence), exclusive=True)

    async def show_png(self, row, sequence):
        try:
            await asyncio.sleep(0.06)
            width, height, image = await asyncio.to_thread(
                _picture, self.folder, row, bool(self.app.image_widget)
            )
            if sequence != self.sequence:
                return
            if self.app.image_widget:
                self.picture.styles.width = max(
                    1,
                    min(
                        self.details.content_size.width - 2,
                        round(width / self.app.cell_pixels),
                        round(24 * width / height),
                    ),
                )
                self.picture.image = image
            else:
                self.picture.update(image)
            self.details.border_title = f"Client PNG · {width} x {height}"
            self.picture.display = True
        except (OSError, ValueError, KeyError, TypeError, Image.DecompressionBombError) as exc:
            if sequence == self.sequence:
                self.body.update(
                    plain_text(f"Preview unavailable: {exc}\n") + self.description(row)
                )

    def on_option_list_option_selected(self, event):
        if self.current and not self.app.write_task:
            row = self.current
            details = self.description(row) + plain_text(
                f"\n\nWiki SHA-1: {row.get('remote_sha1') or '—'}\nClient SHA-1: {row.get('sha1') or '—'}\n{self.folder}\n\n{self.notes}"
            )
            self.app.push_screen(Pages("Artwork details", details))

    def action_mark(self):
        if self.matches.has_focus and self.current and not self.app.write_task:
            if self.state(self.current) != "missing":
                self.status.show("Only missing client PNGs can be marked.", "warning")
                return
            reuse = self.reusable(self.current)
            if reuse:
                self.status.show(plain_text(f"Reuse File:{sorted(reuse)[0]} instead."), "warning")
                return
            others = (self.marked & self.aliases.get(self.current.get("sha256"), set())) - {
                self.current["name"]
            }
            if others:
                self.status.show(
                    plain_text(f"Same PNG already marked: {sorted(others)[0]}"), "warning"
                )
                return
            self.marked.symmetric_difference_update([self.current["name"]])
            self.filter()

    def action_mark_all(self):
        if self.matches.has_focus and not self.app.write_task:
            missing = [r for r in self.filtered if self.state(r) == "missing"]
            names = {r["name"] for r in missing if not self.shared(r) and not self.reusable(r)}
            if len(names) < len(missing):
                self.status.show(
                    "Skipped shared PNGs. Use Space to choose one filename per image.", "warning"
                )
            if names <= self.marked:
                self.marked -= names
            else:
                self.marked |= names
            self.filter()

    def publisher(self):
        session = self.app.session
        if session.offline:
            raise ValueError("Uploads are disabled offline.")
        if session.source.game != 2 or session.source.build != self.plan["build"]:
            raise ValueError("Select the same PoE 2 build as the artwork plan.")
        login = PublisherLogin.resolve(session.reader, create=False)
        if "upload" not in login.reader.rights:
            raise ValueError("Account lacks upload rights. Check Settings → Wiki account.")
        return login

    def action_upload(self):
        if self.app.write_task or not self.is_active:
            return
        names = sorted(self.marked)
        try:
            if not names:
                raise ValueError("Mark missing files with Space before uploading.")
            login = self.publisher()
        except ValueError as exc:
            self.status.show(plain_text(str(exc)), "error")
            return
        message = plain_text(
            f"{login.user} · www.poe2wiki.net\nUpload missing PNGs only. No article edits or replacements.\n\n"
            + "\n".join(names)
        )

        def confirmed(ok):
            if ok and usable(self.app.size) and not self.app.write_task:
                self.matches.disabled = self.search.disabled = True
                self.app.write_task = asyncio.create_task(self.upload(login, names))

        self.app.push_screen(
            Confirm("Upload artwork?", message, f"Upload {len(names):,} files"), confirmed
        )

    async def upload(self, login, names):
        verified = set()

        def send():
            with login.reader.asset_session() as api:
                apply_assets(
                    api,
                    self.folder,
                    names,
                    authorize=api.enable_edits,
                    digest=self.digest,
                    verified=verified.add,
                    log=lambda _: None,
                )

        try:
            if login != self.publisher() or not names or set(names) != self.marked:
                raise ValueError("Account or selection changed. Confirm again.")
            with self.status.activity("Checking revisions, uploading and verifying"):
                await asyncio.to_thread(send)
            self.status.show(f"Verified {len(verified):,} files on PoE2Wiki.", "success")
        except (
            OSError,
            ValueError,
            RuntimeError,
            KeyError,
            TypeError,
            Image.DecompressionBombError,
        ) as exc:
            self.status.show(
                plain_text(f"{len(verified)} verified. Check the wiki before retrying: {exc}"),
                "error",
            )
        finally:
            self.app.write_task = None
            self.verified.update(verified)
            for row in self.rows:
                if row["name"] in verified:
                    self.live_names[row["sha1"]].add(row["name"])
            self.marked -= verified
            self.matches.disabled = self.search.disabled = False
            self.filter()
            self.matches.focus()

    def action_back(self):
        if self.app.write_task:
            return
        if self.search.value:
            self.search.value = ""
            self.matches.focus()
        else:
            self.dismiss()
