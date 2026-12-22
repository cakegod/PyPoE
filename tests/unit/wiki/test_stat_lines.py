"""Offline examples for stat rendering shared between both games."""

from collections.abc import Callable, Iterator, Mapping
from types import SimpleNamespace
from typing import TYPE_CHECKING, Protocol, cast, override

import pytest

from pypoe.export.options import BuilderOptions
from pypoe.game.formats.dat import DatRecord, IndexResult, RelationalReader, Table
from pypoe.game.formats.translations import TranslationFile
from pypoe.game.schemas import load, load_for_poe2_patch
from pypoe.game.text import parse_description_tags
from pypoe.wiki.parser_base import InvalidStatError, WikiParser, mod_slots
from pypoe.wiki.poe1 import parser as poe1
from pypoe.wiki.poe1.lua import HarvestTagHandler
from pypoe.wiki.poe1.masteries import MasteryParser
from pypoe.wiki.poe1.passives import PassiveSkillParser
from pypoe.wiki.poe2 import parser as poe2
from pypoe.wiki.poe2.passives import AlternatePassiveSkillParser
from pypoe.wiki.poe2.passives import PassiveSkillParser as Poe2PassiveSkillParser
lazy from tests._native import Native

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from pypoe.game.constants.shared import WORDLISTS
    from pypoe.game.formats.dat import DatCell
    from pypoe.game.schemas.fields import Specification
    from pypoe.wiki.description_tags import DescriptionTags
    from pypoe.wiki.selection import Row


def _attr(obj: object, name: str) -> object:
    return cast("object", getattr(obj, name))


def _row(value: object) -> Row:
    return cast("Row", value)


def _rows(value: object) -> list[Row]:
    return cast("list[Row]", value)


class _DomainEnum(Protocol):
    MONSTER: object

    def __getitem__(self, name: str) -> object: ...


class _ModConstants(Protocol):
    ModDomain: _DomainEnum
    WORDLISTS: type[WORDLISTS]


class _ParserModule(Protocol):
    BaseParser: type[WikiParser]
    constants: _ModConstants


class _TagModule(Protocol):
    TagHandler: type[DescriptionTags]
    constants: _ModConstants


class _TableStore(Protocol):
    def add(self, name: str, *rows: Mapping[str, object]) -> Sequence[DatRecord]: ...


class _TablesFactory(Protocol):
    def __call__(self, specification: Specification) -> _TableStore: ...


def _translations(**entries: str) -> TranslationFile:
    file = TranslationFile()
    source = "".join(f'description\n 1 {name}\n 1\n # "{line}"\n' for name, line in entries.items())
    file.read(source.encode("utf-16"))
    return file


def _mod_parser(module: _ParserModule) -> WikiParser:
    return object.__new__(module.BaseParser)


def _set_tc(parser: WikiParser, translations: dict[str, TranslationFile]) -> None:
    parser.__dict__["tc"] = translations


@pytest.mark.parametrize("module", [poe1, poe2])
@pytest.mark.shared_native("poe1.BaseParser.get_stats", "poe2.BaseParser.get_stats")
@pytest.mark.usefixtures("compare_builders")
def test_translation_requires_one_unambiguous_amount_per_stat(module: _ParserModule) -> None:
    parser = _mod_parser(module)
    parser.lang = "English"
    _set_tc(parser, {"example.csd": _translations(x="Bonus {0}", y="Extra {0}")})
    for stats, amounts in (
        (["x"], [1, 2]),
        (["x", "y"], [1]),
        (["x", "x"], [1, 2]),
        (["x"], [True]),
        (["x"], [(False, 1)]),
        ([""], [7]),
    ):
        with pytest.raises(InvalidStatError):
            _ = parser.get_stats(iter(stats), iter(amounts), translation_file="example.csd")
    mod = {"Id": "Explicit"}
    with pytest.raises(InvalidStatError):
        _ = parser.get_stats(["x"], mod=mod, translation_file="example.csd")
    with pytest.raises(InvalidStatError):
        _ = parser.get_stats(values=[1], mod=mod, translation_file="example.csd")
    assert parser.get_stats(
        iter(["y", "x", "y"]), iter([2, 1, 2]), translation_file="example.csd"
    ) == ["Extra 2", "Bonus 1"]


