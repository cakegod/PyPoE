"""Reopen local comparisons without trusting saved data or losing the user's place."""

import asyncio
import json

import pytest

from PyPoE.wiki.poe2.publishing.release.review import Review

BUILD = "1.0.0.2.8"


def comparison(root, name="run", *, count=2, warnings=0, **extra):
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
    (folder / "report.json").write_text(json.dumps(metadata))
    (folder / "plan.jsonl").write_text(
        "".join(
            json.dumps(
                {
                    "title": f"Mod {i:03}",
                    "topic": "mods",
                    "page_id": i + 1,
                    "revision": 1,
                    "before": "old",
                    "after": f"new {i}",
                }
            )
            + "\n"
            for i in range(count)
        )
    )
    (folder / "todos.jsonl").write_text(
        "".join(
            json.dumps({"title": f"Check {i}", "topic": "mods", "status": "review"}) + "\n"
            for i in range(warnings)
        )
    )
    return folder


@pytest.fixture
def shell(tmp_path, monkeypatch):
    pytest.importorskip("textual")
    from PyPoE.tui.session import Session, Source
    from PyPoE.tui.shell import Shell

    async def unexpected(*args, **kwargs):
        pytest.fail(f"Unexpected dispatch: {args}")

    monkeypatch.chdir(tmp_path)
    session = Session(tmp_path / "test.ini", offline=True)
    session.source = Source(2, tmp_path.resolve(), BUILD)
    return Shell(session=session, runner=unexpected)


@pytest.mark.parametrize("bad_count", [True, -1, 0.3, "1", None, []])
def test_bad_counts_keep_readable_diffs_but_disable_selection(tmp_path, bad_count):
    folder = comparison(tmp_path, counts={"mods": {"current": bad_count}})
    review = Review.read(folder)
    assert not review.completed and "report.json" in review.errors[0]
    assert "+new 1" in review.changes[1].detail()
    with pytest.raises(ValueError, match="completed preview"):
        review.save_selection(review.changes)


def test_damaged_history_is_not_a_clean_comparison(shell):
    from PyPoE.tui.review import ReviewScreen
    from PyPoE.tui.wiki_library import History

    root = shell.session.reports
    comparison(root, "bad", count=0, counts={"mods": {"current": True}})
    comparison(root, "short", count=0, counts={"mods": {"current": 3, "update": 1}})
    comparison(root, "ok", count=0, counts={"mods": {"current": 3}})
    unreadable = comparison(root, "broken")
    (unreadable / "report.json").write_text("[" * 1200 + "]" * 1200)

    async def exercise():
        async with shell.run_test(size=(34, 10)) as pilot:
            history = History()
            await shell.push_screen(history)
            for name in ("bad", "short", "ok"):
                key = next(k for k, (f, _) in history.files.items() if f.name == name)
                history.actions.restore(key)
                await pilot.pause()
                await pilot.press("enter")
                await shell.workers.wait_for_complete()
                await pilot.pause()
                view = shell.screen
                assert isinstance(view, ReviewScreen)
                assert ("up to date" in str(view.status.content)) == (name == "ok")
                assert view.status.has_class("success" if name == "ok" else "error")
                await pilot.press("escape")

    asyncio.run(exercise())


def test_bad_plan_does_not_hide_earlier_diffs(tmp_path):
    folder = comparison(tmp_path)
    plan = folder / "plan.jsonl"
    first, second = plan.read_text().splitlines()
    plan.write_text(first + "\n" + json.dumps(json.loads(second) | {"before": None}))
    review = Review.read(folder)
    assert not review.completed and "plan.jsonl" in review.errors[0]
    assert len(review.changes) == 1 and "+new 0" in review.changes[0].detail()


def test_history_orders_instants_and_numbers_and_preserves_selection(shell):
    from PyPoE.tui.wiki_library import History

    root = shell.session.reports
    older = comparison(root, "zzz", finished="2026-12-15T13:59:59+02:00")
    first = comparison(root, "earlier", finished="2026-12-15T12:00:00.002Z")
    last = comparison(root, "later", finished="2026-12-15T12:00:00.123Z")
    for number in ("", "-9", "-10", "-11"):
        (last / f"reviewed{number}.jsonl").touch()

    async def exercise():
        async with shell.run_test(size=(34, 10)) as pilot:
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
            key = history.actions.highlighted_option.id
            assert history.files[key][1].stem == "reviewed-10"
            await pilot.press(*"mods", "escape")
            (last / "reviewed-12.jsonl").touch()
            history.scan()
            await pilot.pause()
            assert history.files[history.actions.highlighted_option.id][1].stem == "reviewed-10"

    asyncio.run(exercise())


