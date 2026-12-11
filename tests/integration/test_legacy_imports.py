import importlib

import pytest


@pytest.mark.parametrize(
    ("legacy", "canonical"),
    [
        ("PyPoE.poe.file.dat", "PyPoE.game.formats.dat"),
        ("PyPoE.poe.file.ggpk", "PyPoE.game.storage.ggpk"),
        ("PyPoE.poe.file.specification.data.poe2", "PyPoE.game.schemas.poe2"),
        ("PyPoE.poe.poe1constants", "PyPoE.game.constants.poe1"),
        ("PyPoE.shared.config.validator", "PyPoE.support.config.validator"),
        ("PyPoE.cli.exporter.core", "PyPoE.cli.export"),
        ("PyPoE.cli.exporter.dat.parsers.json", "PyPoE.table_export.json"),
        ("PyPoE.cli.exporter.poe2wiki.parsers.item", "PyPoE.wiki.poe2.items"),
        ("PyPoE.cli.exporter.wiki.handler", "PyPoE.wiki.poe1.publisher"),
    ],
)
def test_legacy_modules_are_the_canonical_objects(legacy, canonical):
    old = importlib.import_module(legacy)
    new = importlib.import_module(canonical)
    assert old is new
    assert old.__spec__ is not None
    assert old.__spec__.name == canonical


def test_legacy_from_imports_and_configuration_share_bindings():
    namespace = {}
    exec(  # noqa: S102 - Exercise literal legacy import statements in isolation.
        "from PyPoE.poe import file, poe2constants\n"
        "from PyPoE.poe.file import specification, dat\n"
        "from PyPoE.cli.exporter import config\n"
        "from PyPoE.cli.exporter.dat import parsers\n"
        "from PyPoE.cli.exporter.dat.parsers import json\n",
        namespace,
    )
    assert namespace["file"] is importlib.import_module("PyPoE.game.formats")
    assert namespace["poe2constants"] is importlib.import_module("PyPoE.game.constants.poe2")
    assert namespace["specification"] is importlib.import_module("PyPoE.game.schemas")
    assert namespace["dat"] is importlib.import_module("PyPoE.game.formats.dat")
    assert namespace["config"] is importlib.import_module("PyPoE.cli.export_config").config
    assert namespace["json"] is importlib.import_module("PyPoE.table_export.json")
