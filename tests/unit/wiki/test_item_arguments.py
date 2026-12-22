from typing import TYPE_CHECKING, cast
lazy import argparse

import pytest

from pypoe.cli import frontend
from pypoe.cli.commands import export as export_commands
from pypoe.wiki.items import ItemBuilder
lazy from pypoe.cli.arguments import CommandParser
lazy from pypoe.export.catalog import BuilderCommand
lazy from tests._native import Native

if TYPE_CHECKING:
    from collections.abc import Callable

    from pypoe.cli.commands.export import ExportArgs

_EXIT_OK = 0
_EXIT_USAGE = 2


def _attr(obj: object, name: str) -> object:
    return cast("object", getattr(obj, name))


def _root_parser() -> CommandParser:
    return cast("Callable[[], CommandParser]", _attr(frontend, "_parser"))()


def _command_for(args: argparse.Namespace) -> BuilderCommand:
    command = cast(
        "Callable[[ExportArgs], BuilderCommand]",
        _attr(export_commands, "_command"),
    )
    return command(cast("ExportArgs", cast("object", args)))


def _arg_value(args: argparse.Namespace, name: str) -> object:
    return getattr(args, name, None)


@pytest.mark.parametrize("game", ["1", "2"])
@pytest.mark.shared_native
def test_item_filter_flags_and_help(
    native: Native | None, game: str, capsys: pytest.CaptureFixture[str]
) -> None:
    parser = _root_parser()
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
    if native is not None:
        assert native("route.filters", command) == [None, None, [], []]
        assert native(
            "route.filters",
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
            ],
        ) == ["Bow$", "Metadata/Items", ["Bow", "Staff"], []]
        assert native("route.filters", [*command, "--class-id", "BowId"]) == [
            None,
            None,
            [],
            ["BowId"],
        ]
        assert "class" in native.reject(
            "route.filters", [*command, "--class", "Bow", "--class-id", "BowId"]
        )
        assert native("terminal.run", [*command, "--help"], False, "") == [0, help_text, ""]
