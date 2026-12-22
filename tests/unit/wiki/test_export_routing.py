"""Each public selector reaches a builder without needing an installed game."""

import shlex
import sys
import warnings
from enum import Enum
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Protocol, cast

import pytest

from pypoe.cli import frontend
from pypoe.cli.commands import export as export_commands
from pypoe.cli.frontend import main_cli
from pypoe.export.catalog import SELECTORS, BuilderCommand
from pypoe.export.draft import Draft
from pypoe.export.jobs import select_pages
from pypoe.export.options import BuilderOptions
from pypoe.export.render import ExporterResult
from pypoe.game.constants import poe1, poe2
from pypoe.game.formats.translations import DuplicateIdentifierWarning, PartialTagMatchWarning
from pypoe.game.schemas import load_for_poe2_patch
from pypoe.game.schemas.errors import SpecificationWarning
from pypoe.game.simulation.mods import get_mod_translation_file
from pypoe.game.source import fetch
from pypoe.game.source.builds import DEFAULT_BUILD, DEFAULT_BUILD_POE1, PatchVersion
from pypoe.wiki.monsters import MonsterPages
from pypoe.wiki.parser_base import WikiParser
from pypoe.wiki.poe2.skills import UntranslatedSkillStatWarning
from pypoe.wiki.release import Comparison
from pypoe.wiki.selection import TableSelection
lazy from tests._native import Native

if TYPE_CHECKING:
    import argparse
    from collections.abc import Callable, Mapping, Sequence

    from pypoe.cli.arguments import CommandParser
    from pypoe.cli.commands.export import ExportArgs
    from pypoe.game.source.fetch import FetchRequest
    from pypoe.wiki.selection import Row


def _attr(obj: object, name: str) -> object:
    return cast("object", getattr(obj, name))


class _ModConstants(Protocol):
    ModGenerationType: type[Enum]
    MOD_TRANSLATION_MAP: Mapping[str, str]


def _ignore_index(column: str) -> None:
    del column


def _echo_rows(args: object, rows: list[object]) -> list[object]:
    del args
    return rows


def _arg_value(args: argparse.Namespace, name: str) -> object:
    return getattr(args, name, None)


def _export_args(args: argparse.Namespace) -> ExportArgs:
    return cast("ExportArgs", cast("object", args))


def _root_parser() -> CommandParser:
    return cast("Callable[[], CommandParser]", _attr(frontend, "_parser"))()


def _command_for(args: argparse.Namespace) -> BuilderCommand:
    command = cast(
        "Callable[[ExportArgs], BuilderCommand]",
        _attr(export_commands, "_command"),
    )
    return command(_export_args(args))


def _options_for(args: argparse.Namespace, image_dir: Path | None) -> BuilderOptions:
    options = cast(
        "Callable[[ExportArgs, Path | None], BuilderOptions]",
        _attr(export_commands, "_options"),
    )
    return options(_export_args(args), image_dir)


def _parser_type(command: BuilderCommand) -> type[object]:
    return cast("type[object]", cast("object", command.parser_class))


def _table_parser(command: BuilderCommand) -> type[TableSelection]:
    return cast("type[TableSelection]", cast("object", command.parser_class))


def _row(value: object) -> Row:
    return cast("Row", value)


def _mod_row(value: object) -> Mapping[str, object]:
    return cast("Mapping[str, object]", value)


def _mod_constants(value: object) -> _ModConstants:
    return cast("_ModConstants", value)


@pytest.mark.parametrize("kind", SELECTORS)
@pytest.mark.shared_native
def test_common_selections(native: Native | None, kind: str) -> None:
    parser = _root_parser()
    for selection, action in (
        (["Exact Name"], "by_name"),
        (["--id", "ExampleId"], "by_id"),
        (["--rows", "5", "10"], "by_rowid"),
        (["--all"], "by_rowid"),
    ):
        args = parser.parse_args([kind, "export", *selection])
        builder = _command_for(args)
        assert builder.action is getattr(builder.parser_class, action)
        game = _arg_value(args, "game")
        if native is not None:
            assert native("route.select", [kind, "export", *selection]) == [kind, game, action]
        assert _parser_type(builder).__module__.startswith(f"pypoe.wiki.poe{game}.")


