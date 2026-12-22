"""PoE 1 stat rendering, description tags and wikitext."""

from collections import OrderedDict
from collections.abc import Iterator, Mapping, Sequence
from typing import TYPE_CHECKING, Protocol, TypedDict, Unpack, cast, override

import pytest

from pypoe.export.options import BuilderOptions
from pypoe.game.formats.translations import TranslationResult
from pypoe.game.schemas import load
from pypoe.game.text import parse_description_tags
from pypoe.wiki.game_id import game_id
from pypoe.wiki.poe1 import incursion, inter_wiki, parser
from pypoe.wiki.poe1.incursion import IncursionRoomParser
from pypoe.wiki.poe1.mods import ModParser
from pypoe.wiki.poe1.skills import SkillParser
from pypoe.wiki.wikitext import find_template
lazy from tests._native import Native

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable
    from pathlib import Path

    from pypoe.game.formats.dat import DatRecord, Table
    from pypoe.game.formats.translations import StatInput
    from pypoe.game.schemas.fields import Specification
    from pypoe.wiki.selection import Row


class _TestTables(Protocol):
    def add(self, name: str, *rows: Mapping[str, object]) -> Table: ...


class _Row(Mapping[str, object]):
    _values: dict[str, object]

    def __init__(self, **values: object) -> None:
        self._values = values

    @override
    def __getitem__(self, key: str) -> object:
        return self._values.get(key)

    @override
    def __iter__(self) -> Iterator[str]:
        return iter(self._values)

    @override
    def __len__(self) -> int:
        return len(self._values)

    @override
    def __hash__(self) -> int:
        return id(self)


@pytest.mark.shared_native
def test_lookup_does_not_materialize_unrelated_index_entries(native: Native | None) -> None:
    class LazyIndex(Mapping[str, object]):
        @override
        def __getitem__(self, key: str) -> object:
            if key == "match":
                return [{"Id": key}]
            raise KeyError(key)

        @override
        def __iter__(self) -> Iterator[str]:
            raise AssertionError("Scanned the index")

        @override
        def __len__(self) -> int:
            return 1

    assert parser.index_rows(LazyIndex(), "match") == [{"Id": "match"}]
    assert parser.index_rows(LazyIndex(), "absent") == []
    if native is not None:
        assert native("client.lookup", {"match": [{"Id": "match"}]}, ["match", "absent"]) == [
            [[{"Id": "match"}], []],
            ["match", "absent"],
        ]


def _record(tables: _TestTables, name: str, **fields: object) -> DatRecord:
    return tables.add(name, fields)[0]


class _StatsOptions(TypedDict, total=False):
    retained_private: frozenset[str] | None
    standalone: bool


class _TranslationsLike(Protocol):
    def get_translation(
        self,
        *,
        tags: Sequence[str],
        values: Mapping[str, StatInput] | list[StatInput],
        lang: str | None,
    ) -> TranslationResult: ...


class _TestSkillParser(SkillParser):
    def write_quality(
        self, infobox: dict[str, object], gra_eff: DatRecord, tf: _TranslationsLike
    ) -> None:
        self._write_quality(infobox, gra_eff, tf)


class _TestBaseParser(parser.BaseParser):
    @override
    def get_stats(
        self,
        stats: Iterable[str] | None = None,
        values: Iterable[int | tuple[int, int]] | None = None,
        mod: Row | Mapping[str, object] | None = None,
        translation_file: str | None = None,
        **options: Unpack[_StatsOptions],
    ) -> list[str]:
        return self._get_stats(stats, values, mod, translation_file, **options)


@pytest.mark.shared_native("IncursionRoomParser.export")
@pytest.mark.usefixtures("compare_builders")
def test_incursion_template_keeps_ordered_titles_and_one_renderer(
    dat_tables: Callable[[Specification], _TestTables],
) -> None:
    tables = dat_tables(load())
    room = _record(
        tables,
        "IncursionRooms.dat64",
        Id="QueensChambersII",
        Name="Queen's Chambers",
        Description=None,
        FlavourText=None,
        Tier=2,
        RoomUpgrade_IncursionRoomsKey=None,
        UIIcon=None,
        MinLevel=0,
        IncursionArchitectKey=None,
    )
    source = object.__new__(IncursionRoomParser)
    [page] = source.export(BuilderOptions(store_images=False, format="template"), [room])
    assert page.out_file == "incursion_room_Queen's Chambers (tier 2).txt"
    assert list(page.titles) == [
        "Queen's Chambers (tier 2)",
        "Queen's Chambers (incursion room)",
    ]
    assert page.identity == ("incursion", "QueensChambersII")
    assert "QueensChambersII" in page.text


