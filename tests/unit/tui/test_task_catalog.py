"""Keep the optional task directory honest against the actual, lazy command tree."""

import subprocess
import sys
from pathlib import Path

import pytest

from PyPoE.cli import contract
from PyPoE.cli.frontend import _parser, main_cli
from PyPoE.tui.task_catalog import TASKS, Capability, Effect, find_tasks


@pytest.fixture(scope="module")
def commands():
    def walk(parser, route=()):
        # Help, version and completions are parser controls, not work. The
        # optional TUI launchers open views of existing tasks, not new tasks.
        # The CLI guide (start) can download data and save a draft itself.
        if route == ("tui",):
            return
        children = parser.children  # Materialize lazy commands here, never in the menu.
        if callable(parser.get_default("func")):
            yield route, parser
        for word, child in children.items():
            yield from walk(child, (*route, word))

    return dict(walk(_parser()))


def test_directory_covers_each_operation_once(commands):
    assert set(commands) == {task.route for task in TASKS}
    assert len({task.id for task in TASKS}) == len(TASKS) == len(commands)
    for task in TASKS:
        assert task.label and task.purpose and task.modes
        assert len({mode.id for mode in task.modes}) == len(task.modes)
        for mode in task.modes:
            assert mode.id and mode.scope
            assert isinstance(mode.effect, Effect)
            assert isinstance(mode.capability, Capability)


def test_help_is_the_only_command_offered_even_for_publication(capsys):
    for task in TASKS:
        assert task.help_command.split() == ["pypoe", "help", *task.route]
        assert main_cli(task.help_command.split()[1:]) == 0
        captured = capsys.readouterr()
        assert captured.out.startswith("Usage: pypoe " + " ".join(task.route))
        assert not captured.err


def test_network_and_persistence_boundaries_match_the_cli(commands):
    def routes(*effects):
        return {task.route for task in TASKS if any(m.effect in effects for m in task.modes)}

    # 'start' prompts for an optional download inside the guide, not via a flag.
    online = {("start",)} | {
        route
        for route, parser in commands.items()
        if parser.get_default("live") is True
        or {"--live", "--allow-download", "--upstream"}.intersection(parser._option_string_actions)
    }
    assert (
        routes(
            Effect.CDN, Effect.REMOTE_READ, Effect.REMOTE_SAVE, Effect.PUBLISH, Effect.PUBLISH_LOG
        )
        == online
    )

    assert routes(Effect.CDN) == {
        ("start",),
        ("build", "download"),
        ("gem", "package"),
        ("wiki", "preview"),
        ("wiki", "assets"),
    }
    assert routes(Effect.PUBLISH) == {("wiki", "apply"), ("wiki", "upload-assets")}
    assert routes(Effect.PUBLISH_LOG) == {("release", "publish")}
    assert routes(Effect.REMOTE_READ) == {("wiki", "preview"), ("schema", "generate")}
    assert routes(Effect.REMOTE_SAVE) == {
        ("schema", "generate"),
        ("wiki", "preview"),
        ("wiki", "assets"),
        ("wiki", "audit"),
        ("wiki", "login"),
        ("site", "export"),
        ("release", "preview"),
    }

    local_outputs = {
        route
        for route, parser in commands.items()
        if {"--output", "--output-dir", "--images-dir", "--save-plan", "--state-dir"}.intersection(
            parser._option_string_actions
        )
    }
    # A report flag is not an offline mode when the source must be live.
    offline_outputs = local_outputs - {
        ("wiki", "preview"),
        ("wiki", "assets"),
        ("release", "publish"),
    }
    assert routes(Effect.LOCAL_WRITE) == offline_outputs | {
        ("start",),
        ("config", "set"),
        ("config", "unset"),
        ("wiki", "login"),
    }
    # The remaining commands all have at least one mode without persistent
    # effects. Gem packages and table catalogs always save a directory.
    assert routes(Effect.LOCAL_READ) == set(commands) - {
        ("config", "set"),
        ("config", "unset"),
        ("gem", "package"),
        ("table", "catalog"),
        ("build", "download"),
        ("wiki", "preview"),
        ("wiki", "assets"),
        ("wiki", "apply"),
        ("wiki", "upload-assets"),
        ("wiki", "audit"),
        ("wiki", "login"),
        ("site", "export"),
        ("release", "preview"),
        ("release", "publish"),
    }
    assert {task.route for task in TASKS if any(m.id == "art" for m in task.modes)} == {
        route
        for route, parser in commands.items()
        if "--images-dir" in parser._option_string_actions
    }