@pytest.mark.parametrize("kind", ["monster", "skill", "incursion", "mastery"])
@pytest.mark.shared_native
def test_indexed_selection_uses_the_cli_ids_in_order(native: Native | None, kind: str) -> None:
    args = _root_parser().parse_args([kind, "export", "--id", "B", "--id", "A"])
    builder = _command_for(args)
    table = SimpleNamespace(
        ensure_index=_ignore_index,
        specification=SimpleNamespace(columns_unique={"Id"}),
        index={"Id": {"A": [1], "B": [2]}},
    )
    parser_type = _table_parser(builder)
    assert issubclass(parser_type, TableSelection)
    name = parser_type.table_name
    source = SimpleNamespace(rr={name: table}, table_name=name, export=_echo_rows)
    assert builder.action(source, args) == [[2], [1]]
    if native is not None:
        assert native(
            "route.index", [kind, "export", "--id", "B", "--id", "A"], {"A": [1], "B": [2]}
        ) == [[2], [1]]


def _filter_mods(rows: Sequence[Mapping[str, object]], *options: str) -> object:
    args = _root_parser().parse_args(["mod", "export", *options])
    builder = _command_for(args)
    parser_type = _table_parser(builder)
    assert issubclass(parser_type, TableSelection)
    name = parser_type.table_name
    source = SimpleNamespace(rr={name: rows}, table_name=name, export=_echo_rows)
    return builder.action(source, args)


@pytest.mark.parametrize(
    ("build", "tablet", "vault"),
    [("0.5.5.10", 34, 36), ("1.0.0.1", 36, 38), ("1.0.0.2.8", 36, 38)],
)
@pytest.mark.ported("client.goose")
def test_mod_filters_and_stat_text_use_the_selected_client(
    build: str, tablet: int, vault: int
) -> None:
    field = load_for_poe2_patch(build)["Mods.dat"].fields["Domain"]
    assert field.enum
    domain_factory: object = getattr(poe2, field.enum) if field.enum else None
    assert isinstance(domain_factory, type)
    assert issubclass(domain_factory, Enum)
    rows = [{"Domain": domain_factory(number)} for number in (tablet, vault)]
    assert _filter_mods(rows, "--domain", "tablet") == rows[:1]
    assert _filter_mods(rows, "--domain", "Vault Key") == rows[1:]
    assert (
        get_mod_translation_file(_mod_row(rows[0]), _mod_constants(poe2))
        == "tablet_stat_descriptions.csd"
    )
    assert (
        get_mod_translation_file(_mod_row(rows[1]), _mod_constants(poe2)) == "stat_descriptions.csd"
    )


@pytest.mark.ported("client.goose")
def test_poe1_mod_filters_include_shared_modes_and_combine_with_generation() -> None:
    rows = [
        {"GameMode": mode, "GenerationType": generation}
        for mode in poe1.GameModes
        for generation in (poe1.ModGenerationType.PREFIX, poe1.ModGenerationType.SUFFIX)
    ]
    assert _filter_mods(rows, "--game", "1", "--game-mode", "all") == rows
    selected = _filter_mods(
        rows, "--game", "1", "--game-mode", "ruthless", "--generation-type", "suffix"
    )
    assert selected == [rows[1], rows[5]]


