"""Walk the public keyboard workflow through the same offline release CLI."""

import asyncio
import json
from collections import Counter
from dataclasses import asdict, replace
from pathlib import Path
from unittest.mock import Mock

import pytest

from PyPoE.cli import contract
from PyPoE.cli.frontend import main_cli
from PyPoE.export import inventory as release_inventory
from PyPoE.game.source import manifest
from PyPoE.tui.runner import LIMIT, Result
from PyPoE.tui.session import ReaderLogin, Session, Source
from PyPoE.wiki import api as update_api
from PyPoE.wiki.api import Snapshot
from PyPoE.wiki.poe2.gems.projection import GemBuild
from PyPoE.wiki.release.approval import read_approval
from PyPoE.wiki.release.review import Review

from . import action_label, rendered_color, toggle_setting


@pytest.fixture
def editor(tmp_path, monkeypatch):
    pytest.importorskip("textual")
    from PyPoE.support.bot_login import BotLogin
    from PyPoE.tui.shell import Shell

    monkeypatch.setattr(BotLogin, "load", lambda _: None)
    for role in ("BOT", "READ"):
        monkeypatch.delenv(f"PYPOE_{role}_USER", raising=False)
    monkeypatch.chdir(tmp_path)
    session = Session(tmp_path / "profile.ini", offline=True)
    session.source = Source(2, tmp_path.resolve(), "1.0.0.2.8", "French")
    calls = []

    async def runner(argv, *, durable=False):
        assert durable
        calls.append(argv)
        await asyncio.sleep(0)
        return Result(main_cli(argv), b"X" * (LIMIT + 1), b"")

    return Shell(session=session, runner=runner), calls


def gem(index):
    return {
        "name": f"Gem {index}",
        "id": f"Metadata/Gem{index}",
        "effect": "ArrowPlayer",
        "variant": "Arrow",
        "status": "checked",
        "game_class": "Active Skill Gem",
        "findings": [],
    }


def infobox(index):
    return (
        "{{Item|metadata_id=Metadata/Gem"
        + str(index)
        + "|class_id=Active Skill Gem|skill_id=ArrowPlayer|gem_effect_id=Arrow|gem_format=1\n"
        "|cast_time=1\n}}"
    )


def test_settings_theme_change_refreshes_wiki_task_source_row(editor):
    from PyPoE.tui.chrome import semantic_color
    from PyPoE.tui.icons import icon_slot
    from PyPoE.tui.wiki_updates import WikiTask

    app, _ = editor

    async def exercise():
        async with app.run_test(size=(102, 30)) as pilot:
            form = WikiTask(app.session.source, "gem", export=False)
            await app.push_screen(form)
            await pilot.pause()
            before = rendered_color(form, "Source", icon_slot("copies"))
            await toggle_setting(app, pilot, "theme")
            assert app.screen is form and app.session.theme == "contrast"
            after = rendered_color(form, "Source", icon_slot("copies"))
            assert after == semantic_color("copies") and after != before

    asyncio.run(exercise())


async def open_preview(app, pilot):
    from PyPoE.tui.wiki_updates import WikiTask

    await app.push_screen(WikiTask(app.session.source, "gem", export=False))
    await pilot.pause()
    return app.screen


@pytest.mark.parametrize("size", [(102, 30), (144, 40)])
def test_gem_preview_reads_full_cli_reports_and_keeps_late_errors(
    editor, tmp_path, monkeypatch, size
):
    app, calls = editor
    from PyPoE.tui.readout import Readout
    from PyPoE.tui.review import ReviewScreen

    monkeypatch.setattr(manifest, "pinned_index_sha256", lambda *_: "b" * 64)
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
    pages.write_text("".join(json.dumps(asdict(p)) + "\n" for p in articles), encoding="utf-8")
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
    texts = {(r["id"], r["variant"]): infobox(i) for i, r in enumerate(records)}
    build = GemBuild(records, texts, Counter(checked=109, error=1), 0)
    monkeypatch.setattr(release_inventory, "project_gems", lambda *_, **kwargs: build)

    async def exercise():
        async with app.run_test(size=size) as pilot:
            form = await open_preview(app, pilot)
            await pilot.press("f6", "f5")
            assert not form.live and not calls
            form.set_copy(pages)
            form.set_folder(tmp_path / "release reviews")
            await pilot.press("end", "enter")
            if app.write_task:
                await app.write_task
            await pilot.pause()
            screen = app.screen
            assert isinstance(screen, ReviewScreen)
            [argv] = calls
            assert "--offline" in argv and "--live" not in argv
            report = screen.review
            assert screen.exit_code == 1 and report.completed
            assert report.report["language"] == "English"
            assert report.report["counts"]["gems"] == {
                "current": 1,
                "update": 1,
                "create": 107,
                "error": 1,
            }
            assert report.problems[0].status == "error"
            assert (report.directory / "plan.jsonl").stat().st_size > LIMIT
            await pilot.press("enter")
            assert isinstance(app.screen, Readout)
            assert "Unknown variant [bold] [link=bad]" in app.screen.data
            await pilot.press("escape", "right")
            assert screen.start == 100
            await pilot.press("slash", *"renamed", "enter", "enter")
            await pilot.pause()
            assert isinstance(app.screen, Readout)
            assert "-|cast_time=2\n+|cast_time=1\n" in app.screen.data
            assert "-Long introduction" not in app.screen.data
            assert "Cast time: 2 → 1" in app.screen.data
            await pilot.press("right")
            assert app.screen.index == 1
            await pilot.press("escape", "tab", "end", "enter")
            assert {"report.json", "coverage.jsonl", "gems.json", "todos.jsonl", "plan.jsonl"} <= {
                p.name for p in app.screen.paths
            }
            await pilot.press("down", "down", "enter", "right")
            assert isinstance(app.screen, Readout) and app.screen.index == 1
            await pilot.press("escape", "escape")
            assert app.screen is screen and screen.search.value == "renamed"
            matching = [change for change in report.changes if "renamed" in change.title.lower()]
            assert matching and screen.entries == matching
            assert not (tmp_path / "profile.ini").exists()

    asyncio.run(exercise())