@pytest.mark.parametrize(
    ("module", "domain", "wording"),
    [
        (poe1, "EXPEDITION_RELIC", "expedition_relic"),
        (poe2, "EXPEDITION_RELIC", "expedition_relic_special"),
        (poe1, "WATCHSTONE", "atlas"),
        (poe1, "HARVEST_TREE", "harvest"),
        (poe1, "LEGION_MONOLITH", "legion"),
    ],
)
@pytest.mark.shared_native("poe1.BaseParser.get_stats", "poe2.BaseParser.get_stats")
@pytest.mark.usefixtures("compare_builders")
def test_mod_uses_its_own_stat_wording(module: _ParserModule, domain: str, wording: str) -> None:
    parser = _mod_parser(module)
    parser.lang = "English"
    _set_tc(parser, {f"{wording}_stat_descriptions.csd": _translations(x="Bonus {0}")})
    mod: dict[str, object] = {
        "Id": "Test",
        "Domain": module.constants.ModDomain[domain],
        "GrantedEffectsPerLevelKeys": [],
    }
    assert parser.get_stats(["x"], [5], mod) == ["Bonus 5"]


@pytest.mark.parametrize("module", [poe1, poe2])
@pytest.mark.shared_native("poe1.BaseParser.get_stats", "poe2.BaseParser.get_stats")
@pytest.mark.usefixtures("compare_builders")
def test_coloured_stats_keep_numbers_without_turning_into_wiki_templates(
    module: _ParserModule,
) -> None:
    parser = _mod_parser(module)
    parser.lang = "English"
    _set_tc(
        parser,
        {
            "example.csd": _translations(
                x="<enchanted>{{{0}% increased Pack size}}",
                y="<goldname>{{Bonus {0:+d}}}",
                z="<nemesismod>{{No change}}",
            )
        },
    )
    assert parser.get_stats(["x", "y", "z"], [(5, 10), 3, 1], translation_file="example.csd") == [
        "(5-10)% increased Pack size",
        "Bonus +3",
        "No change",
    ]


@pytest.mark.parametrize("module", [poe1, poe2])
@pytest.mark.shared_native("poe1.BaseParser.get_stats", "poe2.BaseParser.get_stats")
@pytest.mark.usefixtures("compare_builders")
def test_monster_comparison_keeps_default_order_and_extra_hidden_lines(
    module: _ParserModule,
) -> None:
    parser = _mod_parser(module)
    parser.lang = "English"
    _set_tc(
        parser,
        {
            "stat_descriptions.csd": _translations(x="Original {0}", y="Equal {0}", z="Extra {0}"),
            "mods.csd": _translations(x="Different {0}", y="Equal {0}"),
        },
    )
    mod: dict[str, object] = {
        "Id": "Test",
        "Domain": module.constants.ModDomain.MONSTER,
        "GrantedEffectsPerLevelKeys": [],
    }

    assert parser.get_stats(["x", "y", "z"], [(1, 1), 2, 3], mod, "mods.csd") == [
        '<span class="tooltip" title="Original 1">Different 1</span>',
        "Equal 2 (Hidden)",
        "Extra 3 (Hidden)",
    ]
    assert parser.get_stats(["x"], [(1, 2)], translation_file="mods.csd") == ["Different (1-2)"]


