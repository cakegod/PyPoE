import argparse
from typing import TYPE_CHECKING, cast

import pytest

from PyPoE.cli.commands.export import _command
from PyPoE.cli.frontend import _parser
from PyPoE.export.catalog import BuilderCommand
from PyPoE.wiki.items import ItemBuilder

if TYPE_CHECKING:
    from PyPoE.cli.commands.export import ExportArgs

_EXIT_OK = 0
_EXIT_USAGE = 2


def _command_for(args: argparse.Namespace) -> BuilderCommand:
    return _command(cast("ExportArgs", cast("object", args)))


def _arg_value(args: argparse.Namespace, name: str) -> object:
    return getattr(args, name, None)


@pytest.mark.parametrize("game", ["1", "2"])
def test_item_filter_flags_and_help(game: str, capsys: pytest.CaptureFixture[str]) -> None:
    parser = _parser()
    command = ["item", "export", "--game", game]
    defaults = parser.parse_args(command)
    assert (
        _arg_value(defaults, "re_name"),
        _arg_value(defaults, "re_id"),
        _arg_value(defaults, "item_class"),
        _arg_value(defaults, "item_class_id"),
    ) == (
        None,
        None,
        None,
        None,
    )

    args = parser.parse_args(
        [
            *command,
            "--filter-name",
            "Bow$",
            "--filter-id",
            "Metadata/Items",
            "--class",
            "Bow",
            "--class",
            "Staff",
        ]
    )
    assert _arg_value(args, "re_name") == "Bow$"
    assert _arg_value(args, "re_id") == "Metadata/Items"
    assert _arg_value(args, "item_class") == ["Bow", "Staff"]
    assert _command_for(args).action is ItemBuilder.by_filter
    assert _arg_value(parser.parse_args([*command, "--class-id", "BowId"]), "item_class_id") == [
        "BowId"
    ]
    with pytest.raises(SystemExit) as exc:
        pytest.fail(str(parser.parse_args([*command, "--class", "Bow", "--class-id", "BowId"])))
    assert exc.value.code == _EXIT_USAGE

    with pytest.raises(SystemExit) as exc:
        pytest.fail(str(parser.parse_args([*command, "--help"])))
    assert exc.value.code == _EXIT_OK
    help_text = capsys.readouterr().out
    for flag in ("--filter-name", "--filter-id", "--class ", "--class-id"):
        assert flag in help_text