def test_native_support_is_limited_to_real_preview_and_save_modes():
    supported = {
        (task.route, mode.id): mode.effect
        for task in TASKS
        for mode in task.modes
        if mode.capability is Capability.NATIVE
    }
    preview = contract.table_export("ItemClasses", game=1, data_dir=Path("."), language="English")
    save = contract.table_export(
        "ItemClasses",
        game=1,
        data_dir=Path("."),
        language="English",
        compact=True,
        output=Path("new.json"),
    )
    assert supported == {
        (contract.unique_find("").argv[:2], "bundled"): Effect.LOCAL_READ,
        (contract.unique_export("Widowhail").argv[:2], "draft"): Effect.LOCAL_READ,
        (
            contract.unique_export("Widowhail", output=Path("new.wiki")).argv[:2],
            "save",
        ): Effect.LOCAL_WRITE,
        (contract.table_find("", game=1).argv[:2], "schema"): Effect.LOCAL_READ,
        (preview.argv[:2], "rows"): Effect.LOCAL_READ,
        (save.argv[:2], "save"): Effect.LOCAL_WRITE,
    }
    verify = contract.build_verify(game=2, patch="1.2", cache_dir=Path("."))
    assert {
        (task.route, mode.id): mode.effect
        for task in TASKS
        for mode in task.modes
        if mode.capability is Capability.VALIDATED_FORM
    } == {
        (verify.argv[:2], "verify"): Effect.LOCAL_READ,
        (("item", "find"), "search"): Effect.LOCAL_READ,
        (("gem", "find"), "search"): Effect.LOCAL_READ,
        (("gem", "inspect"), "print"): Effect.LOCAL_READ,
    }
    for task in TASKS:
        for mode in task.modes:
            if mode.effect not in {Effect.LOCAL_READ, Effect.LOCAL_WRITE}:
                assert mode.capability is Capability.CLI_ONLY


def test_cache_effects_are_visible_even_when_printing():
    for task_id in ("gem-export", "gem-check"):
        task = next(task for task in TASKS if task.id == task_id)
        modes = {mode.id: mode for mode in task.modes}
        assert modes["print"].effect is Effect.LOCAL_READ
        assert "--data-dir" in modes["print"].scope
        assert modes["cache"].effect is Effect.LOCAL_WRITE


def test_filtering_preserves_identity_and_does_not_mix_modes():
    assert find_tasks(" \t") == TASKS
    for task in TASKS:
        assert find_tasks(" ".join(task.route)) == (task,)
        assert find_tasks(task.help_command) == (task,)
        assert find_tasks("    ".join(task.label.upper().split()))[0] == task
        assert find_tasks("pypoe " + " ".join(task.route)) == (task,)
    assert [t.id for t in find_tasks("  cDn  ")] == [
        "start",
        "gem-package",
        "build-download",
        "wiki-preview",
        "wiki-assets",
    ]
    assert [t.id for t in find_tasks("  series  MAP ")] == ["map-export"]
    assert [t.id for t in find_tasks("parquet")] == ["table-export"]
    assert [mode.id for mode in find_tasks("parquet")[0].modes] == ["parquet"]
    assert find_tasks("native parquet") == ()
    assert [
        (t.id, m.id, m.capability) for t in find_tasks("gem inspect article") for m in t.modes
    ] == [("gem-inspect", "article", Capability.CLI_ONLY)]
    assert [(t.id, m.id) for t in find_tasks("native local write") for m in t.modes] == [
        ("unique-export", "save"),
        ("table-export", "save"),
    ]
    assert [m.id for m in find_tasks("native compact json")[0].modes] == ["save"]
    assert find_tasks("--allow-download native") == ()
    assert find_tasks(".*") == ()


def test_cold_browsing_needs_no_dependencies_profile_or_engines(tmp_path):
    root = Path(__file__).resolve().parents[3]
    probe = """
import sys
sys.path.insert(0, sys.argv[1])
import PyPoE.tui

def guard(event, args):
    if event == "open" and not str(args[0]).endswith((".py", ".pyc")):
        raise AssertionError(event)
    if event.startswith(("subprocess.", "socket.")) or event in {"os.system", "os.mkdir"}:
        raise AssertionError(event)

sys.addaudithook(guard)
from PyPoE.tui.task_catalog import TASKS, find_tasks
for task in TASKS:
    assert find_tasks(task.label)
assert {name for name in sys.modules if name.startswith("PyPoE.")} == {
    "PyPoE.tui", "PyPoE.tui.task_catalog"
}
"""
    subprocess.run(
        [sys.executable, "-I", "-B", "-S", "-c", probe, str(root)], cwd=tmp_path, check=True
    )
    assert not list(tmp_path.iterdir())
