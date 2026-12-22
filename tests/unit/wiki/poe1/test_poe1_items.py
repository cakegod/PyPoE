"""Check complete item templates on a local PoE 1 build."""

from argparse import Namespace
from collections.abc import Iterator, Mapping
from types import SimpleNamespace
from typing import TYPE_CHECKING, Protocol, override

import pytest

from pypoe.export.options import BuilderOptions
from pypoe.game.schemas import load
from pypoe.wiki.model import Record
from pypoe.wiki.poe1 import parser
from pypoe.wiki.poe1.areas import AreaParser
from pypoe.wiki.poe1.items import ItemsParser
from pypoe.wiki.wikitext import find_template
lazy from tests._native import Native
lazy from tests.integration._typing import ExporterCli

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from pathlib import Path

    from pypoe.game.formats.dat import DatRecord, Table
    from pypoe.game.schemas.fields import Specification
    from pypoe.wiki.items import Fields
    from pypoe.wiki.selection import Row as SelectionRow


class _TestTables(Protocol):
    def add(self, name: str, *rows: Mapping[str, object]) -> Table: ...


class _Row(Mapping[str, object]):
    rowid: int
    _values: dict[str, object]

    def __init__(self, **values: object) -> None:
        self._values = values
        self.rowid = 0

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


def _record(tables: _TestTables, name: str, **fields: object) -> DatRecord:
    return tables.add(name, fields)[0]


class _TestItemsParser(ItemsParser):
    @override
    def visible(self, items: Sequence[SelectionRow], options: BuilderOptions) -> list[SelectionRow]:
        return self._visible(items, options)

    def skip(self, item: object) -> bool:
        return self._in_skip_list(item)

    def exclusions_classes(self) -> frozenset[str]:
        return self._exclusions.classes

    def class_map(self) -> Mapping[str, object]:
        return self._cls_map

    def essence_extra(self, fields: Fields, base: SelectionRow, essence: object) -> bool:
        return self._essence_extra(fields, base, essence)

    def tattoo(self, fields: Fields, item: SelectionRow) -> bool | list[Fields]:
        return type(self).tattoo_component(self, fields, item)


class _TestAreaParser(AreaParser):
    def annotate(self, area: SelectionRow, record: Record) -> None:
        self._annotate(area, record)


@pytest.mark.shared_native
def test_excluded_classes_never_enter_item_builders(
    native: Native | None, tmp_path: Path, dat_tables: Callable[[Specification], _TestTables]
) -> None:
    options = BuilderOptions(game=1, data_dir=str(tmp_path))
    parser_obj = _TestItemsParser(tmp_path, options)
    tables = dat_tables(load())
    for kind in (
        "HideoutDoodad",
        "Microtransaction",
        "NecropolisPack",
        "Incubator",
        "DelveSocketableCurrency",
    ):
        item = _record(
            tables, "BaseItemTypes.dat64", Id="Metadata/Items/Test", ItemClassesKey={"Id": kind}
        )
        assert not parser_obj.visible([item], options)
    assert parser_obj.exclusions_classes().isdisjoint(parser_obj.class_map())
    if native is not None:
        assert native(
            "client.visible",
            1,
            [
                "HideoutDoodad",
                "Microtransaction",
                "NecropolisPack",
                "Incubator",
                "DelveSocketableCurrency",
            ],
        ) == [[], []]