@pytest.mark.shared_native("IncursionRoomParser.export")
@pytest.mark.usefixtures("compare_builders")
def test_non_english_incursion_export_uses_localized_name_without_english_labels(
    monkeypatch: pytest.MonkeyPatch,
    dat_tables: Callable[[Specification], _TestTables],
) -> None:
    def french() -> str:
        return "French"

    monkeypatch.setattr(incursion, "get_language", french)
    tables = dat_tables(load())
    room = _record(
        tables,
        "IncursionRooms.dat64",
        Id="QueensChambersII",
        Name="Chambre de la Reine",
        Description=None,
        FlavourText=None,
        Tier=2,
        RoomUpgrade_IncursionRoomsKey=None,
        UIIcon=None,
        MinLevel=0,
        IncursionArchitectKey=None,
    )
    source = object.__new__(IncursionRoomParser)
    [page] = source.export(BuilderOptions(store_images=False, format="template"), [room])
    assert list(page.titles) == [
        "Chambre de la Reine",
        "Chambre de la Reine (incursion room)",
    ]


@pytest.mark.shared_native("_TestSkillParser.write_quality")
@pytest.mark.usefixtures("compare_builders")
def test_poe1_quality_combines_rows_and_rejects_malformed_stats(
    monkeypatch: pytest.MonkeyPatch,
    dat_tables: Callable[[Specification], _TestTables],
) -> None:
    class Translations:
        @staticmethod
        def get_translation(
            *,
            tags: Sequence[str],
            values: Mapping[str, StatInput] | list[StatInput],
            lang: str | None,
        ) -> TranslationResult:
            del tags, values, lang
            return TranslationResult(source_ids=[], source_values={}, matches=[], missing=[])

    source = object.__new__(_TestSkillParser)
    source.lang = "English"
    tables = dat_tables(load())
    effect = _record(tables, "GrantedEffects.dat64", Id="Skill")
    rows = [
        _Row(StatsKeys=[_Row(Id="a"), _Row(Id="b")], StatsValuesPermille=[500, -2000]),
        _Row(StatsKeys=[_Row(Id="c")], StatsValuesPermille=[400]),
    ]

    def index_for(_table: str, _column: str) -> dict[object, list[_Row]]:
        return {effect: rows}

    monkeypatch.setattr(source, "_index_for", index_for)
    fields: dict[str, object] = {}
    source.write_quality(fields, effect, Translations())
    assert fields == {
        "quality_type1_stat1_id": "a",
        "quality_type1_stat1_value": 500,
        "quality_type1_stat2_id": "b",
        "quality_type1_stat2_value": -2000,
        "quality_type1_stat3_id": "c",
        "quality_type1_stat3_value": 400,
        "quality_type1_breakpoints": "2.0,2.5",
    }

    rows = [_Row(StatsKeys=[_Row(Id="a")], StatsValuesPermille=[])]
    with pytest.raises(ValueError, match="length mismatch"):
        source.write_quality({}, effect, Translations())

    rows = [
        _Row(StatsKeys=[_Row(Id="a")], StatsValuesPermille=[1000]),
        _Row(StatsKeys=[_Row(Id="a")], StatsValuesPermille=[-1000]),
    ]
    with pytest.raises(ValueError, match="conflicting quality Stats"):
        source.write_quality({}, effect, Translations())


