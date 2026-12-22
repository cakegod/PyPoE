"""Reopen local comparisons without trusting saved data or losing the user's place."""

import asyncio
import hashlib
import json
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, NoReturn, TypedDict, Unpack, cast

import pytest

from pypoe.tui.calls import write_bytes, write_text
from pypoe.wiki.release.review import Decision, PublicationStatus, Review, SavedSelection
from pypoe.wiki.sites import POE1, POE2
lazy from tests._native import Native

from . import (
    action_label,
    attr,
    compositor,
    highlighted,
    rendered_color,
    screen_of,
    toggle_setting,
    wait_workers,
)

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from textual.pilot import Pilot
    from textual.widget import Widget
    from textual_image.widget import AutoImage, SixelImage, TGPImage

    from pypoe.tui.apptypes import TuiApp
    from pypoe.tui.review import ReviewScreen
    from pypoe.tui.runner import Result
    from pypoe.tui.session import Session
    from pypoe.wiki.contract import ReleasePreview
    from pypoe.wiki.sites import Site

    from .helpers import ShellT

BUILD = "1.0.0.2.8"


_MIN_LABELS = 2
_MIN_SCROLL_Y = 50
_EXPECTED_CALLS = 2
_EXPECTED_CHOSEN = 2
_MIN_RESULTS_WIDTH = 220
_MAX_DIFF_ROW = 60
_EXPECTED_RENDERED_GLYPHS = 40
_MIN_IMAGE_HEIGHT = 5
_EXPECTED_SENT_TWO = 2
_EXPECTED_SENT_THREE = 3
_EXPECTED_SENT_FOUR = 4


class _BadFilters(TypedDict, total=False):
    fields: dict[str, object]
    modules: list[object]
    series_id: int
    topics: list[object]


def comparison(
    root: Path, name: str = "run", *, count: int = 2, warnings: int = 0, **extra: object
) -> Path:
    folder = root / BUILD / name
    folder.mkdir(parents=True)
    metadata = {
        "mode": "preview",
        "run_id": name,
        "topics": ["mods"],
        "build": BUILD,
        "completed": True,
        "counts": {"mods": {"update": count, "review": warnings}},
        **extra,
    }
    write_text(folder / "report.json", json.dumps(metadata))
    write_text(
        folder / "plan.jsonl",
        "".join(
            json.dumps(
                {
                    "title": f"Mod {i:03}",
                    **({"site": metadata["site"]} if "site" in metadata else {}),
                    "topic": "mods",
                    "page_id": i + 1,
                    "revision": 1,
                    "before": "old",
                    "after": f"new {i}",
                }
            )
            + "\n"
            for i in range(count)
        ),
    )
    write_text(
        folder / "todos.jsonl",
        "".join(
            json.dumps({"title": f"Check {i}", "topic": "mods", "status": "review"}) + "\n"
            for i in range(warnings)
        ),
    )
    return folder