def test_publish_scope_and_titles_stay_visible_and_resize_disarms(shell):
    from PyPoE.cli import contract
    from PyPoE.tui.publish import PublishBatch
    from PyPoE.tui.review import ReviewScreen
    from PyPoE.tui.session import ReaderLogin

    session = shell.session
    session.offline = False
    session.reader = ReaderLogin("Test@Bot", "dummy", 500, frozenset({"edit"}))
    job = contract.release_preview(
        "mod",
        patch=BUILD,
        data_dir=session.source.directory(),
        state_dir=session.reports,
        live=True,
    )
    folder = comparison(session.reports, job.directory.name, count=12)
    review = Review.read(folder)
    screen = ReviewScreen(review, 0, preview=job, marked=set(review.changes))

    async def exercise():
        async with shell.run_test(size=(34, 10)) as pilot:
            await shell.push_screen(screen)
            screen.start_selection(publish=True)
            await pilot.pause()
            dialog = shell.screen
            assert isinstance(dialog, PublishBatch)
            visible = "\n".join(s.text for s in dialog._compositor.render_strips())
            for expected in ("www.poe2wiki.net", "Test@Bot", BUILD, "12 articles", "Mod 000"):
                assert expected in visible
            await pilot.press("pagedown")
            await pilot.pause()
            assert dialog.actions.highlighted == 0 and dialog.messages.scroll_y > 0
            await pilot.press("down")
            assert dialog.actions.highlighted == 1
            await pilot.resize_terminal(33, 9)
            await pilot.press("down", "enter")
            await pilot.resize_terminal(34, 10)
            assert dialog.actions.highlighted == 0
            await pilot.press("enter")
            assert shell.screen is screen and not list(folder.glob("reviewed*"))

    asyncio.run(exercise())


def test_mark_only_visible_rows_restore_search_and_warning_positions(shell):
    from PyPoE.tui.review import ReviewScreen

    review = Review.read(comparison(shell.session.reports, count=225, warnings=2, snapshot="copy"))
    screen = ReviewScreen(review, 0, history=True)

    def title():
        return screen.entries[screen.start + screen.results.highlighted].title

    async def exercise():
        async with shell.run_test(size=(34, 10)) as pilot:
            await shell.push_screen(screen)
            await pilot.press("right", "down")
            assert title() == "Mod 101"
            screen.results.scroll_to(y=60, animate=False)
            await pilot.pause()
            assert screen.results.scroll_y > 50
            await pilot.press("space")
            assert not screen.chosen and screen.results.scroll_y <= 1
            await pilot.press("space")
            assert screen.chosen == {review.changes[101]}
            await pilot.press(*"Mod 020")
            assert title() == "Mod 020"
            assert "Mod 020" in "\n".join(s.text for s in screen._compositor.render_strips())
            await pilot.press("escape")
            assert title() == "Mod 101"
            await pilot.press("tab", "down", "enter", "down")
            assert title() == "Check 1"
            await pilot.press("escape")
            assert title() == "Mod 101" and screen.results.has_focus
            await pilot.press("tab", "down", "enter")
            assert title() == "Check 1"

    asyncio.run(exercise())


@pytest.mark.parametrize("route", ["save", "resume", "publish"])
def test_hidden_marks_must_be_revealed_before_batch_actions(shell, route):
    from PyPoE.cli import contract
    from PyPoE.tui.review import ReviewScreen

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

    async def exercise():
        async with shell.run_test(size=(34, 10)) as pilot:
            await shell.push_screen(screen)
            await pilot.press("space", "right", "down", "space")
            assert screen.batch_actions.highlighted_option.id == route
            await pilot.press(*"000", "down")
            assert screen.batch_actions.highlighted_option.id == "show"
            await pilot.press("tab", "enter")
            assert screen.results.has_focus and not screen.search.display
            assert screen.entries[screen.start + screen.results.highlighted].title == "Mod 101"
            await pilot.press("x", "down", "enter")
            assert not screen.results.option_count and screen.search.has_focus
            assert screen.batch_actions.highlighted_option.id == "show"
            assert shell.screen is screen and not shell.write_task
            assert not list(folder.glob("reviewed*"))
            await pilot.press("tab", "enter")
            assert screen.results.has_focus and not screen.search.display

    asyncio.run(exercise())


