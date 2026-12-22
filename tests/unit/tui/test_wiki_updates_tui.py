"""Walk the public keyboard workflow through the same offline release CLI."""

import asyncio
import hashlib
import json
from collections import Counter
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, cast, final
from unittest.mock import Mock

import pytest

lazy from tests._native import Native

pytest.importorskip("textual")

from pypoe.cli.frontend import main_cli
from pypoe.game.source import manifest
from pypoe.tui.calls import write_text
from pypoe.tui.choices import ActionMenu
from pypoe.tui.controls import Confirm
from pypoe.tui.review import Reports
from pypoe.tui.runner import LIMIT, Result
from pypoe.tui.session import ReaderLogin, Session, Source
from pypoe.tui.wiki_updates import WikiTask, WikiUpdates
from pypoe.wiki import api as update_api
from pypoe.wiki import contract
from pypoe.wiki import inventory as release_inventory
from pypoe.wiki.api import Snapshot
from pypoe.wiki.poe2.gem_projection import GemBuild
from pypoe.wiki.release.approval import read_approval
from pypoe.wiki.release.diagnostics import object_row
from pypoe.wiki.release.review import Review

from . import (
    action_label,
    compositor,
    highlighted,
    rendered_color,
    screen_of,
    toggle_setting,
    wait_workers,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from textual.pilot import Pilot

    from pypoe.export.context import DataContext
    from pypoe.support.progress import Progress
    from pypoe.tui.review import ReviewScreen
    from pypoe.tui.shell import Shell
    from pypoe.tui.wiki_library import WikiCopies
    from pypoe.wiki.poe2.gems.comparison import Record
    from pypoe.wiki.release.review import Decision

    EDITOR = tuple[Shell, list[tuple[str, ...]]]


_EXPECTED_START = 100
_EXPECTED_ERRORS = 2
_EXPECTED_SELECTED = 2
_EXPECTED_DIALOG_CHANGES = 2
_EXPECTED_SAVED_MODS = 2
_POE2_GAME = 2
_EXPECTED_MENU_OPTIONS = 14
_MAX_STATUS_BOTTOM = 30
_EXPECTED_COPY_OPTIONS = 2
_MAX_PANEL_TOP = 16
_EXPECTED_PANEL_HEIGHT = 3
_EXPECTED_STOPPED = 2
_EXPECTED_ENTRIES = 2
_EXPECTED_CALLS = 2
_EXPECTED_CALLS_THREE = 3


@pytest.fixture
def editor(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> EDITOR:
    pytest.importorskip("textual")
    from pypoe.support.bot_login import BotLogin
    from pypoe.tui.shell import Shell

    def no_login(_user: str) -> None:
        return None

    monkeypatch.setattr(BotLogin, "load", no_login)
    for role in ("BOT", "READ"):
        monkeypatch.delenv(f"PYPOE_{role}_USER", raising=False)
    monkeypatch.chdir(tmp_path)
    session = Session(tmp_path / "profile.ini", offline=True)
    session.source = Source(2, _resolve(tmp_path), "1.0.0.2.8", "French")
    calls: list[tuple[str, ...]] = []

    async def runner(argv: tuple[str, ...], *, durable: bool = False) -> Result:
        assert durable
        calls.append(argv)
        await asyncio.sleep(0)
        return Result(main_cli(argv), b"X" * (LIMIT + 1), b"")

    return Shell(session=session, runner=runner), calls


def gem(index: int) -> Record:
    return {
        "name": f"Gem {index}",
        "id": f"Metadata/Gem{index}",
        "effect": "ArrowPlayer",
        "variant": "Arrow",
        "status": "checked",
        "game_class": "Active Skill Gem",
        "findings": [],
    }


def infobox(index: int) -> str:
    return (
        "{{Item|metadata_id=Metadata/Gem"
        + str(index)
        + "|class_id=Active Skill Gem|skill_id=ArrowPlayer|gem_effect_id=Arrow|gem_format=1\n"
        + "|cast_time=1\n}}"
    )


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_settings_theme_change_refreshes_wiki_task_source_row(
    editor: EDITOR,
) -> None:
    from pypoe.tui.chrome import semantic_color
    from pypoe.tui.icons import icon_slot
    from pypoe.tui.wiki_updates import WikiTask

    app, _ = editor

    async with app.run_test(size=(102, 30)) as pilot:
        form = WikiTask(app.session.source, "gem", export=False)
        await app.push_screen(form)
        await pilot.pause()
        before = rendered_color(form, "Source", icon_slot("copies"))
        await toggle_setting(app, pilot, "theme")
        assert app.screen is form
        assert app.session.theme == "contrast"
        after = rendered_color(form, "Source", icon_slot("copies"))
        assert after == semantic_color("copies")
        assert after != before


async def open_preview(app: Shell, pilot: Pilot[None]) -> WikiTask:
    from pypoe.tui.wiki_updates import WikiTask

    await app.push_screen(WikiTask(app.session.source, "gem", export=False))
    await pilot.pause()
    return screen_of(app.screen, WikiTask)


def _install_gem_preview_build(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    def digest(*_args: object) -> str:
        return "b" * 64

    monkeypatch.setattr(manifest, "pinned_index_sha256", digest)
    monkeypatch.setattr(
        update_api.WikiAPI, "__init__", Mock(side_effect=AssertionError("Live access"))
    )
    pages = tmp_path / "snapshot with spaces.jsonl"
    before = (
        ("Long introduction. " * 4000) + "\n" + infobox(0).replace("cast_time=1", "cast_time=2")
    )
    articles = [
        Snapshot("Renamed", 10, 21, before, "now"),
        Snapshot("Current", 11, 22, infobox(1), "now"),
        *(Snapshot(gem(i)["name"], 0, 0, "", "now") for i in range(2, 109)),
    ]
    write_text(pages, "".join(json.dumps(asdict(p)) + "\n" for p in articles), encoding="utf-8")
    records = [gem(i) for i in range(110)]
    records[-1].update(
        status="error",
        findings=[
            {
                "severity": "error",
                "check": "projection_failed",
                "message": "Unknown variant [bold] [link=bad]",
            }
        ],
    )
    texts: dict[tuple[str, str | None], str] = {
        (r["id"], r["variant"]): infobox(i) for i, r in enumerate(records)
    }
    build = GemBuild(records, texts, Counter(checked=109, error=1), 0)

    def project_fixed(*_args: object, **_kwargs: object) -> GemBuild:
        return build

    monkeypatch.setattr(release_inventory, "project_gems", project_fixed)
    return pages


def _install_bulk_gem_projection(monkeypatch: pytest.MonkeyPatch, *, fail: bool) -> None:
    from pypoe.cli.commands import gem_package

    def digest(*_args: object) -> str:
        return "b" * 64

    monkeypatch.setattr(gem_package, "pinned_index_sha256", digest)
    first, second = gem(0), gem(1)
    first.update(name="Spark", status="review", findings=[{"check": "no_description"}])
    second.update(name="Spark")
    if fail:
        second.update(status="error", findings=[{"check": "projection_failed"}])
    records = [first, second]
    texts = {(r["id"], r["variant"]): infobox(i) for i, r in enumerate(records)}

    def project(context: DataContext, **_kwargs: object) -> GemBuild:
        assert context.language == "French"
        return GemBuild(records, texts, Counter(str(r.get("status", "")) for r in records), 0)

    monkeypatch.setattr(release_inventory, "project_gems", project)


async def _drive_gem_review_navigation(
    app: Shell, pilot: Pilot[None], screen: ReviewScreen, report: Review
) -> None:
    from pypoe.tui.readout import Readout

    await pilot.press("enter")
    readout = screen_of(app.screen, Readout)
    assert isinstance(readout.data, str)
    assert "Unknown variant [bold] [link=bad]" in readout.data
    await pilot.press("escape", "right")
    assert screen.start == _EXPECTED_START
    await pilot.press("slash", *"renamed", "enter", "enter")
    await pilot.pause()
    readout = screen_of(app.screen, Readout)
    assert isinstance(readout.data, str)
    assert "-|cast_time=2\n+|cast_time=1\n" in readout.data
    assert "-Long introduction" not in readout.data
    assert "Cast time: 2 → 1" in readout.data
    await pilot.press("right")
    assert readout.index == 1
    await pilot.press("escape", "tab", "end", "enter")
    assert {"report.json", "coverage.jsonl", "gems.json", "todos.jsonl", "plan.jsonl"} <= {
        p.name for p in screen_of(app.screen, Reports).paths
    }
    await pilot.press("down", "down", "enter", "right")
    assert screen_of(app.screen, Readout).index == 1
    await pilot.press("escape", "escape")
    assert app.screen is screen
    assert screen.search.value == "renamed"
    matching = [change for change in report.changes if "renamed" in change.title.lower()]
    assert matching
    assert screen.entries == matching


@pytest.mark.parametrize("size", [(102, 30), (144, 40)])
@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_gem_preview_reads_full_cli_reports_and_keeps_late_errors(
    editor: EDITOR, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, size: tuple[int, int]
) -> None:
    app, calls = editor
    from pypoe.tui.review import ReviewScreen

    pages = _install_gem_preview_build(monkeypatch, tmp_path)

    async with app.run_test(size=size) as pilot:
        form = await open_preview(app, pilot)
        await pilot.press("f6", "f5")
        assert not form.live
        assert not calls
        form.set_copy(pages)
        form.set_folder(tmp_path / "release reviews")
        await pilot.press("end", "enter")
        if app.write_task:
            await app.write_task
        await pilot.pause()
        screen = screen_of(app.screen, ReviewScreen)
        [argv] = calls
        assert "--offline" in argv
        assert "--live" not in argv
        report = screen.review
        assert screen.exit_code == 1
        assert report.completed
        assert report.report["language"] == "English"
        counts = object_row(report.report["counts"])
        assert counts["gems"] == {
            "current": 1,
            "update": 1,
            "create": 107,
            "error": 1,
        }
        assert report.problems[0].status == "error"
        assert (report.directory / "plan.jsonl").stat().st_size > LIMIT
        await _drive_gem_review_navigation(app, pilot, screen, report)
        assert not (tmp_path / "profile.ini").exists()


@pytest.mark.parametrize("fail", [False, True])
@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_bulk_export_uses_selected_language_and_keeps_good_drafts(
    editor: EDITOR, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, fail: bool
) -> None:
    from pypoe.tui.readout import Readout

    app, calls = editor
    app.session.offline = False
    output = tmp_path / "new drafts"
    _install_bulk_gem_projection(monkeypatch, fail=fail)

    async with app.run_test(size=(102, 30)) as pilot:
        await pilot.press(*"wiki", "enter", *"draft", "enter", "enter")
        form = screen_of(app.screen, WikiTask)
        await pilot.press("f6")
        assert form.export
        assert not form.live
        assert form.snapshot is None
        form.set_folder(tmp_path)
        await pilot.press("end", "enter")
        assert not calls
        assert form.status.has_class("error")
        form.set_folder(output)
        await pilot.press("end", "enter")
        if app.write_task:
            await app.write_task
        await pilot.pause()
        [argv] = calls
        assert argv[:4] == ("gem", "export", "--offline", "--all")
        readout = screen_of(app.screen, Readout)
        assert isinstance(readout.data, str)
        assert str(output) in readout.data
        assert ("Save incomplete" in readout.data) == fail
        assert readout.outcome == ("error" if fail else "success")
        lines = compositor(readout).render_strips()
        assert sum("Enter View report" in line.text for line in lines) == 1
        assert "Enter View report" in lines[-1].text
        drafts = sorted(output.glob("*.wiki"))
        assert len(drafts) == (1 if fail else 2)
        assert "review" in drafts[0].name
        assert drafts[0].read_text().strip() == infobox(0)
        assert (output / "gems.json").is_file()
        await pilot.press("enter")
        readout = screen_of(app.screen, Readout)
        assert readout.data == output / "gems.json"
        assert not (tmp_path / "releases").exists()


@pytest.mark.parametrize("topic", ["item", "mod", "passive", "area", "ascendancy"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_topic_actions_keep_the_build_when_switching_format(
    editor: EDITOR, tmp_path: Path, topic: str
) -> None:
    from textual.widgets import OptionList

    app, calls = editor
    from pypoe.tui.readout import Readout

    async def export(argv: tuple[str, ...], *, durable: bool = False) -> Result:
        await asyncio.sleep(0)
        assert durable
        calls.append(argv)
        return Result(1, b"", b"Build mismatch")

    app.runner = export

    async with app.run_test(size=(102, 30)) as pilot:
        await pilot.press(*"wiki", "enter")
        actions = app.screen.query_one("#actions", OptionList)
        await pilot.press("slash", *("modifier" if topic == "mod" else topic))
        expected = [f"compare:{topic}", f"draft:{topic}"]
        if topic == "item":
            expected.append("draft:unique")
        if topic in {"item", "mod"}:
            expected.append("compare:implicit")
        assert [o.id for o in actions.options] == expected
        await pilot.press("enter")
        form = screen_of(app.screen, WikiTask)
        assert form.query_one(".meta").size.width >= len("PoE 2 · 1.0.0.2.8")
        form.actions.restore("details")
        await pilot.press("enter")
        readout = screen_of(app.screen, Readout)
        assert isinstance(readout.data, str)
        assert str(tmp_path) in readout.data
        assert "English" in readout.data
        await pilot.press("escape")
        (tmp_path / "pages").touch()
        form.set_copy(tmp_path / "pages")
        preview = form.request()
        assert isinstance(preview, contract.ReleasePreview)
        assert preview.argv[preview.argv.index("--topic") + 1] == topic
        assert "--offline" in preview.argv
        assert "--live" not in preview.argv
        await pilot.press("escape", "down", "enter")
        form = screen_of(app.screen, WikiTask)
        assert form.export
        assert form.formats[0] == "wikitext"
        form.set_folder(tmp_path / "drafts")
        await pilot.press("home", "enter", "end", "enter")
        if app.write_task:
            await app.write_task
        assert calls == [
            contract.bulk_export(
                topic,
                game=2,
                data_dir=tmp_path,
                language="French",
                patch="1.0.0.2.8",
                output_dir=tmp_path / "drafts",
                format="lua",
            ).argv
        ]
        readout = screen_of(app.screen, Readout)
        assert isinstance(readout.data, str)
        assert "Build mismatch" in readout.data
        assert "Save incomplete" in readout.data
        assert not (tmp_path / "drafts").exists()


@pytest.mark.shared_native
def test_incomplete_report_keeps_earlier_decisions(native: Native | None, tmp_path: Path) -> None:
    write_text(tmp_path / "todos.jsonl", '{"title":"Test","status":"missing"}\n{"title":')
    write_text(tmp_path / "plan.jsonl", '{"title":"A","page_id":1,"before":"old","after":"new"}\n')
    report = Review.read(tmp_path)
    assert not report.completed
    assert len(report.errors) == _EXPECTED_ERRORS
    assert report.problems[0].title == "Test"
    assert not report.changes[0].selectable
    with pytest.raises(ValueError, match="completed preview"):
        assert report.save_selection(report.changes)
    assert report.changes[0].detail().endswith("-old\n+new\n")
    if native is not None:
        assert native("review.read", str(tmp_path)) == [
            False,
            report.errors,
            [[r.title, r.selectable, r.detail()] for r in report.changes],
            ["Test"],
        ]


@final
class _PublishSimulator:
    def __init__(
        self,
        calls: list[tuple[str, ...]],
        job: contract.ReleasePreview,
        report: dict[str, object],
        *,
        swapped: bool,
    ) -> None:
        self.calls = calls
        self.job = job
        self.report = report
        self.swapped = swapped

    async def __call__(self, argv: tuple[str, ...], *, durable: bool = False) -> Result:
        await asyncio.sleep(0)
        assert durable
        self.calls.append(argv)
        name = argv[argv.index("--run-id") + 1]
        folder = self.job.directory.parent / name
        folder.mkdir()
        reference = read_approval(Path(argv[2]), argv[argv.index("--sha256") + 1]).reference
        if self.swapped:
            reference["sha256"] = "0" * 64
        write_text(
            folder / "report.json",
            json.dumps(
                self.report
                | {
                    "run_id": name,
                    "mode": "publish",
                    "counts": {"mods": {"saved": 2}},
                    "reviewed": reference,
                }
            ),
        )
        write_text(
            folder / "coverage.jsonl",
            "".join(
                json.dumps({"title": f"Modifier:Test{i}", "topic": "mods", "status": "saved"})
                + "\n"
                for i in (1, 2)
            ),
        )
        for file in ("todos.jsonl", "plan.jsonl"):
            write_text(folder / file, "")
        return Result(0, b"", b"")


def _prepare_selection_job(
    editor: EDITOR,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    live: bool,
    swapped: bool,
) -> tuple[Shell, list[tuple[str, ...]], contract.ReleasePreview, dict[str, object]]:
    app, calls = editor
    monkeypatch.delenv("PYPOE_BOT_USER", raising=False)
    monkeypatch.delenv("PYPOE_BOT_PASSWORD", raising=False)
    app.session.offline = not live
    job = contract.release_preview(
        "mod",
        patch="1.0.0.2.8",
        data_dir=tmp_path,
        state_dir=tmp_path / "runs",
        live=live,
        snapshot=None if live else "pages.jsonl",
    )
    job.directory.mkdir(parents=True)
    from . import review_metadata

    report: dict[str, object] = {
        **review_metadata(tmp_path),
        "run_id": job.directory.name,
        "mode": "preview",
        "build": job.patch,
        "topics": ["mods"],
        "counts": {"mods": {"update": 2}},
        "completed": True,
    }
    if not live:
        report["snapshot"] = "pages.jsonl"
    write_text(job.report, json.dumps(report))
    write_text(job.directory / "todos.jsonl", "")
    write_text(
        job.directory / "plan.jsonl",
        "".join(
            json.dumps(
                {
                    "topic": "mods",
                    "title": f"Modifier:Test{i}",
                    "identity": f"Test{i}",
                    "page_id": i,
                    "revision": i,
                    "before": "old",
                    "after": "new",
                }
            )
            + "\n"
            for i in (1, 2)
        ),
    )
    app.runner = _PublishSimulator(calls, job, report, swapped=swapped)
    return app, calls, job, report


async def _open_selection_screen(app: Shell, job: contract.ReleasePreview) -> ReviewScreen:
    from pypoe.tui.review import ReviewScreen

    screen = ReviewScreen(Review.read(job.directory), 0, preview=job)
    await app.push_screen(screen)
    return screen


async def _choose_review_selection(
    app: Shell, pilot: Pilot[None], screen: ReviewScreen, *, live: bool
) -> None:
    await pilot.press("tab", "enter", "shift+tab")
    assert len(screen.chosen) == _EXPECTED_SELECTED
    await pilot.press(*"test2")
    assert action_label(screen.batch_actions, "show") == "Show 1 hidden mark"
    await pilot.press("escape")
    await pilot.press("space", "tab")
    if live:
        await pilot.press("down", "enter")
    else:
        await pilot.press("enter")
    if app.write_task:
        await app.write_task
    await pilot.pause()


async def _verify_offline_saved_review(
    app: Shell, pilot: Pilot[None], calls: list[tuple[str, ...]]
) -> None:
    from pypoe.tui.publish import SavedReview

    dialog = screen_of(app.screen, SavedReview)
    assert dialog.selection.count == 1
    assert json.loads(dialog.selection.path.read_bytes())["title"] == "Modifier:Test2"
    await pilot.press("f8", "f9")
    assert not calls
    assert app.screen is dialog


async def _check_publish_dialogs(
    app: Shell,
    pilot: Pilot[None],
    screen: ReviewScreen,
    calls: list[tuple[str, ...]],
    job: contract.ReleasePreview,
) -> None:
    from pypoe.tui.publish import PublishBatch

    assert app.screen is screen
    assert screen.results.has_focus
    await pilot.press("space", "down", "down")
    assert screen.batch_actions.has_focus
    assert [action.id for action in screen.batch_actions.options] == [
        "publish",
        "save",
        "toggle",
        "files",
    ]
    assert screen.batch_actions.content_region.height == screen.batch_actions.option_count
    await pilot.press("up", "tab", "enter")
    publish = screen_of(app.screen, PublishBatch)
    assert not calls
    assert "Wiki account" in str(publish.status.content)
    await pilot.press("escape")
    app.session.reader = ReaderLogin("Test@Reader", "test", 500)
    await pilot.press("enter")
    publish = screen_of(app.screen, PublishBatch)
    assert not calls
    assert "cannot edit" in str(publish.status.content)
    await pilot.press("escape")
    app.session.reader = ReaderLogin("Test@Bot", "test", 500, frozenset({"edit"}))
    await pilot.press("enter")
    dialog = screen_of(app.screen, PublishBatch)
    assert not calls
    assert dialog.status.has_class("warning")
    assert len(dialog.changes) == _EXPECTED_DIALOG_CHANGES
    assert "Test@Bot" in str(dialog.status.content)
    await pilot.press("up", "pagedown")
    assert highlighted(dialog.actions).id == "cancel"
    await pilot.press("enter")
    assert not calls
    assert app.screen is screen
    assert len(list(job.directory.glob("reviewed*.jsonl"))) == 1


async def _finish_live_publish(
    app: Shell,
    pilot: Pilot[None],
    screen: ReviewScreen,
    calls: list[tuple[str, ...]],
    *,
    swapped: bool,
) -> None:
    from pypoe.tui.review import ReviewScreen

    await pilot.press("enter", "down", "enter")
    if app.write_task:
        await app.write_task
    await pilot.pause()
    [argv] = calls
    assert argv[:2] == ("wiki", "publish")
    assert "--no-input" in argv
    assert argv[argv.index("--limit") + 1] == "2"
    saved = Path(argv[2])
    assert argv[argv.index("--sha256") + 1] == _file_sha256(saved)
    review_screen = screen_of(app.screen, ReviewScreen)
    assert not review_screen.selectable
    if swapped:
        assert not review_screen.can_verify
        assert [e.status for e in review_screen.entries] == ["Unverified", "Unverified"]
        assert not screen.can_publish
        return
    counts = cast("dict[str, object]", review_screen.review.report["counts"])
    mods = cast("dict[str, object]", counts["mods"])
    assert mods["saved"] == _EXPECTED_SAVED_MODS
    await pilot.press("escape")
    assert app.screen is screen
    assert not screen.chosen
    assert not screen.entries
    assert highlighted(screen.batch_actions).id == "back"


@pytest.mark.parametrize(("live", "swapped"), [(True, False), (False, False), (True, True)])
@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_review_selection_requires_separate_live_confirmation(
    editor: EDITOR,
    tmp_path: Path,
    *,
    live: bool,
    swapped: bool,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app, calls, job, _report = _prepare_selection_job(
        editor, tmp_path, monkeypatch, live=live, swapped=swapped
    )
    async with app.run_test(size=(120, 36)) as pilot:
        screen = await _open_selection_screen(app, job)
        await _choose_review_selection(app, pilot, screen, live=live)
        if not live:
            await _verify_offline_saved_review(app, pilot, calls)
            return
        await _check_publish_dialogs(app, pilot, screen, calls, job)
        await _finish_live_publish(app, pilot, screen, calls, swapped=swapped)


@dataclass(frozen=True, slots=True)
class _LocalActionCase:
    game: int
    search: str
    label: str
    action: tuple[str, str]
    operand: str | None


_LOCAL_ACTION_CASES = (
    _LocalActionCase(
        2, "export gemtags", "Save Lua module · Gem tags", ("module", "export"), "gemtags"
    ),
    _LocalActionCase(2, "export game tables", "Save game tables", ("table", "catalog"), None),
    _LocalActionCase(1, "export base items", "Save base items", ("item", "export"), None),
    _LocalActionCase(1, "export gems", "Save gems", ("item", "export"), None),
    _LocalActionCase(1, "export modifiers", "Save modifiers", ("mod", "export"), None),
    _LocalActionCase(
        1, "export passive skills", "Save passive skills", ("passive", "export"), None
    ),
)


@pytest.mark.parametrize("case", _LOCAL_ACTION_CASES)
@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_local_wiki_actions_are_scoped_to_the_selected_game(
    editor: EDITOR,
    tmp_path: Path,
    case: _LocalActionCase,
) -> None:
    from pypoe.tui.readout import Readout

    game, search, label, action, operand = (
        case.game,
        case.search,
        case.label,
        case.action,
        case.operand,
    )
    app, calls = editor
    app.session.source = Source(
        game, tmp_path, "1.0.0.2.8" if game == _POE2_GAME else None, "French"
    )

    async def export(argv: tuple[str, ...], *, durable: bool = False) -> Result:
        await asyncio.sleep(0)
        assert durable
        calls.append(argv)
        destination = Path(argv[argv.index("--output-dir") + 1])
        _create_directory(destination)
        write_text(destination / "draft.txt", "Saved")
        return Result(0, b"", b"")

    app.runner = export

    async with app.run_test(size=(110, 32)) as pilot:
        await pilot.press(*"wiki", "enter", "slash", *"preview")
        menu = screen_of(app.screen, WikiUpdates)
        assert menu.actions.option_count
        menu.search.value = search
        await pilot.pause()
        assert menu.actions.option_count == 1
        assert label in str(menu.actions.get_option_at_index(0).prompt)
        await pilot.press("enter")
        form = screen_of(app.screen, WikiTask)
        form.set_folder(tmp_path / "drafts")
        if action[0] == "passive":
            assert "--alternate" not in form.request().argv
            form.actions.restore("tree")
            await pilot.press("enter")
        await pilot.press("end", "enter")
        if app.write_task:
            await app.write_task
        [argv] = calls
        assert ("--alternate" in argv) == (action[0] == "passive")
        assert argv[:2] == action
        assert "--offline" in argv
        assert ("--patch" in argv) == (game == _POE2_GAME)
        assert ("--exclude-gems" in argv) == (search == "export base items")
        assert ("--class-id" in argv) == (search == "export gems")
        if operand:
            assert argv[-1] == operand
        readout = screen_of(app.screen, Readout)
        assert isinstance(readout.data, str)
        assert "Drafts saved" in readout.data


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_poe1_menu_and_confirmation_use_the_selected_wiki(
    editor: EDITOR, tmp_path: Path
) -> None:
    from pypoe.export.catalog import comparisons
    from pypoe.tui.wiki_updates import WikiTask
    from pypoe.wiki.sites import POE1

    app, calls = editor
    app.session.source = Source(1, tmp_path, "3.30.0.9.2")
    app.session.offline = False

    async with app.run_test(size=(110, 32)) as pilot:
        await pilot.press(*"wiki", "enter", "enter")
        menu = screen_of(app.screen, WikiUpdates)
        topics = comparisons(1).keys() - {"artwork"}
        assert {o.id for o in menu.actions.options} == {f"compare:{key}" for key in topics}
        assert POE1.live in str(menu.info.content)
        for key in ("item", "gem", "mastery", "map-series", "module"):
            menu.actions.restore("compare:" + key)
            await pilot.press("enter")
            form = screen_of(app.screen, WikiTask)
            assert not {"seed", "discovery"} & {o.id for o in form.actions.options}
            if key == "module":
                form.actions.restore("module")
                await pilot.press("enter")
                assert (
                    screen_of(app.screen, ActionMenu).actions.option_count == _EXPECTED_MENU_OPTIONS
                )
                await pilot.press(*"heist", "enter")
                assert app.screen is form
            job = form.request()
            assert isinstance(job, contract.ReleasePreview)
            assert job.game == 1
            assert job.topic == key
            assert job.directory.is_relative_to(POE1.state(app.session.reports))
            assert "--create" in job.argv
            assert "--offline" not in job.argv
            await pilot.press("end", "enter")
            dialog = screen_of(app.screen, Confirm)
            assert "www.poewiki.net" in dialog.message
            assert "PoE 1" in dialog.message
            if key == "module":
                assert job.argv[job.argv.index("--module") + 1] == "heist"
                assert "Heist" in dialog.message
            await pilot.press("escape", "escape")
            assert app.screen is menu
        assert not calls


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_table_preview_can_include_a_new_catalog(editor: EDITOR, tmp_path: Path) -> None:
    app, _ = editor

    async with app.run_test(size=(110, 32)) as pilot:
        await pilot.press(*"compare data", "enter")
        form = screen_of(app.screen, WikiTask)
        (tmp_path / "pages.jsonl").touch()
        form.set_copy(tmp_path / "pages.jsonl")
        assert "--create" in form.request().argv
        await pilot.press("home", "down", "enter")
        argv = form.request().argv
        assert "--create" not in argv
        assert "--offline" in argv
        assert argv[argv.index("--topic") + 1] == "data"
        await pilot.press("enter")
        assert "--create" in form.request().argv


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_module_draft_suggestions_reuse_the_portable_name(
    editor: EDITOR, tmp_path: Path
) -> None:
    app, _ = editor
    app.session.source = Source(1, tmp_path)
    (tmp_path / "minimap drafts").mkdir()

    async with app.run_test(size=(120, 36)) as pilot:
        await pilot.press(*"wiki", "enter", "slash", *"export minimap", "enter")
        assert screen_of(app.screen, WikiTask).output == tmp_path / "minimap drafts (2)"


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_live_read_requires_explicit_choice_and_shows_early_failure(editor: EDITOR) -> None:
    app, calls = editor
    app.session.offline = False

    async def fail(argv: tuple[str, ...], *, durable: bool = False) -> Result:
        await asyncio.sleep(0)
        assert durable
        calls.append(argv)
        return Result(2, b"", b"Missing local data [items]")

    app.runner = fail

    async with app.run_test(size=(120, 36)) as pilot:
        form = await open_preview(app, pilot)
        assert form.live
        assert not calls
        assert not {"reader", "data", "copy", "scope"}.intersection(
            o.id for o in form.actions.options
        )
        await pilot.press("enter", "down", "enter")
        if app.write_task:
            await app.write_task
        [argv] = calls
        assert argv[:3] == ("wiki", "compare", "--live")
        assert "--wiki-snapshot" not in argv
        assert app.screen is form
        assert not form.busy
        assert "Missing local data [items]" in str(form.status.content)
        await pilot.press("enter", "escape")
        assert len(calls) == 1


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_wiki_search_help_and_validation(editor: EDITOR, tmp_path: Path) -> None:
    from pypoe.tui.manage import Manage
    from pypoe.tui.readout import Readout

    app, calls = editor
    app.session.source = Source(2, tmp_path)

    async with app.run_test(size=(102, 30)) as pilot:
        await pilot.press(*"wiki", "enter")
        menu = screen_of(app.screen, WikiUpdates)
        assert [o.id for o in menu.actions.options] == [
            "compare",
            "history",
            "copies",
            "artwork",
        ]
        for term, key in [
            ("draft", "export"),
            ("review", "history"),
            ("snapshot", "copies"),
            ("assets", "artwork"),
        ]:
            await pilot.press(*term)
            assert highlighted(menu.actions).id == key
            await pilot.press("escape")
        await pilot.press("enter", "enter")
        form = screen_of(app.screen, WikiTask)
        assert form.status.region.bottom <= _MAX_STATUS_BOTTOM
        assert "local build" in str(form.status.content)
        assert form.actions.highlighted_option is form.actions.get_option("data")
        assert not isinstance(form, Manage)
        app.session.source = Source(2, tmp_path, "1.0.0.2.8")
        await pilot.press("escape", "enter")
        form = screen_of(app.screen, WikiTask)
        assert form.actions.highlighted_option is form.actions.get_option("copies")
        assert "Choose an offline copy" in str(highlighted(form.actions).prompt)
        await pilot.press("f1")
        readout = screen_of(app.screen, Readout)
        assert isinstance(readout.data, str)
        assert "revision" in readout.data
        assert not calls


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_import_poe1_copy_preserves_masteries_and_uses_its_own_folder(
    editor: EDITOR, tmp_path: Path
) -> None:
    from pypoe.tui.wiki_library import WikiCopies, metadata
    from pypoe.wiki.sites import POE1

    app, calls = editor
    previous = app.session.source
    app.session.source = Source(1, tmp_path, "3.30.0.9.2")
    path = tmp_path / "masteries.jsonl"
    page = Snapshot("Mastery:Focus", 1, 2, "{{Mastery|id=Focus}}", "2025-01-01T10:00:00Z", 10000)
    write_text(path, json.dumps(asdict(page)) + "\n")

    async with app.run_test(size=(102, 30)) as pilot:
        copies = WikiCopies()
        await app.push_screen(copies)
        copies.start(path)
        assert app.write_task is not None
        await app.write_task
        await pilot.pause()
        [argv] = calls
        assert argv[argv.index("--game") + 1] == "1"
        assert copies.root == tmp_path / "wiki-copies" / POE1.domain
        [saved] = copies.files.values()
        assert metadata(saved.parent)["wiki"] == POE1.api
        await pilot.press("enter")
        assert app.session.wiki_copy == saved
        app.session.source = previous
        assert app.session.wiki_copy is None


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_import_copy_and_compare_without_pasting_internal_paths(
    editor: EDITOR, tmp_path: Path
) -> None:
    from textual.widgets import Input

    from pypoe.tui.wiki_library import WikiCopies

    app, calls = editor
    pages = tmp_path / "old pages.jsonl"
    write_text(
        pages, json.dumps(asdict(Snapshot("Test", 1, 2, "Article", "2025-01-01T10:00:00Z"))) + "\n"
    )

    async with app.run_test(size=(102, 30)) as pilot:
        await pilot.press(*"wiki", "enter", *"copies", "enter")
        copies = screen_of(app.screen, WikiCopies)
        assert copies.actions.option_count == 1
        await pilot.press("enter")
        app.screen.query_one(Input).value = str(pages)
        await pilot.press("enter")
        if app.write_task:
            await app.write_task
        await pilot.pause()
        [argv] = calls
        assert "--offline" in argv
        assert "--live" not in argv
        assert copies.actions.option_count == _EXPECTED_COPY_OPTIONS, copies.status.content
        assert "1 page" in str(highlighted(copies.actions).prompt)
        await pilot.press("enter")
        form = await open_preview(app, pilot)
        assert not form.live
        assert form.snapshot is not None
        assert form.snapshot.is_file()
        assert form.snapshot != pages
        assert str(form.snapshot) in form.request().argv


@pytest.mark.parametrize("signed_in", [False, True])
@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_download_requires_explicit_confirmation_without_a_game(
    editor: EDITOR, *, signed_in: bool
) -> None:
    app, calls = editor
    app.session.source = Source()
    app.session.offline = False
    if signed_in:
        app.session.reader = ReaderLogin("Helper@Read", "mock", 500)

    async def simulate(argv: tuple[str, ...], *, durable: bool = False) -> Result:
        await asyncio.sleep(0)
        assert durable
        calls.append(argv)
        folder = Path(argv[argv.index("--output-dir") + 1])
        _create_directory(folder, parents=True)
        (folder / "pages.jsonl.gz").touch()
        write_text(
            folder / "report.json",
            json.dumps({"pages": 1234, "source": "live", "last_read": "2025-01-01T12:00:00Z"}),
        )
        return Result(0, b"", b"")

    app.runner = simulate

    from pypoe.tui.wiki_library import WikiCopies

    async with app.run_test(size=(120, 36)) as pilot:
        await pilot.press(*"copies", "enter", "enter", "escape", "enter")
        confirm = screen_of(app.screen, Confirm)
        assert ("Helper@Read" if signed_in else "Anonymous") in confirm.message
        assert not calls
        await pilot.press("down", "enter")
        if app.write_task:
            await app.write_task
        [argv] = calls
        assert argv[:3] == ("wiki", "audit", "--live")
        assert ("--login-reader" in argv) == signed_in
        assert str(app.session.wiki_cache) in argv
        assert "1,234 pages" in str(highlighted(screen_of(app.screen, WikiCopies).actions).prompt)
        await pilot.press("enter")
        wiki_copy = app.session.wiki_copy
        assert wiki_copy is not None
        assert wiki_copy.is_file()


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_browsing_history_does_not_redirect_future_reports(
    editor: EDITOR, tmp_path: Path
) -> None:
    app, calls = editor
    original = app.session.reports
    other = tmp_path / "another folder"
    other.mkdir()

    from pypoe.tui.choices import LocalPath
    from pypoe.tui.wiki_library import History

    async with app.run_test(size=(102, 30)) as pilot:
        await pilot.press(*"history", "enter", "end", "enter")
        from textual.widgets import Input

        path_screen = screen_of(app.screen, LocalPath)
        path_screen.query_one(Input).value = str(other)
        await pilot.press("enter")
        assert screen_of(app.screen, History).root == other
        assert app.session.reports == original
        assert not calls


def _prepare_history_job(app: Shell, tmp_path: Path) -> tuple[contract.ReleasePreview, Path, str]:
    job = contract.release_preview(
        "mod", patch="1.0.0.2.8", data_dir=tmp_path, state_dir=app.session.reports, live=True
    )
    job.directory.mkdir(parents=True)
    write_text(
        job.report,
        json.dumps(
            {
                "mode": "preview",
                "run_id": job.directory.name,
                "completed": True,
                "build": job.patch,
                "topics": ["mods"],
                "counts": {"mods": {"update": 1}},
            }
        ),
    )
    (job.directory / "todos.jsonl").touch()
    line = (
        json.dumps(
            {
                "title": "A",
                "topic": "mods",
                "page_id": 1,
                "revision": 1,
                "before": "old",
                "after": "new",
            }
        )
        + "\n"
    )
    write_text(
        job.directory / "plan.jsonl",
        line + line.replace('"A"', '"B"').replace('"page_id": 1', '"page_id": 2'),
    )
    saved = job.directory / "reviewed.jsonl"
    write_text(saved, line)
    return job, saved, line


@final
class _HistoryRecheck:
    def __init__(
        self,
        calls: list[tuple[str, ...]],
        job: contract.ReleasePreview,
        saved: Path,
        line: str,
    ) -> None:
        self.calls = calls
        self.job = job
        self.saved = saved
        self.line = line

    async def __call__(self, argv: tuple[str, ...], *, durable: bool = False) -> Result:
        await asyncio.sleep(0)
        assert durable
        assert argv[1] == "compare"
        assert "--live" in argv
        assert Path(argv[argv.index("--marks") + 1]) == self.saved
        assert (
            argv[argv.index("--marks-sha256") + 1]
            == hashlib.sha256(self.saved.read_bytes()).hexdigest()
        )
        self.calls.append(argv)
        folder = self.job.directory.parent / argv[argv.index("--run-id") + 1]
        folder.mkdir()
        write_text(
            folder / "report.json",
            json.dumps(json.loads(self.job.report.read_text()) | {"run_id": folder.name}),
        )
        write_text(folder / "plan.jsonl", self.line)
        (folder / "todos.jsonl").touch()
        return Result(0, b"", b"")


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_history_restores_exact_selection_and_requires_new_comparison(
    editor: EDITOR, tmp_path: Path
) -> None:
    from pypoe.tui.publish import SavedReview
    from pypoe.tui.review import ReviewScreen

    app, calls = editor
    app.session.offline = False
    job, saved, line = _prepare_history_job(app, tmp_path)

    async with app.run_test(size=(120, 36)) as pilot:
        await pilot.press(*"history", "enter", "down", "enter")
        await wait_workers(app)
        await pilot.pause()
        assert isinstance(app.screen, ReviewScreen)
        original = screen_of(app.screen, ReviewScreen)
        assert len(original.chosen) == 1
        await pilot.press("down", "space", "tab", "enter")
        confirm = screen_of(app.screen, Confirm)
        assert "2 selected articles" in confirm.message
        assert "A\nB" in confirm.message
        await pilot.press("escape")
        assert app.screen is original
        assert len(original.chosen) == _EXPECTED_SELECTED
        assert not calls
        assert list(job.directory.glob("reviewed*.jsonl")) == [saved]
        await pilot.press("up", "space", "tab", "down", "enter")
        if app.write_task:
            await app.write_task
        await pilot.pause()
        saved_screen = screen_of(app.screen, SavedReview)
        assert not calls
        assert "recheck" not in {o.id for o in saved_screen.actions.options}
        await pilot.press("escape")
        assert original.results.has_focus
        await pilot.press("tab", "home")
        previous = set(job.directory.glob("reviewed*.jsonl"))
        app.runner = _HistoryRecheck(calls, job, saved, line)
        await pilot.press("enter")
        assert not calls
        await pilot.press("down", "enter")
        await pilot.pause()
        assert len(calls) == 1
        rechecked = screen_of(app.screen, ReviewScreen)
        assert rechecked.can_publish
        assert len(rechecked.chosen) == 1
        assert previous == set(job.directory.glob("reviewed*.jsonl"))
        write_text(saved, line.replace("old", "changed"))
        with pytest.raises(ValueError, match="does not match"):
            assert Review.read(job.directory).restore(saved)[1]


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_live_discovery_and_reader_settings_do_not_leak_offline(
    editor: EDITOR, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:

    def connect(user: str, password: str, game: int) -> ReaderLogin:
        return ReaderLogin(user, password, 500, game=game)

    monkeypatch.setattr(ReaderLogin, "connect", staticmethod(connect))
    app, calls = editor
    app.session.offline = False

    async with app.run_test(size=(120, 36)) as pilot:
        form = await open_preview(app, pilot)
        assert "smart" in form.request().argv
        assert "Smart skips" in str(form.info.content)
        form.set_dump(tmp_path / "dump.xml")
        assert "--seed-dump" in form.request().argv
        form.actions.restore("discovery")
        await pilot.press("enter")
        assert "exhaustive" in form.request().argv
        assert "--seed-dump" in form.request().argv
        assert "quick" not in form.discovery
        assert "Exhaustive checks" in str(form.info.content)
        assert "reader" not in {opt.id for opt in form.actions.options}
        app.session.reader = ReaderLogin("Test@Reader", "test-password", 500)
        assert "--login-reader" in form.request().argv
        assert str(app.session.wiki_cache) in form.request().argv
        path = tmp_path / "pages"
        path.touch()
        form.set_copy(path)
        assert not {"discovery", "seed"}.intersection(o.id for o in form.actions.options)
        assert "saved copy" in str(form.info.content)
        assert not {"--discovery", "--login-reader", "--seed-dump"}.intersection(
            form.request().argv
        )
        assert not calls


@final
class _BlockingRunner:
    def __init__(self) -> None:
        self.calls: list[tuple[str, ...]] = []
        self.stopped: list[tuple[str, ...]] = []
        self.reports: list[Callable[[Progress], None] | None] = []

    async def __call__(self, argv: tuple[str, ...], *, durable: bool = False) -> Result:
        del durable
        from pypoe.tui.runner import progress_listener

        self.calls.append(argv)
        self.reports.append(progress_listener.get())
        try:
            assert await asyncio.Event().wait()
        finally:
            self.stopped.append(argv)
        return Result(0, b"", b"")


async def _start_stoppable_operation(
    app: Shell, pilot: Pilot[None], operation: str, path: Path
) -> WikiTask | WikiCopies:
    from pypoe.tui.wiki_library import WikiCopies

    form: WikiTask | WikiCopies
    if operation in {"download", "import"}:
        await pilot.press(*"copies", "enter")
        copies = screen_of(app.screen, WikiCopies)
        copies.start(path if operation == "import" else None)
        form = copies
    else:
        if operation == "draft":
            await pilot.press(*"wiki", "enter", *"draft", "enter", "enter")
            form = screen_of(app.screen, WikiTask)
        else:
            form = await open_preview(app, pilot)
            if operation == "offline":
                form.set_copy(path)
        await pilot.press("end", "enter")
        if operation == "live":
            await pilot.press("down", "enter")
    await pilot.pause()
    return form


def _assert_running_panel(app: Shell, form: WikiTask | WikiCopies, operation: str) -> None:
    assert app.write_task
    assert form.actions.disabled
    assert "Esc Stop" in str(form.keys.content)
    assert not str(form.row_actions.content)
    panel = form.status.region
    assert panel.y < _MAX_PANEL_TOP
    assert panel.height == _EXPECTED_PANEL_HEIGHT
    lines = compositor(app.screen).render_strips()
    visible = "\n".join(line.text for line in lines)
    assert "Esc Stop" in lines[panel.y].text
    assert visible.count("Esc Stop") == 1
    if operation in {"live", "offline", "draft"}:
        assert visible.count("No wiki") == 1
        assert "No wiki" not in str(form.keys.content)
    if operation == "draft":
        assert not any(option.id == "run" for option in form.actions.options)


def _assert_stopped_panel(app: Shell, form: WikiTask | WikiCopies) -> None:
    assert app.screen is form
    assert not app.write_task
    assert not form.actions.disabled
    assert "stopped" in str(form.status.content)
    assert not form.status.has_class("working")
    assert form.status.has_class("warning")
    assert form.actions.display
    assert not form.status.has_class("activity")


@pytest.mark.parametrize("operation", ["live", "offline", "draft", "download", "import"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_escape_stops_wiki_progress_and_restores_controls(
    editor: EDITOR, tmp_path: Path, operation: str
) -> None:
    app, _ = editor
    app.session.offline = operation == "offline"
    from pypoe.support.progress import Progress

    runner = _BlockingRunner()
    app.runner = runner
    path = tmp_path / "pages.jsonl"
    path.touch()
    async with app.run_test(size=(102, 30)) as pilot:
        form = await _start_stoppable_operation(app, pilot, operation, path)
        _assert_running_panel(app, form, operation)
        panel = form.status.region
        listener = runner.reports[0]
        assert listener is not None
        listener(Progress("Processing", 120, unit="pages", detail="long path " * 24))
        await pilot.pause()
        assert form.status.region == panel
        assert "120 pages" in str(form.status.content)
        await pilot.press("escape")
        await pilot.pause()
        _assert_stopped_panel(app, form)
        assert len(runner.stopped) == 1
        assert runner.stopped == runner.calls
        if operation == "live":
            await pilot.press("end", "enter", "down", "enter", "escape")
            assert not app.write_task
            assert len(runner.stopped) == _EXPECTED_STOPPED


def _failing_once_connect(checks: list[str]) -> Callable[[str, str, int], ReaderLogin]:
    def check(user: str, password: str, game: int) -> ReaderLogin:
        assert game == _POE2_GAME
        checks.append(user)
        if len(checks) == 1:
            raise ValueError("Invalid password")
        return ReaderLogin(user, password, 500)

    return check


def _install_reader_login(
    monkeypatch: pytest.MonkeyPatch,
    app: Shell,
    urls: list[str],
    checks: list[str],
) -> None:
    monkeypatch.delenv("PYPOE_READ_USER", raising=False)
    monkeypatch.delenv("PYPOE_READ_PASSWORD", raising=False)
    monkeypatch.setattr(app, "open_url", urls.append)
    monkeypatch.setattr(ReaderLogin, "connect", staticmethod(_failing_once_connect(checks)))


@pytest.mark.parametrize("size", [(102, 30), (120, 34)])
@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_reader_login_validates_before_comparison_and_supports_sign_out(
    editor: EDITOR, monkeypatch: pytest.MonkeyPatch, size: tuple[int, int]
) -> None:
    from pypoe.tui.manage import Manage
    from pypoe.tui.reader_login import ReaderSetup

    app, calls = editor
    app.session.offline = False
    urls: list[str] = []
    checks: list[str] = []
    _install_reader_login(monkeypatch, app, urls, checks)

    async with app.run_test(size=size) as pilot:
        await pilot.press(*"settings", "enter", "down", "down", "down", "down")
        form = screen_of(app.screen, Manage)
        await pilot.press("enter", "tab", "tab", "down", "down", "enter", "down", "enter", "tab")
        setup = screen_of(app.screen, ReaderSetup)
        assert setup.password.password
        assert urls == ["https://www.poe2wiki.net/wiki/Special:BotPasswords"]
        assert setup.keys.region.bottom <= size[1]
        await pilot.press("enter")
        assert "Account@Preview" in str(setup.status.content)
        setup.user.value = "Reader@Preview"
        await pilot.press("enter", "enter")
        assert not checks
        assert setup.password.has_focus
        assert setup.status.has_class("error")
        setup.password.value = "bad-password"
        await pilot.press("enter", "enter")
        assert not checks
        await pilot.press("enter", "down", "enter")
        await wait_workers(app)
        assert app.screen is setup
        assert "Login failed" in str(setup.status.content)
        assert not app.session.reader
        assert not calls
        assert not setup.password.value
        setup.password.value = "generated-test-password"
        await pilot.press("enter", "down", "enter")
        await wait_workers(app)
        await pilot.pause()
        assert app.screen is form
        assert "Signed in" in str(form.message.content)
        assert "account applies immediately" in str(form.message.content)
        assert not form.edited_settings()
        assert "generated-test-password" not in repr(app.session.reader)
        assert "generated-test-password" not in repr(app.session.preferences())
        await pilot.press("enter", "escape")
        assert app.session.reader
        assert not calls
        await pilot.press("enter", "down", "down", "enter")
        assert not app.session.reader
        assert "Signed out" in str(form.message.content)
        assert not calls


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_failed_reader_session_reports_settings_without_opening_login(editor: EDITOR) -> None:

    app, calls = editor
    app.session.offline = False
    app.session.reader = ReaderLogin("Test@Reader", "invalid-test-value", 500)

    async def failed(argv: tuple[str, ...], *, durable: bool = False) -> Result:
        await asyncio.sleep(0)
        del durable
        calls.append(argv)
        build = app.session.source.build
        assert build is not None
        folder = app.session.reports / build / argv[argv.index("--run-id") + 1]
        folder.mkdir(parents=True)
        write_text(
            folder / "report.json",
            json.dumps(
                {
                    "run_id": folder.name,
                    "mode": "preview",
                    "counts": {},
                    "reader_login_failed": True,
                }
            ),
        )
        return Result(1, b"", b"Reader login failed")

    app.runner = failed

    async with app.run_test(size=(120, 36)) as pilot:
        form = await open_preview(app, pilot)
        await pilot.press("enter", "down", "enter")
        if app.write_task:
            await app.write_task
        await pilot.pause()
        assert app.screen is form
        assert not form.busy
        assert len(calls) == 1
        assert "Settings → Wiki account" in str(form.status.content)
        assert form.status.has_class("error")


@final
class _KeyringBackend:
    def __init__(self) -> None:
        self.stored: dict[str, tuple[str, str]] = {}
        self.checks: list[str] = []

    def connect(self, user: str, password: str, game: int) -> ReaderLogin:
        assert game == _POE2_GAME
        if password != "generated-test-password":  # ruff: ignore[hardcoded-password-string] - Synthetic login fixture.
            raise ValueError
        self.checks.append(user)
        return ReaderLogin(user, password, 500)


def _install_keyring(monkeypatch: pytest.MonkeyPatch, keyring: _KeyringBackend) -> None:
    from pypoe.support.bot_login import BotLogin

    def save(role: object, *pair: str) -> None:
        keyring.stored[str(role)] = (pair[0], pair[1])

    def load(role: object) -> tuple[str, str] | None:
        return keyring.stored.get(str(role))

    def forget(role: str, *, expected: bool) -> bool:
        assert keyring.stored[role] == expected
        del keyring.stored[role]
        return True

    monkeypatch.setattr(BotLogin, "save", save)
    monkeypatch.setattr(BotLogin, "load", load)
    monkeypatch.setattr(BotLogin, "forget", forget)
    monkeypatch.setattr(ReaderLogin, "connect", staticmethod(keyring.connect))


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_reader_login_keyring_controls(
    editor: EDITOR, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pypoe.support.bot_login import BotLogin
    from pypoe.tui.reader_login import ReaderSetup

    app, _ = editor
    app.session.offline = False
    keyring = _KeyringBackend()

    def current_reader() -> ReaderLogin | None:
        return app.session.reader

    _install_keyring(monkeypatch, keyring)

    async with app.run_test(size=(102, 30)) as pilot:
        await pilot.press(*"settings", "enter", "down", "down", "down", "down")
        form = app.screen
        await pilot.press("enter")
        setup = screen_of(app.screen, ReaderSetup)
        assert "Ctrl+Q Quit" in str(setup.keys.content)
        setup.user.value = "Reader@Preview"
        setup.password.value = "invalid"
        assert "Space" not in str(setup.row_actions.content)
        await pilot.press("tab", "tab", "down")
        assert str(setup.row_actions.content) == "Enter Toggle"
        await pilot.press("enter", "up", "enter", "down", "enter")
        await wait_workers(app)
        assert not keyring.stored
        assert not app.session.reader
        setup.password.value = "generated-test-password"
        await pilot.press("tab", "enter", "down", "enter")
        await wait_workers(app)
        assert keyring.stored[BotLogin.READER] == ("Reader@Preview", "generated-test-password")
        await pilot.press("enter", "down", "down", "enter")
        assert current_reader() is None
        assert keyring.stored
        await pilot.press("enter", "enter", "down", "enter")
        await wait_workers(app)
        assert current_reader() is not None
        assert keyring.checks == ["Reader@Preview"] * 2
        await pilot.press("enter", "up", "enter")
        assert app.screen is form
        assert keyring.stored
        assert current_reader() is not None
        await pilot.press("enter", "end", "enter")
        await wait_workers(app)
        await pilot.press("up", "enter")
        assert isinstance(app.screen, ReaderSetup)
        assert keyring.stored
        assert current_reader() is not None
        await pilot.press("enter")
        await wait_workers(app)
        await pilot.press("down", "enter")
        await wait_workers(app)
        assert current_reader() is None
        assert not keyring.stored


_TWO_ZONE_TITLES = ("Area:MapSwarm", "Area:MapMezzanine")


def _two_zone_plan(titles: tuple[str, str]) -> str:
    return "".join(
        json.dumps(
            {
                "topic": "areas",
                "title": title,
                "identity": title,
                "page_id": i,
                "revision": i,
                "before": "old",
                "after": "new",
            }
        )
        + "\n"
        for i, title in enumerate(titles, 1)
    )


@final
class _TwoZoneRunner:
    def __init__(
        self,
        app: Shell,
        calls: list[tuple[str, ...]],
        tmp_path: Path,
        titles: tuple[str, str],
        plan: str,
    ) -> None:
        self.app = app
        self.calls = calls
        self.tmp_path = tmp_path
        self.titles = titles
        self.plan = plan

    async def __call__(self, argv: tuple[str, ...], *, durable: bool = False) -> Result:
        await asyncio.sleep(0)
        assert durable
        self.calls.append(argv)
        build = self.app.session.source.build
        assert build is not None
        folder = self.app.session.reports / build / argv[argv.index("--run-id") + 1]
        folder.mkdir(parents=True)
        publishing = argv[1] == "publish"
        from . import review_metadata

        report: dict[str, object] = {
            **review_metadata(self.tmp_path),
            "mode": "publish" if publishing else "preview",
            "run_id": folder.name,
            "build": self.app.session.source.build,
            "completed": True,
            "topics": ["areas"],
            "counts": {
                "areas": {"saved": 1, "error": 1} if publishing else {"update": 2, "review": 1}
            },
        }
        if publishing:
            report["reviewed"] = read_approval(
                Path(argv[2]), argv[argv.index("--sha256") + 1]
            ).reference
        write_text(folder / "report.json", json.dumps(report))
        write_text(folder / "plan.jsonl", self.plan)
        write_text(
            folder / "todos.jsonl",
            json.dumps(
                {
                    "title": self.titles[1] if publishing else "Unrelated",
                    "topic": "areas",
                    "status": "error" if publishing else "review",
                }
            ),
        )
        if publishing:
            write_text(
                folder / "coverage.jsonl",
                json.dumps({"title": self.titles[0], "topic": "areas", "status": "saved"})
                + "\n"
                + (folder / "todos.jsonl").read_text(),
            )
        return Result(int(publishing), b"", b"")


@final
class _InterruptedRunner:
    def __init__(self, calls: list[tuple[str, ...]]) -> None:
        self.calls = calls

    async def __call__(self, argv: tuple[str, ...], *, durable: bool = False) -> Result:
        await asyncio.sleep(0)
        assert durable
        assert argv[1] == "publish"
        self.calls.append(argv)
        raise ConnectionError("Disconnected")


def _prepare_two_zone_case(
    editor: EDITOR, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Shell, list[tuple[str, ...]], tuple[str, str]]:
    app, calls = editor
    for name in ("PYPOE_BOT_USER", "PYPOE_BOT_PASSWORD"):
        monkeypatch.delenv(name, raising=False)
    app.session.offline = False
    app.session.reader = ReaderLogin("Test@Bot", "test", 500, frozenset({"edit"}))
    plan = _two_zone_plan(_TWO_ZONE_TITLES)
    app.runner = _TwoZoneRunner(app, calls, tmp_path, _TWO_ZONE_TITLES, plan)
    return app, calls, _TWO_ZONE_TITLES


async def _run_partial_publish_flow(
    app: Shell, pilot: Pilot[None], calls: list[tuple[str, ...]], titles: tuple[str, str]
) -> ReviewScreen:
    from pypoe.tui.review import ReviewScreen
    from pypoe.tui.wiki_updates import WikiTask

    await pilot.press(*"wiki", "enter", *"areas", "enter")
    form = screen_of(app.screen, WikiTask)
    assert not form.direct
    assert not calls
    await pilot.press("up", "enter")
    assert not calls
    await pilot.press("escape", "down", "enter", "down", "enter")
    if app.write_task:
        await app.write_task
    await pilot.pause()
    screen = screen_of(app.screen, ReviewScreen)
    assert len(screen.entries) == _EXPECTED_ENTRIES
    await pilot.press("m", "a", "p")
    assert screen.search.has_focus
    assert "Space" not in str(screen.keys.content)
    assert "Space" not in str(screen.row_actions.content)
    await pilot.press("escape", "down", "tab", "end", "enter", "escape")
    assert screen.results.highlighted == 1
    assert screen.results.has_focus
    await pilot.press("up")
    await pilot.press("space", "down", "space", "down", "enter", "down", "enter")
    if app.write_task:
        await app.write_task
    await pilot.pause()
    assert len(calls) == _EXPECTED_CALLS
    review_screen = screen_of(app.screen, ReviewScreen)
    assert review_screen.publication
    assert [(d.title, d.status) for d in review_screen.entries] == [
        (titles[1], "Failed"),
        (titles[0], "Published"),
    ]
    await pilot.press("escape")
    assert app.screen is screen
    assert screen.results.has_focus
    assert [d.title for d in screen.chosen] == [titles[1]]
    assert screen.entries == list(screen.chosen)
    await pilot.press("enter")
    assert len(calls) == _EXPECTED_CALLS
    return screen


async def _run_interrupted_publish_flow(
    app: Shell,
    pilot: Pilot[None],
    screen: ReviewScreen,
    calls: list[tuple[str, ...]],
    titles: tuple[str, str],
) -> None:
    from pypoe.tui.review import ReviewScreen

    app.runner = _InterruptedRunner(calls)
    await pilot.press("escape", "tab", "enter", "down", "enter")
    if app.write_task:
        await app.write_task
    await pilot.pause()
    assert len(calls) == _EXPECTED_CALLS_THREE
    review_screen = screen_of(app.screen, ReviewScreen)
    assert review_screen.publication
    assert [(d.title, d.status) for d in review_screen.entries] == [(titles[1], "Unverified")]
    await pilot.press("escape")
    assert app.screen is screen
    assert not screen.can_publish
    assert highlighted(screen.batch_actions).id == "resume"


@pytest.mark.parametrize("size", [(102, 30), (128, 36)])
@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_two_zones_in_seven_keys_and_partial_success(
    editor: EDITOR, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, size: tuple[int, int]
) -> None:
    app, calls, titles = _prepare_two_zone_case(editor, tmp_path, monkeypatch)
    async with app.run_test(size=size) as pilot:
        screen = await _run_partial_publish_flow(app, pilot, calls, titles)
        await _run_interrupted_publish_flow(app, pilot, screen, calls, titles)


@pytest.mark.shared_native
def test_uncertain_publication_uses_exact_selection_and_never_treats_the_plan_as_success(
    native: Native | None,
    tmp_path: Path,
) -> None:
    from pypoe.wiki.release.review import Decision

    def row(title: str) -> Decision:
        return Decision(title, "Update", tmp_path / "plan.jsonl", 0, "areas", b"")

    report = Review(tmp_path)
    selected = [row("Area:MapSwarm"), row("Area:MapMezzanine")]
    report.changes = [*selected, row("Unrelated")]
    report.verified = {("areas", selected[0].title), ("areas", "Unrelated")}
    result = report.publication_results(selected)
    assert [(r.title, r.status) for r in result] == [
        (selected[1].title, "Unverified"),
        (selected[0].title, "Published"),
    ]
    assert "before retrying" in result[0].detail()
    assert not any(row.selectable for row in result)
    report.current.add(("areas", selected[1].title))
    outcomes = report.publication_results(selected)
    assert [row.status for row in outcomes] == ["Published", "Current"]
    assert "No edit" in outcomes[1].detail()
    if native is not None:
        for current, rows in (([], result), (list(report.current), outcomes)):
            assert native("review.outcomes", report.verified, current, [], selected) == [
                [r.title, r.status, r.selectable, r.detail()] for r in rows
            ]


@pytest.mark.shared_native
def test_missing_pending_note_preserves_status_and_other_publication_results(
    native: Native | None,
    tmp_path: Path,
) -> None:
    from pypoe.wiki.release.review import Decision, PublicationStatus

    first = Decision("Area:Town", "Update", tmp_path / "plan.jsonl", 0, "areas", b"")
    other = replace(first, title="Area:Forest")
    missing = replace(first, path=tmp_path / "todos.jsonl", status="pending")
    review = Review(tmp_path, problems=[replace(missing, status="review"), missing])
    review.verified.add(("areas", other.title))
    pending, verified = review.publication_results([first, other])
    assert pending.status == PublicationStatus.PENDING
    assert "verify" in pending.detail()
    assert verified.title == other.title
    assert verified.status == PublicationStatus.PUBLISHED
    assert not pending.selectable
    assert not verified.selectable
    if native is not None:
        assert native("review.outcomes", review.verified, [], review.problems, [first, other]) == [
            [r.title, r.status, r.selectable, r.detail()] for r in (pending, verified)
        ]


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_saved_with_errors_publication_shows_summary_and_stays_uncertain(
    editor: EDITOR, tmp_path: Path
) -> None:
    from pypoe.tui.review import ReviewScreen
    from pypoe.wiki.release.review import Decision

    app, _ = editor
    row = Decision("Bow", "Update", tmp_path / "plan.jsonl", 0, "items", b"")
    screen = ReviewScreen(Review(tmp_path, changes=[row]), 0, marked={row})
    outcome = replace(row, status="Saved with errors", outcome="Saved revision 102.")

    async with app.run_test(size=(120, 36)) as pilot:
        await app.push_screen(screen)
        await pilot.pause()
        screen.apply_publication([row], [outcome])
        await pilot.pause()
        assert "1 article saved with errors" in str(screen.status.content)
        assert screen.status.has_class("error")
        assert screen.uncertain == {("items", "Bow")}
        assert screen.chosen == {row}
        assert screen.remaining == [row]


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_up_to_date_is_a_success_not_an_empty_list(editor: EDITOR, tmp_path: Path) -> None:
    from pypoe.tui.review import ReviewScreen

    app, _ = editor
    report = Review(
        tmp_path,
        report={"mode": "preview", "completed": True, "counts": {"areas": {"current": 750}}},
    )

    async with app.run_test(size=(102, 30)) as pilot:
        screen = ReviewScreen(report, 0)
        await app.push_screen(screen)
        await pilot.pause()
        assert "All 750 articles are up to date" in str(screen.status.content)
        assert not screen.results.display
        assert screen.batch_actions.has_focus
        await pilot.press("enter")
        assert app.screen is not screen


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_export_bundled_snapshot_offline_without_a_build(
    editor: EDITOR, tmp_path: Path
) -> None:
    from pypoe.tui.readout import Readout
    from pypoe.tui.runner import run_cli
    from pypoe.wiki.poe2.uniques import UniquesParser

    app, _ = editor
    app.runner = run_cli
    app.session.source = Source()
    folder = tmp_path / "bundled"

    async with app.run_test(size=(102, 30)) as pilot:
        await pilot.press("down", "enter", *"unique", "enter")
        form = screen_of(app.screen, WikiTask)
        assert form.has_data()
        assert form.language == "English"
        form.set_folder(folder)
        await pilot.press("end", "enter")
        if app.write_task:
            await app.write_task
        await pilot.pause()
        readout = screen_of(app.screen, Readout)
        assert isinstance(readout.data, str)
        assert "Drafts saved" in readout.data
        assert len(list(folder.glob("*.txt"))) == len(UniquesParser(None).names)
        assert "{{Item" in (folder / "unique_Widowhail.txt").read_text(encoding="utf-8")


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_wiki_exports_are_grouped_and_return_to_the_selected_topic(editor: EDITOR) -> None:
    from pypoe.tui.wiki_updates import TOPICS, WikiTask

    app, calls = editor

    async with app.run_test(size=(102, 30)) as pilot:
        await pilot.press(*"wiki", "enter")
        wiki = screen_of(app.screen, WikiUpdates)
        visible = "\n".join(line.text for line in compositor(wiki).render_strips())
        for label in ("Compare pages", "Review history", "Offline copies"):
            assert label in visible
        await pilot.press("escape", "up", "enter")
        topics = screen_of(app.screen, WikiUpdates)
        assert [o.id for o in topics.actions.options] == [
            f"draft:{key}" for key in TOPICS if contract.bulk_formats(key, 2)
        ]
        await pilot.press("end", "up", "enter", *"monster pack", "enter")
        task = screen_of(app.screen, WikiTask)
        assert task.module == "packs"
        await pilot.press("escape", "escape", "escape")
        assert app.screen is topics
        assert highlighted(topics.actions).id == "draft:module"
        await pilot.press("escape", *"export packs", "enter")
        assert screen_of(app.screen, WikiTask).module == "packs"
        assert not calls


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_export_setup_keeps_options_and_never_uses_an_offline_copy(
    editor: EDITOR, tmp_path: Path
) -> None:
    from textual.widgets import Input

    from pypoe.tui.choices import LocalPath
    from pypoe.tui.manage import Manage
    from pypoe.tui.wiki_updates import WikiTask

    app, calls = editor
    source = app.session.source
    app.session.source = Source()
    app.session.wiki_copy = tmp_path / "pages.jsonl"

    async with app.run_test(size=(102, 30)) as pilot:
        await pilot.press(*"draft item", "enter")
        form = screen_of(app.screen, WikiTask)
        assert not form.snapshot
        assert highlighted(form.actions).id == "data"
        await pilot.press("home", "enter", "down", "enter")
        path = screen_of(app.screen, LocalPath)
        field = path.query_one(Input)
        field.value = str(tmp_path)
        await pilot.press("enter")
        assert app.screen is path
        assert "taken" in str(path.status.content)
        field.value = '"new drafts"'
        await pilot.press("enter", "enter")
        assert isinstance(app.screen, Manage)
        app.session.source = source
        await pilot.press("escape")
        assert app.screen is form
        assert form.source == source
        assert form.output == tmp_path / "new drafts"
        assert form.formats[0] == "lua"
        assert highlighted(form.actions).id == "run"
        assert not calls
        visible = "\n".join(line.text for line in compositor(form).render_strips())
        assert all(label in visible for label in ("French", "Lua", "new drafts", "Save drafts"))


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_missing_copy_can_be_chosen_without_reentering_the_comparison(
    editor: EDITOR, tmp_path: Path
) -> None:
    from pypoe.tui.wiki_library import WikiCopies

    app, calls = editor
    folder = tmp_path / "wiki-copies" / "saved"
    folder.mkdir(parents=True)
    write_text(folder / "report.json", '{"pages":1}')
    pages = folder / "pages.jsonl.gz"
    pages.touch()

    async with app.run_test(size=(102, 30)) as pilot:
        await pilot.press(*"compare areas", "enter")
        form = screen_of(app.screen, WikiTask)
        assert highlighted(form.actions).id == "copies"
        await pilot.press("enter")
        assert isinstance(app.screen, WikiCopies)
        await pilot.press("home", "enter")
        assert form.snapshot == pages
        assert app.screen is form
        assert highlighted(form.actions).id == "run"
        assert not calls


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_matching_choices_reflect_the_actual_comparison(editor: EDITOR) -> None:
    from pypoe.tui.wiki_updates import Recheck, WikiTask

    app, calls = editor
    app.session.offline = False

    async with app.run_test(size=(102, 30)) as pilot:
        for topic, selection, text in [
            ("data", None, "content hash"),
            ("mod", None, "by title"),
            ("implicit", None, "Only missing pages"),
            ("module", None, "by title"),
            ("item", Mock(spec=Recheck), "full item index"),
        ]:
            form = WikiTask(app.session.source, topic, export=False, selection=selection)
            await app.push_screen(form)
            await pilot.pause()
            assert not form.matching_mode
            assert "discovery" not in {o.id for o in form.actions.options}
            assert text in str(form.info.content)
            assert form.info.region.bottom <= form.actions.region.y
            if topic == "data":
                await pilot.press("enter")
                assert "several minutes" in screen_of(app.screen, Confirm).message
                await pilot.press("escape")
            await pilot.press("escape")
        assert not calls


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_import_from_source_returns_to_ready_comparison_only(
    editor: EDITOR, tmp_path: Path
) -> None:
    from textual.widgets import Input

    from pypoe.tui.wiki_updates import WikiTask

    app, calls = editor
    pages = tmp_path / "my audit.jsonl"
    write_text(
        pages, json.dumps(asdict(Snapshot("Test", 1, 2, "Article", "2025-01-01T10:00:00Z"))) + "\n"
    )

    async with app.run_test(size=(102, 30)) as pilot:
        await pilot.press(*"compare areas", "enter")
        form = screen_of(app.screen, WikiTask)
        assert form.actions.highlighted_option is form.actions.get_option("copies")
        await pilot.press("enter", "enter")
        app.screen.query_one(Input).value = str(pages)
        await pilot.press("enter")
        if app.write_task:
            await app.write_task
        await pilot.pause()
        assert app.screen is form
        assert form.actions.highlighted_option is form.actions.get_option("run")
        assert form.snapshot
        assert form.snapshot.is_file()
        assert not app.session.wiki_copy
        assert len(calls) == 1
        assert calls[0][:2] == ("wiki", "audit")
        assert str(form.snapshot) in form.request().argv
        assert "--live" not in form.request().argv


@pytest.mark.shared_native
def test_wiki_help_points_export_to_home(native: Native | None) -> None:
    from pypoe.tui.wiki_updates import WikiUpdates

    assert "Export saves local drafts" not in WikiUpdates.help_text
    assert "Export on Home" in WikiUpdates.help_text
    if native is not None:
        assert native("terminal.help", "wiki") == WikiUpdates.help_text


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_poe1_export_uses_resolved_language(editor: EDITOR, tmp_path: Path) -> None:
    from pypoe.tui.wiki_updates import WikiTask

    app, _ = editor
    app.session.source = Source(1, _resolve(tmp_path), "3.25.0", "French")
    form = WikiTask(app.session.source, "gem", export=True)
    assert form.language == "French"
    async with app.run_test(size=(102, 30)) as pilot:
        await app.push_screen(form)
        await pilot.pause()
        assert "French" in str(form.info.content)
        assert "Profile language" not in str(form.info.content)


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_map_series_lookup_blocks_export_until_menu_opens(
    editor: EDITOR, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import threading

    from pypoe.tui.choices import ActionMenu
    from pypoe.tui.wiki_updates import WikiTask
    from pypoe.wiki.poe1.maps import MapsParser

    app, _ = editor
    app.session.source = Source(1, _resolve(tmp_path), "3.25.0", "English")
    started, release = threading.Event(), threading.Event()

    def series_options(*_args: object, **_kwargs: object) -> list[tuple[str, str]]:
        started.set()
        assert release.wait(5)
        return [("Test", "Test Series")]

    def series_options_stub(
        _cls: type[MapsParser], *_args: object, **_kwargs: object
    ) -> list[tuple[str, str]]:
        return series_options()

    monkeypatch.setattr(MapsParser, "series_options", classmethod(series_options_stub))
    form = WikiTask(app.session.source, "map-series", export=True)
    async with app.run_test(size=(102, 30)) as pilot:
        await app.push_screen(form)
        await pilot.pause()
        worker = form.run_worker(form.choose_series(), exclusive=True)
        try:
            assert await asyncio.to_thread(started.wait, 5)
            assert form.busy
            assert form.actions.disabled
            assert not str(form.row_actions.content)
            assert "Esc Cancel" in str(form.keys.content)
            form.action_start()
            assert not app.write_task
            release.set()
            await wait_workers(app)
            await pilot.pause()
            assert isinstance(app.screen, ActionMenu)
            assert not form.busy
            assert not form.actions.disabled
        finally:
            release.set()
            await worker.wait()


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_map_series_lookup_can_be_cancelled(
    editor: EDITOR, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import threading

    from pypoe.tui.wiki_updates import WikiTask
    from pypoe.wiki.poe1.maps import MapsParser

    app, _ = editor
    app.session.source = Source(1, _resolve(tmp_path), "3.25.0", "English")
    started, release = threading.Event(), threading.Event()

    def series_options(*_args: object, **_kwargs: object) -> list[tuple[str, str]]:
        started.set()
        assert release.wait(5)
        return [("Test", "Test Series")]

    def series_options_stub(
        _cls: type[MapsParser], *_args: object, **_kwargs: object
    ) -> list[tuple[str, str]]:
        return series_options()

    monkeypatch.setattr(MapsParser, "series_options", classmethod(series_options_stub))
    form = WikiTask(app.session.source, "atlas", export=True)
    async with app.run_test(size=(102, 30)) as pilot:
        try:
            await app.push_screen(form)
            await pilot.pause()
            form.actions.restore("series")
            await pilot.pause()
            await pilot.press("enter")
            assert await asyncio.to_thread(started.wait, 1)
            await pilot.pause()
            assert form.busy
            assert form.actions.disabled
            assert "Esc Cancel" in str(form.keys.content)
            await pilot.press("escape")
            await pilot.pause()
            assert app.screen is form
            assert not form.busy
            assert not form.actions.disabled
            assert "cancelled" in str(form.status.content).lower()
            assert "Esc Back" in str(form.keys.content)
        finally:
            release.set()
            await wait_workers(app)
            await pilot.pause()


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _create_directory(path: Path, *, parents: bool = False) -> None:
    path.mkdir(parents=parents)


def _resolve(path: Path) -> Path:
    return path.resolve()