@pytest.mark.ported("client.goose")
def test_chart_translation_depends_on_generation() -> None:
    mod = {
        "Domain": poe1.ModDomain.DEEPWATER_CHART,
        "GenerationType": poe1.ModGenerationType.PREFIX,
    }
    assert (
        get_mod_translation_file(_mod_row(mod), _mod_constants(poe1)) == "map_stat_descriptions.csd"
    )
    mod["GenerationType"] = poe1.ModGenerationType.DEEPWATER_VOYAGE_PLANNER
    assert (
        get_mod_translation_file(_mod_row(mod), _mod_constants(poe1))
        == "deepwater_implicit_stat_descriptions.csd"
    )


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
@pytest.mark.shared_native
def test_special_selections(
    native: Native | None, selection: list[str], builder_name: str, action: str
) -> None:
    builder = _command_for(_root_parser().parse_args([selection[0], "export", *selection[1:]]))
    parser_type = _parser_type(builder)
    assert parser_type.__name__ == builder_name
    assert builder.action is getattr(parser_type, action)
    if native is not None:
        assert native("route.special", [selection[0], "export", *selection[1:]]) == [
            selection[0],
            "alternate" if "--alternate" in selection else "",
            action,
        ]


@pytest.mark.shared_native
def test_gem_selector_maps_to_names_without_mutating_the_cli(
    native: Native | None, tmp_path: Path
) -> None:
    args = _root_parser().parse_args(
        ["skill", "export", "--game", "1", "--gem", "Fireball", "--data-dir", str(tmp_path)]
    )
    before = vars(args).copy()
    assert _command_for(args) is not None
    options = _options_for(args, None)
    assert options.name == ("Fireball",)
    assert not options.gem
    assert vars(args) == before
    if native is not None:
        assert native(
            "route.names",
            ["skill", "export", "--game", "1", "--gem", "Fireball", "--data-dir", str(tmp_path)],
        ) == [["Fireball"], "", "Fireball"]


@pytest.mark.parametrize("names", [("alias",), ("valid", "alias")])
@pytest.mark.shared_native
def test_exact_preview_and_export_reject_skipped_aliases(
    native: Native | None, names: tuple[str, ...]
) -> None:
    def build(source: object, options: BuilderOptions) -> ExporterResult:
        del source
        pages = ExporterResult([Draft("items", "Valid", "text")])
        if options.name == ("alias",):
            pages.skipped.append(("alias", "missing base"))
        return pages

    source = object.__new__(WikiParser)
    with pytest.raises(ValueError, match="'alias': missing base"):
        pytest.fail(
            str(
                select_pages(
                    BuilderCommand(WikiParser, build), source, BuilderOptions(name=names), "item"
                )
            )
        )
    if native is not None:
        assert "'alias': missing base" in native.reject(
            "route.skipped", names, [["alias", "missing base"]]
        )


