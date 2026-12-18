"""Each public selector reaches a builder without needing an installed game."""

import warnings
from types import SimpleNamespace

import pytest

from PyPoE.cli.commands.export import SELECTORS, _command, _options
from PyPoE.cli.frontend import _parser, main_cli
from PyPoE.export.draft import Draft
from PyPoE.export.jobs import BuilderCommand, select_pages
from PyPoE.export.options import BuilderOptions
from PyPoE.export.render import ExporterResult
from PyPoE.game.constants import poe1, poe2
from PyPoE.game.formats.translations import DuplicateIdentifierWarning, PartialTagMatchWarning
from PyPoE.game.schemas import load_for_poe2_patch
from PyPoE.game.schemas.errors import SpecificationWarning
from PyPoE.game.simulation.mods import get_mod_translation_file
from PyPoE.game.source.builds import DEFAULT_BUILD, DEFAULT_BUILD_POE1
from PyPoE.wiki.poe2.skills import UntranslatedSkillStatWarning
from PyPoE.wiki.selection import TableSelection


@pytest.mark.parametrize("kind", SELECTORS)
def test_common_selections(kind):
    parser = _parser()
    for selection, action in (
        (["Exact Name"], "by_name"),
        (["--id", "ExampleId"], "by_id"),
        (["--rows", "5", "10"], "by_rowid"),
        (["--all"], "by_rowid"),
    ):
        args = parser.parse_args([kind, "export", *selection])
        builder = _command(args)
        assert builder.action is getattr(builder.parser_class, action)
        assert builder.parser_class.__module__.startswith(f"PyPoE.wiki.poe{args.game}.")


@pytest.mark.parametrize("kind", ["monster", "skill", "incursion", "mastery"])
def test_indexed_selection_uses_the_cli_ids_in_order(kind):
    args = _parser().parse_args([kind, "export", "--id", "B", "--id", "A"])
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


def _filter_mods(rows, *options):
    args = _parser().parse_args(["mod", "export", *options])
    builder = _command(args)
    assert issubclass(builder.parser_class, TableSelection)
    name = builder.parser_class.table_name
    source = SimpleNamespace(rr={name: rows}, table_name=name, export=lambda args, rows: rows)
    return builder.action(source, args)


@pytest.mark.parametrize(
    ("build", "tablet", "vault"),
    [("0.5.5.10", 34, 36), ("1.0.0.1", 36, 38), ("1.0.0.2.8", 36, 38)],
)
def test_mod_filters_and_stat_text_use_the_selected_client(build, tablet, vault):
    field = load_for_poe2_patch(build)["Mods.dat"].fields["Domain"]
    assert field.enum
    domain = getattr(poe2, field.enum)
    rows = [{"Domain": domain(number)} for number in (tablet, vault)]
    assert _filter_mods(rows, "--domain", "tablet") == rows[:1]
    assert _filter_mods(rows, "--domain", "Vault Key") == rows[1:]
    assert get_mod_translation_file(rows[0], poe2) == "tablet_stat_descriptions.csd"
    assert get_mod_translation_file(rows[1], poe2) == "stat_descriptions.csd"


def test_poe1_mod_filters_include_shared_modes_and_combine_with_generation():
    rows = [
        {"GameMode": mode, "GenerationType": generation}
        for mode in poe1.GAME_MODES
        for generation in (poe1.MOD_GENERATION_TYPE.PREFIX, poe1.MOD_GENERATION_TYPE.SUFFIX)
    ]
    assert _filter_mods(rows, "--game", "1", "--game-mode", "all") == rows
    selected = _filter_mods(
        rows, "--game", "1", "--game-mode", "ruthless", "--generation-type", "suffix"
    )
    assert selected == [rows[1], rows[5]]


def test_chart_translation_depends_on_generation():
    mod = {
        "Domain": poe1.MOD_DOMAIN.DEEPWATER_CHART,
        "GenerationType": poe1.MOD_GENERATION_TYPE.PREFIX,
    }
    assert get_mod_translation_file(mod, poe1) == "map_stat_descriptions.csd"
    mod["GenerationType"] = poe1.MOD_GENERATION_TYPE.DEEPWATER_VOYAGE_PLANNER
    assert get_mod_translation_file(mod, poe1) == "deepwater_implicit_stat_descriptions.csd"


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
        (["module", "crafting-bench", "--game", "1"], "Lua", "crafting_bench"),
        (["module", "gemtags"], "Lua", "gemtags"),
        (["unique", "Widowhail"], "UniquesParser", "all"),
    ],
)
def test_special_selections(selection, builder_name, action):
    builder = _command(_parser().parse_args([selection[0], "export", *selection[1:]]))
    assert builder.parser_class.__name__ == builder_name
    assert builder.action is getattr(builder.parser_class, action)


