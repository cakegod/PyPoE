"""PoE 1 stat rendering, description tags and wikitext."""

from __future__ import annotations

from collections import OrderedDict
from pathlib import Path

import pytest

from PyPoE.export.options import BuilderOptions
from PyPoE.game.text import parse_description_tags
from PyPoE.wiki.poe1 import incursion, parser
from PyPoE.wiki.poe1.incursion import IncursionRoomParser
from PyPoE.wiki.poe1.inter_wiki import _compile
from PyPoE.wiki.poe1.mods import ModParser
from PyPoE.wiki.poe1.skills import SkillParser
from PyPoE.wiki.wikitext import find_template


def test_incursion_template_keeps_ordered_titles_and_one_renderer() -> None:
    room: dict[str, object] = {
        "Id": "QueensChambersII",
        "Name": "Queen's Chambers",
        "Description": None,
        "FlavourText": None,
        "Tier": 2,
        "RoomUpgrade_IncursionRoomsKey": None,
        "UIIcon": None,
        "MinLevel": 0,
        "ModsKey": [],
        "IncursionArchitectKey": None,
    }
    source = object.__new__(IncursionRoomParser)
    [page] = source.export(BuilderOptions(store_images=False, format="template"), [room])
    assert page.out_file == "incursion_room_Queen's Chambers (tier 2).txt"
    assert list(page.titles) == [
        "Queen's Chambers (tier 2)",
        "Queen's Chambers (incursion room)",
    ]
    assert page.identity == ("incursion", "QueensChambersII")
    assert "QueensChambersII" in page.text


