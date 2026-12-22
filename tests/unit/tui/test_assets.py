"""Exercise live asset navigation with a simulated account and local PNGs only."""

import asyncio
import hashlib
import json
import shutil
from pathlib import Path
from typing import TYPE_CHECKING, cast
from unittest.mock import Mock

import pytest
from PIL import Image

from pypoe.game.source.builds import DEFAULT_BUILD
from pypoe.tui.calls import write_bytes, write_text
from pypoe.wiki.api import API_URL, WikiAPI
lazy from tests._native import Native

from . import (
    MockObject,
    action_label,
    attr,
    compositor,
    highlighted,
    pick_setting,
    rendered_color,
    review_metadata,
    screen_of,
    toggle_setting,
    typed_mock,
    wait_workers,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from textual.pilot import Pilot

    from pypoe.tui.browser import Browser
    from pypoe.tui.review import ReviewScreen
    from pypoe.tui.session import Session
    from pypoe.tui.shell import Shell
    from pypoe.wiki.release.review import Review

    Calls = list[tuple[tuple[str, ...], list[str] | list[dict[str, object]]]]


pytest.importorskip("textual")


_EXPECTED_PAIR = 2


@pytest.fixture
def editor(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Shell, MockObject]:
    from pypoe.tui.session import ReaderLogin, Session, Source
    from pypoe.tui.shell import Shell

    monkeypatch.chdir(tmp_path)
    session = Session(tmp_path / "prefs.ini")
    session.source = Source(2, tmp_path, DEFAULT_BUILD.value)
    api = typed_mock(Mock(spec=WikiAPI, site=session.source.site))
    api.image_for_sha1.return_value = None
    api.session = Mock()
    api.reader_name = "Editor"
    session.reader = ReaderLogin(
        "Editor@test",
        "secret",
        50,
        frozenset({"edit", "upload"}),
        cast("WikiAPI", cast("object", api)),
    )
    return Shell(session=session), api


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    output = tmp_path / "art"
    images = output / "images"
    images.mkdir(parents=True)
    rows: list[dict[str, object]] = []
    for name, state in [("Key.png", "missing"), ("Orb.png", "missing"), ("Gem.png", "different")]:
        path = images / name
        Image.new("RGBA", (10, 8), {"Orb.png": "blue", "Gem.png": "red"}.get(name, "green")).save(
            path
        )
        rows.append(
            {
                "name": name,
                "status": state,
                "sources": [["Art/Icon.dds", "inventory_icon"]],
                "owners": ["Example"],
                "remote_sha1": None if state == "missing" else "b" * 40,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "sha1": hashlib.sha1(path.read_bytes(), usedforsecurity=False).hexdigest(),
            }
        )
    write_text(
        output / "plan.json",
        json.dumps(
            {
                "format": 1,
                "wiki": API_URL,
                "build": DEFAULT_BUILD.value,
                "files": rows,
                "issues": [],
                "revisions": {},
            }
        ),
    )
    return output


def _json_object(raw: str | bytes) -> dict[str, object]:
    return cast("dict[str, object]", json.loads(raw))


def make_comparison(folder: Path, output: Path) -> None:
    output.mkdir(parents=True)
    assert shutil.copytree(folder, output / "artwork").exists()
    plan = (output / "artwork" / "plan.json").read_bytes()
    rows = cast("list[dict[str, str]]", _json_object(plan)["files"])
    changes = [
        {
            "topic": "artwork",
            "title": "File:" + row["name"],
            "page_id": 0,
            "revision": 0,
            "before": "",
            "after": "",
            "uploads": [{k: row[k] for k in ("name", "sha1", "sha256")}],
        }
        for row in rows
        if row["status"] == "missing"
    ]
    metadata = {
        **review_metadata(folder.parent),
        "topics": ["artwork"],
        "mode": "preview",
        "build": DEFAULT_BUILD.value,
        "run_id": output.name,
        "counts": {"artwork": {"artwork": len(changes)}},
        "completed": True,
        "artwork": {"plan_sha256": hashlib.sha256(plan).hexdigest()},
    }
    write_text(output / "report.json", json.dumps(metadata))
    (output / "todos.jsonl").touch()
    write_text(output / "plan.jsonl", "".join(json.dumps(change) + "\n" for change in changes))


def simulate(
    app: Shell, folder: Path
) -> list[tuple[tuple[str, ...], list[str] | list[dict[str, object]]]]:
    from pypoe.tui.runner import Result
    from pypoe.wiki.release.approval import read_approval

    calls: list[tuple[tuple[str, ...], list[str] | list[dict[str, object]]]] = []

    async def command(argv: tuple[str, ...], *, durable: bool = False) -> Result:
        await asyncio.sleep(0)
        assert durable
        assert argv[1] != "publish" or "--no-input" in argv
        output = app.session.reports / DEFAULT_BUILD.value / argv[argv.index("--run-id") + 1]
        if argv[1] == "compare":
            assert argv[:3] == ("wiki", "compare", "--live")
            assert "--login-reader" in argv
            assert "--check-existing" in argv
            assert "--create" not in argv
            drafts: list[dict[str, object]] = _draft_entries(argv) if "--draft" in argv else []
            calls.append((argv, drafts))
            make_comparison(folder, output)
        else:
            assert argv[:2] == ("wiki", "publish")
            approval = read_approval(Path(argv[2]), argv[argv.index("--sha256") + 1])
            files = approval.selection.uploads
            calls.append((argv, list(files)))
            assert len(files) == int(argv[argv.index("--limit") + 1])
            output.mkdir()
            write_text(
                output / "report.json",
                json.dumps(
                    {
                        "site": API_URL,
                        "game": 2,
                        "mode": "publish",
                        "topics": ["artwork"],
                        "run_id": output.name,
                        "build": DEFAULT_BUILD.value,
                        "reviewed": approval.reference,
                        "completed": True,
                        "counts": {},
                    }
                ),
            )
            (output / "todos.jsonl").touch()
            (output / "plan.jsonl").touch()
            first = next(iter(files))
            write_text(
                output / "coverage.jsonl",
                json.dumps(
                    {
                        "title": first,
                        "topic": "artwork",
                        "status": "verified",
                        "sha256": files[first].sha256,
                    }
                )
                + "\n"
                + json.dumps({"title": "File:" + first, "topic": "artwork", "status": "current"}),
            )
        return Result(0, b"", b"")

    app.runner = command
    return calls


def live_screen(app: Shell, folder: Path) -> ReviewScreen:
    from pypoe.tui.review import ReviewScreen
    from pypoe.wiki.contract import release_preview
    from pypoe.wiki.release.review import Review

    preview = release_preview(
        "artwork",
        titles=("Example",),
        patch=DEFAULT_BUILD.value,
        data_dir=folder.parent,
        state_dir=app.session.reports,
        live=True,
    )
    make_comparison(folder, preview.directory)
    return ReviewScreen(Review.read(preview.directory), 0, preview=preview)


@pytest.mark.parametrize("both", [False, True])
@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_one_step_live_check_and_reviewed_confirmation(
    editor: tuple[Shell, MockObject], folder: Path, *, both: bool
) -> None:
    from pypoe.tui.artwork import Artwork
    from pypoe.tui.publish import PublishBatch
    from pypoe.tui.review import ReviewScreen

    app, api = editor
    calls = simulate(app, folder)

    async with app.run_test(size=(102, 30)) as pilot:
        await pilot.press(*"artwork", "enter")
        form = screen_of(app.screen, Artwork)
        form.titles.value = "Key | Key"
        await pilot.press("enter")
        if app.write_task:
            await app.write_task
        await pilot.pause()
        screen = screen_of(app.screen, ReviewScreen)
        assert screen.selectable
        [(argv, drafts)] = calls
        assert not drafts
        assert "--allow-download" not in argv
        assert argv.count("--page") == 1
        assert len(screen.entries) == _EXPECTED_PAIR
        assert len(screen.review.references) == 1
        await pilot.press("space")
        if both:
            await pilot.press("down", "space")
        await pilot.press("tab", "enter")
        assert isinstance(app.screen, PublishBatch)
        batch = app.screen
        assert len(calls) == 1
        assert batch.actions.highlighted == 0
        await pilot.press("down", "enter")
        if app.write_task:
            await app.write_task
        await pilot.pause()
        assert calls[1][1] == (["Key.png", "Orb.png"] if both else ["Key.png"])
        review_screen = screen_of(app.screen, ReviewScreen)
        assert review_screen.publication
        assert any(row.status == "Artwork verified" for row in review_screen.entries)
        await pilot.press("escape")
        assert app.screen is screen
        assert [r.title for r in screen.chosen] == (["File:Orb.png"] if both else [])
        assert [r.title for r in screen.remaining] == ["File:Orb.png"]
        api.enable_edits.assert_not_called()
        api.upload_png.assert_not_called()


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_duplicate_names_and_current_files_never_bulk_uploaded(
    editor: tuple[Shell, MockObject], folder: Path
) -> None:
    app, _ = editor
    path = folder / "plan.json"
    plan = _json_object(path.read_text())
    files = cast("list[dict[str, str]]", plan["files"])
    first, second, other = files
    for key in ("sha1", "sha256"):
        second[key] = first[key]
    other["status"] = "pixel_match"
    write_text(path, json.dumps(plan))

    async with app.run_test(size=(102, 30)) as pilot:
        screen = live_screen(app, folder)
        await app.push_screen(screen)
        await pilot.pause()
        screen.action_mark_filtered()
        assert not screen.chosen
        await pilot.press("space", "down", "space")
        assert [row.title for row in screen.chosen] == ["File:Orb.png"]
        screen.switch("all")
        await pilot.press("end", "space")
        assert [row.title for row in screen.chosen] == ["File:Orb.png"]
        assert "Same pixels" in screen.entries[-1].detail()


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_mark_all_label_reports_skipped_duplicate_artwork(
    editor: tuple[Shell, MockObject], folder: Path
) -> None:
    app, _ = editor
    path = folder / "plan.json"
    plan = _json_object(path.read_text())
    files = cast("list[dict[str, str]]", plan["files"])
    first, second, _ = files
    for key in ("sha1", "sha256"):
        second[key] = first[key]
    files.extend(
        dict(first, name=f"Extra{i}.png", sha1=str(i) * 40, sha256=str(i) * 64) for i in (1, 2)
    )
    write_text(path, json.dumps(plan))

    async with app.run_test(size=(102, 30)) as pilot:
        screen = live_screen(app, folder)
        await app.push_screen(screen)
        await pilot.pause()
        assert action_label(screen.batch_actions, "toggle") == "Mark all except duplicates"
        screen.action_mark_filtered()
        assert {row.title for row in screen.chosen} == {"File:Extra1.png", "File:Extra2.png"}


@pytest.mark.shared_native
def test_saved_hash_mismatch_recovers_old_pixel_check_failure(
    native: Native | None, folder: Path
) -> None:
    from pypoe.wiki.artwork import read_image
    from pypoe.wiki.release.review import Review

    path = folder / "plan.json"
    plan = _json_object(path.read_text())
    files = cast("list[dict[str, str]]", plan["files"])
    files[-1].update(
        status="present", error="Pixels not compared: Wiki image changed during comparison"
    )
    write_text(path, json.dumps(plan))
    review = Review(folder)
    review.load_artwork(folder, saved=True)
    [issue] = review.problems
    assert not issue.selectable
    assert issue.title == "File:Gem.png"
    assert "File hashes differ" in issue.detail()
    assert "Pixels not compared" in issue.detail()
    assert read_image(*review.pictures(issue)[0]) == (folder / "images/Gem.png").read_bytes()
    if native is not None:
        assert native("review.artwork", str(folder), True) == [
            issue.title,
            issue.selectable,
            issue.detail(),
            str(folder / "images/Gem.png"),
        ]


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_offline_png_and_notes_are_read_only_and_checked(
    editor: tuple[Shell, MockObject], folder: Path
) -> None:
    from pypoe.tui.artwork import Artwork
    from pypoe.tui.picture import Picture
    from pypoe.tui.readout import Readout
    from pypoe.tui.review import ReviewScreen

    app, api = editor
    app.session.offline = True
    plan = folder / "plan.json"
    write_text(
        plan,
        json.dumps(_json_object(plan.read_text()) | {"issues": [["Example", "Check the mapping"]]}),
    )

    async with app.run_test(size=(102, 30)) as pilot:
        form = Artwork()
        await app.push_screen(form)
        form.open_saved(folder)
        await pilot.pause()
        screen = screen_of(app.screen, ReviewScreen)
        assert not screen.selectable
        assert screen.entries[0].detail() == "Check the mapping"
        await pilot.press("down", "space", "enter")
        await wait_workers(app)
        await pilot.pause()
        assert not screen.chosen
        assert isinstance(app.screen, Readout)
        readout = app.screen
        assert isinstance(readout.data, str)
        assert "Art/Icon.dds" in readout.data
        assert "Example" in readout.data
        assert "10 x 8" in str(readout.query_one(Picture).content)
        await pilot.press("escape")
        write_bytes(folder / "images" / "Key.png", b"tamper")
        await pilot.press("enter")
        await wait_workers(app)
        await pilot.pause()
        assert "changed since preview" in str(app.screen.query_one(Picture).content)
        api.upload_png.assert_not_called()
        api.file_states.assert_not_called()


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_new_draft_check_needs_no_live_article(
    editor: tuple[Shell, MockObject], folder: Path
) -> None:
    from pypoe.tui.artwork import Artwork

    app, _ = editor
    calls = simulate(app, folder)

    async with app.run_test(size=(102, 30)) as pilot:
        await app.push_screen(Artwork(title="New item", draft="{{Item}}"))
        await pilot.pause()
        if app.write_task:
            await app.write_task
        [(argv, drafts)] = calls
        assert "--page" not in argv
        payload = drafts[0]
        assert isinstance(payload, dict)
        assert payload["text"] == "{{Item}}"
        assert not _draft_exists(argv)


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_wiki_artwork_saved_offline(editor: tuple[Shell, MockObject], folder: Path) -> None:
    from pypoe.tui.artwork import Artwork
    from pypoe.tui.review import ReviewScreen
    from pypoe.tui.shell import destinations

    app, api = editor
    app.session.offline = True

    async with app.run_test(size=(102, 30)) as pilot:
        app.navigate("wiki")
        await pilot.pause()
        assert ("artwork", "Open saved artwork") in [
            (k, label) for k, label, _ in destinations(app.session)
        ]
        await pilot.press("slash", *"saved artwork")
        from pypoe.tui.wiki_updates import WikiUpdates

        updates = screen_of(app.screen, WikiUpdates)
        assert highlighted(updates.actions).id == "artwork"
        await pilot.press("enter")
        assert isinstance(app.screen, Artwork)
        form = app.screen
        form.output.value = str(folder)
        await pilot.press("ctrl+r")
        assert "Offline" in str(form.status.content)
        assert not form.controls.display
        await pilot.press("enter")
        assert isinstance(app.screen, ReviewScreen)
        api.snapshots.assert_not_called()
        api.file_states.assert_not_called()


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_review_artwork_only_for_checked_proposals(
    editor: tuple[Shell, MockObject], tmp_path: Path, folder: Path
) -> None:
    from pypoe.tui.review import ReviewScreen
    from pypoe.wiki.release.review import Decision, Review

    app = editor[0]
    calls = simulate(app, folder)
    path = tmp_path / "plan.jsonl"
    review = Review(
        tmp_path,
        report={
            "build": DEFAULT_BUILD.value,
            "topics": ["gems"],
            "mode": "preview",
            "completed": True,
        },
    )
    with path.open("wb") as file:
        for name in ["Ice", "Fire"]:
            line = (
                json.dumps({"title": name, "after": "new " + name, "before": "old"}) + "\n"
            ).encode()
            review.changes.append(
                Decision(name, "update", path, file.tell(), "gems", hashlib.sha256(line).digest())
            )
            assert file.write(line)
    screen = ReviewScreen(review, 0, history=True, marked={review.changes[1]})
    async with app.run_test(size=(102, 30)) as pilot:
        await app.push_screen(screen)
        await pilot.pause()
        await _exercise_review_marks(screen, pilot, review)
        await _exercise_review_download(app, pilot, screen, calls)
        await _exercise_changed_plan(editor, pilot, screen, calls, path)


async def _exercise_review_marks(screen: ReviewScreen, pilot: Pilot[None], review: Review) -> None:
    actions = screen.batch_actions
    await pilot.press("tab", "down", "down", "enter")
    assert len(screen.chosen) == _EXPECTED_PAIR
    assert action_label(actions) == "Unmark all"
    await pilot.press("enter")
    assert not screen.chosen
    assert action_label(actions) == "Mark all"
    await pilot.press("up", *"unmatched")
    assert "artwork" not in {o.id for o in actions.options}
    await pilot.press("tab")
    assert actions.has_focus
    assert not highlighted(actions).disabled
    await pilot.press("up")
    assert screen.search.has_focus
    await pilot.press("escape", "tab", *"ice upda")
    assert screen.search.has_focus
    assert screen.entries == [review.changes[0]]
    await pilot.press("escape", "down", "space", *"Ice")
    assert action_label(actions, "show") == "Show 1 hidden mark"
    assert action_label(actions, "artwork").endswith("all marks")
    await pilot.press("tab", "end", "up")
    assert actions.has_focus
    assert highlighted(actions).id == "artwork"
    assert "Local bundles only" in str(actions.get_option("artwork").prompt)


async def _exercise_review_download(
    app: Shell, pilot: Pilot[None], screen: ReviewScreen, calls: Calls
) -> None:
    from pypoe.tui.review import ReviewScreen

    actions = screen.batch_actions
    await pilot.press("f2")
    await pilot.pause()
    await pick_setting(app, pilot, "artwork_bundles", "download")
    await pilot.press("end", "enter")
    await pilot.pause()
    assert app.screen is screen
    assert actions.highlighted_option is actions.get_option("artwork")
    assert "Download missing bundles" in str(actions.get_option("artwork").prompt)
    await pilot.press("enter")
    if app.write_task:
        await app.write_task
    await pilot.pause()
    assert isinstance(app.screen, ReviewScreen)
    [(argv, raw_drafts)] = calls
    drafts = cast("list[dict[str, object]]", raw_drafts)
    assert "--allow-download" in argv
    assert [(r["title"], r["text"]) for r in drafts] == [("Fire", "new Fire")]
    await pilot.press("escape")
    assert app.screen is screen
    assert actions.has_focus
    assert screen.search.value == "Ice"
    assert highlighted(actions).id == "artwork"


async def _exercise_changed_plan(
    editor: tuple[Shell, MockObject],
    pilot: Pilot[None],
    screen: ReviewScreen,
    calls: Calls,
    path: Path,
) -> None:
    from pypoe.tui import artwork
    from pypoe.tui.review import ReviewScreen

    app, api = editor
    actions = screen.batch_actions
    original = await asyncio.to_thread(path.read_bytes)
    write_text(path, "changed")
    await pilot.press("enter")
    if app.write_task:
        await app.write_task
    await pilot.pause()
    assert isinstance(app.screen, artwork.Artwork)
    assert "changed" in str(app.screen.status.content)
    assert len(calls) == 1
    assert app.screen.controls.has_focus
    assert app.screen.controls.highlighted_option.prompt.label == "Retry artwork check online"
    write_bytes(path, original)
    await pilot.press("enter")
    if app.write_task:
        await app.write_task
    await pilot.pause()
    assert isinstance(app.screen, ReviewScreen)
    assert len(calls) == _EXPECTED_PAIR
    await pilot.press("escape")
    assert app.screen is screen
    assert highlighted(actions).id == "artwork"
    api.upload_png.assert_not_called()
    api.snapshots.assert_not_called()


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_bundle_switch_persists_without_saving_unrelated_changes(
    editor: tuple[Shell, MockObject],
) -> None:
    from pypoe.tui.artwork import Artwork
    from pypoe.tui.manage import Manage
    from pypoe.tui.session import Session

    app, api = editor
    session = app.session
    path = session.path
    assert path is not None
    write_text(path, "[Config]\nlanguage = French\n[Terminal]\nicons = minimal\n", encoding="utf-8")

    async with app.run_test(size=(102, 30)) as pilot:
        session.theme = "contrast"  # Pre-existing session change outside Settings
        form = Artwork()
        await app.push_screen(form)
        await pilot.pause()
        assert [o.id for o in form.controls.options] == ["check", "open"]
        for previous in [False, True]:
            assert session.artwork_download is previous
            assert session.artwork_bundle_label in str(form.controls.get_option("check").prompt)
            await pilot.press("f2")
            await pilot.pause()
            if previous:
                await pick_setting(app, pilot, "artwork_bundles", "local")
            else:
                await pick_setting(app, pilot, "artwork_bundles", "download")
            assert session.artwork_download is not previous
            await pilot.press("escape")
            assert session.artwork_download is previous
            assert app.screen is form
            await pilot.press("f2")
            await pilot.pause()
            if previous:
                await pick_setting(app, pilot, "artwork_bundles", "local")
            else:
                await pick_setting(app, pilot, "artwork_bundles", "download")
            settings = screen_of(app.screen, Manage)
            assert session.artwork_bundle_label in str(highlighted(settings.actions).prompt)
            await pilot.press("end", "enter")
            assert app.screen is form
            assert form.titles.has_focus
            assert session.artwork_bundle_label in str(form.controls.get_option("check").prompt)
            restored = Session(session.path)
            restored.discover()
            assert restored.artwork_download is not previous
            assert restored.icons == "minimal"
            assert restored.source.language == "French"
            assert restored.theme == "wraeclast"
            assert "theme" in session.changed_preferences()
            assert session.path is not None
            assert "poe2_data_dir" not in session.path.read_text()
        api.snapshots.assert_not_called()


def _populate_asset_names(session: Session) -> None:
    for kind in ("gem", "item", "unique", "table"):
        session.names[session.source, kind] = ["Ice Nova", "Ice Crash"] if kind == "gem" else []


def _theme_colors(screen: Browser) -> tuple[str, str]:
    from pypoe.tui.icons import icon_slot

    return (
        rendered_color(screen, "All resources", icon_slot("all")),
        rendered_color(screen, "Save as…", "Save as…"),
    )


async def _check_theme_panel_state(pilot: Pilot[None], screen: Browser, selected: int) -> None:
    await pilot.press("escape")
    await pilot.pause()
    assert screen.matches.display
    assert screen.search.display
    assert screen.search.value == "ice"
    assert screen.matches.highlighted == selected


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_settings_theme_change_refreshes_browser_header_and_actions(
    editor: tuple[Shell, MockObject],
) -> None:
    from pypoe.tui.browser import Browser
    from pypoe.tui.chrome import semantic_color
    from pypoe.tui.icons import icon_slot
    from pypoe.tui.runner import Result

    app, api = editor
    session = app.session

    async def run(_argv: tuple[str, ...], *, durable: bool = False) -> Result:
        await asyncio.sleep(0)
        del durable
        return Result(0, b"{{Item\n|name = Ice Nova\n}}\n", b"")

    app.runner = run
    app.gems = None
    _populate_asset_names(session)
    screen = Browser("all")

    async with app.run_test(size=(120, 36)) as pilot:
        await app.push_screen(screen)
        await wait_workers(app)
        await pilot.pause()
        await pilot.press("i", "c", "e")
        await wait_workers(app)
        await pilot.pause()
        await pilot.press("down", "down")
        await pilot.pause()
        selected = screen.filtered.index(("gem", "Ice Crash"))
        assert screen.matches.highlighted == selected
        await pilot.press("enter")
        await wait_workers(app)
        await pilot.pause()
        assert screen.search.value == "ice"
        assert screen.current == ("gem", "Ice Crash")

        before = _theme_colors(screen)
        assert before == (semantic_color("all"), semantic_color("save"))
        await toggle_setting(app, pilot, "theme")
        assert app.screen is screen
        assert session.theme == "contrast"
        assert screen.search.value == "ice"
        assert screen.current == ("gem", "Ice Crash")
        assert screen.matches.highlighted == selected
        after = _theme_colors(screen)
        assert after == (semantic_color("all"), semantic_color("save"))
        assert after != before
        await _check_theme_panel_state(pilot, screen, selected)
        row = next(line for line in compositor(screen).render_strips() if "Ice Crash" in line.text)
        badge = next(item for item in row if icon_slot("gem") in item.text)
        assert badge.style is not None
        assert badge.style.color is not None
        assert badge.style.color.get_truecolor().hex == semantic_color("gem")
    api.snapshots.assert_not_called()


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_settings_theme_change_refreshes_artwork_and_asset_review(
    editor: tuple[Shell, MockObject],
) -> None:
    from pypoe.tui.artwork import Artwork
    from pypoe.tui.chrome import semantic_color
    from pypoe.tui.icons import icon_slot

    app, _ = editor
    app.session.offline = True

    async with app.run_test(size=(102, 30)) as pilot:
        artwork = Artwork()
        await app.push_screen(artwork)
        await pilot.pause()
        before = rendered_color(artwork, "Open saved artwork", icon_slot("wiki"))
        await toggle_setting(app, pilot, "theme")
        assert app.screen is artwork
        assert app.session.theme == "contrast"
        after = rendered_color(artwork, "Open saved artwork", icon_slot("wiki"))
        assert after == semantic_color("wiki")
        assert after != before
        await pilot.press("escape")
        await pilot.pause()
        assert app.screen is not artwork


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_theme_and_icon_change_refresh_proposed_artwork_retry(
    editor: tuple[Shell, MockObject],
) -> None:
    from pypoe.tui.artwork import Artwork
    from pypoe.tui.chrome import semantic_color
    from pypoe.tui.icons import icon_slot

    app, _ = editor

    async with app.run_test(size=(102, 30)) as pilot:
        artwork = Artwork(title="New item", draft="{{Item}}", build="other")
        await app.push_screen(artwork)
        await pilot.pause()
        assert artwork.controls.display
        assert action_label(artwork.controls) == "Retry artwork check online"
        before = rendered_color(artwork, "Retry artwork check online", "Retry artwork check online")
        old_icon = icon_slot("run")
        await toggle_setting(app, pilot, "theme")
        assert app.screen is artwork
        assert app.session.theme == "contrast"
        after = rendered_color(artwork, "Retry artwork check online", "Retry artwork check online")
        assert after == semantic_color("run")
        assert after != before
        await toggle_setting(app, pilot, "icons", presses=2)
        assert app.screen is artwork
        assert app.session.icons == "minimal"
        line = next(
            line
            for line in compositor(artwork).render_strips()
            if "Retry artwork check online" in line.text
        )
        assert old_icon not in line.text


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_proposed_artwork_check_runs_after_returning_from_settings(
    editor: tuple[Shell, MockObject],
) -> None:
    from pypoe.tui.artwork import Artwork

    app, _ = editor

    async with app.run_test(size=(102, 30)) as pilot:
        artwork = Artwork(title="New item", draft="{{Item}}", build="other")
        await app.push_screen(artwork)
        await pilot.press("f2")
        assert app.screen is not artwork
        await pilot.pause()
        await pilot.press("escape")
        await pilot.pause()
        assert app.screen is artwork
        assert artwork.controls.display
        assert action_label(artwork.controls) == "Retry artwork check online"
        assert "matching PoE 2 build" in str(artwork.status.content)


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_held_preview_cannot_be_forwarded_as_unheld_artwork(
    editor: tuple[Shell, MockObject],
) -> None:
    from pypoe.tui.browser import Browser
    from pypoe.tui.runner import LIMIT, Result

    app, api = editor
    draft = b"{{Item\n|name = Ice Nova\n}}"
    hold = "Review Ice Nova · Missing field".encode()
    app.gems = None
    app.session.names[app.session.source, "gem"] = ["Ice Nova"]

    async def run(argv: tuple[str, ...], *, durable: bool = False) -> Result:
        del argv, durable
        await asyncio.sleep(0)
        return Result(0, draft, hold)

    app.runner = run

    async with app.run_test(size=(102, 30)) as pilot:
        menu = Browser("gem")
        await app.push_screen(menu)
        await pilot.press("enter")
        await wait_workers(app)
        assert menu.current == ("gem", "Ice Nova")
        current = menu.current
        assert current is not None
        for diagnostics, reason in (
            (hold, "Missing field"),
            (b"x" * 19000 + b"\n" + hold, "Missing field"),
            (b"x" * LIMIT, "truncated"),
        ):
            display = cast(
                "Callable[[object, object, object], None]",
                attr(menu, "_display_preview"),
            )
            display(current, Result(0, draft, diagnostics), None)
            assert reason in menu.review_warning
            keys = {action.key for action in menu.available_actions()}
            assert {"draft", "save"} <= keys
            assert "artwork" not in keys
            menu.action_artwork()
            assert app.screen is menu
        display(current, Result(0, draft, b"Informational"), None)
        assert "artwork" in {action.key for action in menu.available_actions()}
        api.file_states.assert_not_called()


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_only_settings_changes_artwork_policy_and_action_keeps_focus(
    editor: tuple[Shell, MockObject],
) -> None:
    from pypoe.tui.browser import Browser
    from pypoe.tui.manage import Manage
    from pypoe.tui.runner import Result
    from pypoe.tui.shell import destinations

    app, api = editor

    async def run(argv: tuple[str, ...], *, durable: bool = False) -> Result:
        del argv, durable
        await asyncio.sleep(0)
        return Result(0, b"{{Item\n|name = Ice Nova\n}}", b"")

    app.runner = run
    app.gems = None
    app.session.names[app.session.source, "gem"] = ["Ice Nova"]

    async with app.run_test(size=(102, 30)) as pilot:
        menu = Browser("gem")
        await app.push_screen(menu)
        await pilot.press("enter")
        await wait_workers(app)
        await pilot.press("down", "down", "f2")
        settings = screen_of(app.screen, Manage)
        ids = [
            row.id
            for row in settings.actions.options
            if row.id and row.id not in {"cancel", "save"}
        ]
        indexed = [key for key, _, _ in destinations(app.session) if key.startswith("setting:")]
        assert indexed == [f"setting:{key}" for key in ids]
        await pick_setting(app, pilot, "artwork_bundles", "download")
        await pilot.press("end", "enter")
        await pilot.pause()
        assert app.screen is menu
        option = menu.actions.highlighted_option
        assert option is not None
        assert option.id == "artwork"
        assert app.session.artwork_download
        assert "Download missing" in str(option.prompt)
        app.session.offline = True
        assert {
            "setting:language",
            "setting:theme",
            "setting:icons",
            "setting:artwork_bundles",
            "setting:account",
            "setting:reference",
        } <= {key for key, _, _ in destinations(app.session)}
        api.file_states.assert_not_called()
        api.snapshots.assert_not_called()


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_quit_warns_once_for_all_nested_reviews_and_cancel_preserves_both(
    editor: tuple[Shell, MockObject], folder: Path
) -> None:
    from pypoe.tui.controls import Confirm
    from pypoe.tui.review import ReviewScreen
    from pypoe.wiki.release.review import Review

    app, api = editor

    async with app.run_test(size=(102, 30)) as pilot:
        articles = ReviewScreen(Review(folder), 0)
        await app.push_screen(articles)
        articles.chosen.add(Mock())
        art = live_screen(app, folder)
        await app.push_screen(art)
        await pilot.press("space", "ctrl+q")
        dialog = screen_of(app.screen, Confirm)
        assert dialog.actions.highlighted == 0
        assert "article marks" in dialog.message
        assert "file marks" in dialog.message
        await pilot.press("ctrl+q")
        assert app.screen is dialog
        await pilot.press("enter")
        assert app.screen is art
        assert [d.title for d in art.chosen] == ["File:Key.png"]
        assert articles.chosen
        await pilot.press("escape")
        current = screen_of(app.screen, Confirm)
        assert "article marks" not in current.message
        await pilot.press("down", "enter")
        assert app.screen is articles
        assert articles.chosen
        api.upload_png.assert_not_called()


@pytest.mark.parametrize("offline", [True, False])
@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_open_saved_artwork_is_separate_from_online_check(
    editor: tuple[Shell, MockObject], folder: Path, *, offline: bool
) -> None:
    from pypoe.tui.artwork import Artwork
    from pypoe.tui.choices import LocalPath
    from pypoe.tui.controls import SingleInput
    from pypoe.tui.review import ReviewScreen

    app, api = editor
    app.session.offline = offline

    async with app.run_test(size=(102, 30)) as pilot:
        form = Artwork()
        await app.push_screen(form)
        await pilot.pause()
        if offline:
            assert list(form.query(SingleInput)) == [form.output]
            assert form.output.has_focus
            assert not form.output.value
            assert "Enter Open saved" in str(form.hint.content)
            await pilot.press("enter")
            assert form.status.has_class("error")
            assert "Choose a local" in str(form.status.content)
        else:
            assert form.titles.has_focus
            assert "Enter Check artwork online" in str(form.hint.content)
            form.titles.value = "Do not check this page"
            await pilot.press("shift+tab", "down")
            assert form.controls.highlighted_option is form.controls.get_option("open")
            await pilot.press("enter")
            assert isinstance(app.screen, LocalPath)
        focused = app.focused
        assert isinstance(focused, SingleInput)
        focused.value = f'"{folder / "plan.json"}"'
        await pilot.press("enter")
        assert isinstance(app.screen, ReviewScreen)
        assert app.screen.review.directory == folder
        await pilot.pause()
        assert app.screen.history
        assert not app.screen.selectable
        assert "read-only" in app.screen.help_text
        assert app.screen.review.report["build"] == DEFAULT_BUILD.value
        api.snapshots.assert_not_called()
        api.file_states.assert_not_called()


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_browser_hides_artwork_action_without_local_build(
    editor: tuple[Shell, MockObject],
) -> None:
    from pypoe.tui.browser import Browser
    from pypoe.tui.runner import Result
    from pypoe.tui.session import Source

    app, _ = editor
    session = app.session
    session.source = Source(2)

    async def run(argv: tuple[str, ...], *, durable: bool = False) -> Result:
        await asyncio.sleep(0)
        del durable
        if argv[1] == "find":
            return Result(0, b"Ice Nova\n", b"")
        return Result(0, b"{{Item\n|name = Ice Nova\n}}\n", b"")

    app.runner = run
    app.gems = None
    session.names[session.source, "unique"] = ["Ice Nova"]
    screen = Browser("unique")

    async with app.run_test(size=(120, 36)) as pilot:
        await app.push_screen(screen)
        await wait_workers(app)
        await pilot.pause()
        await pilot.press(*"ice")
        await wait_workers(app)
        await pilot.pause()
        await pilot.press("enter")
        await wait_workers(app)
        await pilot.pause()
        assert screen.ready
        assert screen.draft
        ids = {option.id for option in screen.actions.options if option.id}
        assert "draft" in ids
        assert "artwork" not in ids


def _draft_entries(argv: tuple[str, ...]) -> list[dict[str, object]]:
    path = Path(argv[argv.index("--draft") + 1])
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def _draft_exists(argv: tuple[str, ...]) -> bool:
    return Path(argv[argv.index("--draft") + 1]).exists()