@pytest.mark.shared_native
def test_scarabs_and_invocations_use_client_tags_and_actions(
    native: Native | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    parser_obj = _TestItemsParser(tmp_path, BuilderOptions(game=1, data_dir=str(tmp_path)))
    fragment = {"ItemClassesKey": {"Id": "MapFragment"}, "Id": "Metadata/Items/Scarabs/New"}
    assert parser_obj.skip(dict(fragment, TagsKeys=[{"Id": "scarab"}]))
    assert not parser_obj.skip(dict(fragment, TagsKeys=[]))

    item = _Row(ItemClassesKey={"Id": "StackableCurrency"}, Id="Metadata/Items/Currency/New")
    item.rowid = 1
    currency: dict[str, object] = {"Action": "corrupt_relic"}

    def index_for(_table: str, _column: str) -> dict[int, dict[str, object]]:
        return {1: currency}

    monkeypatch.setattr(parser_obj, "_index_for", index_for)
    assert parser_obj.skip(item)
    currency["Action"] = "other"
    assert not parser_obj.skip(item)
    if native is not None:
        assert native(
            "client.skip",
            1,
            [
                dict(fragment, TagsKeys=[{"Id": "scarab"}]),
                dict(fragment, TagsKeys=[]),
                dict(item),
                dict(item),
            ],
            [None, None, "corrupt_relic", "other"],
        ) == [True, False, True, False]


@pytest.mark.parametrize("language", ["English", "French"])
@pytest.mark.shared_native
def test_opening_an_item_export_does_not_preload_game_files(
    native: Native | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, language: str
) -> None:
    monkeypatch.setattr(parser, "get_language", lambda: language)
    args = BuilderOptions(game=1, data_dir=str(tmp_path))
    source = ItemsParser(tmp_path, args)
    assert not source.rr.open_files
    assert not source.tc.open_files
    assert source.tc.language == language
    assert (source.english_reader is source.rr) == (language == "English")
    assert source.english_reader.specification is source.specification
    if native is not None:
        assert native("client.lazy", 1, str(tmp_path), language) == [
            [],
            [],
            language,
            language == "English",
            True,
        ]


@pytest.fixture(scope="module")
def item_parser(poe1_data: Path) -> ItemsParser:
    args = BuilderOptions(game=1, data_dir=str(poe1_data), store_images=False)
    return ItemsParser(base_path=poe1_data, parsed_args=args)


@pytest.mark.parametrize(
    "name",
    [
        "Jade Amulet",
        "Monkey Paw Talisman",
        "Avian Twins Talisman",
        "Gold Ring",
        "Rustic Sash",
        "Prismatic Jewel",
        "Assassin's Mitts",
        "Soldier Boots",
        "Oiled Coat",
        "Sallet",
        "Steel Kite Shield",
        "Sharktooth Arrow Quiver",
        "Gemini Claw",
        "Sai",
        "Tornado Wand",
        "Gladius",
        "Vaal Rapier",
        "Vaal Hatchet",
        "Auric Mace",
        "Harbinger Bow",
        "Foul Staff",
        "Reaver Sword",
        "Vaal Axe",
        "Terror Maul",
        "Void Sceptre",
        "Fishing Rod",
        "Vortex",
        "Summon Stone Golem",
        "Vaal Haste",
        "Eviscerate",
        "Lightning Trap",
        "Pyroclast Mine",
        "Chance to Poison Support",
        "Cast On Critical Strike Support",
        "Trap Support",
        "Vaal Orb",
        "The Void",
        "Colossal Life Flask",
        "Diamond Flask",
        "Silver Flask",
        "Jade Flask",
        "Mortal Grief",
        "Offering to the Goddess",
        "Golden Key",
        "Bane of the Loyal",
    ],
)
@pytest.mark.shared_cli
def test_local_item_templates(
    name: str,
    item_parser: ItemsParser,
    poe1_data: Path,
    exporter_cli: ExporterCli,
    native_cli: Path | None,
) -> None:
    args = BuilderOptions(
        name=(name,), store_images=False, format="template", english_file_link=True
    )
    if native_cli is None:
        pages = [page.text for page in item_parser.by_name(args)]
    else:
        result = exporter_cli(
            "item", "export", "--offline", "--game", "1", "--data-dir", poe1_data, name
        )
        assert result.returncode == 0, result.stderr
        pages = [part for part in result.stdout.split("\n\n") if part.strip()]
    assert pages
    for page in pages:
        fields = find_template(page, "Item")["kwargs"]
        assert fields["name"]
        assert fields["class_id"]
        # Transfigured gems identify the shared base separately from their skill.
        if "base_item_id" in fields:
            assert fields["skill_id"]
            assert fields["base_item_id"].startswith("Metadata/Items/")
        else:
            assert fields["metadata_id"].startswith("Metadata/Items/")


@pytest.mark.shared_native("_TestItemsParser.essence_extra")
@pytest.mark.usefixtures("compare_builders")
def test_essence_lists_only_exceptions_before_their_category_and_item_fallbacks(
    monkeypatch: pytest.MonkeyPatch,
    dat_tables: Callable[[Specification], _TestTables],
) -> None:
    labels = {
        "EssenceModLevelRestriction": {"Text": "Maximum {0}"},
        "EssenceCategoryWand": {"Text": "Wands"},
        "EssenceCategoryBoots": {"Text": "Boots"},
        "EssenceCategoryArmour": {"Text": "Armour"},
        "EssenceCategoryOther": {"Text": "Other {0}"},
    }
    source = object.__new__(_TestItemsParser)
    tables = {"ClientStrings.dat64": Namespace(index={"Id": labels})}
    monkeypatch.setattr(source, "rr", tables, raising=False)

    def get_stats(mod: object) -> list[object]:
        return [mod]

    monkeypatch.setattr(source, "_get_stats", get_stats)
    schema_tables = dat_tables(load())
    base = _record(schema_tables, "BaseItemTypes.dat64", Id="Metadata/Items/Test")
    essence = _Row(
        ItemLevelRestriction=12,
        Display_Items_ModsKey="Core",
        Display_Wand_ModsKey="Power",
        Display_Bow_ModsKey="Core",
        Display_Armour_ModsKey="Defence",
        Display_Gloves_ModsKey="Defence",
        Display_Boots_ModsKey="Speed",
    )
    fields: dict[str, object] = {"description": "Intro"}
    assert source.essence_extra(fields, base, essence)
    assert fields == {
        "is_essence": True,
        "description": (
            "Intro<br>Maximum 12<br><br>Wands: Power<br>Boots: Speed"
            "<br>Other Armour: Defence<br>Other Items: Core"
        ),
    }
    fields = {}
    assert source.essence_extra(fields, base, _Row(ItemLevelRestriction=0))
    assert fields == {"is_essence": True}


@pytest.mark.shared_native("_TestAreaParser.annotate")
@pytest.mark.usefixtures("compare_builders")
def test_area_atlas_without_flavour_text_is_safe(
    monkeypatch: pytest.MonkeyPatch,
    dat_tables: Callable[[Specification], _TestTables],
) -> None:
    source = object.__new__(_TestAreaParser)
    tables = dat_tables(load())
    area = _record(tables, "WorldAreas.dat64", SpawnWeight_TagsKeys=[], SpawnWeight_Values=[])

    def index_for(_table: str, _column: str) -> dict[object, list[dict[str, object]]]:
        return {area: [{"FlavourText": None}]}

    monkeypatch.setattr(source, "_index_for", index_for)
    record = Record("areas", "area", {})
    source.annotate(area, record)
    assert record.fields == {}


@pytest.mark.shared_native("_TestItemsParser.tattoo")
@pytest.mark.usefixtures("compare_builders")
def test_tattoo_incomplete_data_is_not_silently_dropped(
    monkeypatch: pytest.MonkeyPatch,
    dat_tables: Callable[[Specification], _TestTables],
) -> None:
    source = object.__new__(_TestItemsParser)
    tables = dat_tables(load())
    item = _record(tables, "BaseItemTypes.dat64", Id="Metadata/Items/Tattoos/Missing")
    data = _Row(Set=_Row(Qualifier="", Name="Tattoo"), Override=_Row(), Tribe=3)

    def index_for(_table: str, _column: str) -> dict[object, list[_Row]]:
        return {item: [data]}

    monkeypatch.setattr(source, "_index_for", index_for)
    with pytest.raises(ValueError, match=r"Incomplete tattoo data.*Missing"):
        pytest.fail(str(source.tattoo({}, item)))


@pytest.mark.shared_native("_TestItemsParser.tattoo")
@pytest.mark.usefixtures("compare_builders")
def test_tattoo_does_not_shadow_builtin_set(
    monkeypatch: pytest.MonkeyPatch,
    dat_tables: Callable[[Specification], _TestTables],
) -> None:
    source = object.__new__(_TestItemsParser)
    source.lang = "English"

    def get_translation(*_args: object, **_kwargs: object) -> SimpleNamespace:
        return SimpleNamespace(lines=[])

    monkeypatch.setattr(
        source,
        "tc",
        {"stat_descriptions.csd": SimpleNamespace(get_translation=get_translation)},
        raising=False,
    )
    tables = dat_tables(load())
    item = _record(tables, "BaseItemTypes.dat64")
    data = _Row(
        Set=_Row(Qualifier="", Name="Tattoo"),
        Override=_Row(
            Limit=None, RequiresAdjacent=0, MaxAdjacent=0, Stats=[], StatValues=[], Effect=None
        ),
        Tribe=3,
    )

    def index_for(_table: str, _column: str) -> dict[object, list[_Row]]:
        return {item: [data]}

    monkeypatch.setattr(source, "_index_for", index_for)
    fields: dict[str, object] = {}
    assert source.tattoo(fields, item)
    assert fields == {"tattoo_target": "Tattoo", "tattoo_tribe": 3, "description": ""}