def test_non_english_incursion_export_uses_localized_name_without_english_labels(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(incursion, "get_language", lambda: "French")
    room: dict[str, object] = {
        "Id": "QueensChambersII",
        "Name": "Chambre de la Reine",
        "Description": None,
        "FlavourText": None,
        "Tier": 2,
        "RoomUpgrade_IncursionRoomsKey": None,
        "UIIcon": None,
        "MinLevel": 0,
        "ModsKey": [],
        "IncursionArchitectKey": None,
    }
    source = object.__new__(IncursionRoomParser)
    [page] = source.export(BuilderOptions(store_images=False, format="template"), [room])
    assert list(page.titles) == [
        "Chambre de la Reine",
        "Chambre de la Reine (incursion room)",
    ]


def test_poe1_quality_combines_rows_and_rejects_malformed_stats(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Row(dict[str, object]):
        __hash__ = object.__hash__

    class Translation:
        string_instances: list[object] = []

    class Translations:
        def get_translation(self, *, tags: object, values: object, lang: str) -> Translation:
            return Translation()

    source = object.__new__(SkillParser)
    source.lang = "English"
    effect = Row(Id="Skill")
    rows = [
        Row(StatsKeys=[Row(Id="a"), Row(Id="b")], StatsValuesPermille=[500, -2000]),
        Row(StatsKeys=[Row(Id="c")], StatsValuesPermille=[400]),
    ]
    monkeypatch.setattr(source, "_index_for", lambda *_: {effect: rows})
    fields: dict[str, object] = {}
    source._write_quality(fields, effect, Translations())
    assert fields == {
        "quality_type1_stat1_id": "a",
        "quality_type1_stat1_value": 500,
        "quality_type1_stat2_id": "b",
        "quality_type1_stat2_value": -2000,
        "quality_type1_stat3_id": "c",
        "quality_type1_stat3_value": 400,
        "quality_type1_breakpoints": "2.0,2.5",
    }

    rows = [Row(StatsKeys=[Row(Id="a")], StatsValuesPermille=[])]
    with pytest.raises(ValueError, match="length mismatch"):
        source._write_quality({}, effect, Translations())

    rows = [
        Row(StatsKeys=[Row(Id="a")], StatsValuesPermille=[1000]),
        Row(StatsKeys=[Row(Id="a")], StatsValuesPermille=[-1000]),
    ]
    with pytest.raises(ValueError, match="conflicting quality Stats"):
        source._write_quality({}, effect, Translations())


def test_mod_export_only_looks_up_known_prices_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    parser = object.__new__(ModParser)
    lookups: list[tuple[str, str]] = []

    def item_index(table: str, column: str) -> dict[str, dict[str, str]]:
        lookups.append((table, column))
        return {"Metadata/Items/Currency/CurrencyRerollMagicShard": {"Name": "Localized shard"}}

    monkeypatch.setattr(parser, "_index_for", item_index)
    monkeypatch.setattr(parser, "_get_stats", lambda *args: [])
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
    assert "sell_price1_name" not in parser.export(args, [mod])[0].text
    assert not lookups

    mod["ModTypeKey"] = {"Name": "Strength", "ModSellPriceTypesKeys": [{"Id": "Medium"}]}
    pages = parser.export(args, [mod, mod])
    assert lookups == [("BaseItemTypes.dat64", "Id")]
    for page in pages:
        fields = find_template(page.text, "Mod")["kwargs"]
        assert fields["sell_price1_name"] == "Localized shard"
        assert fields["sell_price1_amount"] == "3"
        assert fields["spawn_weight1_tag"] == "ring"
        assert fields["spawn_weight1_value"] == "0"


def test_poe1_mod_export_holds_multiple_granted_buffs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    parser = object.__new__(ModParser)
    monkeypatch.setattr(parser, "_get_stats", lambda *args, **kwargs: [])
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
    [page] = parser.export(BuilderOptions(game=1), [mod])
    assert "Multiple granted buffs" in page.hold
    fields = find_template(page.text, "Mod")["kwargs"]
    assert fields["granted_buff_id"] == "BuffA"


@pytest.fixture(scope="module")
def parserobj(poe1_data: Path) -> parser.BaseParser:
    args = BuilderOptions(game=1, data_dir=str(poe1_data), store_images=False)
    return parser.BaseParser(base_path=poe1_data, parsed_args=args)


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
def test_get_stats(parserobj: parser.BaseParser, mod_id: str, result: list[str]) -> None:
    mod = parserobj.rr["Mods.dat64"].index["Id"][mod_id]
    assert parserobj._get_stats(mod=mod) == result


def test_divination_card_tags(parserobj: parser.BaseParser) -> None:
    rr = parserobj.rr
    handler = parser.TagHandler(rr)
    texts = [
        row["Description"]
        for row in rr["CurrencyItems.dat64"]
        if row["BaseItemTypesKey"]["ItemClassesKey"]["Id"] == "DivinationCard"
    ]
    assert texts
    for text in texts:
        parse_description_tags(text).handle_tags(handler.tag_handlers)


@pytest.mark.parametrize(("string", "result"), iwdata)
def test_interwiki_linker(string: str, result: str) -> None:
    assert parser.make_inter_wiki_links(string) == result


def test_link_rules_keep_priority_and_treat_plain_names_literally() -> None:
    link = _compile((("Fire(?:ball)?", "Skill"), "Fireball", "A.B"))
    assert link("Fireball, A.B, AxB") == "[[Skill|Fireball]], [[A.B]], AxB"
    alternatives = _compile((("Fire|Cold", "Element"), ("Burn(?:|ing)", "Burn")))
    assert alternatives("Cold Burning") == "[[Element|Cold]] [[Burn|Burning]]"
    punctuation = _compile(("?Fire", r"\Cold", "+Life"))
    assert punctuation(r"x?Fire y\Cold z+Life") == r"x[[?Fire]] y[[\Cold]] z[[+Life]]"
    with pytest.raises(ValueError, match="non-capturing"):
        _compile((("Fire(ball)", "Skill"),))


def test_cached_links_are_english_only(monkeypatch: pytest.MonkeyPatch) -> None:
    assert parser.make_inter_wiki_links("Life") == "[[Life]]"
    monkeypatch.setattr(parser, "get_language", lambda: "French")
    assert parser.make_inter_wiki_links("Life") == "Life"


@pytest.mark.parametrize(("string", "template", "texts", "args", "kwargs"), ftdata)
def test_find_template(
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
