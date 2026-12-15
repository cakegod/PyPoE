"""The offline find/inspect forms share CLI selection rules, not a command prompt."""

import asyncio
import json
import shlex
from contextlib import asynccontextmanager

import pytest

from PyPoE.cli import contract
from PyPoE.tui.runner import LIMIT, Result, run_cli

GEM_ID = "Metadata/Items/Test/Gem"


def _report(**changes):
    report = {
        "report_version": 1,
        "patch": "1.2",
        "language": "French",
        "bundle_index_sha256": "a" * 64,
        "source_sha256": "b" * 64,
        "source": {"item": {"Id": GEM_ID}, "tables": {"BaseItemTypes.dat64": [{"row": 1}]}},
    }
    return json.dumps(report | changes).encode()


@pytest.fixture
def form():
    pytest.importorskip("textual")
    from PyPoE.tui.app import UniqueApp
    from PyPoE.tui.local_discovery import LocalDiscovery

    @asynccontextmanager
    async def open_form(task, *results, size=(80, 24), runner=None):
        calls = []
        replies = iter(results)

        async def record(argv, *, durable=False):
            calls.append(argv)
            assert not durable and argv[2] == "--offline"
            if runner:
                return await runner(argv)
            reply = next(replies)
            if isinstance(reply, Exception):
                raise reply
            return reply

        app = UniqueApp(contract, runner=record)
        async with app.run_test(size=size) as pilot:
            screen = LocalDiscovery(task, runner=record)
            await app.push_screen(screen)
            await pilot.pause()
            assert screen.directory.has_focus and not calls
            yield pilot, screen, calls

    return open_form


@pytest.mark.parametrize("size", [(40, 12), (80, 24)])
def test_choose_one_qualified_name_then_review_inspect_separately(form, size, tmp_path):
    root = tmp_path / "L'atelier · [Café]"
    names = b"Arc (Bleu)\nArc (Rouge) [R]\n"
    find = contract.gem_find("--force", data_dir=root, language="French", patch="1.2")
    inspect = contract.gem_inspect("Arc (Rouge) [R]", data_dir=root, language="French", patch="1.2")

    async def exercise():
        async with form(
            "gem-find",
            Result(0, names, b"Warning: [red]\x1b[2J"),
            Result(0, _report(), b""),
            size=size,
        ) as (pilot, screen, calls):
            screen.directory.value = str(root)
            await pilot.press("enter", "enter", "f5")
            assert screen.language.expanded and not calls
            await pilot.press("f", "enter", "tab", "1", ".", "2", "enter")
            assert screen.language.value == "French" and screen.term.has_focus
            screen.term.value = "--force"
            await pilot.press("tab", "enter", "f5")
            assert screen.details.has_focus and not calls
            text = str(screen.text.content)
            assert "Search: '--force'" in text and "Missing translations" in text
            assert "Requested schema: 1.2" in text and "Build not verified." in text
            assert shlex.split(text.splitlines()[-1]) == ["pypoe", *find.argv]
            await pilot.press("enter")
            assert calls == [find.argv] and screen.matches.option_count == 2
            assert screen.matches.highlighted == 0
            assert "Warnings" in str(screen.keys.content)
            await pilot.press("tab", "enter")
            assert r"Warning: [red]\u001b[2J" in pilot.app.screen.data
            await pilot.press("escape", "shift+tab", "down")
            await pilot.resize_terminal(50, 16)
            await pilot.press("enter")
            child = pilot.app.screen
            assert child is not screen and child.selector.has_focus
            assert child.term.value == "Arc (Rouge) [R]"
            assert child.directory.value == str(root)
            assert child.patch.value == "1.2" and child.language.value == "French"
            pilot.app.screen.review_button.press()
            await pilot.pause()
            assert child.editor.display and "Select Name" in str(child.status.content)
            await pilot.press("space")
            pilot.app.screen.review_button.press()
            await pilot.pause()
            assert calls == [find.argv]
            assert "Gem name: 'Arc (Rouge) [R]'" in str(child.text.content)
            await pilot.press("enter", "enter")
            assert calls == [find.argv, inspect.argv]
            assert GEM_ID in str(child.text.content)
            assert "CLI patch: 1.2" in str(child.text.content)
            assert "digests do not verify the build" in str(child.text.content)
            await pilot.press("escape", "escape")
            assert pilot.app.screen is screen and screen.matches.highlighted == 1
            await pilot.press("escape", "escape")
            assert pilot.app.search_box.has_focus
            assert not root.exists()

    asyncio.run(exercise())


