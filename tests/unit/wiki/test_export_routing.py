"""Each public selector reaches a builder without needing an installed game."""

import warnings

import pytest

from PyPoE.cli.export import _SELECTORS, _command
from PyPoE.cli.frontend import _parser, main_cli
from PyPoE.game.formats.translations import DuplicateIdentifierWarning, PartialTagMatchWarning
from PyPoE.game.schemas.errors import SpecificationWarning
from PyPoE.wiki.poe2.skills import UntranslatedSkillStatWarning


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


@pytest.mark.parametrize("selection", [["--gem", "Falling Thunder"], ["--all", "--include-gems"]])
def test_poe2_gems_use_the_compact_item_export(selection):
    with pytest.raises(ValueError, match="pypoe export gem NAME"):
        _command(_parser().parse_args(["export", "skill", *selection]))