@pytest.mark.parametrize("fail", [False, True])
def test_bulk_export_uses_selected_language_and_keeps_good_drafts(
    editor, tmp_path, monkeypatch, fail
):
    from PyPoE.cli.commands import gem_package
    from PyPoE.tui.readout import Readout

    app, calls = editor
    app.session.offline = False
    output = tmp_path / "new drafts"
    monkeypatch.setattr(gem_package, "pinned_index_sha256", lambda *_: "b" * 64)
    first, second = gem(0), gem(1)
    first.update(name="Spark", status="review", findings=[{"check": "no_description"}])
    second.update(name="Spark")
    if fail:
        second.update(status="error", findings=[{"check": "projection_failed"}])
    records = [first, second]
    texts = {(r["id"], r["variant"]): infobox(i) for i, r in enumerate(records)}

    def project(context, **kwargs):
        assert context.language == "French"
        return GemBuild(records, texts, Counter(r["status"] for r in records), 0)

    monkeypatch.setattr(release_inventory, "project_gems", project)

    async def exercise():
        async with app.run_test(size=(102, 30)) as pilot:
            await pilot.press(*"wiki", "enter", *"draft", "enter", "enter")
            form = app.screen
            await pilot.press("f6")
            assert form.export and not form.live and form.snapshot is None
            form.set_folder(tmp_path)
            await pilot.press("end", "enter")
            assert not calls and form.status.has_class("error")
            form.set_folder(output)
            await pilot.press("end", "enter")
            if app.write_task:
                await app.write_task
            await pilot.pause()
            [argv] = calls
            assert argv[:4] == ("gem", "export", "--offline", "--all")
            assert isinstance(app.screen, Readout)
            assert str(output) in app.screen.data
            assert ("Save incomplete" in app.screen.data) == fail
            assert app.screen.outcome == ("error" if fail else "success")
            lines = app.screen._compositor.render_strips()
            assert sum("Enter View report" in line.text for line in lines) == 1
            assert "Enter View report" in lines[-1].text
            drafts = sorted(output.glob("*.wiki"))
            assert len(drafts) == (1 if fail else 2)
            assert "review" in drafts[0].name and drafts[0].read_text().strip() == infobox(0)
            assert (output / "gems.json").is_file()
            await pilot.press("enter")
            assert isinstance(app.screen, Readout) and app.screen.data == output / "gems.json"
            assert not (tmp_path / "releases").exists()

    asyncio.run(exercise())


@pytest.mark.parametrize("topic", ["item", "mod", "passive", "area", "ascendancy"])
def test_topic_actions_keep_the_build_when_switching_format(editor, tmp_path, topic):
    from textual.widgets import OptionList

    app, calls = editor
    from PyPoE.tui.readout import Readout

    async def export(argv, *, durable=False):
        assert durable
        calls.append(argv)
        return Result(1, b"", b"Build mismatch")

    app.runner = export

    async def exercise():
        async with app.run_test(size=(102, 30)) as pilot:
            await pilot.press(*"wiki", "enter")
            actions = app.screen.query_one("#actions", OptionList)
            await pilot.press("slash", *("modifier" if topic == "mod" else topic))
            expected = [f"compare:{topic}", f"draft:{topic}"]
            if topic == "item":
                expected.append("draft:unique")
            if topic in ("item", "mod"):
                expected.append("compare:implicit")
            assert [o.id for o in actions.options] == expected
            await pilot.press("enter")
            form = app.screen
            assert form.query_one(".meta").size.width >= len("PoE 2 · 1.0.0.2.8")
            form.actions.restore("details")
            await pilot.press("enter")
            assert isinstance(app.screen, Readout)
            assert str(tmp_path) in app.screen.data and "English" in app.screen.data
            await pilot.press("escape")
            (tmp_path / "pages").touch()
            form.set_copy(tmp_path / "pages")
            preview = form.request()
            assert isinstance(preview, contract.ReleasePreview)
            assert preview.argv[preview.argv.index("--topic") + 1] == topic
            assert "--offline" in preview.argv and "--live" not in preview.argv
            await pilot.press("escape", "down", "enter")
            form = app.screen
            assert form.export and form.formats[0] == "wikitext"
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
            assert isinstance(app.screen, Readout)
            assert "Build mismatch" in app.screen.data and "Save incomplete" in app.screen.data
            assert not (tmp_path / "drafts").exists()

    asyncio.run(exercise())


def test_incomplete_report_keeps_earlier_decisions(tmp_path):
    (tmp_path / "todos.jsonl").write_text('{"title":"Test","status":"missing"}\n{"title":')
    (tmp_path / "plan.jsonl").write_text('{"title":"A","page_id":1,"before":"old","after":"new"}\n')
    report = Review.read(tmp_path)
    assert not report.completed and len(report.errors) == 2
    assert report.problems[0].title == "Test"
    assert not report.changes[0].selectable
    with pytest.raises(ValueError, match="completed preview"):
        report.save_selection(report.changes)
    assert report.changes[0].detail().endswith("-old\n+new\n")