def test_no_ambient_configuration_invalid_or_stale_reviews(form):
    async def exercise():
        async with form("item-find") as (pilot, screen, calls):
            pilot.app.screen.review_button.press()
            await pilot.pause()
            assert "Choose a language" in str(screen.status.content)
            screen.language.value = "French"
            await pilot.pause()
            assert not screen.status.has_class("error")
            for path in ("", " ", "https://example.invalid", r"\\other\share", "//other/share"):
                screen.directory.value = path
                await pilot.pause()
                pilot.app.screen.review_button.press()
                await pilot.pause()
                assert screen.editor.display and screen.status.has_class("error")
            screen.directory.value = "."
            for patch in ("latest", " ", "1.2 --force"):
                screen.patch.value = patch
                await pilot.pause()
                pilot.app.screen.review_button.press()
                await pilot.pause()
                assert screen.editor.display and screen.status.has_class("error")
            screen.patch.value = ""
            screen.term.value = "x" * 8200
            await pilot.pause()
            pilot.app.screen.review_button.press()
            await pilot.pause()
            assert "too long" in str(screen.status.content)
            screen.term.value = ""
            pilot.app.screen.review_button.press()
            await pilot.pause()
            screen.language.value = "English"
            await pilot.press("enter")
            assert screen.editor.display and "changed" in str(screen.status.content)
            assert not calls

    asyncio.run(exercise())


def test_item_results_are_names_only_and_no_matches_is_not_an_error(form):
    replies = (
        Result(0, b"", b""),
        Result(0, b"[red] Urn\n", b""),
        Result(0, b"X" * (LIMIT + 1), b""),
        Result(0, b"First\n\x1b[2J\n", b""),
        TimeoutError(),
        OSError("no process"),
    )

    async def exercise():
        async with form("item-find", *replies) as (pilot, screen, calls):
            screen.directory.value = "."
            screen.language.value = "English"
            pilot.app.screen.review_button.press()
            await pilot.pause()
            await pilot.press("enter")
            assert screen.status.content == "No matches" and not screen.status.has_class("error")
            assert calls == [contract.item_find("", data_dir=".", language="English").argv]
            await pilot.press("escape")
            pilot.app.screen.review_button.press()
            await pilot.pause()
            await pilot.press("enter", "enter")
            assert screen.matches.highlighted_option.prompt == "[red] Urn"
            assert pilot.app.screen is screen and len(calls) == 2
            for error in ("oversized", "oversized", "timed out", "no process"):
                await pilot.press("escape")
                await pilot.pause()
                pilot.app.screen.review_button.press()
                await pilot.pause()
                await pilot.press("enter")
                assert screen.status.has_class("error") and error in str(screen.text.content)
                assert not screen.matches.option_count
            assert len(calls) == len(replies)

    asyncio.run(exercise())


def test_ambiguous_gem_reports_choices_and_only_explicit_id_is_used(form):
    async def exercise():
        async with form(
            "gem-inspect",
            Result(1, _report(), b"Ambiguous. Try Metadata/First or Metadata/Other."),
            Result(0, _report(), b""),
        ) as (pilot, screen, calls):
            screen.directory.value = "."
            screen.language.value = "French"
            screen.selector.focus()
            await pilot.press("space")
            for bad in ("", " ", GEM_ID):
                screen.term.value = bad
                await pilot.pause()
                pilot.app.screen.review_button.press()
                await pilot.pause()
                assert not calls and screen.status.has_class("error")
            screen.term.value = "Arc"
            pilot.app.screen.review_button.press()
            await pilot.pause()
            await pilot.press("enter", "enter")
            assert "Metadata/First or Metadata/Other" in str(screen.text.content)
            assert GEM_ID not in str(screen.text.content) and len(calls) == 1
            await pilot.press("escape", "right", "space")
            pilot.app.screen.review_button.press()
            await pilot.pause()
            assert screen.editor.display and "Metadata/" in str(screen.status.content)
            screen.term.value = GEM_ID
            pilot.app.screen.review_button.press()
            await pilot.pause()
            assert "Metadata ID" in str(screen.text.content) and len(calls) == 1
            await pilot.press("enter")
            assert (
                calls[1]
                == contract.gem_inspect(gem_id=GEM_ID, data_dir=".", language="French").argv
            )
            assert "CLI patch: 1.2" in str(screen.text.content)

    asyncio.run(exercise())