@pytest.mark.parametrize("module", [poe1, poe2])
@pytest.mark.shared_native("poe1.BaseParser.get_stats", "poe2.BaseParser.get_stats")
@pytest.mark.usefixtures("compare_builders")
def test_monster_comparison_keeps_multiple_game_only_lines_in_order(
    module: _ParserModule,
) -> None:
    parser = _mod_parser(module)
    parser.lang = "English"
    _set_tc(
        parser,
        {
            "stat_descriptions.csd": _translations(x="Original {0}"),
            "mods.csd": _translations(x="Different {0}", b="Extra B {0}", a="Extra A {0}"),
        },
    )
    mod: dict[str, object] = {
        "Id": "Test",
        "Domain": module.constants.ModDomain.MONSTER,
        "GrantedEffectsPerLevelKeys": [],
    }
    assert parser.get_stats(["x", "b", "a"], [(1, 1), 2, 3], mod, "mods.csd") == [
        '<span class="tooltip" title="Original 1">Different 1</span>',
        "Extra B 2",
        "Extra A 3",
    ]


@pytest.mark.parametrize(
    ("game", "column", "orb", "spectrum", "corrupted"),
    [
        (poe1, "WordlistsKey", "{{iil|Orb}}", "[[Grand Spectrum]]", "Changed"),
        (poe2, "Wordlist", "{{il|html=|Orb}}", "{{il|html=|Grand Spectrum}}", "[[Changed]]"),
    ],
)
@pytest.mark.shared_native
def test_description_tags_use_each_games_item_links(
    native: Native | None,
    game: _TagModule,
    column: str,
    orb: str,
    spectrum: str,
    corrupted: str,
) -> None:
    def ignore_column(column: str) -> None:
        del column

    def indexed(key: str, values: object) -> SimpleNamespace:
        return SimpleNamespace(ensure_index=ignore_column, index={key: values})

    unique = [{column: game.constants.WORDLISTS.UNIQUE_ITEM}]
    reader: dict[str, object] = {
        "Words.dat64": indexed("Text", {"Grand Spectrum": unique, "Twin": unique}),
        "BaseItemTypes.dat64": indexed(
            "Name", {"Orb": [1], "Grand Spectrum": [], "Twin": [1], "Changed": []}
        ),
        "ItemClassCategories.dat64": [],
    }
    if game is poe1:
        harvest = HarvestTagHandler(cast("RelationalReader", cast("object", reader)))
        assert (
            harvest.render("<white>{Orb} <whiteitem>{Orb}")
            == "{{c|white|Orb}} {{c|white|{{iil|Orb}}}}"
        )
    handler = game.TagHandler(cast("RelationalReader", cast("object", reader)))
    tags = handler.tag_handlers
    text = parse_description_tags(
        "<size:30>{<currencyitem>{3x Orb}} <uniqueitem>{Grand Spectrum} <uniqueitem>{Twin} <corrupted>{Changed}"
    )
    expected = (
        f"{{{{c|currency|3x {orb}}}}} {{{{c|unique|{spectrum}}}}} "
        f"{{{{c|unique|[[Twin]]}}}} {{{{c|corrupted|{corrupted}}}}}"
    )
    assert text.handle_tags(tags) == expected
    if native is not None:
        from tests.unit.wiki._builders import _copy

        assert (
            native(
                "client.tags",
                1 if game is poe1 else 2,
                _copy(reader, {}),
                "<size:30>{<currencyitem>{3x Orb}} <uniqueitem>{Grand Spectrum} <uniqueitem>{Twin} <corrupted>{Changed}",
                False,
            )
            == expected
        )
        if game is poe1:
            assert (
                native("client.tags", 1, _copy(reader, {}), "<white>{Orb} <whiteitem>{Orb}", True)
                == "{{c|white|Orb}} {{c|white|{{iil|Orb}}}}"
            )