@pytest.mark.parametrize(("live", "swapped"), [(True, False), (False, False), (True, True)])
def test_review_selection_requires_separate_live_confirmation(
    editor, tmp_path, live, swapped, monkeypatch
):
    from PyPoE.tui.publish import PublishBatch, SavedReview
    from PyPoE.tui.review import ReviewScreen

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

    report = {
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
    job.report.write_text(json.dumps(report))
    (job.directory / "todos.jsonl").write_text("")
    (job.directory / "plan.jsonl").write_text(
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
        )
    )

    async def simulated(argv, *, durable=False):
        assert durable
        calls.append(argv)
        name = argv[argv.index("--run-id") + 1]
        folder = job.directory.parent / name
        folder.mkdir()
        reference = read_approval(Path(argv[2]), argv[argv.index("--sha256") + 1]).reference
        if swapped:
            reference["sha256"] = "0" * 64
        (folder / "report.json").write_text(
            json.dumps(
                report
                | {
                    "run_id": name,
                    "mode": "publish",
                    "counts": {"mods": {"saved": 2}},
                    "reviewed": reference,
                }
            )
        )
        (folder / "coverage.jsonl").write_text(
            "".join(
                json.dumps({"title": f"Modifier:Test{i}", "topic": "mods", "status": "saved"})
                + "\n"
                for i in (1, 2)
            )
        )
        for file in ("todos.jsonl", "plan.jsonl"):
            (folder / file).write_text("")
        return Result(0, b"", b"")

    app.runner = simulated

    async def exercise():
        async with app.run_test(size=(120, 36)) as pilot:
            screen = ReviewScreen(Review.read(job.directory), 0, preview=job)
            await app.push_screen(screen)
            await pilot.press("tab", "enter", "shift+tab")
            assert len(screen.chosen) == 2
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
            if not live:
                dialog = app.screen
                assert isinstance(dialog, SavedReview)
                assert dialog.selection.count == 1
                assert json.loads(dialog.selection.path.read_bytes())["title"] == "Modifier:Test2"
                await pilot.press("f8", "f9")
                assert not calls and app.screen is dialog
                return
            assert app.screen is screen and screen.results.has_focus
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
            assert isinstance(app.screen, PublishBatch) and not calls
            assert "Wiki account" in str(app.screen.status.content)
            await pilot.press("escape")
            app.session.reader = ReaderLogin("Test@Reader", "test", 500)
            await pilot.press("enter")
            assert not calls and "cannot edit" in str(app.screen.status.content)
            await pilot.press("escape")
            app.session.reader = ReaderLogin("Test@Bot", "test", 500, frozenset({"edit"}))
            await pilot.press("enter")
            dialog = app.screen
            assert isinstance(dialog, PublishBatch) and not calls
            assert dialog.status.has_class("warning") and len(dialog.changes) == 2
            assert "Test@Bot" in str(dialog.status.content)
            await pilot.press("up", "pagedown")
            assert dialog.actions.highlighted_option.id == "cancel"
            await pilot.press("enter")
            assert not calls and app.screen is screen
            assert len(list(job.directory.glob("reviewed*.jsonl"))) == 1
            await pilot.press("enter", "down", "enter")
            if app.write_task:
                await app.write_task
            await pilot.pause()
            [argv] = calls
            assert argv[:2] == ("wiki", "publish") and "--no-input" in argv
            assert argv[argv.index("--limit") + 1] == "2"
            from hashlib import sha256

            saved = Path(argv[2])
            assert argv[argv.index("--sha256") + 1] == sha256(saved.read_bytes()).hexdigest()
            assert isinstance(app.screen, ReviewScreen) and not app.screen.selectable
            if swapped:
                assert not app.screen.can_verify
                assert [e.status for e in app.screen.entries] == ["Unverified", "Unverified"]
                assert not screen.can_publish
                return
            assert app.screen.review.report["counts"]["mods"]["saved"] == 2
            await pilot.press("escape")
            assert app.screen is screen and not screen.chosen and not screen.entries
            assert screen.batch_actions.highlighted_option.id == "back"

    asyncio.run(exercise())


@pytest.mark.parametrize(
    ("game", "search", "label", "action", "operand"),
    [
        (2, "export gemtags", "Save Lua module · Gem tags", ("module", "export"), "gemtags"),
        (2, "export game tables", "Save game tables", ("table", "catalog"), None),
        (1, "export base items", "Save base items", ("item", "export"), None),
        (1, "export gems", "Save gems", ("item", "export"), None),
        (1, "export modifiers", "Save modifiers", ("mod", "export"), None),
        (1, "export passive skills", "Save passive skills", ("passive", "export"), None),
    ],
)
def test_local_wiki_actions_are_scoped_to_the_selected_game(
    editor, tmp_path, game, search, label, action, operand
):
    from PyPoE.tui.readout import Readout

    app, calls = editor
    app.session.source = Source(game, tmp_path, "1.0.0.2.8" if game == 2 else None, "French")

    async def export(argv, *, durable=False):
        assert durable
        calls.append(argv)
        destination = Path(argv[argv.index("--output-dir") + 1])
        destination.mkdir()
        (destination / "draft.txt").write_text("Saved")
        return Result(0, b"", b"")

    app.runner = export

    async def exercise():
        async with app.run_test(size=(110, 32)) as pilot:
            await pilot.press(*"wiki", "enter", "slash", *"preview")
            menu = app.screen
            assert menu.actions.option_count
            menu.search.value = search
            await pilot.pause()
            assert menu.actions.option_count == 1
            assert label in str(menu.actions.get_option_at_index(0).prompt)
            await pilot.press("enter")
            form = app.screen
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
            assert argv[:2] == action and "--offline" in argv
            assert ("--patch" in argv) == (game == 2)
            assert ("--exclude-gems" in argv) == (search == "export base items")
            assert ("--class-id" in argv) == (search == "export gems")
            if operand:
                assert argv[-1] == operand
            assert isinstance(app.screen, Readout) and "Drafts saved" in app.screen.data

    asyncio.run(exercise())


def test_poe1_menu_and_confirmation_use_the_selected_wiki(editor, tmp_path):
    from PyPoE.export.catalog import comparisons
    from PyPoE.tui.wiki_updates import WikiTask
    from PyPoE.wiki.sites import POE1

    app, calls = editor
    app.session.source = Source(1, tmp_path, "3.30.0.9.2")
    app.session.offline = False

    async def exercise():
        async with app.run_test(size=(110, 32)) as pilot:
            await pilot.press(*"wiki", "enter", "enter")
            menu = app.screen
            topics = comparisons(1).keys() - {"artwork"}
            assert {o.id for o in menu.actions.options} == {f"compare:{key}" for key in topics}
            assert POE1.live in str(menu.info.content)
            for key in ("item", "gem", "mastery", "map-series", "module"):
                menu.actions.restore("compare:" + key)
                await pilot.press("enter")
                form = app.screen
                assert isinstance(form, WikiTask)
                assert not {"seed", "discovery"} & {o.id for o in form.actions.options}
                if key == "module":
                    form.actions.restore("module")
                    await pilot.press("enter")
                    assert app.screen.actions.option_count == 14
                    await pilot.press(*"heist", "enter")
                    assert app.screen is form
                job = form.request()
                assert job.game == 1 and job.topic == key
                assert job.directory.is_relative_to(POE1.state(app.session.reports))
                assert "--create" in job.argv and "--offline" not in job.argv
                await pilot.press("end", "enter")
                assert "www.poewiki.net" in app.screen.message
                assert "PoE 1" in app.screen.message
                if key == "module":
                    assert job.argv[job.argv.index("--module") + 1] == "heist"
                    assert "Heist" in app.screen.message
                await pilot.press("escape", "escape")
                assert app.screen is menu
            assert not calls

    asyncio.run(exercise())


def test_table_preview_can_include_a_new_catalog(editor, tmp_path):
    app, _ = editor

    async def exercise():
        async with app.run_test(size=(110, 32)) as pilot:
            await pilot.press(*"compare data", "enter")
            form = app.screen
            (tmp_path / "pages.jsonl").touch()
            form.set_copy(tmp_path / "pages.jsonl")
            assert "--create" in form.request().argv
            await pilot.press("home", "down", "enter")
            argv = form.request().argv
            assert "--create" not in argv and "--offline" in argv
            assert argv[argv.index("--topic") + 1] == "data"
            await pilot.press("enter")
            assert "--create" in form.request().argv

    asyncio.run(exercise())