@pytest.mark.parametrize("full", [False, True])
def test_invalid_or_clipped_json_never_becomes_a_source_summary(form, full):
    from PyPoE.tui.local_discovery import _inspect

    request = contract.gem_inspect(gem_id=GEM_ID, data_dir=".", language="French", patch="1.2")
    valid = _report()
    for data in (
        b"",
        valid[:-2],
        b"\xff",
        b"[]",
        b'{"patch":"1.2",' + valid[1:],
        _report(report_version=True),
        _report(article={"diff": "not a source-only report"}),
        _report(extra=float("nan")),
        _report(source={"item": {"Id": GEM_ID}, "tables": {"bad": "not rows"}}),
        _report(patch="2.0"),
        _report(language="English"),
        _report(source_sha256="bad"),
        _report(source=None),
        _report(source={"tables": {}}),
    ):
        with pytest.raises(ValueError, match="complete gem source"):
            _inspect(data, request, GEM_ID, full=full)
    with pytest.raises(ValueError, match="complete gem source"):
        _inspect(valid, request, "Metadata/Other", full=full)
    with pytest.raises(ValueError, match="No partial report"):
        _inspect(valid.ljust(LIMIT + 1), request, GEM_ID, full=full)
    result = _inspect(valid.ljust(LIMIT), request, GEM_ID, full=full)
    if full:
        assert result == valid.decode().ljust(LIMIT)
    else:
        assert "[Preview truncated]" in result


def test_late_selection_and_cancelled_reads_do_not_open_an_inspection(form):
    async def exercise():
        stopped = asyncio.Event()

        async def run(argv):
            if not stopped.is_set():
                try:
                    await asyncio.Event().wait()
                except asyncio.CancelledError:
                    stopped.set()
            return Result(0, b"Arc\n", b"")

        async with form("gem-find", runner=run) as (pilot, screen, calls):
            screen.directory.value = "."
            screen.language.value = "English"
            pilot.app.screen.review_button.press()
            await pilot.pause()
            await pilot.press("enter", "enter", "escape")
            assert stopped.is_set() and len(calls) == 1 and not screen.matches.option_count
            pilot.app.screen.review_button.press()
            await pilot.pause()
            await pilot.press("enter")
            rows = screen.matches
            stale = rows.OptionSelected(rows, rows.highlighted_option, rows.highlighted)
            await pilot.press("escape")
            pilot.app.screen.review_button.press()
            await pilot.pause()
            await pilot.press("enter")
            screen.post_message(stale)
            await pilot.pause()
            assert pilot.app.screen is screen and len(calls) == 3 and rows.has_focus

    asyncio.run(exercise())


def test_quit_waits_for_a_running_read(form):
    async def exercise():
        stopped = asyncio.Event()

        async def hold(argv):
            try:
                await asyncio.Event().wait()
            finally:
                stopped.set()

        async with form("item-find", runner=hold) as (pilot, screen, calls):
            screen.directory.value = "."
            screen.language.value = "French"
            pilot.app.screen.review_button.press()
            await pilot.pause()
            await pilot.press("enter", "ctrl+q")
        assert stopped.is_set() and len(calls) == 1

    asyncio.run(exercise())


def test_real_cli_does_not_fall_back_from_a_missing_directory(form, tmp_path):
    missing = tmp_path / "not installed"

    async def exercise():
        async with form("gem-find", runner=run_cli) as (pilot, screen, calls):
            screen.directory.value = str(missing)
            screen.language.value = "French"
            pilot.app.screen.review_button.press()
            await pilot.pause()
            await pilot.press("enter")
            await pilot.app.workers.wait_for_complete()
            await pilot.pause()
            assert screen.status.has_class("error") and str(missing) in str(screen.text.content)
            assert len(calls) == 1 and not missing.exists()

    asyncio.run(exercise())