@pytest.mark.shared_native("ModParser.export")
@pytest.mark.usefixtures("compare_builders")
def test_mod_export_only_looks_up_known_prices_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    parser = object.__new__(ModParser)
    lookups: list[tuple[str, str]] = []

    def item_index(table: str, column: str) -> dict[str, dict[str, str]]:
        lookups.append((table, column))
        return {"Metadata/Items/Currency/CurrencyRerollMagicShard": {"Name": "Localized shard"}}

    monkeypatch.setattr(parser, "_index_for", item_index)

    def get_stats(*_args: object, **_kwargs: object) -> list[str]:
        return []

    monkeypatch.setattr(parser, "_get_stats", get_stats)
    mod: dict[str, object] = {
        "Id": "Test",
        "BuffTemplate": None,
        "GrantedEffectsPerLevelKeys": [],
        "SpawnWeight_TagsKeys": [{"Id": "ring"}],
        "SpawnWeight_Values": [0],
        "GenerationWeight_TagsKeys": [],
        "GenerationWeight_Values": [],
        "ModTypeKey": None,
    }
    args = BuilderOptions()
    assert (
        "sell_price1_name"
        not in parser.export(args, [cast("DatRecord", cast("object", mod))])[0].text
    )
    assert not lookups

    mod["ModTypeKey"] = {"Name": "Strength", "ModSellPriceTypesKeys": [{"Id": "Medium"}]}
    pages = parser.export(
        args, [cast("DatRecord", cast("object", mod)), cast("DatRecord", cast("object", mod))]
    )
    assert lookups == [("BaseItemTypes.dat64", "Id")]
    for page in pages:
        fields = find_template(page.text, "Mod")["kwargs"]
        assert fields["sell_price1_name"] == "Localized shard"
        assert fields["sell_price1_amount"] == "3"
        assert fields["spawn_weight1_tag"] == "ring"
        assert fields["spawn_weight1_value"] == "0"


@pytest.mark.shared_native("ModParser.export")
@pytest.mark.usefixtures("compare_builders")
def test_poe1_mod_export_holds_multiple_granted_buffs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    parser = object.__new__(ModParser)

    def get_stats(*_args: object, **_kwargs: object) -> list[str]:
        return []

    monkeypatch.setattr(parser, "_get_stats", get_stats)
    buff: dict[str, object] = {
        "BuffDefinitionsKey": {"Id": "BuffA"},
        "StatsKey": [],
        "AuraRadius": 10,
    }
    mod: dict[str, object] = {
        "Id": "Test",
        "BuffTemplate": buff,
        "BuffTemplate2": [buff],
        "GrantedEffectsPerLevelKeys": [],
        "SpawnWeight_TagsKeys": [],
        "SpawnWeight_Values": [],
        "GenerationWeight_TagsKeys": [],
        "GenerationWeight_Values": [],
        "ModTypeKey": None,
        "Domain": None,
        "GenerationType": None,
        "GameMode": None,
    }
    [page] = parser.export(BuilderOptions(game=1), [cast("DatRecord", cast("object", mod))])
    assert "Multiple granted buffs" in page.hold
    fields = find_template(page.text, "Mod")["kwargs"]
    assert fields["granted_buff_id"] == "BuffA"


@pytest.fixture(scope="module")
def parserobj(poe1_data: Path) -> _TestBaseParser:
    args = BuilderOptions(game=1, data_dir=str(poe1_data), store_images=False)
    return _TestBaseParser(base_path=poe1_data, parsed_args=args)


# Mod ID, expected results
mdata: tuple[tuple[str, list[str]], ...] = (
    (
        "Strength1",
        [
            "+(8-12) to [[Strength]]",
        ],
    ),
    (
        "MonsterCriticals1",
        [
            "300% increased Global [[Critical Strike Chance]] (Hidden)",
            "+65% to Global [[Critical Strike Multiplier]] (Hidden)",
        ],
    ),
)