def test_module_draft_suggestions_reuse_the_portable_name(editor, tmp_path):
    app, _ = editor
    app.session.source = Source(1, tmp_path)
    (tmp_path / "minimap drafts").mkdir()

    async def exercise():
        async with app.run_test(size=(120, 36)) as pilot:
            await pilot.press(*"wiki", "enter", "slash", *"export minimap", "enter")
            assert app.screen.output == tmp_path / "minimap drafts (2)"

    asyncio.run(exercise())


def test_live_read_requires_explicit_choice_and_shows_early_failure(editor):
    app, calls = editor
    app.session.offline = False

    async def fail(argv, *, durable=False):
        assert durable
        calls.append(argv)
        return Result(2, b"", b"Missing local data [items]")

    app.runner = fail

    async def exercise():
        async with app.run_test(size=(120, 36)) as pilot:
            form = await open_preview(app, pilot)
            assert form.live and not calls
            assert not {"reader", "data", "copy", "scope"}.intersection(
                o.id for o in form.actions.options
            )
            await pilot.press("enter", "down", "enter")
            if app.write_task:
                await app.write_task
            [argv] = calls
            assert argv[:3] == ("wiki", "compare", "--live")
            assert "--wiki-snapshot" not in argv
            assert app.screen is form and not form.busy
            assert "Missing local data [items]" in str(form.status.content)
            await pilot.press("enter", "escape")
            assert len(calls) == 1

    asyncio.run(exercise())


def test_wiki_search_help_and_validation(editor, tmp_path):
    from PyPoE.tui.manage import Manage
    from PyPoE.tui.readout import Readout

    app, calls = editor
    app.session.source = Source(2, tmp_path)

    async def exercise():
        async with app.run_test(size=(102, 30)) as pilot:
            await pilot.press(*"wiki", "enter")
            menu = app.screen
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
                assert menu.actions.highlighted_option.id == key
                await pilot.press("escape")
            await pilot.press("enter", "enter")
            form = app.screen
            assert form.status.region.bottom <= 30 and "local build" in str(form.status.content)
            assert form.actions.highlighted_option is form.actions.get_option("data")
            assert not isinstance(form, Manage)
            app.session.source = Source(2, tmp_path, "1.0.0.2.8")
            await pilot.press("escape", "enter")
            assert app.screen.actions.highlighted_option is app.screen.actions.get_option("copies")
            assert "Choose an offline copy" in str(app.screen.actions.highlighted_option.prompt)
            await pilot.press("f1")
            assert isinstance(app.screen, Readout) and "revision" in app.screen.data
            assert not calls

    asyncio.run(exercise())


def test_import_poe1_copy_preserves_masteries_and_uses_its_own_folder(editor, tmp_path):
    from PyPoE.tui.wiki_library import WikiCopies, metadata
    from PyPoE.wiki.sites import POE1

    app, calls = editor
    previous = app.session.source
    app.session.source = Source(1, tmp_path, "3.30.0.9.2")
    path = tmp_path / "masteries.jsonl"
    page = Snapshot("Mastery:Focus", 1, 2, "{{Mastery|id=Focus}}", "2025-01-01T10:00:00Z", 10000)
    path.write_text(json.dumps(asdict(page)) + "\n")

    async def exercise():
        async with app.run_test(size=(102, 30)) as pilot:
            copies = WikiCopies()
            await app.push_screen(copies)
            copies.start(path)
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

    asyncio.run(exercise())


def test_import_copy_and_compare_without_pasting_internal_paths(editor, tmp_path):
    from textual.widgets import Input

    from PyPoE.tui.wiki_library import WikiCopies

    app, calls = editor
    pages = tmp_path / "old pages.jsonl"
    pages.write_text(
        json.dumps(asdict(Snapshot("Test", 1, 2, "Article", "2025-01-01T10:00:00Z"))) + "\n"
    )

    async def exercise():
        async with app.run_test(size=(102, 30)) as pilot:
            await pilot.press(*"wiki", "enter", *"copies", "enter")
            copies = app.screen
            assert isinstance(copies, WikiCopies)
            assert copies.actions.option_count == 1
            await pilot.press("enter")
            app.screen.query_one(Input).value = str(pages)
            await pilot.press("enter")
            if app.write_task:
                await app.write_task
            await pilot.pause()
            [argv] = calls
            assert "--offline" in argv and "--live" not in argv
            assert copies.actions.option_count == 2, copies.status.content
            assert "1 page" in str(copies.actions.highlighted_option.prompt)
            await pilot.press("enter")
            form = await open_preview(app, pilot)
            assert not form.live
            assert form.snapshot.is_file() and form.snapshot != pages
            assert str(form.snapshot) in form.request().argv

    asyncio.run(exercise())


@pytest.mark.parametrize("signed_in", [False, True])
def test_download_requires_explicit_confirmation_without_a_game(editor, signed_in):
    app, calls = editor
    app.session.source = Source()
    app.session.offline = False
    if signed_in:
        app.session.reader = ReaderLogin("Helper@Read", "mock", 500)

    async def simulate(argv, *, durable=False):
        assert durable
        calls.append(argv)
        folder = Path(argv[argv.index("--output-dir") + 1])
        folder.mkdir(parents=True)
        (folder / "pages.jsonl.gz").touch()
        (folder / "report.json").write_text(
            json.dumps({"pages": 1234, "source": "live", "last_read": "2025-01-01T12:00:00Z"})
        )
        return Result(0, b"", b"")

    app.runner = simulate

    async def exercise():
        async with app.run_test(size=(120, 36)) as pilot:
            await pilot.press(*"copies", "enter", "enter", "escape", "enter")
            assert ("Helper@Read" if signed_in else "Anonymous") in app.screen.message
            assert not calls
            await pilot.press("down", "enter")
            if app.write_task:
                await app.write_task
            [argv] = calls
            assert argv[:3] == ("wiki", "audit", "--live")
            assert ("--login-reader" in argv) == signed_in
            assert str(app.session.wiki_cache) in argv
            assert "1,234 pages" in str(app.screen.actions.highlighted_option.prompt)
            await pilot.press("enter")
            assert app.session.wiki_copy.is_file()

    asyncio.run(exercise())