def test_gem_selector_maps_to_names_without_mutating_the_cli(tmp_path):
    args = _parser().parse_args(
        ["skill", "export", "--game", "1", "--gem", "Fireball", "--data-dir", str(tmp_path)]
    )
    before = vars(args).copy()
    _command(args)
    options = _options(args, None)
    assert options.name == ("Fireball",)
    assert options.gem == ""
    assert vars(args) == before


@pytest.mark.parametrize("names", [("alias",), ("valid", "alias")])
def test_exact_preview_and_export_reject_skipped_aliases(names):
    def build(source, options):
        pages = ExporterResult([Draft("items", "Valid", "text")])
        if options.name == ("alias",):
            pages.skipped.append(("alias", "missing base"))
        return pages

    with pytest.raises(ValueError, match="'alias': missing base"):
        select_pages(BuilderCommand(object, build), None, BuilderOptions(name=names), "item")


@pytest.mark.parametrize("debug", [False, True])
def test_export_only_shows_routine_data_warnings_in_debug(debug, monkeypatch, capsys):
    def export(_args):
        warnings.warn("duplicate", DuplicateIdentifierWarning)
        warnings.warn("partial", PartialTagMatchWarning)
        warnings.warn("untranslated", UntranslatedSkillStatWarning)
        warnings.warn("broken relation", SpecificationWarning)
        print("{{Item}}")
        return 0

    monkeypatch.setattr("PyPoE.cli.commands.export._pages", export)
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        flags = ["--debug"] if debug else []
        assert main_cli(["unique", "export", "Fixture", *flags]) == 0
    assert capsys.readouterr().out == "{{Item}}\n"
    assert [str(warning.message) for warning in seen] == (
        ["duplicate", "partial", "untranslated", "broken relation"]
        if debug
        else ["broken relation"]
    )


@pytest.mark.parametrize("selection", [["--gem", "Falling Thunder"]])
def test_poe2_gems_use_the_compact_item_export(selection):
    with pytest.raises(ValueError, match="pypoe gem export NAME"):
        _command(_parser().parse_args(["skill", "export", *selection]))


@pytest.mark.parametrize("words", [["check"], ["inspect", "Ice Nova"], ["export", "Ice Nova"]])
def test_gem_tasks_do_not_mask_configured_sources_with_a_default_patch(words):
    parser = _parser()
    args = parser.parse_args(["gem", *words])
    assert args.patch is None  # Resolve configured data before pinning the effective build.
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
        if parser.prog in {
            "pypoe wiki login",
            "pypoe wiki publish",
        }:
            # Never offer copy-and-paste examples that change credentials or publish edits.
            assert not parser.epilog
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
            _command(parser.parse_args([kind, "export", *selection]))
    assert _command(parser.parse_args([kind, "export", "--all"]))


def test_default_download_matches_preview(monkeypatch):
    from PyPoE.game.source import fetch
    from PyPoE.wiki.release import Comparison

    requests = []
    monkeypatch.setattr(fetch, "fetch", requests.append)
    previews = []
    monkeypatch.setattr("PyPoE.wiki.workflow.compare", previews.append)
    for action, flags, expected in (
        ("verify", [], DEFAULT_BUILD),
        ("download", ["--game", "1"], DEFAULT_BUILD_POE1),
    ):
        assert main_cli(["build", action, *flags]) == 0
        assert main_cli(["wiki", "compare", "--live", "--page", "Short Bow", *flags]) == 0
        assert requests[-1].patch == previews[-1].build == expected
        assert Comparison(game=previews[-1].game).build == expected
        assert requests[-1].game.value == previews[-1].game


@pytest.mark.parametrize("game", [1, 2])
def test_monster_export_preserves_each_games_zero_policy(game):
    from PyPoE.wiki.monsters import MonsterPages

    row: dict[str, object] = {
        "Id": "Metadata/Monsters/Test",
        "Name": "Test",
        "ObjectSize": 1,
        "MinimumAttackDistance": 0,
        "MaximumAttackDistance": 4,
        "ModelSizeMultiplier": 100,
        "ExperienceMultiplier": 0,
        "DamageMultiplier": 100,
        "LifeMultiplier": 150,
        "AttackSpeed": 1200,
    }
    if game == 1:
        row.update(
            MonsterTypesKey={"Id": "Beast"},
            ModsKeys=[],
            Part1_ModsKeys=[],
            Part2_ModsKeys=[],
            Endgame_ModsKeys=[],
            TagsKeys=[],
            GrantedEffectsKeys=[],
        )
    else:
        row["MonsterType"] = {"Id": "Beast"}
    cmd = _command(_parser().parse_args(["monster", "export", "--game", str(game), "--all"]))
    assert issubclass(cmd.parser_class, MonsterPages)
    parser = object.__new__(cmd.parser_class)
    [draft] = parser.export(BuilderOptions(game=game), [row])
    assert draft.out_file == "monster_Metadata_Monsters_Test.txt"
    assert ("minimum_attack_distance" in draft.text) == (game == 2)
    assert ("experience_multiplier" in draft.text) == (game == 2)
    assert "1.5" in draft.text
    assert "1.2" in draft.text