@pytest.mark.parametrize("debug", [False, True])
@pytest.mark.shared_native
def test_export_only_shows_routine_data_warnings_in_debug(
    native: Native | None,
    *,
    debug: bool,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def export(_args: object) -> int:
        warnings.warn("duplicate", DuplicateIdentifierWarning, stacklevel=2)
        warnings.warn("partial", PartialTagMatchWarning, stacklevel=2)
        warnings.warn("untranslated", UntranslatedSkillStatWarning, stacklevel=2)
        warnings.warn("broken relation", SpecificationWarning, stacklevel=2)
        written = sys.stdout.write("{{Item}}\n")
        assert written is None or written == len("{{Item}}\n")
        return 0

    monkeypatch.setattr("pypoe.cli.commands.export._pages", export)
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
    if native is not None:
        assert native(
            "route.warnings", debug, ["duplicate", "partial", "untranslated", "broken relation"]
        ) == [str(warning.message) for warning in seen]


@pytest.mark.parametrize("selection", [["--gem", "Falling Thunder"]])
@pytest.mark.shared_native
def test_poe2_gems_use_the_compact_item_export(native: Native | None, selection: list[str]) -> None:
    with pytest.raises(ValueError, match="pypoe gem export NAME"):
        pytest.fail(str(_command_for(_root_parser().parse_args(["skill", "export", *selection]))))
    if native is not None:
        assert "pypoe gem export NAME" in native.reject(
            "route.select", ["skill", "export", *selection]
        )


@pytest.mark.parametrize("words", [["check"], ["inspect", "Ice Nova"], ["export", "Ice Nova"]])
@pytest.mark.shared_native
def test_gem_tasks_do_not_mask_configured_sources_with_a_default_patch(
    native: Native | None, words: list[str]
) -> None:
    parser = _root_parser()
    args = parser.parse_args(["gem", *words])
    assert _arg_value(args, "patch") is None  # Resolve configured data before pinning the build.
    assert _arg_value(args, "output") is None
    args = parser.parse_args(["gem", *words, "--patch", "2.0.0.1", "-o", "target"])
    patch = _arg_value(args, "patch")
    output = _arg_value(args, "output")
    assert isinstance(patch, PatchVersion)
    assert isinstance(output, Path)
    assert patch.value == "2.0.0.1"
    assert output.name == "target"
    if native is not None:
        assert native("route.paths", ["gem", *words]) == [None, None]
        assert native("route.paths", ["gem", *words, "--patch", "2.0.0.1", "-o", "target"]) == [
            "2.0.0.1",
            "target",
        ]


@pytest.mark.ported("arguments.goose")
def test_every_leaf_has_a_parseable_example() -> None:
    root = _root_parser()

    def check(parser: CommandParser) -> None:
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
            assert _arg_value(args, "command_parser") is parser
            assert callable(_arg_value(args, "func"))

    check(root)


@pytest.mark.parametrize("kind", ["unique", "map"])
@pytest.mark.shared_native
def test_bulk_page_exports_require_explicit_selection(native: Native | None, kind: str) -> None:
    parser = _root_parser()
    for selection in ([], ["Name", "--all"]):
        with pytest.raises(ValueError, match="--all"):
            pytest.fail(str(_command_for(parser.parse_args([kind, "export", *selection]))))
    assert _command_for(parser.parse_args([kind, "export", "--all"]))
    if native is not None:
        for invalid in ([], ["Name", "--all"]):
            assert "--all" in native.reject("route.select", [kind, "export", *invalid])
        assert native("route.select", [kind, "export", "--all"])


@pytest.mark.shared_native
def test_default_download_matches_preview(
    native: Native | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    requests: list[FetchRequest] = []
    monkeypatch.setattr(fetch, "fetch", requests.append)
    previews: list[Comparison] = []
    monkeypatch.setattr("pypoe.wiki.workflow.compare", previews.append)
    for action, flags, expected in (
        ("verify", [], DEFAULT_BUILD),
        ("download", ["--game", "1"], DEFAULT_BUILD_POE1),
    ):
        assert main_cli(["build", action, *flags]) == 0
        assert main_cli(["wiki", "compare", "--live", "--page", "Short Bow", *flags]) == 0
        assert requests[-1].patch == previews[-1].build == expected
        assert Comparison(game=previews[-1].game).build == expected
        assert requests[-1].game.value == previews[-1].game
    if native is not None:
        for flags, build in (([], DEFAULT_BUILD), (["--game", "1"], DEFAULT_BUILD_POE1)):
            assert native("route.build", ["build", "download", *flags]) == build.value
            assert (
                native("route.build", ["wiki", "compare", "--live", "--page", "Short Bow", *flags])
                == build.value
            )


_POE2 = 2


@pytest.mark.parametrize("game", [1, _POE2])
@pytest.mark.shared_native
def test_monster_export_preserves_each_games_zero_policy(native: Native | None, game: int) -> None:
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
    cmd = _command_for(
        _root_parser().parse_args(["monster", "export", "--game", str(game), "--all"])
    )
    parser_type = _parser_type(cmd)
    assert issubclass(parser_type, MonsterPages)
    parser = object.__new__(parser_type)
    [draft] = parser.export(BuilderOptions(game=game), [_row(row)])
    assert draft.out_file == "monster_Metadata_Monsters_Test.txt"
    assert ("minimum_attack_distance" in draft.text) == (game == _POE2)
    assert ("experience_multiplier" in draft.text) == (game == _POE2)
    assert "1.5" in draft.text
    assert "1.2" in draft.text
    if native is not None:
        assert native("client.monster", game, row) == [draft.out_file, draft.text]