def test_literal_spaces_and_escapes_do_not_alias_or_enable_other_controls(form):
    names = ("Arc bleu", "Arc\u00a0bleu", "Arc\u202fbleu", r"Arc\u00a0bleu")
    raw = "\n".join(names).encode()
    controls = ("\r", "\n\n", "\t", "\x1b", "\u202e", "\u200b", "\u200d", "\u2009")
    bad = [f"Arc{c}bleu" for c in controls] + ["\u0301", "\u00a0\u0301\u202f"]
    replies = [Result(0, f"{name}\n".encode(), b"") for name in bad]

    async def exercise():
        async with form("gem-find", Result(0, raw, b""), *replies) as (pilot, screen, calls):
            screen.directory.value = "."
            screen.language.value = "French"
            pilot.app.screen.review_button.press()
            await pilot.pause()
            await pilot.press("enter")
            assert [o.prompt for o in screen.matches.options] == [
                "Arc bleu",
                r"Arc\u00a0bleu",
                r"Arc\u202fbleu",
                r"Arc\\u00a0bleu",
            ]
            await pilot.press("end", "enter")
            assert pilot.app.screen.term.value == names[-1]
            await pilot.press("escape")
            for _ in bad:
                await pilot.press("escape")
                await pilot.pause()
                pilot.app.screen.review_button.press()
                await pilot.pause()
                await pilot.press("enter")
                assert not screen.matches.option_count and screen.status.has_class("error")
            assert len(calls) == 1 + len(bad)

    asyncio.run(exercise())


def test_queued_gem_choices_cannot_cross_or_duplicate_a_modal(form):
    from PyPoE.tui.local_discovery import LocalDiscovery
    from PyPoE.tui.readout import Readout

    async def exercise():
        names = "\n".join(f"Gem {number}" for number in range(75)).encode()
        async with form("gem-find", Result(0, names, b"")) as (pilot, screen, calls):
            screen.directory.value = "."
            screen.language.value = "French"
            pilot.app.screen.review_button.press()
            await pilot.pause()
            await pilot.press("enter", "end")
            rows = screen.matches
            assert rows.highlighted == 74 and rows.has_focus
            depth = len(pilot.app.screen_stack)

            def selection():
                return rows.OptionSelected(rows, rows.highlighted_option, rows.highlighted)

            old = selection()
            rows.action_select()  # A real Enter queued just before F2 pushes its readout.
            screen.action_source()
            await pilot.pause()
            readout = pilot.app.screen
            assert isinstance(readout, Readout) and len(pilot.app.screen_stack) == depth + 1
            covered = selection()
            screen.post_message(covered)
            screen.action_source()
            await screen.action_back()
            await pilot.resize_terminal(40, 12)
            await pilot.pause()
            assert pilot.app.screen is readout and len(pilot.app.screen_stack) == depth + 1
            await pilot.press("escape")
            screen.post_message(old)
            screen.post_message(covered)
            await pilot.pause()
            assert pilot.app.screen is screen and rows.has_focus and rows.highlighted == 74
            assert "Gem 74" in pilot.app.export_screenshot().replace("&#160;", " ")

            old = selection()
            rows.action_select()
            rows.action_select()
            await pilot.pause()
            child = pilot.app.screen
            assert isinstance(child, LocalDiscovery) and child.term.value == "Gem 74"
            assert len(pilot.app.screen_stack) == depth + 1
            await pilot.press("escape")
            screen.post_message(old)
            await pilot.pause()
            assert pilot.app.screen is screen and rows.has_focus and rows.highlighted == 74
            assert len(calls) == 1

    asyncio.run(exercise())


def test_covered_editor_cannot_review_or_dispatch_a_read(form):
    from PyPoE.tui.readout import Readout

    async def exercise():
        async with form("item-find") as (pilot, screen, calls):
            screen.directory.value = "."
            screen.language.value = "French"
            for phase in ("edit", "review"):
                overlay = Readout("Help", "Read only")
                await pilot.app.push_screen(overlay)
                await pilot.pause()
                screen.action_review()
                assert screen._phase == phase
                screen.action_read()
                await pilot.pause()
                assert screen._phase == phase and not calls
                await screen.action_back()
                await pilot.pause()
                assert pilot.app.screen is overlay and screen._phase == phase and not calls
                await pilot.press("escape")
                if phase == "edit":
                    await pilot.press("shift+tab", "enter")

    asyncio.run(exercise())
