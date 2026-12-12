"""Each public selector reaches a builder without needing an installed game."""

import warnings
from types import SimpleNamespace

import pytest

from PyPoE.cli.data_paths import DEFAULT_BUILD
from PyPoE.cli.export import _SELECTORS, _command
from PyPoE.cli.frontend import _parser, main_cli
from PyPoE.game.formats.translations import DuplicateIdentifierWarning, PartialTagMatchWarning
from PyPoE.game.schemas.errors import SpecificationWarning
from PyPoE.wiki.poe2.skills import UntranslatedSkillStatWarning
from PyPoE.wiki.selection import TableSelection


@pytest.mark.parametrize("kind", _SELECTORS)
def test_common_selections(kind):
    parser = _parser()
    for selection, action in (
        (["Exact Name"], "by_name"),
        (["--id", "ExampleId"], "by_id"),
        (["--rows", "5", "10"], "by_rowid"),
        (["--all"], "by_rowid"),
    ):
        args = parser.parse_args(["export", kind, *selection])
        builder = _command(args)
        assert builder.action is getattr(builder.parser_class, action)
        assert builder.parser_class.__module__.startswith(f"PyPoE.wiki.poe{args.game}.")


@pytest.mark.parametrize("kind", ["monster", "skill", "incursion", "mastery"])
def test_indexed_selection_uses_the_cli_ids_in_order(kind):
    args = _parser().parse_args(["export", kind, "--id", "B", "--id", "A"])
    builder = _command(args)
    table = SimpleNamespace(
        ensure_index=lambda column: None,
        specification=SimpleNamespace(columns_unique={"Id"}),
        index={"Id": {"A": [1], "B": [2]}},
    )
    assert issubclass(builder.parser_class, TableSelection)
    name = builder.parser_class.table_name
    source = SimpleNamespace(rr={name: table}, table_name=name, export=lambda args, rows: rows)
    assert builder.action(source, args) == [[2], [1]]


@pytest.mark.parametrize(
    ("selection", "builder_name", "action"),
    [
        (["skill", "--game", "1", "--gem", "Fireball"], "SkillParser", "by_gem"),
        (["item", "--filter-name", "Gem"], "ItemsParser", "by_filter"),
        (["monster", "--filter-id", "Metadata"], "MonsterParser", "by_filter"),
        (
            ["passive", "--alternate", "--filter-id", "alt"],
            "AlternatePassiveSkillParser",
            "by_rowid",
        ),
        (["map", "--kind", "atlas"], "MapsParser", "export_atlas_nodes"),
        (["lua", "crafting-bench", "--game", "1"], "CraftingBenchParser", "main"),
        (["lua", "gemtags"], "GemTagsParser", "main"),
        (["unique", "Widowhail"], "UniquesParser", "all"),
    ],
)
def test_special_selections(selection, builder_name, action):
    builder = _command(_parser().parse_args(["export", *selection]))
    assert builder.parser_class.__name__ == builder_name
    assert builder.action is getattr(builder.parser_class, action)


@pytest.mark.parametrize("debug", [False, True])
def test_export_only_shows_routine_data_warnings_in_debug(debug, monkeypatch, capsys):
    def export(_args):
        warnings.warn("duplicate", DuplicateIdentifierWarning)
        warnings.warn("partial", PartialTagMatchWarning)
        warnings.warn("untranslated", UntranslatedSkillStatWarning)
        warnings.warn("broken relation", SpecificationWarning)
        print("{{Item}}")
        return 0

    monkeypatch.setattr("PyPoE.cli.export._pages", export)
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        flags = ["--debug"] if debug else []
        assert main_cli(["export", "unique", "Fixture", *flags]) == 0
    assert capsys.readouterr().out == "{{Item}}\n"
    assert [str(warning.message) for warning in seen] == (
        ["duplicate", "partial", "untranslated", "broken relation"]
        if debug
        else ["broken relation"]
    )


@pytest.mark.parametrize("selection", [["--gem", "Falling Thunder"]])
def test_poe2_gems_use_the_compact_item_export(selection):
    with pytest.raises(ValueError, match="pypoe gem export NAME"):
        _command(_parser().parse_args(["export", "skill", *selection]))


@pytest.mark.parametrize("words", [["check"], ["inspect", "Ice Nova"], ["export", "Ice Nova"]])
def test_gem_tasks_pin_the_same_build_without_requiring_output(words):
    parser = _parser()
    args = parser.parse_args(["gem", *words])
    assert args.patch == DEFAULT_BUILD
    assert args.output is None
    args = parser.parse_args(["gem", *words, "--patch", "2.0.0.1", "-o", "target"])
    assert args.patch.value == "2.0.0.1"
    assert args.output.name == "target"


def test_every_leaf_has_a_parseable_example():
    import shlex

    root = _parser()

    def check(parser):
        if parser.children:
            for child in parser.children.values():
                check(child)
            return
        assert parser.epilog, parser.prog
        examples = [
            line.strip() for line in parser.epilog.splitlines() if line.strip().startswith("pypoe ")
        ]
        assert examples, parser.prog
        for example in examples:
            args = root.parse_args(shlex.split(example)[1:])
            assert args.command_parser is parser
            assert callable(args.func)

    check(root)


@pytest.mark.parametrize("kind", ["unique", "map"])
def test_bulk_page_exports_require_explicit_selection(kind):
    parser = _parser()
    for selection in ([], ["Name", "--all"]):
        with pytest.raises(ValueError, match="--all"):
            _command(parser.parse_args(["export", kind, *selection]))
    assert _command(parser.parse_args(["export", kind, "--all"]))


def test_default_download_matches_preview(monkeypatch):
    from PyPoE.cli import fetch

    requests = []
    monkeypatch.setattr(fetch, "fetch", requests.append)
    assert main_cli(["data", "download", "--check"]) == 0
    preview = _parser().parse_args(["update", "preview", "Short Bow"])
    assert requests[0].patch == preview.patch
    assert preview.patch == DEFAULT_BUILD
    assert main_cli(["data", "download", "--game", "1"]) == 1
    assert len(requests) == 1
