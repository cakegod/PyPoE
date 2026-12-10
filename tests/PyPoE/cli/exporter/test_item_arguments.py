from argparse import ArgumentParser

import pytest

from PyPoE.cli.exporter.poe2wiki.parsers.item import ItemsHandler as Poe2ItemsHandler
from PyPoE.cli.exporter.wiki.parsers.item import ItemsHandler as Poe1ItemsHandler


@pytest.mark.parametrize("handler", [Poe1ItemsHandler, Poe2ItemsHandler])
def test_item_filter_flags_and_help(handler, capsys):
    parser = ArgumentParser(prog="pypoe_exporter")
    handler(parser.add_subparsers())
    command = ("items", "item", "filter")
    defaults = parser.parse_args(command)
    assert (defaults.re_name, defaults.re_id, defaults.item_class, defaults.item_class_id) == (
        None,
        None,
        None,
        None,
    )
    args = parser.parse_args(
        [
            *command,
            "-ft-n",
            "Bow$",
            "--filter-metadata-id",
            "Metadata/Items",
            "-ft-c",
            "Bow",
            "Staff",
            "--filter-class-id",
            "BowId",
        ]
    )
    assert (args.re_name, args.re_id, args.item_class, args.item_class_id) == (
        "Bow$",
        "Metadata/Items",
        ["Bow", "Staff"],
        ["BowId"],
    )
    with pytest.raises(SystemExit) as exc:
        parser.parse_args([*command, "--help"])
    assert exc.value.code == 0
    help_text = capsys.readouterr().out
    flags = ["--filter-name", "--filter-metadata-id", "--filter-class ", "--filter-class-id"]
    positions = [help_text.index(flag) for flag in flags]
    assert positions == sorted(positions)