@pytest.mark.shared_native
def test_harvest_tags_are_bound_and_regular_tags_still_work(
    native: Native | None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    class _EmptyTable:
        @staticmethod
        def ensure_index(column: str) -> None:
            del column

    table = _EmptyTable()

    def get_table(reader: RelationalReader, name: str) -> object:
        del reader, name
        return table

    monkeypatch.setattr(RelationalReader, "__getitem__", get_table)
    tags = HarvestTagHandler(RelationalReader(path_or_file_system=str(tmp_path)))
    text = parse_description_tags("<size:30>{<craftingfire>{Fire}}")
    assert text.handle_tags(tags.tag_handlers) == "{{c|craftingfire|Fire}}"
    if native is not None:
        assert (
            native("client.tags", 1, {}, "<size:30>{<craftingfire>{Fire}}", True)
            == "{{c|craftingfire|Fire}}"
        )


@pytest.mark.shared_native("MasteryParser.export")
@pytest.mark.usefixtures("compare_builders")
def test_mastery_id_filter_runs_before_loading_related_tables() -> None:
    parser = object.__new__(MasteryParser)
    assert parser.export(BuilderOptions(game=1, re_id="^Other"), [_row({"Id": "Test"})]) == []


@pytest.mark.shared_native("MasteryParser.export")
@pytest.mark.usefixtures("compare_builders")
def test_mastery_effects_only_render_linked_slots(monkeypatch: pytest.MonkeyPatch) -> None:
    class Group(Mapping[str, object]):
        _values: dict[str, object]

        def __init__(self, **values: object) -> None:
            self._values = values

        @override
        def __hash__(self) -> int:
            return object.__hash__(self)

        @override
        def __getitem__(self, key: str) -> object:
            return self._values[key]

        @override
        def __iter__(self) -> Iterator[str]:
            return iter(self._values)

        @override
        def __len__(self) -> int:
            return len(self._values)

    effect: dict[str, object] = {
        "Id": "First",
        "Stats": [{"Id": "x"}],
        "Stat1Value": 7,
        "Stat2Value": 0,
        "Stat3Value": 0,
    }
    mastery = Group(Id="Test", Art={"InactiveIcon": "Icon.dds"}, MasteryEffects=[effect])
    broken = Group(
        Id="Broken",
        Art={"InactiveIcon": "Icon.dds"},
        MasteryEffects=[effect, effect | {"Stats": [None, {"Id": "x"}]}],
    )
    parser = object.__new__(MasteryParser)
    parser.lang = "English"
    rows: dict[object, list[dict[str, object]]] = {
        mastery: [{"Name": "Test"}],
        broken: [{"Name": "Broken"}],
    }

    def index_for(*args: object) -> dict[object, list[dict[str, object]]]:
        del args
        return rows

    monkeypatch.setattr(parser, "_index_for", index_for)
    translations: dict[str, TranslationFile] = {
        "passive_skill_stat_descriptions.csd": _translations(x="Bonus {0}")
    }
    _set_tc(parser, translations)

    result = parser.export(BuilderOptions(game=1), _rows([broken, mastery]))
    assert [key for key, _ in result.skipped] == ["Broken"]
    [page] = result
    assert "effect1_stat1_value" in page.text
    assert "Bonus 7" in page.text
    assert "effect1_stat2" not in page.text


@pytest.mark.shared_native("PassiveSkillParser._write_stats")
@pytest.mark.usefixtures("compare_builders")
def test_passive_buffs_follow_zero_stats_and_restart_in_ruthless() -> None:
    parser = object.__new__(PassiveSkillParser)
    parser.lang = "English"
    translations: dict[str, TranslationFile] = {
        "passive_skill_stat_descriptions.csd": _translations(x="Bonus {0}"),
        "passive_skill_aura_stat_descriptions.csd": _translations(y="[[Nearby|close]] {0}"),
    }
    _set_tc(parser, translations)
    buff: dict[str, object] = {
        "BuffDefinitionsKey": {"Binary_StatsKeys": [{"Id": "y"}]},
        "AuraRadius": 25,
    }
    passive: dict[str, object] = {
        "Id": "Test",
        "Stats": [{"Id": "x"}],
        "Stat1Value": 0,
        "PassiveSkillBuffs": [buff],
        "StatsHardmode": [],
        "BuffsHardmode": [buff],
    }
    fields: dict[str, object] = {}
    write_stats = cast(
        "Callable[[Row, dict[str, object]], None]",
        _attr(parser, "_write_stats"),
    )
    write_stats(_row(passive), fields)
    assert fields["stat1_value"] == 0
    assert fields["stat2_id"] == fields["ruthless_stat1_id"] == "y"
    assert fields["stat2_value"] == fields["ruthless_stat1_value"] == 1
    assert fields["ruthless_stat_text"] == "{{Radius|close|2.5m}} 1"


@pytest.mark.shared_native("Poe2PassiveSkillParser.export")
@pytest.mark.usefixtures("compare_builders")
def test_passive_stat_slots_reject_bad_rows_without_losing_valid_passives(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    parser = object.__new__(Poe2PassiveSkillParser)
    parser.lang = "English"
    parser.specification = load_for_poe2_patch()

    def no_connections(*_: object) -> None:
        pass

    monkeypatch.setattr(parser, "_connections", no_connections)
    _set_tc(
        parser,
        {
            "passive_skill_stat_descriptions.csd": _translations(x="First {0}", y="Second {0}"),
            "passive_skill_aura_stat_descriptions.csd": _translations(z="Aura {0}"),
        },
    )
    buff = {"BuffDefinition": {"Id": "aura", "Stats": [{"Id": "z"}]}}
    row: dict[str, object] = {
        "Name": "Test",
        "Stats": [{"Id": "x"}, {"Id": "y"}],
        "Stat1Value": 0,
        "Stat2Value": -7,
        "Icon_DDSFile": "Art/Test.dds",
    }
    rows: list[dict[str, object]] = [
        row | {"Id": "Missing", "Stat1Value": None},
        row | {"Id": "Boolean", "Stat1Value": True},
        row | {"Id": "Range", "Stat1Value": (3, 5)},
        row | {"Id": "Unlinked", "Stats": [None, {"Id": "y"}]},
        row | {"Id": "MissingBuff", "PassiveSkillBuffs": [None]},
        row | {"Id": "Short", "PassiveSkillBuffs": [buff | {"Buff_StatValues": []}]},
        row | {"Id": "Shifted", "PassiveSkillBuffs": [buff | {"Buff_StatValues": [None, 42]}]},
        row | {"Id": "Valid", "PassiveSkillBuffs": [buff | {"Buff_StatValues": [11]}]},
    ]
    result = parser.export(BuilderOptions(game=2), _rows(rows))
    assert [key for key, _ in result.skipped] == [row["Id"] for row in rows[:-1]]
    [page] = result
    assert not page.hold
    assert "Second -7<br>Aura 11" in page.text
    assert "First" not in page.text


@pytest.mark.shared_native("AlternatePassiveSkillParser.export")
@pytest.mark.usefixtures("compare_builders")
def test_alternate_passive_requires_both_integer_bounds() -> None:
    parser = object.__new__(AlternatePassiveSkillParser)
    parser.lang = "English"
    _set_tc(parser, {"passive_skill_stat_descriptions.csd": _translations(x="Bonus {0}")})
    row: dict[str, object] = {
        "Name": "Test",
        "StatsKeys": [{"Id": "x"}],
        "Stat1Min": 0,
        "Stat1Max": 7,
        "Icon_DDSFile": "Art/Test.dds",
    }
    rows: list[dict[str, object]] = [
        row | {"Id": "Missing", "Stat1Max": None},
        row | {"Id": "Boolean", "Stat1Min": False},
        row | {"Id": "Valid"},
    ]
    result = parser.export(BuilderOptions(game=2), _rows(rows))
    assert [key for key, _ in result.skipped] == ["Missing", "Boolean"]
    [page] = result
    assert not page.hold
    assert "Bonus (0-7)" in page.text


@pytest.mark.parametrize("module", [poe1, poe2])
@pytest.mark.shared_native("poe1.BaseParser.get_stats", "poe2.BaseParser.get_stats")
@pytest.mark.usefixtures("compare_builders")
def test_no_description_blocks_monster_fallback_but_not_unrelated_effects(
    module: _ParserModule,
) -> None:
    parser = _mod_parser(module)
    parser.lang = "English"
    parser.page_issues = []
    monster = _translations(x="Hidden {0}")
    monster.read("no_description x\n".encode("utf-16"))
    _set_tc(
        parser,
        {
            "stat_descriptions.csd": _translations(x="Fallback {0}", y="Shown {0}"),
            "mods.csd": monster,
        },
    )
    mod: dict[str, object] = {
        "Id": "Test",
        "Domain": module.constants.ModDomain.MONSTER,
        "GrantedEffectsPerLevelKeys": [],
    }
    assert parser.get_stats(["x", "y", "z"], [1, 2, 3], mod, "mods.csd") == ["Shown 2 (Hidden)"]
    assert parser.page_issues == ["Missing translation for z"]


@pytest.mark.shared_native
def test_unlinked_modifier_bounds_are_read_only_when_auditing_holes(
    native: Native | None, dat_tables: _TablesFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    (mod,) = dat_tables(load()).add("Mods.dat", {"Stat1Min": 5, "Stat1Max": 10})
    reads: list[str] = []
    read = type(mod).__getitem__

    def track(row: DatRecord, key: str) -> DatCell:
        reads.append(key)
        return read(row, key)

    monkeypatch.setattr(type(mod), "__getitem__", track)
    parser = object.__new__(poe1.BaseParser)
    assert parser.read_mod_stats(mod) == ([], [])
    assert "Stat1Min" not in reads
    assert "Stat1Max" not in reads
    assert next(mod_slots(mod)) == (1, "StatsKey1", None, (5, 10))
    if native is not None:
        assert native("client.mod_slots", "poe1", {"Stat1Min": 5, "Stat1Max": 10}, 1, True) == [
            [],
            [],
        ]


@pytest.mark.parametrize("build", ["poe1", "0.5.5.10", "1.0.0.1", "1.0.0.4.3"])
@pytest.mark.shared_native
def test_modifier_schema_and_export_agree_across_gaps_and_last_two_slots(
    native: Native | None, dat_tables: _TablesFactory, build: str
) -> None:
    schema = load() if build == "poe1" else load_for_poe2_patch(build)
    key = "StatsKey" if schema.sequel == 1 else "Stat"
    values: dict[str, object] = {
        key + "7": "cold",
        key + "8": "fire",
        "Stat7Min": -4,
        "Stat7Max": 0,
        "Stat8Min": 0,
        "Stat8Max": 9,
    }
    [row] = dat_tables(schema).add("Mods.dat", values)
    assert row["StatsKeys"] == [None] * 6 + ["cold", "fire"]
    assert row["Stats"] == [[None, None, None]] * 6 + [["cold", -4, 0], ["fire", 0, 9]]
    assert row["Stats"] == [[stat, *bounds] for _, _, stat, bounds in mod_slots(row)]
    assert isinstance(row.parent, Table)
    matches = IndexResult(row.parent, "Id")
    assert not list(mod_slots(matches))
    matches.append(row)
    assert list(mod_slots(matches, linked_only=True)) == [
        (7, key + "7", "cold", (-4, 0)),
        (8, key + "8", "fire", (0, 9)),
    ]
    matches.append(row)
    assert not list(mod_slots(matches))
    if native is not None:
        for size in (0, 1, 2):
            assert native("client.mod_slots", build, values, size, False) == (
                [row["StatsKeys"], row["Stats"]] if size == 1 else [[], []]
            )
        assert native("client.mod_slots", build, values, 1, True) == [
            [[7, key + "7", "cold", [-4, 0]], [8, key + "8", "fire", [0, 9]]],
            ["Stat7Min", "Stat7Max", "Stat8Min", "Stat8Max"],
        ]