@pytest.fixture
def shell(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ShellT:
    pytest.importorskip("textual")
    from pypoe.tui.session import Session, Source
    from pypoe.tui.shell import Shell

    async def unexpected(*args: object, **kwargs: object) -> Result:
        await asyncio.sleep(0)
        del kwargs
        pytest.fail(f"Unexpected dispatch: {args}")

    monkeypatch.chdir(tmp_path)
    session = Session(tmp_path / "test.ini", offline=True)
    session.source = Source(2, tmp_path.resolve(), BUILD)
    return Shell(session=session, runner=unexpected)


def _prepare_artwork_review(folder: Path, name: str, state: str, *, confirmed: bool) -> None:
    from PIL import Image

    from pypoe.wiki.artwork import write_plan

    image: dict[str, object] = {
        "name": name,
        "status": state,
        "owners": ["Resin"],
        "sources": [["Art/Resin.dds", "inventory_icon"]],
    }
    art = folder / "artwork"
    for subdir, prefix, color in [(art, "", "red"), (art / "wiki", "wiki_", "green")]:
        if prefix and not confirmed:
            continue
        path = subdir / "images" / name
        path.parent.mkdir(parents=True)
        Image.new("RGB", (108, 108), color).save(path)
        image[prefix + "sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        image["remote_sha1" if prefix else "sha1"] = hashlib.sha1(
            path.read_bytes(), usedforsecurity=False
        ).hexdigest()
    digest = write_plan(art, {"format": 1, "build": BUILD, "wiki": POE2.api, "files": [image]})
    report = cast("dict[str, object]", json.loads((folder / "report.json").read_text()))
    report.update(
        artwork={"plan_sha256": digest},
        counts={"items": {"review": 1, "current": 1}, "artwork": {"review": 1}},
    )
    write_text(folder / "report.json", json.dumps(report))
    write_text(
        folder / "coverage.jsonl",
        json.dumps(
            {
                "title": "Resin",
                "topic": "items",
                "status": "current",
                "class_id": "StackableCurrency",
            }
        ),
    )
    write_text(
        folder / "todos.jsonl",
        "\n".join(
            map(
                json.dumps,
                [
                    {
                        "title": "Resin",
                        "topic": "items",
                        "status": "review",
                        "reason": "No matching QuestItems.dat64 record",
                    },
                    {
                        "title": "File:" + name,
                        "topic": "artwork",
                        "status": "review",
                        "reason": "The image pixels differ",
                        "reason_code": state,
                    },
                ],
            )
        ),
    )


@pytest.mark.parametrize("confirmed", [True, False])
@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_artwork_is_visible_beside_current_text_and_unrelated_quest_warning(
    shell: ShellT, tmp_path: Path, *, confirmed: bool
) -> None:
    from pypoe.tui.readout import Readout
    from pypoe.tui.review import ReviewScreen

    folder = comparison(tmp_path, topics=["items"], count=1)
    name = "Resin inventory icon.png"
    state = "pixel_mismatch" if confirmed else "different"
    _prepare_artwork_review(folder, name, state, confirmed=confirmed)
    review = Review.read(folder)
    assert review.completed
    screen = ReviewScreen(review, 0, history=True)

    def visible() -> str:
        return "\n".join(s.text for s in compositor(shell.screen).render_strips())

    async with shell.run_test(size=(102, 30)) as pilot:
        await shell.push_screen(screen)
        await pilot.press(*"Resin")
        await pilot.pause()
        assert ("Art differs" if confirmed else "Check art") in visible()
        assert "Text OK" in visible()
        assert "Currency" in visible()
        assert "Preview artwork" in visible()
        assert not screen.bulk_rows
        screen.results = screen.results.focus()
        await pilot.press("enter")
        await wait_workers(shell)
        await pilot.pause()
        assert isinstance(shell.screen, Readout)
        assert "Client · " + name in visible()
        assert ("Wiki · " + name in visible()) == confirmed
        from pypoe.tui.chrome import semantic_color

        assert rendered_color(shell.screen, "Client · ", "Client") == semantic_color("active")
        assert rendered_color(shell.screen, "How to resolve", "How to resolve") == semantic_color(
            "active"
        )
        if confirmed:
            assert rendered_color(shell.screen, "Wiki · ", "Wiki") == semantic_color("run")
        await pilot.press("escape")
        assert action_label(screen.batch_actions, "images") == "Artwork (1)"
        from pypoe.tui.icons import icon

        assert icon("images").strip()
        assert icon("verify").strip()
        screen.switch("images")
        await pilot.pause()
        assert [row.title for row in screen.entries] == ["File:" + name]
        screen.switch("warnings")
        await pilot.pause()
        assert "Quest data" in visible()
        assert name in visible()


@pytest.mark.parametrize("icons", ["unicode", "minimal"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_conflict_details_share_theme_icons_and_keep_wiki_markup_literal(
    shell: ShellT, tmp_path: Path, icons: str
) -> None:
    from pypoe.tui.chrome import semantic_color
    from pypoe.tui.icons import icon
    from pypoe.tui.readout import Readout
    from pypoe.tui.review import ReviewScreen

    shell.session.icons = icons
    folder = comparison(tmp_path, count=0)
    warning = {
        "topic": "items",
        "status": "conflict",
        "title": "Sample",
        "revision": 7,
        "confirmed_revision": 5,
        "confirmed_build": "1.0",
        "game_id": "Key",
        "conflicts": {"implicit1": {"confirmed": "one", "wiki": "[bold]two", "proposed": "three"}},
        "diff": "-old\n+new",
    }
    write_text(folder / "todos.jsonl", json.dumps(warning))
    screen = ReviewScreen(Review.read(folder), 1)
    async with shell.run_test(size=(120, 35)) as pilot:
        await shell.push_screen(screen)
        await pilot.press("enter")
        await wait_workers(shell)
        await pilot.pause()
        detail = shell.screen
        assert isinstance(detail, Readout)
        assert detail.heading_bar.kind == "warning"
        content = str(detail.content_text.content)
        assert "[bold]two" in content
        assert "How to resolve" in content
        assert icon("wiki") in content if icons == "unicode" else "▤" not in content
        for value, label, kind in [
            ("one", "Confirmed", "secondary"),
            ("[bold]two", "Wiki", "run"),
            ("three", "Proposed", "active"),
            ("-old", "-old", "error"),
            ("+new", "+new", "success"),
        ]:
            assert rendered_color(shell.screen, value, label) == semantic_color(kind)


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_compare_options_are_on_the_task_form(shell: ShellT) -> None:
    from pypoe.tui.wiki_updates import WikiTask

    session = shell.session
    session.wiki_copy = wiki_copy(session)
    form = WikiTask(session.source, "area", export=False)

    async with shell.run_test(size=(102, 30)) as pilot:
        await shell.push_screen(form)
        await pilot.pause()
        assert [o.id for o in form.actions.options] == [
            "copies",
            "create",
            "folder",
            "details",
            "run",
        ]
        assert form.create
        assert "--create" in form.request().argv
        await pilot.press("home", "down", "enter")
        assert not form.create
        assert "--create" not in form.request().argv
        await pilot.press("enter")
        assert form.create
        assert "--create" in form.request().argv
        assert not hasattr(session, "wiki_options")


@pytest.mark.parametrize("bad_count", [True, -1, 0.3, "1", None, []])
@pytest.mark.shared_native
def test_bad_counts_keep_readable_diffs_but_disable_selection(
    native: Native | None, tmp_path: Path, bad_count: object
) -> None:
    folder = comparison(tmp_path, counts={"mods": {"current": bad_count}})
    review = Review.read(folder)
    assert not review.completed
    assert "report.json" in review.errors[0]
    assert "+new 1" in review.changes[1].detail()
    with pytest.raises(ValueError, match="completed preview"):
        assert review.save_selection(review.changes)
    if native is not None:
        assert native("review.read", str(review.directory)) == [
            review.completed,
            review.errors,
            [[r.title, r.selectable, r.detail()] for r in review.changes],
            [r.title for r in review.problems],
        ]


_BAD_FILTERS: list[_BadFilters] = [
    {"fields": {}},
    {"modules": [None]},
    {"series_id": 1},
    {"topics": [cast("object", [])]},
]


@pytest.mark.parametrize("bad", _BAD_FILTERS)
@pytest.mark.shared_native
def test_bad_history_filters_cannot_expand_a_recheck(
    native: Native | None, tmp_path: Path, bad: _BadFilters
) -> None:
    review = Review.read(comparison(tmp_path, **bad))
    assert review.errors
    assert not review.completed
    if native is not None:
        assert native("review.read", str(review.directory)) == [
            review.completed,
            review.errors,
            [[r.title, r.selectable, r.detail()] for r in review.changes],
            [r.title for r in review.problems],
        ]


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_damaged_history_is_not_a_clean_comparison(shell: ShellT) -> None:
    from pypoe.tui.review import ReviewScreen
    from pypoe.tui.wiki_library import History

    root = shell.session.reports
    assert comparison(root, "bad", count=0, counts={"mods": {"current": True}}).is_dir()
    assert comparison(root, "short", count=0, counts={"mods": {"current": 3, "update": 1}}).is_dir()
    ok = comparison(root, "ok", count=0, counts={"mods": {"current": 3}})
    write_text(
        ok / "coverage.jsonl",
        "".join(
            json.dumps({"title": f"Mod {i}", "topic": "mods", "status": "current"}) + "\n"
            for i in range(3)
        ),
    )
    unreadable = comparison(root, "broken")
    write_text(unreadable / "report.json", "[" * 1200 + "]" * 1200)

    async with shell.run_test(size=(102, 30)) as pilot:
        history = History()
        await shell.push_screen(history)
        for name in ("bad", "short", "ok"):
            key = next(k for k, (f, _) in history.files.items() if f.name == name)
            history.actions.restore(key)
            await pilot.pause()
            await pilot.press("enter")
            await wait_workers(shell)
            await pilot.pause()
            view = shell.screen
            assert isinstance(view, ReviewScreen)
            assert ("up to date" in str(view.status.content)) == (name == "ok")
            assert view.status.has_class("success" if name == "ok" else "error")
            await pilot.press("escape")


@pytest.mark.parametrize(
    ("statuses", "expected", "level"),
    [
        (["Published"], "Published 1 article", "success"),
        (["Saved with errors"], "1 article saved with errors", "error"),
        (
            ["Published", "Saved with errors", "Unverified"],
            "Published 1 article · 1 article saved with errors · Check 1 article",
            "warning",
        ),
        (
            ["Saved with errors", "Saved with errors", "Current"],
            "2 articles saved with errors · 1 already up to date",
            "warning",
        ),
    ],
)
@pytest.mark.shared_native
def test_publication_summary_names_saved_with_errors(
    native: Native | None, statuses: list[str], expected: str, level: str
) -> None:
    from pypoe.tui.review import publication_summary

    results = [
        Decision(f"Page {i}", status, Path("plan.jsonl"), 0, "items", b"")
        for i, status in enumerate(statuses)
    ]
    assert publication_summary(results) == (expected, level)
    if native is not None:
        assert native("review.summary", statuses) == [expected, level]


@pytest.mark.shared_native
def test_every_publication_status_has_an_explicit_glyph(native: Native | None) -> None:
    from pypoe.tui import review as review_module
    from pypoe.tui.review import row_glyph

    row_glyphs = cast("dict[object, str]", attr(review_module, "_ROW_GLYPHS"))

    expected = {
        PublicationStatus.PUBLISHED: "success",
        PublicationStatus.PENDING: "warning",
        PublicationStatus.CURRENT: "success",
        PublicationStatus.ARTWORK_VERIFIED: "success",
        PublicationStatus.SAVED_WITH_ERRORS: "error",
        PublicationStatus.UNVERIFIED: "warning",
        PublicationStatus.BLOCKED: "warning",
        PublicationStatus.FAILED: "error",
    }
    assert {status: row_glyph(status) for status in PublicationStatus} == expected
    assert {status.casefold() for status in PublicationStatus} <= row_glyphs.keys()
    assert row_glyph("published") == "success"
    assert row_glyph("saved with errors") == "error"
    assert row_glyph("Update") == "changed"
    assert row_glyph("Needs art") == "warning"
    assert row_glyph("Present") == "warning"
    assert row_glyph("Unknown") == "error"
    if native is not None:
        for label in [
            *PublicationStatus,
            "published",
            "saved with errors",
            "Update",
            "Needs art",
            "Present",
            "Unknown",
        ]:
            assert native("review.glyph", label) == row_glyph(label)


@pytest.mark.parametrize("icons", ["nerd", "minimal"])
@pytest.mark.parametrize("status", list(PublicationStatus))
@pytest.mark.shared_native
async def test_outcome_row_renders_status_glyph_and_color(
    native: Native | None, shell: ShellT, tmp_path: Path, icons: str, status: PublicationStatus
) -> None:
    from pypoe.tui.chrome import semantic_color
    from pypoe.tui.icons import ICONS, icon_slot
    from pypoe.tui.review import row_glyph

    async def check(pilot: Pilot[None], screen: ReviewScreen) -> None:
        if icons == "minimal":
            await toggle_setting(shell, pilot, "icons", presses=2)
            assert shell.screen is screen
            assert shell.session.icons == "minimal"
        glyph = row_glyph(status)
        slot = icon_slot(glyph)
        assert slot == ICONS[glyph][icons != "nerd"] + " "
        if native is not None:
            assert native("review.row", status, icons, shell.session.theme) == [
                slot,
                semantic_color(glyph),
                screen.display_status(screen.entries[0]),
            ]
        line = screen.results.render_line(0)
        assert slot in line.text
        for text in (slot, " " + screen.display_status(screen.entries[0])):
            segment = next(segment for segment in line if text in segment.text)
            style = segment.style
            assert style is not None
            color = style.color
            assert color is not None
            assert color.get_truecolor().hex == semantic_color(glyph)

    await review_view(shell, tmp_path, check, status=status)


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_icon_change_refreshes_outcome_row_glyph(shell: ShellT, tmp_path: Path) -> None:
    from pypoe.tui.icons import icon_slot
    from pypoe.tui.review import row_glyph

    async def check(pilot: Pilot[None], screen: ReviewScreen) -> None:
        def status_line() -> str:
            return next(
                line.text
                for line in compositor(screen).render_strips()
                if "Published 1 article" in line.text
            )

        nerd = icon_slot(row_glyph(PublicationStatus.PUBLISHED))
        assert nerd in screen.results.render_line(0).text
        assert nerd in status_line()
        await toggle_setting(shell, pilot, "icons", presses=2)
        assert shell.screen is screen
        assert shell.session.icons == "minimal"
        minimal = icon_slot(row_glyph(PublicationStatus.PUBLISHED))
        assert minimal != nerd
        assert minimal in screen.results.render_line(0).text
        assert minimal in status_line()

    await review_view(shell, tmp_path, check, status=PublicationStatus.PUBLISHED)


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_theme_change_refreshes_outcome_row_and_action_colors(
    shell: ShellT, tmp_path: Path
) -> None:
    from pypoe.tui.chrome import semantic_color
    from pypoe.tui.icons import icon_slot
    from pypoe.tui.review import row_glyph

    status = PublicationStatus.FAILED

    async def check(pilot: Pilot[None], screen: ReviewScreen) -> None:
        glyph = row_glyph(status)
        slot = icon_slot(glyph)
        labels = (" " + screen.display_status(screen.entries[0]),)

        def colors() -> tuple[dict[str, str], dict[str, str]]:
            line = screen.results.render_line(0)
            row: dict[str, str] = {}
            for text in (slot, *labels):
                segment = next(s for s in line if text in s.text)
                style = segment.style
                assert style is not None
                color = style.color
                assert color is not None
                row[text] = color.get_truecolor().hex
            actions: dict[str, str] = {}
            for i, key, label in ((0, "back", "Back to review"), (1, "files", "View reports")):
                segment = next(s for s in screen.batch_actions.render_line(i) if label in s.text)
                style = segment.style
                assert style is not None
                color = style.color
                assert color is not None
                actions[key] = color.get_truecolor().hex
            return row, actions

        before, actions_before = colors()
        assert before == {text: semantic_color(glyph) for text in (slot, *labels)}
        await toggle_setting(shell, pilot, "theme")
        assert shell.screen is screen
        assert shell.session.theme == "contrast"
        after, actions_after = colors()
        assert after == {text: semantic_color(glyph) for text in (slot, *labels)}
        assert actions_after == {key: semantic_color(key) for key in ("back", "files")}
        assert after != before
        assert actions_after != actions_before

    await review_view(shell, tmp_path, check, status=status)


@pytest.mark.shared_native
def test_bad_plan_does_not_hide_earlier_diffs(native: Native | None, tmp_path: Path) -> None:
    folder = comparison(tmp_path)
    plan = folder / "plan.jsonl"
    first, second = plan.read_text().splitlines()
    write_text(plan, first + "\n" + json.dumps(json.loads(second) | {"before": None}))
    review = Review.read(folder)
    assert not review.completed
    assert "plan.jsonl" in review.errors[0]
    assert len(review.changes) == 1
    assert "+new 0" in review.changes[0].detail()
    if native is not None:
        assert native("review.read", str(review.directory)) == [
            review.completed,
            review.errors,
            [[r.title, r.selectable, r.detail()] for r in review.changes],
            [r.title for r in review.problems],
        ]


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_history_orders_instants_and_numbers_and_preserves_selection(shell: ShellT) -> None:
    from pypoe.tui.wiki_library import History

    root = shell.session.reports
    older = comparison(root, "zzz", finished="2026-12-15T13:59:59+02:00")
    first = comparison(root, "earlier", finished="2026-12-15T12:00:00.002Z")
    last = comparison(root, "later", finished="2026-12-15T12:00:00.123Z")
    for number in ("", "-9", "-10", "-11"):
        (last / f"reviewed{number}.jsonl").touch()

    async with shell.run_test(size=(102, 30)) as pilot:
        history = History()
        await shell.push_screen(history)
        await pilot.pause()
        assert [folder for folder, _ in history.files.values()] == [last] * 5 + [first, older]
        assert [path.stem for _, path in history.files.values() if path] == [
            "reviewed-11",
            "reviewed-10",
            "reviewed-9",
            "reviewed",
        ]
        assert len({label for _, label, _ in history.rows}) == len(history.rows)
        await pilot.press("down", "down")
        key = highlighted(history.actions).id
        assert key is not None
        path = history.files[key][1]
        assert path
        assert path.stem == "reviewed-10"
        await pilot.press(*"mods", "escape")
        (last / "reviewed-12.jsonl").touch()
        history.scan()
        await pilot.pause()
        current = highlighted(history.actions).id
        assert current is not None
        assert history.files[current][1] == path


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_history_rejects_symlinked_reports_root(shell: ShellT, tmp_path: Path) -> None:
    from textual.widgets import Input

    from pypoe.tui.wiki_library import History

    root = shell.session.reports
    assert comparison(root, "original").is_dir()
    target = tmp_path / "target reports"
    assert comparison(target, "target").is_dir()
    link = tmp_path / "linked reports"
    link.symlink_to(target, target_is_directory=True)
    history = History()

    async with shell.run_test(size=(102, 30)) as pilot:
        await shell.push_screen(history)
        await pilot.pause()
        assert [Path(folder).name for folder, _ in history.files.values()] == ["original"]
        await pilot.press("end", "enter")
        shell.screen.query_one(Input).value = str(link)
        await pilot.press("enter")
        await pilot.pause()
        assert shell.screen is history
        assert history.root == root
        assert history.status.has_class("error")
        assert "not a link" in str(history.status.content)
        assert [Path(folder).name for folder, _ in history.files.values()] == ["original"]
        moved = tmp_path / "moved reports"
        assert root.rename(moved).exists()
        root.symlink_to(target, target_is_directory=True)
        history.scan()
        await pilot.pause()
        assert not history.files
        assert not history.rows
        assert history.actions.option_count == 1
        assert history.root_problem
        assert "not a link" in history.root_problem
        assert history.status.has_class("error")
        assert "not a link" in str(history.status.content)


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_history_rejects_symlinked_reports_parent(shell: ShellT, tmp_path: Path) -> None:
    from pypoe.tui.wiki_library import History

    root = shell.session.reports
    assert comparison(root, "original").is_dir()
    target = tmp_path / "target" / "reports"
    assert comparison(target, "target").is_dir()
    linked = tmp_path / "linked parent"
    linked.symlink_to(target.parent, target_is_directory=True)
    history = History()

    async with shell.run_test(size=(102, 30)) as pilot:
        await shell.push_screen(history)
        await pilot.pause()
        history.set_root(linked / target.name)
        assert history.root == root
        assert history.status.has_class("error")
        assert "not a link" in str(history.status.content)
        assert [Path(folder).name for folder, _ in history.files.values()] == ["original"]


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_history_rejects_file_as_reports_root(shell: ShellT, tmp_path: Path) -> None:
    from pypoe.tui.wiki_library import History

    assert comparison(shell.session.reports, "original").is_dir()
    path = tmp_path / "not a folder"
    write_text(path, "x")
    history = History()

    async with shell.run_test(size=(102, 30)) as pilot:
        await shell.push_screen(history)
        await pilot.pause()
        history.set_root(path)
        assert history.root == shell.session.reports
        assert history.status.has_class("error")
        assert "game versions" in str(history.status.content)
        assert [Path(folder).name for folder, _ in history.files.values()] == ["original"]


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_theme_change_refreshes_history_cached_labels(shell: ShellT) -> None:
    from pypoe.tui.chrome import semantic_color
    from pypoe.tui.icons import icon_slot
    from pypoe.tui.wiki_library import History

    assert comparison(shell.session.reports, "theme", topics=["custom"]).is_dir()
    history = History()

    async with shell.run_test(size=(102, 30)) as pilot:
        await shell.push_screen(history)
        await pilot.pause()
        keys = set(history.labels)
        labels_before = {key: history.labels[key] for key in keys}
        assert "root" in labels_before
        assert len(labels_before) >= _MIN_LABELS

        def colors() -> tuple[str, str]:
            return (
                rendered_color(
                    history,
                    "Choose another reports folder…",
                    "Choose another reports folder…",
                ),
                rendered_color(history, "custom ·", icon_slot("history")),
            )

        before = colors()
        assert before == (semantic_color("folder"), semantic_color("history"))
        await toggle_setting(shell, pilot, "theme")
        assert shell.screen is history
        assert shell.session.theme == "contrast"
        assert set(history.labels) == keys
        assert all(history.labels[key] is not label for key, label in labels_before.items())
        after = colors()
        assert after == (semantic_color("folder"), semantic_color("history"))
        assert all(new != old for new, old in zip(after, before, strict=True))


@pytest.mark.shared_native
def test_foreign_plan_cannot_be_marked_even_when_report_matches(
    native: Native | None, tmp_path: Path
) -> None:
    folder = comparison(tmp_path, game=1, site=POE1.api)
    plan = folder / "plan.jsonl"
    write_text(plan, plan.read_text().replace(POE1.api, POE2.api))
    review = Review.read(folder)
    assert not review.completed
    assert not review.changes
    assert "different wiki" in review.errors[0]
    if native is not None:
        assert native("review.read", str(review.directory)) == [
            review.completed,
            review.errors,
            [[r.title, r.selectable, r.detail()] for r in review.changes],
            [r.title for r in review.problems],
        ]


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_history_only_opens_reviews_from_the_selected_site(shell: ShellT) -> None:
    from pypoe.tui.review import ReviewScreen
    from pypoe.tui.wiki_library import History

    session = shell.session
    session.source = replace(session.source, game=1)
    root = POE1.state(session.reports)
    expected = comparison(root, game=1, site=POE1.api)
    assert comparison(root, "legacy").is_dir()
    assert comparison(root, "foreign", game=1, site=POE2.api).is_dir()
    assert comparison(session.reports, "other", game=2, site=POE2.api).is_dir()

    async with shell.run_test(size=(102, 30)) as pilot:
        history = History()
        await shell.push_screen(history)
        assert history.root == root
        assert list(history.files.values()) == [(expected, None)]
        await pilot.press("enter")
        await wait_workers(shell)
        assert isinstance(shell.screen, ReviewScreen)
        assert shell.screen.selectable
        assert shell.screen.review.directory == expected


@pytest.mark.parametrize("site", [POE1, POE2])
@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_publish_scope_and_titles_stay_visible_and_resize_disarms(
    shell: ShellT, site: Site
) -> None:
    from pypoe.tui.publish import PublishBatch
    from pypoe.tui.review import ReviewScreen
    from pypoe.tui.session import ReaderLogin
    from pypoe.wiki import contract

    session = shell.session
    session.source = replace(session.source, game=site.game)
    session.offline = False
    session.reader = ReaderLogin("Test@Bot", "dummy", 500, frozenset({"edit"}), game=site.game)
    job = contract.release_preview(
        "mod",
        patch=BUILD,
        game=site.game,
        data_dir=session.source.directory(),
        state_dir=session.reports,
        live=True,
    )
    folder = comparison(
        site.state(session.reports), job.directory.name, count=40, game=site.game, site=site.api
    )
    review = Review.read(folder)
    screen = ReviewScreen(review, 0, preview=job, marked=set(review.changes))

    async with shell.run_test(size=(102, 30)) as pilot:
        await shell.push_screen(screen)
        screen.start_selection(publish=True)
        await pilot.pause()
        dialog = screen_of(shell.screen, PublishBatch)
        visible = "\n".join(s.text for s in compositor(dialog).render_strips())
        for expected in (f"www.{site.domain}", "Test@Bot", BUILD, "40 articles", "Mod 000"):
            assert expected in visible
        await pilot.press("pagedown")
        await pilot.pause()
        assert dialog.actions.highlighted == 0
        assert dialog.messages.scroll_y > 0
        await pilot.press("down")
        assert dialog.actions.highlighted == 1
        await pilot.resize_terminal(102, 29)
        await pilot.press("down", "enter")
        await pilot.resize_terminal(102, 30)
        assert dialog.actions.highlighted == 0
        await pilot.press("enter")
        assert shell.screen is screen
        assert not list(folder.glob("reviewed*"))


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_mark_only_visible_rows_restore_search_and_warning_positions(shell: ShellT) -> None:
    from pypoe.tui.review import ReviewScreen

    review = Review.read(comparison(shell.session.reports, count=225, warnings=2, snapshot="copy"))
    screen = ReviewScreen(review, 0, history=True)

    def title() -> str:
        assert screen.results.highlighted is not None
        return screen.entries[screen.start + screen.results.highlighted].title

    async with shell.run_test(size=(102, 30)) as pilot:
        await shell.push_screen(screen)
        scope = screen.bulk_rows
        assert scope == set(review.changes)
        await pilot.press("right", "down")
        assert title() == "Mod 101"
        screen.results.scroll_to(y=60, animate=False)
        await pilot.pause()
        assert screen.results.scroll_y > _MIN_SCROLL_Y
        await pilot.press("space")
        assert not screen.chosen
        assert screen.results.scroll_y <= 1
        await pilot.press("space")
        assert screen.chosen == {review.changes[101]}
        assert screen.bulk_rows is scope
        await pilot.press(*"Mod 020")
        assert title() == "Mod 020"
        assert screen.bulk_rows == {review.changes[20]}
        assert "Mod 020" in "\n".join(s.text for s in compositor(screen).render_strips())
        await pilot.press("escape")
        assert title() == "Mod 101"
        await pilot.press("tab", "down", "enter", "down")
        assert title() == "Check 1"
        await pilot.press("escape")
        assert title() == "Mod 101"
        assert screen.results.has_focus
        await pilot.press("tab", "down", "enter")
        assert title() == "Check 1"


@pytest.mark.parametrize("route", ["save", "resume", "publish"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_hidden_marks_must_be_revealed_before_batch_actions(
    shell: ShellT, route: str
) -> None:
    from pypoe.tui.review import ReviewScreen
    from pypoe.wiki import contract

    session = shell.session
    session.offline = route == "save"
    job = contract.release_preview(
        "mod",
        patch=BUILD,
        data_dir=session.source.directory(),
        state_dir=session.reports,
        live=True,
    )
    folder = comparison(session.reports, job.directory.name, count=202)
    review = Review.read(folder)
    screen = ReviewScreen(
        review, 0, preview=job if route == "publish" else None, history=route != "publish"
    )

    async with shell.run_test(size=(102, 30)) as pilot:
        await shell.push_screen(screen)
        await pilot.press("space", "right", "down", "space")
        assert highlighted(screen.batch_actions).id == route
        await pilot.press(*"000", "down")
        assert highlighted(screen.batch_actions).id == "show"
        await pilot.press("tab", "enter")
        assert screen.results.has_focus
        assert not screen.search.display
        assert screen.results.highlighted is not None
        assert screen.entries[screen.start + screen.results.highlighted].title == "Mod 101"
        await pilot.press("x", "down", "enter")
        assert not screen.results.option_count
        assert screen.search.has_focus
        assert highlighted(screen.batch_actions).id == "show"
        assert shell.screen is screen
        assert not shell.write_task
        assert not list(folder.glob("reviewed*"))
        await pilot.press("tab", "enter")
        assert screen.results.has_focus
        assert not screen.search.display


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_review_offers_each_scope_once_and_filters_missing_as_a_warning(
    shell: ShellT,
) -> None:
    from pypoe.tui.review import ReviewScreen

    folder = comparison(
        shell.session.reports,
        count=1,
        warnings=2,
        counts={"mods": {"update": 1, "review": 1, "missing": 1}},
    )
    problems = folder / "todos.jsonl"
    write_text(problems, problems.read_text().replace('"review"', '"missing"', 1))
    screen = ReviewScreen(Review.read(folder), 0, history=True)

    def actions() -> list[str | None]:
        return [o.id for o in screen.batch_actions.options]

    async with shell.run_test(size=(102, 30)) as pilot:
        await shell.push_screen(screen)
        assert actions() == ["warnings", "all", "files"]
        await pilot.press("space")
        assert actions() == ["save", "warnings", "all", "files"]
        await pilot.press("tab", "down", "enter")
        assert actions() == ["show", "files"]
        assert [r.status for r in screen.entries] == ["missing", "review"]
        await pilot.press(*"missing")
        assert [r.title for r in screen.entries] == ["Check 0"]
        assert "Space" not in str(screen.row_actions.content)
        await pilot.press("escape", "escape", "tab", "down", "down", "enter")
        assert [r.title for r in screen.entries] == ["Check 0", "Check 1", "Mod 000"]
        assert actions() == ["save", "files"]
        await pilot.press("escape")
        assert screen.results.has_focus
        assert screen.chosen == {screen.entries[0]}


@pytest.mark.parametrize("size", [(102, 30), (120, 35)])
@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_completed_comparison_explains_blocked_fields_without_allowing_marks(
    shell: ShellT, size: tuple[int, int]
) -> None:
    from pypoe.tui.readout import Readout
    from pypoe.tui.review import ReviewScreen

    folder = comparison(
        shell.session.reports,
        count=0,
        snapshot="copy",
        topics=["items"],
        counts={"items": {"conflict": 1, "review": 1}},
    )
    conflict = {
        "topic": "items",
        "title": "Spiked Club",
        "status": "conflict",
        "reason": "Edited since 1.0: implicit1",
        "game_id": "Metadata/Club",
        "confirmed_revision": 23,
        "confirmed_build": "1.0",
        "revision": 24,
        "conflicts": {"implicit1": {"confirmed": "Range", "wiki": None, "proposed": "Range"}},
        "diff": "+|implicit1 = Range",
    }
    check = {
        "topic": "items",
        "title": "Ring",
        "status": "review",
        "reason": "Ambiguous wiki identity",
        "candidates": ["One", "Two"],
    }
    write_text(folder / "todos.jsonl", json.dumps(check) + "\n" + json.dumps(conflict) + "\n")
    screen = ReviewScreen(Review.read(folder), 1, history=True)
    async with shell.run_test(size=size) as pilot:
        await shell.push_screen(screen)
        await pilot.pause()
        assert screen.status.has_class("warning")
        assert "incomplete" not in str(screen.status.content)
        assert "1 conflict" in str(screen.status.content)
        assert "1 review" in str(screen.status.content)
        assert "implicit1" in str(screen.results.options[0].prompt)
        assert "Ambiguous" in str(screen.results.options[1].prompt)
        assert "How to resolve" in str(screen.row_actions.content)
        await pilot.press("space", "enter")
        await wait_workers(shell)
        await pilot.pause()
        detail = screen_of(shell.screen, Readout)
        assert detail.diff
        assert isinstance(detail.data, str)
        assert "Wiki       (absent)" in detail.data
        assert "Missing item modifiers" in detail.data
        await pilot.press("escape", *"ambiguous")
        assert [d.title for d in screen.entries] == ["Ring"]
        await pilot.press("enter")
        await wait_workers(shell)
        await pilot.pause()
        detail = screen_of(shell.screen, Readout)
        assert isinstance(detail.data, str)
        assert "Possible articles" in detail.data
        assert "How to resolve" in detail.data
        assert not screen.chosen
        assert not screen.selectable


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_long_document_follows_end_on_resize_but_resets_for_next_page(shell: ShellT) -> None:
    from pypoe.tui.readout import Readout

    async with shell.run_test(size=(156, 42)) as pilot:
        screen = Readout("Article diff", "+long line of text\n" * 800)
        await shell.push_screen(screen)
        await pilot.pause()
        await pilot.press("end")
        assert screen.panel.scroll_y > 0
        await pilot.resize_terminal(102, 30)
        await pilot.pause()
        assert screen.panel.scroll_y == screen.panel.max_scroll_y > 0
        await pilot.press("right")
        await pilot.pause()
        assert screen.index == 1
        assert screen.panel.scroll_y == 0


async def _retry_replaced_saved_file(
    shell: ShellT,
    pilot: Pilot[None],
    screen: ReviewScreen,
    review: Review,
) -> None:
    from pypoe.tui.publish import SavedReview
    from pypoe.tui.wiki_updates import Recheck

    saved = screen.saved
    assert saved
    folder = saved.path.parent
    write_text(saved.path, (folder / "plan.jsonl").read_text().splitlines()[0] + "\n")
    await pilot.press("down", "enter")
    await wait_workers(shell)
    await pilot.pause()
    assert isinstance(shell.screen, SavedReview)
    assert shell.screen.status.has_class("error")
    assert screen.chosen == {review.changes[1]}
    assert screen.saved is None
    with pytest.raises(ValueError, match="changed"):
        assert Recheck(review, tuple(screen.chosen), saved).prepare()[1]
    await pilot.press("escape", "tab", "enter")
    if shell.write_task:
        await shell.write_task
    await pilot.pause()
    saved_now = cast("SavedSelection", cast("object", screen.saved))
    assert saved_now != saved
    assert json.loads(saved_now.path.read_bytes())["title"] == "Mod 001"


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_save_restores_article_and_rejects_replaced_file(shell: ShellT) -> None:
    from pypoe.tui.controls import Confirm
    from pypoe.tui.publish import SavedReview
    from pypoe.tui.readout import Readout
    from pypoe.tui.review import ReviewScreen

    folder = comparison(shell.session.reports)
    review = Review.read(folder)
    screen = ReviewScreen(review, 0, history=True)

    async with shell.run_test(size=(102, 30)) as pilot:
        await shell.push_screen(screen)
        await pilot.press("down", "space", "escape")
        assert isinstance(shell.screen, Confirm)
        assert shell.screen.actions.highlighted == 0
        await pilot.press("enter", "ctrl+q")
        assert isinstance(shell.screen, Confirm)
        assert shell.screen.actions.highlighted == 0
        await pilot.press("escape", "tab", "enter")
        if shell.write_task:
            await shell.write_task
        await pilot.pause()
        assert isinstance(shell.screen, SavedReview)
        saved = screen.saved
        assert saved
        assert screen.chosen == {review.changes[1]}
        await pilot.press("enter", "enter")
        await wait_workers(shell)
        await pilot.pause()
        detail = screen_of(shell.screen, Readout)
        assert isinstance(detail.data, str)
        assert "+new 1" in detail.data
        await pilot.press("escape", "tab", "enter")
        if shell.write_task:
            await shell.write_task
        await pilot.pause()
        assert isinstance(shell.screen, SavedReview)
        assert list(folder.glob("reviewed*")) == [saved.path]
        await _retry_replaced_saved_file(shell, pilot, screen, review)
        await pilot.press("escape", "escape")
        assert not isinstance(shell.screen, (ReviewScreen, Confirm))


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_slow_diff_cannot_open_after_navigation(
    shell: ShellT, monkeypatch: pytest.MonkeyPatch
) -> None:
    from threading import Event

    from pypoe.tui.review import ReviewScreen
    from pypoe.wiki.release.review import Decision

    started, release = Event(), Event()

    def delayed(*_: object, **kwargs: object) -> NoReturn:
        del kwargs
        started.set()
        assert release.wait(5)
        raise ValueError("late failure")

    monkeypatch.setattr(Decision, "detail", delayed)
    review = Review.read(comparison(shell.session.reports))
    screen = ReviewScreen(review, 0, history=True)

    async with shell.run_test(size=(102, 30)) as pilot:
        await shell.push_screen(screen)
        await pilot.pause()
        try:
            await pilot.press("enter")
            assert await asyncio.to_thread(started.wait, 2)
            assert screen.status.has_class("working")
            await pilot.press("down", "up")
            assert not screen.status.has_class("working")
        finally:
            release.set()
        await wait_workers(shell)
        await pilot.pause()
        assert shell.screen is screen
        assert not screen.status.display


@pytest.mark.shared_native
def test_wiki_cache_follows_selected_game_and_preserves_explicit_override(
    native: Native | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pypoe.tui.session import Session, Source

    monkeypatch.chdir(tmp_path)
    session = Session(offline=True)
    assert session.wiki_cache.parent == tmp_path / "wiki-copies"
    session.source = Source(game=1)
    assert session.wiki_cache.parent == tmp_path / "wiki-copies" / "poewiki.net"
    assert session.copies_root == session.wiki_cache.parent
    explicit = tmp_path / "revisions.sqlite"
    session.wiki_cache = explicit
    assert session.wiki_cache == explicit
    assert session.copies_root == tmp_path
    if native is not None:
        assert native("review.cache", str(tmp_path), 2, None) == str(tmp_path / "wiki-copies")
        assert native("review.cache", str(tmp_path), 1, None) == str(
            tmp_path / "wiki-copies" / "poewiki.net"
        )
        assert native("review.cache", str(tmp_path), 1, str(explicit)) == str(tmp_path)


def wiki_copy(session: Session, name: str = "saved") -> Path:
    folder = session.wiki_cache.parent / name
    folder.mkdir(parents=True, exist_ok=True)
    write_text(folder / "report.json", '{"pages":1}')
    path = folder / "pages.jsonl.gz"
    path.touch()
    return path


@pytest.mark.parametrize("damage", ["deleted", "symlink", "symlinked-parent", "symlinked-root"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_compare_recovers_from_a_copy_that_changed_after_selection(
    shell: ShellT, damage: str
) -> None:
    from pypoe.tui.controls import Confirm
    from pypoe.tui.wiki_library import WikiCopies
    from pypoe.tui.wiki_updates import WikiTask

    session = shell.session
    session.offline = False
    original = wiki_copy(session)
    replacement = wiki_copy(session, "another")
    session.wiki_copy = original
    form = WikiTask(session.source, "area", export=False)

    async with shell.run_test(size=(102, 30)) as pilot:
        await shell.push_screen(form)
        await pilot.pause()
        assert highlighted(form.actions).id == "run"
        if damage in {"symlinked-parent", "symlinked-root"}:
            directory = (
                original.parent if damage == "symlinked-parent" else session.wiki_cache.parent
            )
            moved = directory.with_name("moved")
            assert directory.rename(moved).exists()
            directory.symlink_to(moved, target_is_directory=True)
        else:
            original.unlink()
            if damage == "symlink":
                original.symlink_to(replacement)
        await pilot.press("enter")
        assert highlighted(form.actions).id == "copies"
        assert "unavailable" in str(form.status.content)
        assert not form.live
        assert not shell.write_task
        await pilot.press("enter", "escape")
        assert shell.screen is form
        assert not form.live
        assert form.snapshot == original
        assert session.wiki_copy == original
        await pilot.press("enter")
        assert isinstance(shell.screen, WikiCopies)
        assert original not in shell.screen.files.values()
        await pilot.press(*"use live wiki", "enter")
        assert shell.screen is form
        assert form.live
        assert not shell.write_task
        assert not form.snapshot
        assert session.wiki_copy == original
        await pilot.press("enter")
        assert isinstance(shell.screen, Confirm)
        assert not shell.write_task
        assert "Read pages from www.poe2wiki.net" in shell.screen.message
        await pilot.press("escape")
        assert shell.screen is form
        assert form.live


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_copies_reports_symlinked_copies_root(shell: ShellT, tmp_path: Path) -> None:
    from pypoe.tui.wiki_library import WikiCopies

    target = tmp_path / "target copies"
    target.mkdir()
    root = shell.session.copies_root
    root.parent.mkdir(parents=True, exist_ok=True)
    root.symlink_to(target, target_is_directory=True)
    copies = WikiCopies()

    async with shell.run_test(size=(102, 30)) as pilot:
        await shell.push_screen(copies)
        await pilot.pause()
        assert copies.root_problem
        assert "link" in copies.root_problem
        assert copies.status.has_class("error")
        assert "link" in str(copies.status.content)
        assert "link" in copies.help_text
        assert not copies.files


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_chooser_does_not_select_stale_row(shell: ShellT) -> None:
    from pypoe.tui.wiki_library import WikiCopies

    original = wiki_copy(shell.session)
    copies = WikiCopies()

    async with shell.run_test(size=(102, 30)) as pilot:
        await shell.push_screen(copies)
        await pilot.pause()
        original.unlink()
        await pilot.press("enter")
        assert shell.screen is copies
        assert not copies.files
        assert not shell.session.wiki_copy
        assert highlighted(copies.actions).id == "import"
        assert "Copy unavailable" in str(copies.status.content)


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_import_retry_keeps_path_and_full_error_in_help(
    shell: ShellT, tmp_path: Path
) -> None:
    from textual.widgets import Input

    from pypoe.tui.readout import Readout
    from pypoe.tui.runner import Result
    from pypoe.tui.wiki_library import WikiCopies

    path = tmp_path / "import with spaces.jsonl"
    path.touch()
    copies = WikiCopies()
    calls: list[tuple[str, ...]] = []
    error = "Copy could not be read. " + "Long audit error. " * 12 + "Specific line 101."

    async def audit(argv: tuple[str, ...], *, durable: bool = False) -> Result:
        await asyncio.sleep(0)
        assert durable
        assert argv[:3] == ("wiki", "audit", "--offline")
        assert argv[argv.index("--wiki-snapshot") + 1] == str(path)
        calls.append(argv)
        if len(calls) == 1:
            return Result(1, b"", error.encode())
        _create_audit_report(argv)
        return Result(0, b"", b"")

    shell.runner = audit

    async with shell.run_test(size=(102, 30)) as pilot:
        await shell.push_screen(copies)
        await pilot.pause()
        await pilot.press("enter")
        shell.screen.query_one(Input).value = str(path)
        await pilot.press("enter")
        if shell.write_task:
            await shell.write_task
        await pilot.pause()
        displayed = "\n".join(line.text for line in compositor(copies).render_strips())
        assert "Import failed" in displayed
        assert "Import a wiki" in displayed
        await pilot.press("f1")
        detail = screen_of(shell.screen, Readout)
        assert isinstance(detail.data, str)
        assert error in detail.data
        await pilot.press("escape", "enter")
        field = shell.screen.query_one(Input)
        assert field.value == str(path)
        assert field.has_focus
        await pilot.press("escape", "enter", "enter")
        if shell.write_task:
            await shell.write_task
        await pilot.pause()
        assert len(calls) == _EXPECTED_CALLS
        assert not copies.import_path
        assert not copies.copy_error
        assert copies.status.has_class("success")
        assert not shell.session.wiki_copy
        await pilot.press("enter")
        assert shell.session.wiki_copy
        assert shell.session.wiki_copy.is_file()


@pytest.mark.parametrize("kind", ["comparison", "saved-review"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_slow_review_read_cannot_open_over_the_next_screen(
    shell: ShellT, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    from threading import Event

    from pypoe.tui.publish import SavedReview
    from pypoe.tui.readout import Readout
    from pypoe.tui.review import ReviewScreen
    from pypoe.tui.wiki_library import History

    folder = comparison(shell.session.reports)
    review = Review.read(folder)
    marked = set(review.changes)
    selection = review.save_selection(marked)
    started, release = Event(), Event()

    def delayed() -> str:
        started.set()
        assert release.wait(5)
        if kind == "saved-review":
            return selection.path.read_text()
        raise ValueError("late comparison error")

    def read_file(_self: object) -> str:
        return delayed()

    def open_review(*_args: object) -> str:
        return delayed()

    if kind == "saved-review":
        monkeypatch.setattr(SavedReview, "read_file", read_file)
    else:
        monkeypatch.setattr(History, "open_review", staticmethod(open_review))

    async with shell.run_test(size=(102, 30)) as pilot:
        if kind == "saved-review":
            owner = ReviewScreen(review, 0, history=True, marked=marked, saved=selection)
            await shell.push_screen(owner)
            screen = SavedReview(selection, owner)
            await shell.push_screen(screen)
            await pilot.press("down")
        else:
            screen = History()
            await shell.push_screen(screen)
        await pilot.pause()
        try:
            await pilot.press("enter")
            assert await asyncio.to_thread(started.wait, 2)
            assert screen.status.has_class("working")
            await pilot.press("f1")
            help_page = shell.screen
            assert isinstance(help_page, Readout)
            assert help_page.heading == "Help"
            await pilot.press("escape")
            assert shell.screen is screen
            assert not screen.status.has_class("working")
        finally:
            release.set()
        await wait_workers(shell)
        await pilot.pause()
        assert shell.screen is screen


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_replacement_copy_only_applies_to_the_current_comparison(shell: ShellT) -> None:
    from pypoe.tui.wiki_updates import WikiTask

    session = shell.session
    session.wiki_copy = original = wiki_copy(session)
    original.unlink()
    replacement = wiki_copy(session, "another")
    form = WikiTask(session.source, "area", export=False)

    async with shell.run_test(size=(102, 30)) as pilot:
        await shell.push_screen(form)
        await pilot.press("enter", "enter")
        assert shell.screen is form
        assert session.wiki_copy == original
        assert form.snapshot == replacement
        assert not form.live
        assert not shell.write_task
        assert "--offline" in form.request().argv


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_filtered_results_stay_visible_and_paging_cannot_change_commands(
    shell: ShellT,
) -> None:
    from pypoe.tui.readout import Readout
    from pypoe.tui.review import ReviewScreen

    folder = comparison(shell.session.reports, count=102, warnings=1, discovery="quick")
    screen = ReviewScreen(Review.read(folder), 0, history=True)

    async with shell.run_test(size=(120, 36)) as pilot:
        await shell.push_screen(screen)
        await pilot.press("space", "tab", "down", "right")
        assert screen.start == 0
        assert highlighted(screen.batch_actions).id == "warnings"
        await pilot.press("enter")
        assert screen.mode == "warnings"
        await pilot.press("escape")
        await pilot.resize_terminal(102, 30)
        await pilot.press("slash", "0", "down")
        lines = [line.text for line in compositor(screen).render_strips()]
        assert any("Mod 000" in line and "▌" in line for line in lines), lines
        assert "Esc Clear" in str(screen.keys.content)
        assert any("Saved comparison" in row for row in lines)
        assert "Check artwork online" not in screen.help_text
        await pilot.press("tab")
        assert "Esc Clear" in str(screen.keys.content)
        await pilot.press("up", "down", "space")
        assert len(screen.chosen) == _EXPECTED_CHOSEN
        await pilot.press("enter")
        await wait_workers(shell)
        await pilot.pause()
        assert isinstance(shell.screen, Readout)


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_review_hints_preserve_wide_titles_and_keep_short_titles_local(shell: ShellT) -> None:
    from pypoe.tui.review import ReviewScreen

    folder = comparison(shell.session.reports)
    plan = folder / "plan.jsonl"
    title = "測試" * 40
    write_text(plan, plan.read_text().replace("Mod 001", title))
    screen = ReviewScreen(Review.read(folder), 0, history=True)

    async with shell.run_test(size=(250, 40)) as pilot:
        await shell.push_screen(screen)
        await pilot.pause()
        row = screen.results.render_line(0).text
        assert screen.results.region.width > _MIN_RESULTS_WIDTH
        assert row.index("Enter View diff") < _MAX_DIFF_ROW
        assert "Space Mark" in row
        await pilot.press("down")
        row = screen.results.render_line(1).text
        assert title in row
        assert "Enter View diff" in row
        await pilot.resize_terminal(102, 30)
        await pilot.pause()
        rendered = "\n".join(line.text for line in compositor(screen).render_strips())
        assert rendered.count("測") == rendered.count("試") == _EXPECTED_RENDERED_GLYPHS
        assert "Enter View diff" in rendered
        assert "Space Mark" in rendered


@pytest.mark.parametrize("size", [(102, 30), (144, 40)])
@pytest.mark.parametrize("offline", [True, False])
@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_marking_keeps_review_borders_and_selected_title_stationary(
    shell: ShellT, size: tuple[int, int], *, offline: bool
) -> None:
    from pypoe.tui.review import ReviewScreen

    shell.session.offline = offline
    folder = comparison(shell.session.reports, count=100, warnings=2)
    screen = ReviewScreen(Review.read(folder), 0, history=True)

    def geometry() -> tuple[int, object, object, object]:
        rows = compositor(screen).render_strips()
        selected = next(i for i, line in enumerate(rows) if "Mod 099" in line.text)
        return selected, screen.results.region, screen.batch_actions.region, screen.keys.region

    async with shell.run_test(size=size) as pilot:
        await shell.push_screen(screen)
        await pilot.press("end")
        before = geometry()
        for count in (1, 0):
            await pilot.press("space")
            assert f"{count} marked" in str(screen.results.border_title)
            assert geometry() == before


@pytest.mark.parametrize("icons", ["nerd", "minimal"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_checkbox_click_marks_only_clicked_article_and_title_opens_diff(
    shell: ShellT, icons: str
) -> None:
    from pypoe.tui.readout import Readout
    from pypoe.tui.review import ReviewScreen

    shell.session.icons = icons
    review = Review.read(comparison(shell.session.reports))
    screen = ReviewScreen(review, 0, history=True)

    async with shell.run_test(size=(102, 30)) as pilot:
        await shell.push_screen(screen)
        await pilot.pause()
        cases: list[tuple[str, set[object]]] = [("[ ]", {review.changes[1]}), ("[x]", set())]

        def target() -> tuple[str, int]:
            y, text = next(
                (y, row.text)
                for y, row in enumerate(compositor(screen).render_strips())
                if "Mod 001" in row.text
            )
            return text, y

        for symbol, expected in cases:
            line, y = target()
            assert await pilot.click(offset=(line.index(symbol), y))
            assert shell.screen is screen
            assert screen.chosen == expected
        line, y = target()
        assert await pilot.click(offset=(line.index("Mod 001"), y))
        await wait_workers(shell)
        await pilot.pause()
        detail = screen_of(shell.screen, Readout)
        assert isinstance(detail.data, str)
        assert "+new 1" in detail.data


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_comparison_source_picker_preserves_other_choices_and_session_default(
    shell: ShellT, tmp_path: Path
) -> None:
    from pypoe.tui.controls import Confirm
    from pypoe.tui.wiki_library import WikiCopies
    from pypoe.tui.wiki_updates import WikiTask

    session = shell.session
    session.offline = False
    saved = wiki_copy(session)
    form = WikiTask(session.source, "gem", export=False, create=False)

    async with shell.run_test(size=(102, 30)) as pilot:
        await shell.push_screen(form)
        form.set_folder(tmp_path / "custom")
        await pilot.press("home", "enter")
        copies = shell.screen
        assert isinstance(copies, WikiCopies)
        assert copies.for_comparison
        assert copies.actions.highlighted_option is copies.actions.get_option("live")
        await pilot.press("escape")
        assert form.actions.highlighted_option is form.actions.get_option("copies")
        assert form.live
        assert not shell.write_task
        await pilot.press("enter", "home", "enter")
        assert shell.screen is form
        assert form.snapshot == saved
        assert not session.wiki_copy
        assert not form.live
        assert not form.create
        assert form.output == tmp_path / "custom"
        assert "--offline" in form.request().argv
        assert not {"seed", "discovery"}.intersection(o.id for o in form.actions.options)
        await pilot.press("home", "enter")
        current_form = screen_of(shell.screen, WikiCopies)
        assert "Current" in str(highlighted(current_form.actions).prompt)
        await pilot.press(*"live", "enter")
        assert shell.screen is form
        assert form.live
        assert not form.snapshot
        assert not form.create
        assert form.output == tmp_path / "custom"
        await pilot.press("enter")
        assert isinstance(shell.screen, Confirm)
        assert not shell.write_task


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_one_confirmation_lists_text_changes_and_missing_files_and_cancels_both(
    shell: ShellT,
) -> None:
    from pypoe.tui.publish import PublishBatch
    from pypoe.tui.review import ReviewScreen
    from pypoe.tui.session import ReaderLogin
    from pypoe.wiki import contract

    session = shell.session
    session.offline = False
    session.reader = ReaderLogin("Test@Bot", "dummy", 500, frozenset({"edit", "upload"}))
    job = contract.release_preview(
        "area",
        patch=BUILD,
        data_dir=session.source.directory(),
        state_dir=session.reports,
        live=True,
    )
    folder = comparison(
        session.reports,
        job.directory.name,
        count=2,
        topics=["areas"],
        counts={"areas": {"update": 1, "artwork": 1}},
    )
    plan = folder / "plan.jsonl"
    rows = cast(
        "list[dict[str, object]]", [json.loads(line) for line in plan.read_text().splitlines()]
    )
    for row in rows:
        row["topic"] = "areas"
        row["uploads"] = [{"name": "Town.png", "sha256": "a" * 64, "sha1": "b" * 40}]
    rows[1]["after"] = rows[1]["before"]
    write_text(plan, "".join(json.dumps(row) + "\n" for row in rows))
    screen = ReviewScreen(Review.read(folder), 0, preview=job)

    async with shell.run_test(size=(102, 30)) as pilot:
        await shell.push_screen(screen)
        await pilot.press("space", "down", "space", "tab")
        assert "artwork" not in [o.id for o in screen.batch_actions.options]
        assert action_label(screen.batch_actions) == "Publish 1 article and upload 1 PNG…"
        await pilot.press("enter")
        dialog = screen_of(shell.screen, PublishBatch)
        assert dialog.actions.highlighted == 0
        visible = "\n".join(line.text for line in compositor(dialog).render_strips())
        assert visible.count("Town.png") == 1
        assert "Mod 000" in visible
        assert "Mod 001" in visible
        await pilot.press("enter")
        assert shell.screen is screen
        assert len(screen.chosen) == _EXPECTED_CHOSEN
        assert not list(folder.glob("reviewed*"))


@pytest.mark.shared_native
def test_marked_icon_groups_only_include_selected_inventory_icons(
    native: Native | None, tmp_path: Path
) -> None:
    from pypoe.tui.review import ReviewScreen
    from pypoe.wiki.release.shared_icons import Upload

    digest = "a" * 64

    def row(title: str, topic: str, status: str, name: str) -> Decision:
        return Decision(
            title,
            status,
            tmp_path / "plan.jsonl",
            0,
            topic,
            b"",
            uploads=(Upload(name, digest, "b" * 40),),
        )

    first = row("A", "items", "Update", "A inventory icon.png")
    second = row("B", "items", "Update", "B inventory icon.png")
    repair = row("E", "items", "Artwork", "E inventory icon.png")
    other_name = row("C", "items", "Artwork", "C.png")
    other_topic = row("D", "areas", "Artwork", "D inventory icon.png")
    screen = ReviewScreen(
        Review(tmp_path, changes=[first, second, repair, other_name, other_topic]),
        0,
        marked={first, second},
    )
    from pypoe.wiki.release.shared_icons import shared_icons

    assert shared_icons(screen.chosen) == {digest: ("A inventory icon.png", "B inventory icon.png")}
    assert shared_icons(screen.remaining) == {
        digest: ("A inventory icon.png", "B inventory icon.png", "E inventory icon.png")
    }
    if native is not None:
        for rows in (screen.chosen, screen.remaining):
            assert native("icon.groups", list(rows)) == {
                k: list(v) for k, v in shared_icons(rows).items()
            }


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_partial_publication_refreshes_shared_icon_group(
    shell: ShellT, tmp_path: Path
) -> None:
    from pypoe.tui.review import ReviewScreen
    from pypoe.wiki.release.shared_icons import Upload

    digest = "a" * 64

    def row(title: str) -> Decision:
        return Decision(
            title,
            "Create",
            tmp_path / "plan.jsonl",
            0,
            "items",
            b"",
            uploads=(Upload(f"{title} inventory icon.png", digest, "b" * 40),),
        )

    first, second = row("A"), row("B")
    meta: dict[str, object] = {
        "mode": "preview",
        "build": BUILD,
        "topics": ["items"],
        "completed": True,
    }
    review = Review(tmp_path, meta, changes=[first, second])
    screen = ReviewScreen(review, 0, marked={first, second}, history=True)
    results = [
        replace(first, status="Published", outcome="Saved."),
        replace(second, status="Unverified", outcome="Check the page."),
    ]

    async with shell.run_test(size=(120, 36)) as pilot:
        await shell.push_screen(screen)
        await pilot.pause()
        assert "Shared icon" in screen.artwork_label(second)
        screen.search.value = "SHARED icon"
        screen.filter()
        assert screen.entries == [first, second]
        assert screen.bulk_rows == {first, second}
        screen.apply_publication([first, second], results)
        await pilot.pause()
        assert screen.remaining == [second]
        assert screen.shared == {}
        assert screen.entries == []
        assert not screen.bulk_rows
        screen.search.value = "png upload"
        screen.filter()
        assert screen.entries == [second]
        assert screen.bulk_rows == {second}
        assert "Shared icon" not in screen.artwork_label(second)
        assert "1 PNG to upload" in screen.artwork_label(second)


class _ReviewViewOptions(TypedDict, total=False):
    status: str | None
    outcome: str
    exit_code: int
    error: str | None
    errors: tuple[str, ...] | list[str]
    with_problems: bool


async def review_view(
    shell: ShellT,
    tmp_path: Path,
    check: Callable[[Pilot[None], ReviewScreen], Awaitable[None]],
    **options: Unpack[_ReviewViewOptions],
) -> None:
    from pypoe.tui.review import ReviewScreen

    status = options.get("status")
    outcome = options.get("outcome", "Saved revision 102.")
    exit_code = options.get("exit_code", 0)
    error = options.get("error")
    errors = options.get("errors", ())
    with_problems = options.get("with_problems", False)
    rows = (
        [Decision("Bow", status, tmp_path / "plan.jsonl", 0, "items", b"", outcome=outcome)]
        if status is not None
        else None
    )
    problems = [Decision("Check", "review", tmp_path / "todos.jsonl", 0, "items", b"")]
    screen = ReviewScreen(
        Review(tmp_path, problems=problems if with_problems else [], errors=list(errors)),
        exit_code,
        error or "",
        outcomes=rows,
    )

    async with shell.run_test(size=(120, 36)) as pilot:
        await shell.push_screen(screen)
        await pilot.pause()
        await check(pilot, screen)


@pytest.mark.parametrize("status", ["Saved with errors", "Failed"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_outcome_detail_keeps_error_glyph_and_color(
    shell: ShellT, tmp_path: Path, status: str
) -> None:
    from textual.color import Color

    from pypoe.tui.chrome import semantic_color
    from pypoe.tui.readout import Readout

    async def check(pilot: Pilot[None], screen: ReviewScreen) -> None:
        del screen
        await pilot.press("enter")
        await wait_workers(shell)
        await pilot.pause()
        detail = shell.screen
        assert isinstance(detail, Readout)
        assert detail.outcome == "error"
        assert detail.heading_bar.kind == "error"
        view = detail.heading_bar.query_one(".view")
        assert view.styles.color == Color.parse(semantic_color("error"))

    await review_view(shell, tmp_path, check, status=status)


@pytest.mark.parametrize("status", ["Failed", "Saved with errors"])
@pytest.mark.shared_native
async def test_outcome_detail_shows_when_stderr_is_empty(
    native: Native | None, shell: ShellT, tmp_path: Path, status: str
) -> None:
    from textual.widgets import Static

    async def check(pilot: Pilot[None], screen: ReviewScreen) -> None:
        await asyncio.sleep(0)
        del pilot
        assert screen.query_one("#warning", Static).content == "Saved revision 102."

    await review_view(
        shell,
        tmp_path,
        check,
        status=status,
        outcome="Saved revision 102.\nMore detail.",
        exit_code=1,
    )
    if native is not None:
        assert (
            native("review.warning", status, 1, "", [], False, "Saved revision 102.\nMore detail.")
            == "Saved revision 102."
        )


@pytest.mark.shared_native
async def test_empty_stderr_without_outcome_issue_has_no_warning(
    native: Native | None, shell: ShellT, tmp_path: Path
) -> None:
    async def check(pilot: Pilot[None], screen: ReviewScreen) -> None:
        await asyncio.sleep(0)
        del pilot
        assert not list(screen.query("#warning"))

    await review_view(shell, tmp_path, check, status="Published", outcome="Saved.", exit_code=1)
    if native is not None:
        assert native("review.warning", "Published", 1, "", [], False, "Saved.") == None


@pytest.mark.parametrize(
    "case",
    [
        ("Failed", 1, "CLI failed.", (), False, "CLI failed."),
        ("Failed", 1, "", ("Read report failed.",), False, "Read report failed."),
        ("Failed", 1, "CLI failed.", ("Read report failed.",), False, "CLI failed."),
        ("Failed", 1, "CLI failed.", (), True, "Saved revision 102."),
        ("Published", 1, "CLI failed.", (), True, None),
        (None, 1, "CLI failed.", (), False, "CLI failed."),
        (None, 1, "", (), False, None),
        (None, 1, "CLI failed.", ("Read report failed.",), False, "Read report failed."),
        (None, 1, "CLI failed.", (), True, None),
    ],
)
@pytest.mark.shared_native
async def test_warning_priority(
    native: Native | None,
    shell: ShellT,
    tmp_path: Path,
    case: tuple[str | None, int, str, tuple[str, ...], bool, str | None],
) -> None:
    from textual.widgets import Static

    status, exit_code, error, errors, with_problems, expected = case

    async def check(pilot: Pilot[None], screen: ReviewScreen) -> None:
        await asyncio.sleep(0)
        del pilot
        if expected is None:
            assert not list(screen.query("#warning"))
        else:
            assert screen.query_one("#warning", Static).content == expected

    await review_view(
        shell,
        tmp_path,
        check,
        status=status,
        exit_code=exit_code,
        error=error,
        errors=errors,
        with_problems=with_problems,
    )
    if native is not None:
        assert (
            native(
                "review.warning",
                status,
                exit_code,
                error,
                errors,
                with_problems,
                "Saved revision 102.",
            )
            == expected
        )


def _write_shared_icon_plan(folder: Path) -> None:
    rows: list[dict[str, object]] = []
    for i, name in enumerate(("Strawberry", "Potato")):
        text = "{{Item|name=" + name + "}}"
        rows.append(
            {
                "topic": "items",
                "title": name,
                "before": text if i else "",
                "after": text,
                "page_id": i,
                "revision": i,
                "uploads": [
                    {"name": name + " inventory icon.png", "sha256": "a" * 64, "sha1": "b" * 40}
                ],
            }
        )
    write_text(folder / "plan.jsonl", "".join(json.dumps(row) + "\n" for row in rows))


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_shared_name_never_adds_unmarked_article_and_keeps_marks_on_cancel(
    shell: ShellT,
) -> None:
    from pypoe.tui.publish import PublishBatch, SharedIconPicker
    from pypoe.tui.review import ReviewScreen
    from pypoe.tui.session import ReaderLogin
    from pypoe.wiki import contract

    session = shell.session
    session.offline = False
    session.reader = ReaderLogin(
        "Test@Bot", "dummy", 500, frozenset({"edit", "upload", "createpage"})
    )
    job = contract.release_preview(
        "item",
        patch=BUILD,
        data_dir=session.source.directory(),
        state_dir=session.reports,
        live=True,
        create=True,
    )
    folder = comparison(
        session.reports,
        job.directory.name,
        topics=["items"],
        counts={"items": {"create": 1, "artwork": 1}},
    )
    _write_shared_icon_plan(folder)
    review = Review.read(folder)
    screen = ReviewScreen(review, 0, preview=job)

    async with shell.run_test(size=(102, 30)) as pilot:
        await shell.push_screen(screen)
        await pilot.press("space", "tab", "enter")
        dialog = screen_of(shell.screen, PublishBatch)
        assert [d.title for d in dialog.changes] == ["Strawberry"]
        await pilot.press("escape")
        screen.results = screen.results.focus()
        await pilot.press("down", "space", "tab", "enter")
        picker = shell.screen
        assert isinstance(picker, SharedIconPicker)
        assert "2 marked" in str(picker.status.content)
        from pypoe.tui.readout import Readout

        await pilot.press("f1")
        await pilot.pause()
        assert isinstance(shell.screen, Readout)
        assert "Only marked articles are included" in str(shell.screen.data)
        await pilot.press("escape")
        await pilot.pause()
        assert shell.screen is picker
        await pilot.press("down", "enter")
        dialog = screen_of(shell.screen, PublishBatch)
        assert dialog.files == ["Strawberry inventory icon.png"]
        assert dialog.actions.highlighted == 0
        assert not dialog.artwork_only
        assert "Potato · inventory_icon = Strawberry" in "\n".join(
            s.text for s in compositor(dialog).render_strips()
        )
        await pilot.press("escape", "enter")
        picker = screen_of(shell.screen, SharedIconPicker)
        borders = picker.actions.region, picker.custom.region
        await pilot.press(*"Vault Key")
        assert borders == (picker.actions.region, picker.custom.region)
        await pilot.press("enter")
        assert screen_of(shell.screen, PublishBatch).files == ["Vault Key inventory icon.png"]
        await pilot.press("escape")
        assert shell.screen is screen
        assert screen.chosen == set(review.changes)
        assert not list(folder.glob("approval*"))


@pytest.mark.parametrize("pair", [False, True])
@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_native_image_leaves_a_clear_row_before_review_text(
    shell: ShellT, tmp_path: Path, *, pair: bool
) -> None:
    from PIL import Image

    from pypoe.tui.readout import Readout

    widget = cast("object", pytest.importorskip("textual_image.widget"))

    sixel_image = cast("type[SixelImage]", attr(widget, "SixelImage"))
    shell.image_widget = cast("type[AutoImage | SixelImage | TGPImage]", sixel_image)
    shell.cell_pixels, shell.sixel_height = (9, 20)
    name = "Sanguar Oil inventory icon.png"
    path = tmp_path / "images" / name
    path.parent.mkdir()
    Image.new("RGBA", (108, 108), "red").save(path)
    row: dict[str, object] = {
        "name": name,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "sha1": hashlib.sha1(path.read_bytes(), usedforsecurity=False).hexdigest(),
    }
    pictures: list[tuple[Path, dict[str, object]]] = [(tmp_path, row)]
    if pair:
        pictures.append((tmp_path, dict(row, original=True)))
    note = "The wiki and client files have different hashes."
    async with shell.run_test(size=(129, 27)) as pilot:
        detail = Readout("Check art", note, pictures=pictures)
        await shell.push_screen(detail)
        await wait_workers(shell)
        for width in (129, 82, 120):
            await pilot.resize_terminal(width, 27)
            await pilot.pause()
            images = list(detail.query(cast("type[Widget]", sixel_image)))
            assert len(images) == len(pictures)
            for image in images:
                assert image.region.height >= _MIN_IMAGE_HEIGHT
                assert image.region.bottom < detail.content_text.region.y
            lines = compositor(shell.screen).render_strips()
            assert note in lines[detail.content_text.region.y].text


@pytest.mark.parametrize("live", [False, True])
@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_immediate_compare_reopens_the_same_input_and_f5_rechecks(
    shell: ShellT, tmp_path: Path, *, live: bool
) -> None:
    from pypoe.tui.review import ReviewScreen
    from pypoe.tui.runner import Result
    from pypoe.wiki.contract import release_preview

    shell.session.offline = not live
    copy = tmp_path / "pages.jsonl"
    write_text(copy, "first")
    root = tmp_path / "work"
    data = tmp_path / "game"
    data.mkdir()

    def task() -> ReleasePreview:
        return release_preview(
            "mod",
            patch=BUILD,
            data_dir=data,
            state_dir=root,
            snapshot=None if live else copy,
            live=live,
        )

    sent: list[tuple[str, ...]] = []

    async def compare(argv: tuple[str, ...], **kwargs: object) -> Result:
        await asyncio.sleep(0)
        del kwargs
        sent.append(argv)
        run_id = argv[argv.index("--run-id") + 1]
        if live:
            assert comparison(root, run_id, site=POE2.api, game=2).is_dir()
        else:
            assert comparison(root, run_id, site=POE2.api, game=2, snapshot=str(copy)).is_dir()
        return Result(0, b"", b"")

    shell.runner = compare
    async with shell.run_test(size=(110, 31)) as pilot:
        app = cast("TuiApp", cast("object", shell))
        first = await ReviewScreen.compare(app, task())
        screen = await ReviewScreen.compare(app, task())
        await shell.push_screen(screen)
        await pilot.pause()
        assert len(sent) == 1
        assert first.review.directory == screen.review.directory
        assert "0 requests" in str(screen.status.content)
        assert "F5" in str(screen.status.content)
        await pilot.press("0", "0", "1", "f5")
        await pilot.pause()
        if shell.write_task:
            await shell.write_task
        await pilot.pause()
        assert len(sent) == _EXPECTED_SENT_TWO
        assert isinstance(shell.screen, ReviewScreen)
        assert shell.screen.review.directory != first.review.directory
        assert shell.screen.search.value == "001"
        if live:
            write_text(data / "manifest.json", "new data")
        else:
            write_text(copy, "new snapshot")
        changed = await ReviewScreen.compare(app, task())
        assert len(sent) == _EXPECTED_SENT_THREE
        write_text(changed.review.directory / "plan.jsonl", "tampered")
        assert await ReviewScreen.compare(app, task())
        assert len(sent) == _EXPECTED_SENT_FOUR


@pytest.mark.shared_native
def test_recent_preview_expires_is_account_scoped_and_never_reuses_marked_rechecks(
    native: Native | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pypoe.tui.comparison_cache import ComparisonCache
    from pypoe.tui.session import ReaderLogin
    from pypoe.wiki.contract import release_preview

    cache = ComparisonCache()
    request = release_preview(
        "mod", patch=BUILD, data_dir=tmp_path, state_dir=tmp_path, live=True, login_reader=True
    )
    reader = ReaderLogin("Me", "", 500)
    key = cache.key(request, reader)
    assert key
    assert key != cache.key(request, ReaderLogin("Other", "", 500))
    assert (
        cache.key(replace(request, argv=(*request.argv, "--marks", "marks.json")), reader) is None
    )
    clock = [100]
    monkeypatch.setattr("pypoe.tui.comparison_cache.monotonic", lambda: clock[0])
    review = Review.read(comparison(tmp_path, request.directory.name))
    cache.remember(key, request, review, 0)
    clock[0] += 299
    assert cache.find(key)
    clock[0] += 1
    assert cache.find(key) is None
    cache.remember(key, request, review, 2)
    assert cache.find(key) is None
    if native is not None:
        assert native("review.reuse", request.argv, "Me", "Other", [100, 399, 400], [0, 2]) == [
            False,
            False,
            True,
            False,
            False,
        ]


@pytest.mark.shared_native
def test_paged_review_text_keeps_section_formatting(native: Native | None) -> None:
    from pypoe.tui.icons import icon_slot
    from pypoe.tui.review_detail import review_text

    text = review_text("How to resolve\nCheck the page.", "warning", first=False)
    assert icon_slot("help") in text.plain
    assert "How to resolve" in text.plain
    if native is not None:
        assert (
            native("review.text", "How to resolve\nCheck the page.", "warning", False) == text.plain
        )


@pytest.mark.shared_native
def test_review_text_keeps_diff_positions_and_colours(native: Native | None) -> None:
    from pypoe.tui.chrome import semantic_color
    from pypoe.tui.review_detail import review_text

    header = "@@ -1 +1 @@"
    diff = f"{header}\n [literal] \x07\n-befóre\n+after雪\n"
    text = review_text(diff, "warning")
    assert text.plain == diff.replace("\x07", "")
    assert [(text.plain[span.start : span.end], span.style) for span in text.spans] == [
        (header, semantic_color("secondary")),
        ("-befóre", semantic_color("error")),
        ("+after雪", semantic_color("success")),
    ]
    if native is not None:
        assert native("review.diff", diff) == [
            text.plain,
            [[text.plain[span.start : span.end], span.style] for span in text.spans],
        ]


@pytest.mark.shared_native
def test_warning_summary_and_search_include_field_differences(native: Native | None) -> None:
    from pypoe.wiki.release.diagnostics import warning_search, warning_summary

    record = {
        "status": "review",
        "reason": "",
        "differences": {"damage_min": {"wiki": "10", "client": "12"}},
    }
    assert "damage_min" in warning_summary(record)
    assert "damage_min" in warning_search(record)
    assert "12" in warning_search(record)
    if native is not None:
        assert native("review.diagnostic", record) == [
            warning_summary(record),
            warning_search(record),
        ]


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_review_search_matches_field_differences(shell: ShellT, tmp_path: Path) -> None:
    from pypoe.tui.review import ReviewScreen

    folder = comparison(tmp_path, warnings=1)
    write_text(
        folder / "todos.jsonl",
        json.dumps(
            {
                "title": "Check 0",
                "topic": "mods",
                "status": "review",
                "reason": "",
                "differences": {"damage_min": {"wiki": "10", "client": "12"}},
            }
        )
        + "\n",
    )
    review = Review.read(folder)
    screen = ReviewScreen(review, 0, history=True)
    async with shell.run_test(size=(102, 30)) as pilot:
        await shell.push_screen(screen)
        await pilot.pause()
        screen.switch("warnings")
        screen.search.value = "damage_min"
        screen.filter()
        assert [entry.title for entry in screen.entries] == ["Check 0"]
        screen.search.value = "12"
        screen.filter()
        assert [entry.title for entry in screen.entries] == ["Check 0"]


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_review_search_keeps_current_rows_only_while_querying_changes(shell: ShellT) -> None:
    from pypoe.tui.review import ReviewScreen

    review = Review.read(comparison(shell.session.reports, warnings=1))
    current = replace(review.changes[0], title="Current Mod", status="current")
    review.matched.append(current)
    screen = ReviewScreen(review, 0, history=True)
    async with shell.run_test(size=(102, 30)) as pilot:
        await shell.push_screen(screen)
        await pilot.pause()
        for query, entries, total in (
            ("current mod", [current], len(review.changes) + 1),
            ("", review.changes, len(review.changes)),
            ("mod 001", review.changes[1:], len(review.changes) + 1),
        ):
            screen.search.value = query
            screen.filter()
            assert screen.entries == entries
            assert screen.total == total
        screen.switch("warnings")
        screen.search.value = "current"
        screen.filter()
        assert not screen.entries
        assert screen.total == len(review.problems)


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_standalone_artwork_warning_has_status_summary(shell: ShellT, tmp_path: Path) -> None:
    from pypoe.tui.review import ReviewScreen
    from pypoe.wiki.artwork import write_plan

    folder = tmp_path / BUILD / "art"
    art = folder / "artwork"
    art.mkdir(parents=True)
    digest = write_plan(
        art,
        {
            "format": 1,
            "wiki": POE2.api,
            "build": BUILD,
            "files": [],
            "issues": [],
            "revisions": {},
        },
    )
    write_text(
        folder / "report.json",
        json.dumps(
            {
                "mode": "preview",
                "run_id": "art",
                "topics": ["artwork"],
                "build": BUILD,
                "completed": True,
                "counts": {"artwork": {"review": 1}},
                "artwork": {"plan_sha256": digest, "files": 0},
            }
        ),
    )
    write_text(folder / "plan.jsonl", "")
    write_text(folder / "coverage.jsonl", "")
    write_text(
        folder / "todos.jsonl",
        json.dumps(
            {
                "title": "File:Key.png",
                "topic": "artwork",
                "status": "review",
                "reason_code": "pixel_mismatch",
                "reason": "Pixels differ",
            }
        )
        + "\n",
    )
    review = Review.read(folder)
    assert review.completed
    assert review.problems
    screen = ReviewScreen(review, 0, history=True)
    async with shell.run_test(size=(102, 30)) as pilot:
        await shell.push_screen(screen)
        await pilot.pause()
        assert screen.status.display
        assert "Check the artwork" in str(screen.status.content)
        assert "Artwork ·" in str(screen.status.content)


@pytest.mark.shared_native
def test_comparison_cache_inputs_include_saved_run_artwork(
    native: Native | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pypoe.support.file_version import file_version
    from pypoe.tui import comparison_cache as comparison_module
    from pypoe.wiki.contract import release_preview

    request = release_preview(
        "item",
        patch=BUILD,
        data_dir=tmp_path,
        state_dir=tmp_path,
        snapshot=tmp_path / "snapshot.jsonl",
        live=False,
    )
    art = request.directory / "artwork"
    art.mkdir(parents=True)
    files = [
        {"name": name, "saved_run": run}
        for name, run in (
            ("Key.png", "run0"),
            ("Chest.png", "run0"),
            ("Key.png", "run0"),
            ("Key.png", "other"),
        )
    ]
    write_text(art / "plan.json", json.dumps({"files": files}))
    origin = request.directory.parent / "run0" / "artwork"
    saved = origin / "images" / "Chest.png"
    saved.parent.mkdir(parents=True)
    write_bytes(saved, b"one")
    other = request.directory.parent / "other" / "artwork" / "images" / "Key.png"
    other.parent.mkdir(parents=True)
    write_bytes(other, b"two")
    seen: list[Path] = []

    def file_probe(
        path: Path, *, missing_ok: bool = False
    ) -> tuple[int, int, int, int, int] | None:
        seen.append(path)
        return file_version(path, missing_ok=missing_ok)

    monkeypatch.setattr(comparison_module, "file_version", file_probe)
    cache = comparison_module.ComparisonCache()
    key = cache.key(request, None)
    assert key
    review = Review(request.directory, {"completed": True})
    cache.remember(key, request, review, 0)
    if native is not None:
        versions = native("review.versions", str(request.directory))
    assert seen.count(origin) == seen.count(origin / "plan.json") == 1
    assert seen.count(origin / "images" / "Key.png") == seen.count(saved) == 1
    assert seen.count(other) == 1
    hit = cache.find(key)
    assert hit
    assert hit.review is review
    if native is not None:
        assert versions == native("review.versions", str(request.directory))
    write_bytes(saved, b"changed")
    assert cache.find(key) is None
    if native is not None:
        assert versions != native("review.versions", str(request.directory))
    cache.remember(key, request, review, 0)
    if native is not None:
        versions = native("review.versions", str(request.directory))
    other.unlink()
    assert cache.find(key) is None
    if native is not None:
        assert versions != native("review.versions", str(request.directory))
    cache.remember(key, request, review, 0)
    if native is not None:
        versions = native("review.versions", str(request.directory))
    write_bytes(other, b"two")
    assert cache.find(key) is None
    if native is not None:
        assert versions != native("review.versions", str(request.directory))
    cache.remember(key, request, review, 0)
    if native is not None:
        versions = native("review.versions", str(request.directory))
    previous = origin.rename(origin.with_name("previous"))
    origin.mkdir()
    _ = (previous / "images").rename(origin / "images")
    assert cache.find(key) is None
    if native is not None:
        assert versions != native("review.versions", str(request.directory))


@pytest.mark.shared_native
def test_preview_rejects_missing_or_extra_current_coverage(
    native: Native | None, tmp_path: Path
) -> None:
    def read(
        name: str, counts: dict[str, dict[str, object]], coverage: list[dict[str, object]] | None
    ) -> Review:
        folder = tmp_path / BUILD / name
        folder.mkdir(parents=True)
        write_text(
            folder / "report.json",
            json.dumps(
                {
                    "mode": "preview",
                    "run_id": name,
                    "topics": ["items"],
                    "build": BUILD,
                    "completed": True,
                    "counts": counts,
                }
            ),
        )
        write_text(folder / "plan.jsonl", "")
        write_text(folder / "todos.jsonl", "")
        if coverage is not None:
            write_text(
                folder / "coverage.jsonl", "".join(json.dumps(row) + "\n" for row in coverage)
            )
        return Review.read(folder)

    missing = read("missing", {"items": {"current": 1}}, None)
    assert not missing.completed
    assert any("coverage.jsonl" in error for error in missing.errors)
    extra = read(
        "extra",
        {"items": {"current": 0}},
        [{"title": "Bow", "topic": "items", "status": "current"}],
    )
    assert not extra.completed
    assert any("coverage" in error for error in extra.errors)
    if native is not None:
        for report in (missing, extra):
            assert native("review.read", str(report.directory)) == [False, report.errors, [], []]


def _create_audit_report(argv: tuple[str, ...]) -> None:
    folder = Path(argv[argv.index("--output-dir") + 1])
    folder.mkdir(parents=True)
    (folder / "pages.jsonl.gz").touch()
    write_text(folder / "report.json", '{"pages":1}')