# List of strings that are prone to breaking and difficult
iwdata: tuple[tuple[str, str], ...] = (
    # Purity of Fire vs Fire Skill, capital vs lower case spelling.
    # The word "level" is not a wiki term, so it stays plain.
    (
        "Grants level 15 Purity of Fire Skill",
        "Grants level 15 [[Purity of Fire]] [[Skill]]",
    ),
    # Families span passes. Specific phrases and irregular forms must win.
    (
        "Commandment of the Grave and Word of the Tempest",
        "[[Commandment of the Grave]] and [[Word of the Tempest]]",
    ),
    (
        "Chaos Skill, Cold Skills, Triggered Gem",
        (
            "[[Chaos (gem tag)|Chaos Skill]], [[Cold (gem tag)|Cold Skills]], "
            "[[Trigger (gem tag)|Triggered Gem]]"
        ),
    ),
    (
        "Cartography Scarab, Delirium Scarabs, Horned Scarabs",
        (
            "[[Cartography Scarab (disambiguation)|Cartography Scarab]], "
            "[[Delirium Scarab (disambiguation)|Delirium Scarabs]], [[Horned Scarab|Horned Scarabs]]"
        ),
    ),
    (
        "Endurance, Frenzy and Power Charges",
        "[[Charge|Endurance, Frenzy and Power Charges]]",
    ),
    ("[[Axe]], Staves and Swords", "[[Axe]], [[Staff|Staves]] and [[Sword|Swords]]"),
    # Good for testing the nesting issue
    (
        "1 to Maximum Frenzy Charges",
        "1 to Maximum [[Frenzy Charge|Frenzy Charges]]",
    ),
    (
        "(11 to 28)% increased Armour and Energy Shield",
        "(11 to 28)% increased [[Armour]] and [[Energy Shield]]",
    ),
    # Skill vs Kill
    (
        "10% reduced Mana Cost of Skills if you've been Hit Recently",
        "10% reduced [[Mana]] Cost of [[Skill|Skills]] if you've been [[Hit]] [[Recently]]",
    ),
    # Support gem in string match
    (
        "Socketed Gems are supported by level 6 Stun",
        "[[Item socket|Socketed]] Gems are supported by [[Stun Support|level 6 Stun]]",
    ),
    (
        "Socketed Gems are Supported by level 10 Faster Casting",
        (
            "[[Item socket|Socketed]] Gems are Supported by "
            "[[Faster Casting Support|level 10 Faster Casting]]"
        ),
    ),
    # Stun Duration and an already-named Support must not be stolen by the
    # support-grant phrase.
    (
        "Socketed Gems are supported by level 6 Stun Duration",
        "[[Item socket|Socketed]] Gems are supported by level 6 [[Stun Duration]]",
    ),
    (
        "Socketed Gems are supported by level 6 Stun Support",
        "[[Item socket|Socketed]] Gems are supported by level 6 [[Stun Support]]",
    ),
    (
        "Socketed Gems are Supported by level 10 Faster Casting Support",
        "[[Item socket|Socketed]] Gems are Supported by level 10 [[Faster Casting Support]]",
    ),
    ("Atlas Passives", "Atlas [[Passive Skill|Passives]]"),
    ("60% reduced Effect of Freeze on you", "60% reduced Effect of [[Freeze]] on you"),
    ("[[Life|Maximum Life]] and Mana", "[[Life|Maximum Life]] and [[Mana]]"),
)

# Input string, template name, other text, template args, template kwargs
ftdata: tuple[tuple[str, str, list[str], list[object], OrderedDict[str, str]], ...] = (
    # Intended behaviour
    (
        """other{{Test|param=5}}text""",
        "Test",
        ["other", "text"],
        [],
        OrderedDict((("param", "5"),)),
    ),
    (
        """other{{Test}}text""",
        "Test",
        ["other", "text"],
        [],
        OrderedDict(()),
    ),
    # Shouldn't be matched
    (
        """other{{Test match|param=5}}text""",
        "Test",
        ["other{{Test match|param=5}}text"],
        [],
        OrderedDict(()),
    ),
    (
        """other{{Test match}}text""",
        "Test",
        ["other{{Test match}}text"],
        [],
        OrderedDict(()),
    ),
    # Real life test
    (
        """{{Upcoming content|version=3.0.0}}

{{Item
|rarity                           = Normal
|name                             = Captured Soul of Glace
|drop_level                       = 1
|description                      = {{c|corrupted|Cannot be traded or modified}}
|metadata_id                      = Metadata/Items/PantheonSouls/PantheonSoulBrineKingUpgrade1
|release_version                  = 3.0.0
}}

'''{{PAGENAME}}''' can be given to [[Sin]] to upgrade the [[The Pantheon|Soul of the Brine King]] Pantheon Power.

==Acquisition==
This item can be obtained by using a {{il|Divine Vessel}} with a {{il|Beach Map}} and then killing [[Glace]]; The captured soul will be in whichever map device was used to open the map.""",
        "Item",
        [
            """{{Upcoming content|version=3.0.0}}

""",
            """

'''{{PAGENAME}}''' can be given to [[Sin]] to upgrade the [[The Pantheon|Soul of the Brine King]] Pantheon Power.

==Acquisition==
This item can be obtained by using a {{il|Divine Vessel}} with a {{il|Beach Map}} and then killing [[Glace]]; The captured soul will be in whichever map device was used to open the map.""",
        ],
        [],
        OrderedDict(
            (
                ("rarity", "Normal"),
                ("name", "Captured Soul of Glace"),
                ("drop_level", "1"),
                ("description", "{{c|corrupted|Cannot be traded or modified}}"),
                ("metadata_id", "Metadata/Items/PantheonSouls/PantheonSoulBrineKingUpgrade1"),
                ("release_version", "3.0.0"),
            )
        ),
    ),
)