def test_browsing_history_does_not_redirect_future_reports(editor, tmp_path):
    app, calls = editor
    original = app.session.reports
    other = tmp_path / "another folder"
    other.mkdir()

    async def exercise():
        async with app.run_test(size=(102, 30)) as pilot:
            await pilot.press(*"history", "enter", "end", "enter")
            app.screen.query_one("Input").value = str(other)
            await pilot.press("enter")
            assert app.screen.root == other
            assert app.session.reports == original and not calls

    asyncio.run(exercise())


def test_history_restores_exact_selection_and_requires_new_comparison(editor, tmp_path):
    from PyPoE.tui.publish import SavedReview
    from PyPoE.tui.review import ReviewScreen

    app, calls = editor
    app.session.offline = False
    job = contract.release_preview(
        "mod", patch="1.0.0.2.8", data_dir=tmp_path, state_dir=app.session.reports, live=True
    )
    job.directory.mkdir(parents=True)
    job.report.write_text(
        json.dumps(
            {
                "mode": "preview",
                "run_id": job.directory.name,
                "completed": True,
                "build": job.patch,
                "topics": ["mods"],
                "counts": {"mods": {"update": 1}},
            }
        )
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
    (job.directory / "plan.jsonl").write_text(
        line + line.replace('"A"', '"B"').replace('"page_id": 1', '"page_id": 2')
    )
    saved = job.directory / "reviewed.jsonl"
    saved.write_text(line)

    async def exercise():
        async with app.run_test(size=(120, 36)) as pilot:
            await pilot.press(*"history", "enter", "down", "enter")
            await app.workers.wait_for_complete()
            await pilot.pause()
            assert isinstance(app.screen, ReviewScreen) and len(app.screen.chosen) == 1
            original = app.screen
            await pilot.press("down", "space", "tab", "enter")
            assert "2 selected articles" in app.screen.message and "A\nB" in app.screen.message
            await pilot.press("escape")
            assert app.screen is original and len(original.chosen) == 2
            assert not calls and list(job.directory.glob("reviewed*.jsonl")) == [saved]
            await pilot.press("up", "space", "tab", "down", "enter")
            if app.write_task:
                await app.write_task
            await pilot.pause()
            assert isinstance(app.screen, SavedReview)
            assert not calls and "recheck" not in {o.id for o in app.screen.actions.options}
            await pilot.press("escape")
            assert original.results.has_focus
            await pilot.press("tab", "home")
            previous = set(job.directory.glob("reviewed*.jsonl"))

            async def recheck(argv, *, durable=False):
                assert durable and argv[1] == "compare" and "--live" in argv
                from hashlib import sha256

                assert Path(argv[argv.index("--marks") + 1]) == saved
                assert (
                    argv[argv.index("--marks-sha256") + 1] == sha256(saved.read_bytes()).hexdigest()
                )
                calls.append(argv)
                folder = job.directory.parent / argv[argv.index("--run-id") + 1]
                folder.mkdir()
                (folder / "report.json").write_text(
                    json.dumps(json.loads(job.report.read_text()) | {"run_id": folder.name})
                )
                (folder / "plan.jsonl").write_text(line)
                (folder / "todos.jsonl").touch()
                return Result(0, b"", b"")

            app.runner = recheck
            await pilot.press("enter")
            assert not calls
            await pilot.press("down", "enter")
            await pilot.pause()
            assert len(calls) == 1 and isinstance(app.screen, ReviewScreen)
            assert app.screen.can_publish and len(app.screen.chosen) == 1
            assert previous == set(job.directory.glob("reviewed*.jsonl"))
            saved.write_text(line.replace("old", "changed"))
            with pytest.raises(ValueError, match="does not match"):
                Review.read(job.directory).restore(saved)

    asyncio.run(exercise())


def test_live_discovery_and_reader_settings_do_not_leak_offline(editor, tmp_path, monkeypatch):

    monkeypatch.setattr(
        ReaderLogin, "connect", staticmethod(lambda u, p, game: ReaderLogin(u, p, 500, game=game))
    )
    app, calls = editor
    app.session.offline = False

    async def exercise():
        async with app.run_test(size=(120, 36)) as pilot:
            form = await open_preview(app, pilot)
            assert "smart" in form.request().argv
            assert "Smart skips" in str(form.info.content)
            form.set_dump(tmp_path / "dump.xml")
            assert "--seed-dump" in form.request().argv
            form.actions.restore("discovery")
            await pilot.press("enter")
            assert "exhaustive" in form.request().argv and "--seed-dump" in form.request().argv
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

    asyncio.run(exercise())


@pytest.mark.parametrize("operation", ["live", "offline", "draft", "download", "import"])
def test_escape_stops_wiki_progress_and_restores_controls(editor, tmp_path, operation):
    app, calls = editor
    app.session.offline = operation == "offline"
    from PyPoE.support.progress import Progress
    from PyPoE.tui.runner import progress_listener

    stopped = []
    reports = []

    async def slow(argv, *, durable=False):
        calls.append(argv)
        reports.append(progress_listener.get())
        try:
            await asyncio.Event().wait()
        finally:
            stopped.append(argv)

    app.runner = slow

    async def exercise():
        async with app.run_test(size=(102, 30)) as pilot:
            path = tmp_path / "pages.jsonl"
            path.touch()
            if operation in ("download", "import"):
                await pilot.press(*"copies", "enter")
                form = app.screen
                form.start(path if operation == "import" else None)
            else:
                if operation == "draft":
                    await pilot.press(*"wiki", "enter", *"draft", "enter", "enter")
                    form = app.screen
                else:
                    form = await open_preview(app, pilot)
                    if operation == "offline":
                        form.set_copy(path)
                await pilot.press("end", "enter")
                if operation == "live":
                    await pilot.press("down", "enter")
            await pilot.pause()
            assert app.write_task and form.actions.disabled and "Esc Stop" in str(form.keys.content)
            assert not str(form.row_actions.content)
            panel = form.status.region
            assert panel.y < 16 and panel.height == 3
            lines = app.screen._compositor.render_strips()
            visible = "\n".join(line.text for line in lines)
            assert "Esc Stop" in lines[panel.y].text and visible.count("Esc Stop") == 1
            if operation in ("live", "offline", "draft"):
                assert visible.count("No wiki") == 1
                assert "No wiki" not in str(form.keys.content)
            if operation == "draft":
                assert not any(option.id == "run" for option in form.actions.options)
            reports[0](Progress("Processing", 120, unit="pages", detail="long path " * 24))
            await pilot.pause()
            assert form.status.region == panel
            assert "120 pages" in str(form.status.content)
            await pilot.press("escape")
            await pilot.pause()
            assert app.screen is form and not app.write_task and not form.actions.disabled
            assert "stopped" in str(form.status.content) and not form.status.has_class("working")
            assert form.status.has_class("warning")
            assert form.actions.display and not form.status.has_class("activity")
            assert len(stopped) == 1 and stopped == calls
            if operation == "live":
                await pilot.press("end", "enter", "down", "enter", "escape")
                assert not app.write_task and len(stopped) == 2

    asyncio.run(exercise())


@pytest.mark.parametrize("size", [(102, 30), (120, 34)])
def test_reader_login_validates_before_comparison_and_supports_sign_out(editor, monkeypatch, size):
    from PyPoE.tui.reader_login import ReaderSetup

    app, calls = editor
    app.session.offline = False
    urls = []
    checks = []
    monkeypatch.delenv("PYPOE_READ_USER", raising=False)
    monkeypatch.delenv("PYPOE_READ_PASSWORD", raising=False)
    monkeypatch.setattr(app, "open_url", urls.append)

    def check(user, password, game):
        assert game == 2
        checks.append(user)
        if len(checks) == 1:
            raise ValueError("Invalid password")
        return ReaderLogin(user, password, 500)

    monkeypatch.setattr(ReaderLogin, "connect", staticmethod(check))

    async def exercise():
        async with app.run_test(size=size) as pilot:
            await pilot.press(*"settings", "enter", "down", "down")
            form = app.screen
            await pilot.press(
                "enter", "tab", "tab", "down", "down", "enter", "down", "enter", "tab"
            )
            setup = app.screen
            assert isinstance(setup, ReaderSetup) and setup.password.password
            assert urls == ["https://www.poe2wiki.net/wiki/Special:BotPasswords"]
            assert setup.keys.region.bottom <= size[1]
            await pilot.press("enter")
            assert "Account@Preview" in str(setup.status.content)
            setup.user.value = "Reader@Preview"
            await pilot.press("enter", "enter")
            assert not checks and setup.password.has_focus and setup.status.has_class("error")
            setup.password.value = "bad-password"
            await pilot.press("enter", "enter")
            assert not checks
            await pilot.press("enter", "down", "enter")
            await app.workers.wait_for_complete()
            assert app.screen is setup and "Login failed" in str(setup.status.content)
            assert not app.session.reader and not calls and not setup.password.value
            setup.password.value = "generated-test-password"
            await pilot.press("enter", "down", "enter")
            await app.workers.wait_for_complete()
            await pilot.pause()
            assert app.screen is form and "Signed in" in str(form.message.content)
            assert "generated-test-password" not in repr(app.session.reader)
            assert "generated-test-password" not in repr(app.session.preferences())
            await pilot.press("enter", "escape")
            assert app.session.reader and not calls
            await pilot.press("enter", "down", "down", "enter")
            assert not app.session.reader and "Signed out" in str(form.message.content)
            assert not calls

    asyncio.run(exercise())


def test_failed_reader_session_reports_settings_without_opening_login(editor):

    app, calls = editor
    app.session.offline = False
    app.session.reader = ReaderLogin("Test@Reader", "invalid-test-value", 500)

    async def failed(argv, *, durable=False):
        calls.append(argv)
        folder = app.session.reports / app.session.source.build / argv[argv.index("--run-id") + 1]
        folder.mkdir(parents=True)
        (folder / "report.json").write_text(
            json.dumps(
                {
                    "run_id": folder.name,
                    "mode": "preview",
                    "counts": {},
                    "reader_login_failed": True,
                }
            )
        )
        return Result(1, b"", b"Reader login failed")

    app.runner = failed

    async def exercise():
        async with app.run_test(size=(120, 36)) as pilot:
            form = await open_preview(app, pilot)
            await pilot.press("enter", "down", "enter")
            if app.write_task:
                await app.write_task
            await pilot.pause()
            assert app.screen is form and not form.busy and len(calls) == 1
            assert "Settings → Wiki account" in str(form.status.content)
            assert form.status.has_class("error")

    asyncio.run(exercise())


def test_reader_login_keyring_controls(editor, monkeypatch):
    from PyPoE.support.bot_login import BotLogin
    from PyPoE.tui.reader_login import ReaderSetup

    app, _ = editor
    app.session.offline = False
    stored = {}
    checks = []
    monkeypatch.setattr(BotLogin, "save", lambda role, *pair: stored.update({role: pair}))
    monkeypatch.setattr(BotLogin, "load", lambda role: stored.get(role))

    def forget(role, *, expected):
        assert stored[role] == expected
        del stored[role]
        return True

    monkeypatch.setattr(BotLogin, "forget", forget)

    def check(user, password, game):
        assert game == 2
        if password != "generated-test-password":  # noqa: S105
            raise ValueError
        checks.append(user)
        return ReaderLogin(user, password, 500)

    monkeypatch.setattr(ReaderLogin, "connect", staticmethod(check))

    async def exercise():
        async with app.run_test(size=(102, 30)) as pilot:
            await pilot.press(*"settings", "enter", "down", "down")
            form = app.screen
            await pilot.press("enter")
            setup = app.screen
            setup.user.value = "Reader@Preview"
            setup.password.value = "invalid"
            assert "Space" not in str(setup.row_actions.content)
            await pilot.press("tab", "tab", "down")
            assert str(setup.row_actions.content) == "Enter Toggle"
            await pilot.press("enter", "up", "enter", "down", "enter")
            await app.workers.wait_for_complete()
            assert not stored and not app.session.reader
            setup.password.value = "generated-test-password"
            await pilot.press("tab", "enter", "down", "enter")
            await app.workers.wait_for_complete()
            assert stored[BotLogin.READER] == ("Reader@Preview", "generated-test-password")
            await pilot.press("enter", "down", "down", "enter")
            assert not app.session.reader and stored
            await pilot.press("enter", "enter", "down", "enter")
            await app.workers.wait_for_complete()
            assert app.session.reader and checks == ["Reader@Preview"] * 2
            await pilot.press("enter", "up", "enter")
            assert app.screen is form and stored and app.session.reader
            await pilot.press("enter", "end", "enter")
            await app.workers.wait_for_complete()
            await pilot.press("up", "enter")
            assert isinstance(app.screen, ReaderSetup) and stored and app.session.reader
            await pilot.press("enter")
            await app.workers.wait_for_complete()
            await pilot.press("down", "enter")
            await app.workers.wait_for_complete()
            assert not app.session.reader and not stored

    asyncio.run(exercise())


@pytest.mark.parametrize("size", [(102, 30), (128, 36)])
def test_two_zones_in_seven_keys_and_partial_success(editor, tmp_path, monkeypatch, size):
    from PyPoE.tui.review import ReviewScreen
    from PyPoE.tui.wiki_updates import WikiTask

    app, calls = editor
    for name in ("PYPOE_BOT_USER", "PYPOE_BOT_PASSWORD"):
        monkeypatch.delenv(name, raising=False)
    app.session.offline = False
    app.session.reader = ReaderLogin("Test@Bot", "test", 500, frozenset({"edit"}))
    titles = ("Area:MapSwarm", "Area:MapMezzanine")
    plan = "".join(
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

    async def simulate(argv, *, durable=False):
        assert durable
        calls.append(argv)
        folder = app.session.reports / app.session.source.build / argv[argv.index("--run-id") + 1]
        folder.mkdir(parents=True)
        publishing = argv[1] == "publish"
        from . import review_metadata

        report = {
            **review_metadata(tmp_path),
            "mode": "publish" if publishing else "preview",
            "run_id": folder.name,
            "build": app.session.source.build,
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
        (folder / "report.json").write_text(json.dumps(report))
        (folder / "plan.jsonl").write_text(plan)
        (folder / "todos.jsonl").write_text(
            json.dumps(
                {
                    "title": titles[1] if publishing else "Unrelated",
                    "topic": "areas",
                    "status": "error" if publishing else "review",
                }
            )
        )
        if publishing:
            (folder / "coverage.jsonl").write_text(
                json.dumps({"title": titles[0], "topic": "areas", "status": "saved"})
                + "\n"
                + (folder / "todos.jsonl").read_text()
            )
        return Result(int(publishing), b"", b"")

    app.runner = simulate

    async def exercise():
        async with app.run_test(size=size) as pilot:
            await pilot.press(*"wiki", "enter", *"areas", "enter")
            form = app.screen
            assert isinstance(form, WikiTask) and not form.direct and not calls
            await pilot.press("up", "enter")
            assert not calls
            await pilot.press("escape", "down", "enter", "down", "enter")
            if app.write_task:
                await app.write_task
            await pilot.pause()
            screen = app.screen
            assert isinstance(screen, ReviewScreen) and len(screen.entries) == 2
            await pilot.press("m", "a", "p")
            assert screen.search.has_focus and "Space" not in str(screen.keys.content)
            assert "Space" not in str(screen.row_actions.content)
            await pilot.press("escape", "down", "tab", "end", "enter", "escape")
            assert screen.results.highlighted == 1 and screen.results.has_focus
            await pilot.press("up")
            await pilot.press("space", "down", "space", "down", "enter", "down", "enter")
            if app.write_task:
                await app.write_task
            await pilot.pause()
            assert len(calls) == 2 and app.screen.publication
            assert [(d.title, d.status) for d in app.screen.entries] == [
                (titles[1], "Failed"),
                (titles[0], "Published"),
            ]
            await pilot.press("escape")
            assert app.screen is screen and screen.results.has_focus
            assert [d.title for d in screen.chosen] == [titles[1]]
            assert screen.entries == list(screen.chosen)
            await pilot.press("enter")
            assert len(calls) == 2

            async def interrupted(argv, *, durable=False):
                assert durable and argv[1] == "publish"
                calls.append(argv)
                raise ConnectionError("Disconnected")

            app.runner = interrupted
            await pilot.press("escape", "tab", "enter", "down", "enter")
            if app.write_task:
                await app.write_task
            await pilot.pause()
            assert len(calls) == 3 and app.screen.publication
            assert [(d.title, d.status) for d in app.screen.entries] == [(titles[1], "Unverified")]
            await pilot.press("escape")
            assert app.screen is screen and not screen.can_publish
            assert screen.batch_actions.highlighted_option.id == "resume"

    asyncio.run(exercise())


def test_uncertain_publication_uses_exact_selection_and_never_treats_the_plan_as_success(tmp_path):
    from PyPoE.wiki.release.review import Decision

    def row(title):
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


def test_missing_pending_note_preserves_status_and_other_publication_results(tmp_path):
    from PyPoE.wiki.release.review import Decision, PublicationStatus

    first = Decision("Area:Town", "Update", tmp_path / "plan.jsonl", 0, "areas", b"")
    other = replace(first, title="Area:Forest")
    missing = replace(first, path=tmp_path / "todos.jsonl", status="pending")
    review = Review(tmp_path, problems=[replace(missing, status="review"), missing])
    review.verified.add(("areas", other.title))
    pending, verified = review.publication_results([first, other])
    assert pending.status == PublicationStatus.PENDING and "verify" in pending.detail()
    assert verified.title == other.title and verified.status == PublicationStatus.PUBLISHED
    assert not pending.selectable and not verified.selectable


def test_saved_with_errors_publication_shows_summary_and_stays_uncertain(editor, tmp_path):
    from PyPoE.tui.review import ReviewScreen
    from PyPoE.wiki.release.review import Decision

    app, _ = editor
    row = Decision("Bow", "Update", tmp_path / "plan.jsonl", 0, "items", b"")
    screen = ReviewScreen(Review(tmp_path, changes=[row]), 0, marked={row})
    outcome = replace(row, status="Saved with errors", outcome="Saved revision 102.")

    async def exercise():
        async with app.run_test(size=(120, 36)) as pilot:
            await app.push_screen(screen)
            await pilot.pause()
            screen.apply_publication([row], [outcome])
            await pilot.pause()
            assert "1 article saved with errors" in str(screen.status.content)
            assert screen.status.has_class("error")
            assert screen.uncertain == {("items", "Bow")}
            assert screen.chosen == {row} and screen.remaining == [row]

    asyncio.run(exercise())


def test_up_to_date_is_a_success_not_an_empty_list(editor, tmp_path):
    from PyPoE.tui.review import ReviewScreen

    app, _ = editor
    report = Review(
        tmp_path,
        report={"mode": "preview", "completed": True, "counts": {"areas": {"current": 750}}},
    )

    async def exercise():
        async with app.run_test(size=(102, 30)) as pilot:
            screen = ReviewScreen(report, 0)
            await app.push_screen(screen)
            await pilot.pause()
            assert "All 750 articles are up to date" in str(screen.status.content)
            assert not screen.results.display and screen.batch_actions.has_focus
            await pilot.press("enter")
            assert app.screen is not screen

    asyncio.run(exercise())


def test_export_bundled_snapshot_offline_without_a_build(editor, tmp_path):
    from PyPoE.tui.runner import run_cli
    from PyPoE.wiki.poe2.uniques import UniquesParser

    app, _ = editor
    app.runner = run_cli
    app.session.source = Source()
    folder = tmp_path / "bundled"

    async def exercise():
        async with app.run_test(size=(102, 30)) as pilot:
            await pilot.press("down", "enter", *"unique", "enter")
            form = app.screen
            assert form.has_data() and form.language == "English"
            form.set_folder(folder)
            await pilot.press("end", "enter")
            if app.write_task:
                await app.write_task
            await pilot.pause()
            assert "Drafts saved" in app.screen.data
            assert len(list(folder.glob("*.txt"))) == len(UniquesParser(None).names)
            assert "{{Item" in (folder / "unique_Widowhail.txt").read_text(encoding="utf-8")

    asyncio.run(exercise())


def test_wiki_exports_are_grouped_and_return_to_the_selected_topic(editor):
    from PyPoE.tui.wiki_updates import TOPICS, WikiTask

    app, calls = editor

    async def exercise():
        async with app.run_test(size=(102, 30)) as pilot:
            await pilot.press(*"wiki", "enter")
            wiki = app.screen
            visible = "\n".join(line.text for line in wiki._compositor.render_strips())
            for label in ("Compare pages", "Review history", "Offline copies"):
                assert label in visible
            await pilot.press("escape", "up", "enter")
            topics = app.screen
            assert [o.id for o in topics.actions.options] == [
                f"draft:{key}" for key in TOPICS if contract.bulk_formats(key, 2)
            ]
            await pilot.press("end", "up", "enter", *"monster pack", "enter")
            assert isinstance(app.screen, WikiTask) and app.screen.module == "packs"
            await pilot.press("escape", "escape", "escape")
            assert app.screen is topics and topics.actions.highlighted_option.id == "draft:module"
            await pilot.press("escape", *"export packs", "enter")
            assert isinstance(app.screen, WikiTask) and app.screen.module == "packs"
            assert not calls

    asyncio.run(exercise())


def test_export_setup_keeps_options_and_never_uses_an_offline_copy(editor, tmp_path):
    from textual.widgets import Input

    from PyPoE.tui.choices import LocalPath
    from PyPoE.tui.manage import Manage
    from PyPoE.tui.wiki_updates import WikiTask

    app, calls = editor
    source = app.session.source
    app.session.source = Source()
    app.session.wiki_copy = tmp_path / "pages.jsonl"

    async def exercise():
        async with app.run_test(size=(102, 30)) as pilot:
            await pilot.press(*"draft item", "enter")
            form = app.screen
            assert isinstance(form, WikiTask) and not form.snapshot
            assert form.actions.highlighted_option.id == "data"
            await pilot.press("home", "enter", "down", "enter")
            path = app.screen
            assert isinstance(path, LocalPath)
            field = path.query_one(Input)
            field.value = str(tmp_path)
            await pilot.press("enter")
            assert app.screen is path and "taken" in str(path.status.content)
            field.value = '"new drafts"'
            await pilot.press("enter", "enter")
            assert isinstance(app.screen, Manage)
            app.session.source = source
            await pilot.press("escape")
            assert app.screen is form and form.source == source
            assert form.output == tmp_path / "new drafts" and form.formats[0] == "lua"
            assert form.actions.highlighted_option.id == "run" and not calls
            visible = "\n".join(line.text for line in form._compositor.render_strips())
            assert all(label in visible for label in ("French", "Lua", "new drafts", "Save drafts"))

    asyncio.run(exercise())


def test_missing_copy_can_be_chosen_without_reentering_the_comparison(editor, tmp_path):
    from PyPoE.tui.wiki_library import WikiCopies

    app, calls = editor
    folder = tmp_path / "wiki-copies" / "saved"
    folder.mkdir(parents=True)
    (folder / "report.json").write_text('{"pages":1}')
    pages = folder / "pages.jsonl.gz"
    pages.touch()

    async def exercise():
        async with app.run_test(size=(102, 30)) as pilot:
            await pilot.press(*"compare areas", "enter")
            form = app.screen
            assert form.actions.highlighted_option.id == "copies"
            await pilot.press("enter")
            assert isinstance(app.screen, WikiCopies)
            await pilot.press("home", "enter")
            assert form.snapshot == pages and app.screen is form
            assert form.actions.highlighted_option.id == "run" and not calls

    asyncio.run(exercise())


def test_matching_choices_reflect_the_actual_comparison(editor):
    from PyPoE.tui.wiki_updates import Recheck, WikiTask

    app, calls = editor
    app.session.offline = False

    async def exercise():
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
                assert not form.matching_mode and "discovery" not in {
                    o.id for o in form.actions.options
                }
                assert text in str(form.info.content)
                assert form.info.region.bottom <= form.actions.region.y
                if topic == "data":
                    await pilot.press("enter")
                    assert "several minutes" in app.screen.message
                    await pilot.press("escape")
                await pilot.press("escape")
            assert not calls

    asyncio.run(exercise())


def test_import_from_source_returns_to_ready_comparison_only(editor, tmp_path):
    from textual.widgets import Input

    from PyPoE.tui.wiki_updates import WikiTask

    app, calls = editor
    pages = tmp_path / "my audit.jsonl"
    pages.write_text(
        json.dumps(asdict(Snapshot("Test", 1, 2, "Article", "2025-01-01T10:00:00Z"))) + "\n"
    )

    async def exercise():
        async with app.run_test(size=(102, 30)) as pilot:
            await pilot.press(*"compare areas", "enter")
            form = app.screen
            assert isinstance(form, WikiTask)
            assert form.actions.highlighted_option is form.actions.get_option("copies")
            await pilot.press("enter", "enter")
            app.screen.query_one(Input).value = str(pages)
            await pilot.press("enter")
            if app.write_task:
                await app.write_task
            await pilot.pause()
            assert (
                app.screen is form
                and form.actions.highlighted_option is form.actions.get_option("run")
            )
            assert form.snapshot and form.snapshot.is_file() and not app.session.wiki_copy
            assert len(calls) == 1 and calls[0][:2] == ("wiki", "audit")
            assert str(form.snapshot) in form.request().argv and "--live" not in form.request().argv

    asyncio.run(exercise())
