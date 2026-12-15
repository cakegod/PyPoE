"""Browse locally staged client PNGs and publish only explicitly marked missing files."""

from __future__ import annotations

import asyncio
import io
from collections import defaultdict
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING

from PIL import Image
from rich.style import Style
from rich.text import Text
from textual import events
from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.screen import Screen
from textual.widgets import Input, Static
from textual.widgets.option_list import Option

from PyPoE.cli.commands.wiki_assets import apply_assets, load_plan, read_image
from PyPoE.tui.chrome import CommandLabel, HeaderLine
from PyPoE.tui.controls import Confirm, DiscardMarks, Document, MarkableMatches, Matches
from PyPoE.tui.feedback import GLOBAL_KEYS, KeyBar, RowActions, StatusLine, usable
from PyPoE.tui.readout import Readout, plain_text
from PyPoE.tui.review import count_text
from PyPoE.tui.session import PublisherLogin
from PyPoE.wiki.poe2.assets import file_name

if TYPE_CHECKING:
    from PyPoE.tui.shell import Shell


def _picture(folder, row, native, height_limit):
    data = read_image(folder, row)
    with Image.open(io.BytesIO(data)) as image:
        width, height = image.size
        if native:
            return width, height, io.BytesIO(data)
        # Half cells preserve the aspect ratio without a terminal graphics protocol.
        image.thumbnail((42, height_limit))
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
        if row["status"] == "missing" and (
            row.get("remote_sha1") is not None or not row.get("sha256") or not row.get("sha1")
        ):
            raise ValueError(f"Invalid missing image metadata for {name}")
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
    AssetReview #details { width: 1fr; border: round $primary; padding: 0 1; }
    AssetReview #image { width: auto; height: auto; }
    AssetReview #info { max-height: 2; }
    AssetReview #asset-actions { height: auto; }
    """
    help_text = (
        "The picture is from the client. On wiki means the filename exists, not necessarily that the pictures match. ! flags different pixels or dimensions. "
        "Article marks select the pages to check, not the files to upload. Click [ ], press Space or use Tab and choose Mark file. "
        "Mark all skips shared name choices. For each Shared group, select one ( ) name. Selecting another moves the mark; selecting the same name clears it. "
        "Type to filter. Enter shows details. Esc clears the filter or goes back."
    )

    def __init__(self, folder: Path, *, saved: bool = False):
        super().__init__()
        self.saved = saved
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
                if row["status"] == "pixel_match":
                    self.live_names[row["sha1"]].add(row["name"])
        # Number only actual choices. A wiki file with different pixels isn't an
        # alternative upload name even when its local source matches this PNG.
        choices = defaultdict(list)
        for row in self.rows:
            if row.get("sha256") and row["status"] == "missing" and not self.reusable(row):
                choices[row["sha256"]].append(row["name"])
        groups = [digest for digest, names in choices.items() if len(names) > 1]
        self.groups = {digest: i for i, digest in enumerate(groups, 1)}
        self.notes = "\n".join(f"{owner}: {reason}" for owner, reason in self.plan["issues"])
        self.marked = set()
        self.verified = set()
        self.filtered = []
        self.before_search = None
        self.sequence = 0

    def compose(self) -> ComposeResult:
        self.header = HeaderLine("Wiki artwork", "wiki")
        yield self.header
        self.info = Static(id="info", markup=False)
        yield self.info
        with Horizontal():
            self.matches = MarkableMatches(id="matches", markup=False)
            self.matches.preview_on_click = True
            yield self.matches
            with Document(id="details", can_focus=False) as self.details:
                self.picture = (
                    self.app.image_widget(id="image")
                    if self.app.image_widget
                    else Static(id="image", markup=False)
                )
                self.picture.display = False
                yield self.picture
                self.body = Static(markup=False)
                yield self.body
        self.actions = Matches(id="asset-actions", classes="inline-actions commands", markup=False)
        self.actions.border_title = "Actions"
        yield self.actions
        self.search = Input(
            placeholder="Filter filename, article or status", id="query", select_on_focus=False
        )
        self.search.display = False
        self.matches.search_field = self.actions.search_field = self.search
        yield self.search
        self.status = StatusLine(id="status", markup=False)
        yield self.status
        self.hint = RowActions(id="row-actions")
        yield self.hint
        self.keys = KeyBar(id="keys")
        yield self.keys

    def on_mount(self):
        context = []
        if self.saved:
            context.append("Saved preview · Not refreshed")
            self.help_text += (
                " File states come from the saved check. Reopening does not contact the wiki."
            )
        if self.app.session.offline:
            context.append("Offline · No uploads")
            self.help_text += " Offline marks are temporary. Uploads are disabled."
        else:
            self.help_text += " Review upload lists marked files before confirmation. Uploads recheck the wiki and never edit articles or replace files."
        context.append(f"PoE 2 · {self.plan['build']}")
        self.header.context.update(" · ".join(context))
        self.filter()
        if not self.rows and self.notes:
            self.actions.focus()

    def state(self, row):
        return "verified" if row["name"] in self.verified else row["status"]

    def shared(self, row):
        return len(self.aliases.get(row.get("sha256"), ())) > 1

    def choice(self, row):
        return self.groups.get(row.get("sha256")) if self.can_include(row) else None

    def chosen_name(self, row):
        return next(iter(self.marked.intersection(self.aliases[row["sha256"]])), None)

    def reusable(self, row):
        return self.live_names.get(row.get("sha1"), set()) - {row["name"]}

    def file_label(self, row):
        state = self.state(row)
        if state == "missing":
            if self.reusable(row):
                return "Reuse"
            group = self.choice(row)
            return f"Shared {group}" if group else "Missing"
        if state == "verified":
            return "Verified"
        if row.get("remote_sha1"):
            return "On wiki !" if state == "pixel_mismatch" else "On wiki"
        return {"unmapped": "No source", "unavailable": "No preview"}.get(state, state.title())

    def can_include(self, row):
        return bool(row and self.state(row) == "missing" and not self.reusable(row))

    def bulk(self):
        # Shared files need a deliberate name choice, but must never trap a mark.
        rows = [r for r in self.filtered if self.can_include(r)]
        automatic = {r["name"] for r in rows if not self.choice(r)}
        marked = {r["name"] for r in rows if r["name"] in self.marked}
        return ("Unmark", marked) if marked and automatic <= marked else ("Mark", automatic)

    def filter(self):
        terms = self.search.value.casefold().split()
        selected = self.matches.highlighted_option
        target = selected.id if selected else None
        if terms:
            self.before_search = self.before_search or target
        elif self.before_search:
            target, self.before_search = self.before_search, None
        self.filtered = []
        options = []
        for row in self.rows:
            state = self.state(row)
            name = row["name"]
            label = self.file_label(row)
            shared = "shared" if self.shared(row) or len(row["owners"]) > 1 else ""
            haystack = f"{name} {state} {label} {shared} {row['owners']}".casefold()
            if not all(term in haystack for term in terms):
                continue
            mark = "   "
            if self.choice(row):
                mark = "(*)" if name in self.marked else "( )"
            elif self.can_include(row):
                mark = "[x]" if name in self.marked else "[ ]"
            prompt = Text(plain_text(f"{mark} {label:10} {name}"))
            if self.can_include(row):
                prompt.stylize(Style(meta={"toggle_mark": True}), 0, len(mark))
            options.append(Option(prompt, id=name))
            self.filtered.append(row)
        self.matches.can_focus = bool(options)
        self.matches.set_options(options)
        self.matches.restore(target)
        self.matches.border_title = f"{len(options):,} of {count_text(len(self.rows), 'file')}"
        verb, names = self.bulk()
        self.bulk_label = ""
        if names:
            self.bulk_label = f"{verb} all" + (" matches" if terms else "")
            if verb == "Mark" and any(self.choice(r) for r in self.filtered):
                self.bulk_label += " except shared"
        self.hidden = self.marked - {r["name"] for r in self.filtered}
        existing = sum(bool(r.get("remote_sha1")) or r["name"] in self.verified for r in self.rows)
        eligible = {r["sha256"] for r in self.rows if self.can_include(r)}
        has_choices = not self.groups.keys().isdisjoint(eligible)
        mismatches = sum(r["status"] == "pixel_mismatch" for r in self.rows)
        if not self.rows:
            summary = (
                "No image files identified. See source notes."
                if self.notes
                else "No artwork found."
            )
        elif existing == len(self.rows):
            summary = "All files on wiki · No replacements"
        else:
            available = count_text(len(eligible), "distinct PNG")
            summary = f"{existing:,} on wiki · {available} available · {len(self.marked):,} marked"
            if has_choices:
                summary += " · Choose one name per shared PNG"
        if self.hidden:
            summary += f" · {len(self.hidden):,} hidden"
        if mismatches:
            summary += f" · {mismatches:,} with different pixels (!)"
        self.info.update(summary)
        self.preview()

    def refresh_actions(self):
        actions = []
        if self.can_include(self.current):
            remove = self.current["name"] in self.marked
            label = "Unmark file" if remove else "Mark file"
            if self.choice(self.current):
                label = (
                    "Clear name"
                    if remove
                    else "Switch to this name"
                    if self.chosen_name(self.current)
                    else "Use this name"
                )
            actions.append(Option(CommandLabel("toggle", label), id="include"))
        if self.bulk_label:
            actions.append(Option(CommandLabel("toggle", self.bulk_label), id="toggle"))
        if self.hidden:
            label = f"Show {count_text(len(self.hidden), 'hidden mark')}"
            actions.append(Option(CommandLabel("show", label), id="show"))
        elif self.marked and not self.app.session.offline:
            label = f"Review upload ({len(self.marked):,})…"
            actions.append(Option(CommandLabel("live", label), id="upload"))
        if self.notes:
            label = f"Source notes ({len(self.plan['issues']):,})"
            actions.append(Option(CommandLabel("warning", label), id="notes"))
        selected = self.actions.highlighted_option if self.actions.has_focus else None
        self.actions.display = bool(actions)
        self.actions.set_options(actions)
        self.actions.restore(selected.id if selected else None)
        self.update_keys()

    def on_descendant_focus(self):
        self.update_keys()

    def update_keys(self):
        if self.actions.has_focus:
            self.hint.update("Enter Choose")
            move = "↑↓ Move"
            if self.current:
                move += "  Shift+Tab Results"
            elif self.search.display:
                move += "  Shift+Tab Filter"
        elif self.search.has_focus:
            self.hint.update("Enter File details" if self.current else "")
            move = "↓ Results" if self.current else ""
            if self.actions.display:
                move += "  Tab Actions"
        else:
            row = self.current
            hint = "Enter File details" if row else ""
            if self.can_include(row):
                verb = "Unmark" if row["name"] in self.marked else "Mark"
                if self.choice(row):
                    verb = (
                        "Clear"
                        if row["name"] in self.marked
                        else "Switch"
                        if self.chosen_name(row)
                        else "Use"
                    )
                    hint = f"Space {verb} name  " + hint
                else:
                    hint = f"Space {verb} file  " + hint
            self.hint.update(hint)
            move = "↑↓ Move" if row else ""
            if self.actions.display:
                move += "  Tab Actions"
            if row:
                move += "  / Filter"
        back = "Clear" if self.search.display else "Back"
        self.keys.update(f"{move}  Esc {back}  {GLOBAL_KEYS}")

    def on_key(self, event: events.Key):
        self.matches.navigate(event, self.actions)

    def on_input_changed(self, event):
        if event.value == self.search.value:
            self.filter()

    def on_input_submitted(self, event):
        if event.value == self.search.value and self.current:
            self.action_browse()
            self.matches.action_select()

    def action_browse(self):
        if self.current:
            self.matches.focus()

    def clear_filter(self):
        self.search.display = False
        self.search.value = ""
        self.filter()
        (self.matches if self.current else self.actions).focus()

    @property
    def current(self):
        i = self.matches.highlighted
        return self.filtered[i] if i is not None and i < len(self.filtered) else None

    def on_option_list_option_highlighted(self, event):
        if event.option_list is self.matches:
            self.preview()

    def description(self, row):
        state = self.state(row)
        notes = []
        if row.get("remote_sha1"):
            notes.append(
                {
                    "identical": "Exact file match. No upload needed.",
                    "pixel_match": "Same pixels, different PNG encoding. No upload needed.",
                    "pixel_mismatch": "Pixels or dimensions differ. Existing image will not be overwritten.",
                    "different": "File hashes differ. Pixels not checked in this saved review.",
                    "unavailable": "Client preview unavailable. Existing image kept.",
                    "conflict": "Conflicting client sources. Existing image kept.",
                }.get(state, "Existing image kept. Pixels not compared.")
            )
        elif state == "verified":
            notes.append("Verified on wiki. The file matches the client PNG.")
        elif state == "reserved":
            notes.append("The wiki has not confirmed this filename is free. No upload allowed.")
        elif state == "conflict":
            notes.append("Multiple client sources for this filename. Resolve the mapping first.")
        elif self.choice(row):
            chosen = self.chosen_name(row)
            if chosen == row["name"]:
                notes.append("Selected upload name. Space clears it.")
            elif chosen:
                notes.append(f"Selected: {chosen}\nSpace switches to this name.")
            else:
                notes.append("Same PNG, multiple missing names. Choose one with Space.")
            notes.append("Other article links are not changed.")
        elif state == "missing" and not self.reusable(row):
            if row["name"] in self.marked:
                notes.append(
                    "Marked for this review." if self.app.session.offline else "Marked for upload."
                )
            else:
                notes.append("Missing from wiki. Space marks this file.")
        elif state == "unmapped":
            notes.append("Missing from wiki. No matching client source.")
        if len(row["owners"]) > 1:
            notes.append(f"One filename · {len(row['owners'])} references in this check")
        if self.state(row) == "missing" and self.reusable(row):
            notes.append("Reuse existing File:" + sorted(self.reusable(row))[0])
        aliases = sorted(self.aliases.get(row.get("sha256"), set()) - {row["name"]})
        return plain_text(
            "\n".join(
                [
                    row["name"],
                    self.file_label(row),
                    *notes,
                    *(str(x) for x in row["owners"]),
                    *(f"{role}: {path}" for path, role in row["sources"]),
                    *(f"Same PNG: {x}" for x in aliases),
                    str(row.get("error", "")).replace(
                        "Use --allow-download to fetch it.",
                        "Enable bundle downloads and check again.",
                    ),
                ]
            ).strip()
        )

    def preview(self):
        self.sequence += 1
        self.picture.display = False
        self.details.scroll_home(animate=False)
        row = self.current
        self.refresh_actions()
        self.details.border_title = "Client artwork"
        if not row:
            self.body.update(
                plain_text(self.notes if self.notes and not self.rows else "No matching files.")
            )
            return
        self.body.update(self.description(row))
        if row.get("sha256") and (
            row["status"] != "identical" or (self.folder / "images" / row["name"]).is_file()
        ):
            self.run_worker(partial(self.show_png, row, self.sequence), exclusive=True)

    async def show_png(self, row, sequence):
        try:
            await asyncio.sleep(0.06)
            # Leave space for the selected name and instructions below the image.
            height_limit = min(24, max(12, 2 * (self.details.content_size.height - 6)))
            width, height, image = await asyncio.to_thread(
                _picture, self.folder, row, bool(self.app.image_widget), height_limit
            )
            if sequence != self.sequence:
                return
            if self.app.image_widget:
                self.picture.styles.width = max(
                    1,
                    min(
                        self.details.content_size.width - 2,
                        round(width / self.app.cell_pixels),
                        round(height_limit * width / height),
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
        if (
            self.app.write_task
            or not self.is_active
            or event.option is not event.option_list.highlighted_option
        ):
            return
        if event.option_list is self.actions:
            if event.option_id == "include":
                self.toggle_current()
            elif event.option_id == "toggle":
                self.action_mark_all()
            elif event.option_id == "notes":
                self.app.push_screen(Readout("Artwork source notes", self.notes))
            elif event.option_id in {"show", "upload"}:
                self.action_upload()
        elif self.current:
            row = self.current
            remote = row["sha1"] if self.state(row) == "verified" else row.get("remote_sha1")
            details = self.description(row) + plain_text(
                f"\n\nWiki SHA-1: {remote or '—'}\nClient SHA-1: {row.get('sha1') or '—'}\n{self.folder}"
            )
            self.app.push_screen(Readout("Artwork details", details))

    def action_mark(self):
        if self.matches.has_focus and self.matches.reveal_highlight():
            self.toggle_current()

    def toggle_current(self):
        if self.current and not self.app.write_task:
            if self.state(self.current) != "missing":
                self.status.show(
                    "Already on wiki. Existing files cannot be replaced."
                    if self.current.get("remote_sha1") or self.state(self.current) == "verified"
                    else "Only missing client PNGs can be marked."
                )
                return
            reuse = self.reusable(self.current)
            if reuse:
                self.status.show(plain_text(f"Reuse File:{sorted(reuse)[0]} instead."), "warning")
                return
            self.status.show("")
            name = self.current["name"]
            if (
                self.choice(self.current)
                and (previous := self.chosen_name(self.current))
                and previous != name
            ):
                self.marked.remove(previous)
                self.status.show(plain_text(f"Switched upload name to {name}"))
            self.marked.symmetric_difference_update([name])
            self.filter()

    def action_mark_all(self):
        if (self.matches.has_focus or self.actions.has_focus) and not self.app.write_task:
            self.status.show("")
            verb, names = self.bulk()
            if verb == "Unmark":
                self.marked -= names
            else:
                self.marked |= names
                if any(self.choice(r) for r in self.filtered):
                    self.status.show("Shared PNGs need one filename. Choose those individually.")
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
        if self.hidden:
            self.before_search = next(
                row["name"] for row in self.rows if row["name"] in self.hidden
            )
            self.clear_filter()
            self.status.show("Filter cleared. Showing the first hidden mark.")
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
                self.matches.disabled = self.search.disabled = self.actions.disabled = True
                self.hint.update("")
                self.keys.update("Uploading · Wait for verification before quitting")
                self.app.write_task = asyncio.create_task(self.upload(login, names))

        self.app.push_screen(
            Confirm("Upload artwork?", message, f"Upload {count_text(len(names), 'file')}"),
            confirmed,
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
            self.status.show(
                f"Verified {count_text(len(verified), 'file')} on PoE2Wiki.", "success"
            )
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
            self.matches.disabled = self.search.disabled = self.actions.disabled = False
            self.filter()
            (self.matches if self.current else self.search).focus()

    def action_back(self):
        if self.app.write_task:
            return
        if self.search.display:
            self.clear_filter()
        elif self.unsaved_marks:
            self.app.push_screen(
                DiscardMarks(self.unsaved_marks),
                lambda discard: self.dismiss() if discard else None,
            )
        else:
            self.dismiss()

    @property
    def unsaved_marks(self) -> str:
        if self.marked:
            return f"{count_text(len(self.marked), 'artwork file')} will be unmarked."
        return ""