def test_long_document_follows_end_on_resize_but_resets_for_next_page(shell):
    from PyPoE.tui.review import Pages

    async def exercise():
        async with shell.run_test(size=(90, 24)) as pilot:
            screen = Pages("Article diff", "+long line of text\n" * 800)
            await shell.push_screen(screen)
            await pilot.pause()
            await pilot.press("end")
            assert screen.panel.scroll_y > 0
            await pilot.resize_terminal(34, 10)
            await pilot.pause()
            assert screen.panel.scroll_y == screen.panel.max_scroll_y > 0
            await pilot.press("right")
            await pilot.pause()
            assert screen.index == 1 and screen.panel.scroll_y == 0

    asyncio.run(exercise())


def test_save_restores_article_and_rejects_replaced_file(shell):
    from PyPoE.tui.controls import Confirm
    from PyPoE.tui.publish import SavedReview
    from PyPoE.tui.review import Pages, ReviewScreen
    from PyPoE.tui.wiki_updates import Recheck

    folder = comparison(shell.session.reports)
    review = Review.read(folder)
    screen = ReviewScreen(review, 0, history=True)

    async def exercise():
        async with shell.run_test(size=(34, 10)) as pilot:
            await shell.push_screen(screen)
            await pilot.press("down", "space", "escape")
            assert isinstance(shell.screen, Confirm) and shell.screen.actions.highlighted == 0
            await pilot.press("enter", "ctrl+q")
            assert isinstance(shell.screen, Confirm) and shell.screen.actions.highlighted == 0
            await pilot.press("escape", "tab", "enter")
            if shell.write_task:
                await shell.write_task
            await pilot.pause()
            assert isinstance(shell.screen, SavedReview)
            saved = screen.saved
            assert saved and screen.chosen == {review.changes[1]}
            await pilot.press("enter", "enter")
            await shell.workers.wait_for_complete()
            await pilot.pause()
            assert isinstance(shell.screen, Pages) and "+new 1" in shell.screen.data
            await pilot.press("escape", "tab", "enter")
            if shell.write_task:
                await shell.write_task
            await pilot.pause()
            assert isinstance(shell.screen, SavedReview)
            assert list(folder.glob("reviewed*")) == [saved.path]
            saved.path.write_text((folder / "plan.jsonl").read_text().splitlines()[0] + "\n")
            await pilot.press("down", "enter")
            await shell.workers.wait_for_complete()
            await pilot.pause()
            assert isinstance(shell.screen, SavedReview)
            assert shell.screen.status.has_class("error")
            assert screen.chosen == {review.changes[1]} and screen.saved is None
            with pytest.raises(ValueError, match="changed"):
                Recheck(review, tuple(screen.chosen), saved).prepare()
            await pilot.press("escape", "tab", "enter")
            if shell.write_task:
                await shell.write_task
            await pilot.pause()
            assert screen.saved and screen.saved != saved
            assert json.loads(screen.saved.path.read_bytes())["title"] == "Mod 001"
            await pilot.press("escape", "escape")
            assert not isinstance(shell.screen, (ReviewScreen, Confirm))

    asyncio.run(exercise())


def test_slow_diff_cannot_open_after_navigation(shell, monkeypatch):
    from threading import Event

    from PyPoE.tui.review import ReviewScreen
    from PyPoE.wiki.poe2.publishing.release.review import Decision

    started, release = Event(), Event()

    def delayed(*_, **kwargs):
        started.set()
        release.wait(5)
        raise ValueError("late failure")

    monkeypatch.setattr(Decision, "detail", delayed)
    review = Review.read(comparison(shell.session.reports))
    screen = ReviewScreen(review, 0, history=True)

    async def exercise():
        async with shell.run_test(size=(34, 10)) as pilot:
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
            await shell.workers.wait_for_complete()
            await pilot.pause()
            assert shell.screen is screen and not screen.status.display

    asyncio.run(exercise())
