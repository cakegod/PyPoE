"""Cutover checklist. Keep old spellings out of the shipped command registry.

The left side records the pre-cutover parser. The right side names the intended
outcomes; a route can split, but none can disappear without a review. Listing
each local argument also catches a newly added flag on an existing route.
"""

import argparse
from pathlib import Path

import pytest

from PyPoE.cli.arguments import CommandParser
from PyPoE.cli.contract import UniqueInvocation, unique_export, unique_find
from PyPoE.cli.frontend import _parser, main_cli

_SOURCE = "--data-dir --patch"
_OUTPUT = "-o/--output --split:0"
_PAGE = f"name* --id[] --rows:2 --all:0 {_SOURCE} {_OUTPUT} --format"
_IMAGES = "--images --image-format"

# Executable route -> (old arguments, new route, ...).
_MIGRATION = {
    "start": (_SOURCE, "start"),
    "data download": (
        "patch? --game --cache --table[] --check:0 --force:0",
        "build download",
        "build verify",
    ),
    "data tables": ("query? --game --patch", "table find"),
    "data uniques": ("query* --snapshot", "unique find"),
    "data items": (f"query* {_SOURCE}", "item find"),
    "data gems": (f"query* {_SOURCE}", "gem find"),
    "data schema": ("source? --game -o/--output!", "schema generate"),
    "export item": (
        f"{_PAGE} --game --filter-id --filter-name --class[] --class-id[] --no-english-file-links:0 {_IMAGES}",
        "item export",
    ),
    "export skill": (f"{_PAGE} --game --gem[] {_IMAGES}", "skill export"),
    "export mod": (
        f"{_PAGE} --game --filter-id --domain --generation-type --game-mode",
        "mod export",
    ),
    "export passive": (f"{_PAGE} --game --filter-id --alternate:0 {_IMAGES}", "passive export"),
    "export area": (f"{_PAGE} --game --filter-id", "area export"),
    "export monster": (f"{_PAGE} --game --filter-id", "monster export"),
    "export ascendancy": (f"{_PAGE} {_IMAGES}", "ascendancy export"),
    "export mastery": (f"{_PAGE} --filter-id {_IMAGES}", "mastery export"),
    "export incursion": (f"{_PAGE} {_IMAGES}", "incursion export"),
    "export lua": (f"module --game {_SOURCE} {_OUTPUT} {_IMAGES}", "module export"),
    "export map": (
        f"name* --all:0 --kind --series --series-id --no-english-file-links:0 {_SOURCE} {_OUTPUT} --format {_IMAGES}",
        "map export",
    ),
    "export unique": (f"name* --all:0 --snapshot {_OUTPUT} --format", "unique export"),
    "export table": (
        f"files* --all:0 --format -o/--output --language --objects:0 --compact:0 --virtual-fields:0 --record-length:0 --ascii:0 --game {_SOURCE}",
        "table export",
    ),
    "export all": (f"{_SOURCE} --wiki-titles --fail-fast:0 -o/--output", "batch export"),
    "gem check": (f"{_SOURCE} -o/--output --baseline --fail-on-change:0", "gem check"),
    "gem inspect": (f"gem+ {_SOURCE} -o/--output --article --base-revision", "gem inspect"),
    "gem export": (f"gem+ {_SOURCE} --effect --text -o/--output", "gem export", "gem package"),
    "update preview": ("pages+ --patch --field[] -o/--output", "wiki preview"),
    "update publish": ("plan --no-input:0", "wiki apply"),
    "update audit": ("-o/--output --snapshot --cache", "wiki audit"),
    "update run": (
        f"{_SOURCE} --snapshot --only+ --create:0 --install-site:0 -o/--output --publish:0 --limit --batch-size --no-input:0",
        "release preview",
        "release publish",
    ),
    "update site": ("-o/--output --check:0", "site export"),
    "settings": ("", "config show"),
    "settings get": ("key", "config get"),
    "settings set": ("key value", "config set"),
    "settings unset": ("key", "config unset"),
}


def _argument(action: argparse.Action) -> str:
    """Use argparse cardinalities, [] for repeats, ! for required flags."""
    name = "/".join(action.option_strings) or action.dest
    if isinstance(action, argparse._AppendAction):
        name += "[]"
    if action.nargs is not None:
        name += f":{action.nargs}" if isinstance(action.nargs, int) else action.nargs
    if action.required and action.option_strings:
        name += "!"
    return name


def _inventory(parser: CommandParser, path: str = "") -> dict[str, list[str]]:
    children = parser.children  # Materialize lazy arguments only in this test.
    inventory = {}
    local = sorted(
        _argument(action)
        for action in parser._actions
        if not isinstance(action, argparse._SubParsersAction)
        and not (
            path
            and action.help == argparse.SUPPRESS
            and action.dest in {"help", "config", "debug", "quiet", "mem"}
        )
    )
    if not path or callable(parser.get_default("func")):
        inventory[path or "pypoe"] = local
    else:
        assert children and not local, f"Unclassified command group or missing handler: {path}"
    for name, child in children.items():
        inventory.update(_inventory(child, f"{path} {name}".strip()))
    return inventory


def test_cutover_accounts_for_every_runnable_route_and_local_argument():
    expected = {key: sorted(row[0].split()) for key, row in _MIGRATION.items()}
    expected["pypoe"] = sorted(
        "-h/--help:0 --config --debug:0 -q/--quiet:0 --mem -V/--version:0 --completion".split()
    )
    assert _inventory(_parser()) == expected
    targets = [target for row in _MIGRATION.values() for target in row[1:]]
    assert len(set(targets)) == len(targets) == 36
    assert all(len(target.split()) == 2 for target in targets if target != "start")


@pytest.mark.parametrize("route", _MIGRATION)
def test_both_help_entry_points_show_the_same_command(route, capsys):
    assert main_cli(["help", *route.split()]) == 0
    direct = capsys.readouterr()
    assert direct.out.startswith(f"Usage: pypoe {route}")
    assert direct.err == ""
    with pytest.raises(SystemExit) as exc:
        main_cli([*route.split(), "--help"])
    assert exc.value.code == 0
    assert capsys.readouterr() == direct


def test_search_uses_one_literal_operand_and_no_shell_quoting():
    assert unique_find("").argv == ("unique", "find")
    assert unique_find("The Dancing Mirage").argv == ("unique", "find", "The Dancing Mirage")
    assert unique_find("--help").argv == ("unique", "find", "--", "--help")


def test_export_distinguishes_snapshot_output_and_literal_name():
    source = Path("my snapshot.json")
    target = Path("Adonia's Ego.wiki")
    request = unique_export("Adonia's Ego", snapshot=source, output=target)
    assert request.argv == (
        "unique",
        "export",
        "--unique-snapshot",
        str(source),
        "--output",
        str(target),
        "Adonia's Ego",
    )
    expected = unique_export("Widowhail")
    assert unique_export("Widowhail", output=Path("-")) == expected
    assert UniqueInvocation("export", "Widowhail", output=Path("-")) == expected
    assert unique_export("--all", output=Path("-draft")).argv == (
        "unique",
        "export",
        "--output=-draft",
        "--",
        "--all",
    )


@pytest.mark.parametrize("name", ["", " ", "\t"])
def test_empty_exact_name_cannot_widen_to_all(name):
    with pytest.raises(ValueError, match="one unique name"):
        unique_export(name)


def test_invalid_arguments_fail_before_launch():
    with pytest.raises(ValueError, match="NUL"):
        unique_find("bad\x00query")
    with pytest.raises(ValueError, match="NUL"):
        unique_export("Widowhail", output=Path("bad\x00path"))