@pytest.mark.parametrize(("mod_id", "result"), mdata)
@pytest.mark.shared_native
def test_get_stats(
    native: Native | None, parserobj: _TestBaseParser, mod_id: str, result: list[str]
) -> None:
    mod = parserobj.rr["Mods.dat64"].index["Id"][mod_id]
    assert parserobj.get_stats(mod=mod) == result
    if native is not None:
        assert native("client.mod", 1, str(parserobj.data_context.base_path), mod_id) == result


@pytest.mark.shared_native
def test_divination_card_tags(native: Native | None, parserobj: _TestBaseParser) -> None:
    rr = parserobj.rr
    handler = parser.TagHandler(rr)
    texts = [
        parser.row_text(row, "Description")
        for row in rr["CurrencyItems.dat64"]
        if game_id(parser.row_field(parser.row_field(row, "BaseItemTypesKey"), "ItemClassesKey"))
        == "DivinationCard"
    ]
    assert texts
    for text in texts:
        assert parse_description_tags(text).handle_tags(handler.tag_handlers) is not None
    if native is not None:
        assert native("client.cards", 1, str(parserobj.data_context.base_path)) == [
            parse_description_tags(text).handle_tags(handler.tag_handlers) for text in texts
        ]


@pytest.mark.parametrize(("string", "result"), iwdata)
@pytest.mark.ported("links.goose")
def test_interwiki_linker(string: str, result: str) -> None:
    assert parser.make_inter_wiki_links(string) == result


@pytest.mark.shared_native
def test_link_rules_keep_priority_and_treat_plain_names_literally(native: Native | None) -> None:
    compile_rules = cast("Callable[..., Callable[[str], str]]", vars(inter_wiki)["_compile"])
    link = compile_rules((("Fire(?:ball)?", "Skill"), "Fireball", "A.B"))
    assert link("Fireball, A.B, AxB") == "[[Skill|Fireball]], [[A.B]], AxB"
    alternatives = compile_rules((("Fire|Cold", "Element"), ("Burn(?:|ing)", "Burn")))
    assert alternatives("Cold Burning") == "[[Element|Cold]] [[Burn|Burning]]"
    punctuation = compile_rules(("?Fire", r"\Cold", "+Life"))
    assert punctuation(r"x?Fire y\Cold z+Life") == r"x[[?Fire]] y[[\Cold]] z[[+Life]]"
    with pytest.raises(ValueError, match="non-capturing"):
        pytest.fail(str(compile_rules((("Fire(ball)", "Skill"),))))
    if native is not None:
        assert native(
            "links.rules", [["Fire(?:ball)?", "Skill"], "Fireball", "A.B"], "Fireball, A.B, AxB"
        ) == link("Fireball, A.B, AxB")
        assert native(
            "links.rules", [["Fire|Cold", "Element"], ["Burn(?:|ing)", "Burn"]], "Cold Burning"
        ) == alternatives("Cold Burning")
        assert native(
            "links.rules", ["?Fire", r"\Cold", "+Life"], r"x?Fire y\Cold z+Life"
        ) == punctuation(r"x?Fire y\Cold z+Life")
        assert "non-capturing" in native.reject(
            "links.rules", [["Fire(ball)", "Skill"]], "Fireball"
        )


@pytest.mark.shared_native
def test_cached_links_are_english_only(
    native: Native | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert parser.make_inter_wiki_links("Life") == "[[Life]]"

    def french() -> str:
        return "French"

    monkeypatch.setattr(parser, "get_language", french)
    assert parser.make_inter_wiki_links("Life") == "Life"
    if native is not None:
        assert native("links.languages", "Life", ["English", "French"]) == ["[[Life]]", "Life"]


@pytest.mark.parametrize(("string", "template", "texts", "args", "kwargs"), ftdata)
@pytest.mark.shared_native
def test_find_template(
    native: Native | None,
    string: str,
    template: str,
    texts: list[str],
    args: list[object],
    kwargs: OrderedDict[str, str],
) -> None:
    result = parser.find_template(string, template)
    assert result["texts"] == texts
    assert result["args"] == args
    assert result["kwargs"] == kwargs
    if native is not None:
        assert native("links.template", string, template) == [
            texts,
            args,
            list(map(list, kwargs.items())),
        ]
