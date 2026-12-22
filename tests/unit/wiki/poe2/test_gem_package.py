from collections import UserDict
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest

from pypoe.game.formats.dat import DatCell, DatRecord, DatRecordParent, RelationalReader
from pypoe.wiki.poe2.gems.source import gem_names, select_gem
from pypoe.wiki.poe2.item_infobox import format_item_infobox
lazy from tests._native import Native

from ._access import get_attribute, set_attribute
from ._checks import expect_result

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence


class Record(UserDict[str, object]):
    rowid: int

    def __init__(self, rowid: int, **fields: object) -> None:
        super().__init__(fields)
        self.rowid = rowid


def _ignore_index(_column: str) -> None:
    return None


def _private(obj: object, name: str) -> object:
    return get_attribute(obj, name)


def _reader(bases: Sequence[object], variant_index: Mapping[int, object]) -> RelationalReader:
    return cast(
        "RelationalReader",
        cast(
            "object",
            {
                "BaseItemTypes.dat64": bases,
                "SkillGems.dat64": SimpleNamespace(
                    index={"BaseItemType": variant_index}, ensure_index=_ignore_index
                ),
            },
        ),
    )


@pytest.mark.shared_native("skills.gem_names", "skills.select_gem")
@pytest.mark.usefixtures("check_native_calls")
def test_selects_distinct_gem_ids_and_named_variants() -> None:
    item_class = {"Id": "Active Skill Gem"}
    first = Record(1, Id="Metadata/Gem1", Name="Gem", ItemClass=item_class)
    second = Record(2, Id="Metadata/Gem2", Name="Gem", ItemClass=item_class)
    match = {"Name": "Named Variant", "GrantedEffect": {"Id": "VariantPlayer"}}
    base_effect = {"Name": "", "GrantedEffect": {"Id": "BasePlayer"}}
    variant_index = {
        1: [{"IsVaalVariant": False, "GemEffects": [base_effect, match, None]}],
        2: [
            {
                "IsVaalVariant": False,
                "GemEffects": [{"Name": "", "GrantedEffect": {"Id": "OtherPlayer"}}],
            }
        ],
    }
    rr = _reader([first, second], variant_index)
    with pytest.raises(ValueError, match=r"Ambiguous gem name.*Metadata/Gem1, Metadata/Gem2"):
        expect_result(select_gem(rr, "gem", None))
    assert gem_names(rr) == {"Gem (Gem 1)", "Gem (Gem 2)", "Named Variant"}
    assert select_gem(rr, "gem (Gem 1)", None) == (first, True)
    assert select_gem(rr, "Metadata/Gem2", None) == (second, True)
    assert select_gem(rr, "METADATA/gem2", None) == (second, True)
    assert select_gem(rr, "named variant", None) == (first, False)
    assert select_gem(rr, "Gem", "VariantPlayer") == (first, True)
    with pytest.raises(ValueError, match="No matching"):
        expect_result(select_gem(rr, "Named Variant", "BasePlayer"))

    match["Name"] = "Named Variant "
    assert "Named Variant" in gem_names(rr)
    match["Name"] = "Named Variant\r\n"
    with pytest.raises(ValueError, match="unsafe characters"):
        expect_result(gem_names(rr))


@pytest.mark.shared_native("skills.gem_names", "skills.select_gem")
@pytest.mark.usefixtures("check_native_calls")
def test_mapping_rows_keep_distinct_base_ids_when_case_aliases_collide() -> None:
    gem_class = {"Id": "Active Skill Gem"}
    first = Record(1, Id="Metadata/Gem1", Name="Gem", ItemClass=gem_class)
    second = Record(2, Id="Metadata/Gem2", Name="gem", ItemClass=gem_class)
    variants = [
        {"IsVaalVariant": False, "GemEffects": [{"Name": "gEM", "GrantedEffect": {"Id": "Skill"}}]}
    ]
    assert gem_names(_reader([first], {1: variants})) == {"Gem"}
    rr = _reader([first, second], {1: variants, 2: variants})
    assert gem_names(rr) == {"Gem (Gem 1)", "gem (Gem 2)"}
    assert select_gem(rr, "Gem (Gem 1)", None)[0] is first
    assert select_gem(rr, "gem (Gem 2)", None)[0] is second
    assert select_gem(rr, "Metadata/Gem1", None)[0] is first
    assert select_gem(rr, "Metadata/Gem2", None)[0] is second


@pytest.mark.shared_native
def test_soulcore_type_columns_handle_dat_record_relations(
    native: Native | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pypoe.game.schemas.fields import Field, TableSpec
    from pypoe.wiki.poe2.items import ItemsParser

    type_parent = cast(
        "DatRecordParent",
        cast(
            "object",
            SimpleNamespace(
                file_name="SoulCoreTypes.dat",
                table_columns={"Id": 0, "Name": 1},
                specification=TableSpec(
                    [Field("ref|string", name="Id"), Field("ref|string", name="Name")]
                ),
            ),
        ),
    )
    soul_parent = cast(
        "DatRecordParent",
        cast(
            "object",
            SimpleNamespace(
                file_name="SoulCores.dat",
                table_columns={"RequiredLevel": 0, "Limit": 1, "Type": 2, "Description": 3},
                specification=TableSpec(
                    [
                        Field("int", name="RequiredLevel"),
                        Field("ref|out", name="Limit"),
                        Field("ref|out", name="Type"),
                        Field("ref|string", name="Description"),
                    ]
                ),
            ),
        ),
    )
    type_row = DatRecord(type_parent, 0)
    type_row.extend(["SoulCoreStrength", "Strength"])
    soul = DatRecord(soul_parent, 0)
    soul.extend([0, None, type_row, "Extra description"])
    base = SimpleNamespace(rowid=7)
    source = object.__new__(ItemsParser)
    source.page_issues = []
    source.lang = "English"
    set_attribute(source, "_source_numbers", {})

    def index_for(table: str, _column: str) -> Mapping[object, object]:
        result: dict[object, object] = {}
        if table == "SoulCoreStats.dat64":
            result[soul] = []
        elif table == "SoulCores.dat64":
            result[7] = soul
        return result

    monkeypatch.setattr(source, "_index_for", index_for)
    fields: dict[str, object] = {}
    soulcore = cast(
        "Callable[[dict[str, object], object], bool]", _private(source, "_type_soulcore")
    )
    assert soulcore(fields, base)
    assert "No matching CurrencyItems.dat64 record" in source.page_issues
    assert fields == {"augment_type_id": "SoulCoreStrength", "augment_type": "Strength"}
    if native is not None:
        assert native(
            "item.soulcore",
            7,
            {
                7: {
                    "RequiredLevel": 0,
                    "Limit": None,
                    "Type": {"Id": "SoulCoreStrength", "Name": "Strength"},
                    "Description": "Extra description",
                }
            },
            {},
        ) == [True, fields, source.page_issues]


@pytest.mark.shared_native
def test_uncut_gem_rejects_unknown_class_with_clear_error(native: Native | None) -> None:
    from pypoe.wiki.poe2.items import ItemsParser

    source = object.__new__(ItemsParser)
    item: dict[str, object] = {"Id": "Metadata/Gem", "ItemClass": {"Id": "Other"}}
    uncutgem = cast(
        "Callable[[dict[str, object], object], bool]", _private(source, "_type_uncutgem")
    )
    with pytest.raises(ValueError, match="Unknown uncut gem class: Other"):
        assert uncutgem({}, item)
    if native is not None:
        assert "Unknown uncut gem class: Other" in native.reject("item.uncut", item)


@pytest.mark.shared_native("gem.format_item_infobox")
@pytest.mark.usefixtures("check_native_calls")
def test_gem_item_condition_renders_compact_wikitext() -> None:
    fields = {"name": "Gem", "gem_format": 1, "gem_levels": "\nlevel; cost_amounts\n1; 0"}
    card = format_item_infobox(fields)
    assert card.startswith("{{Item\n|gem_format = 1\n|name = Gem\n")
    assert "1     ; 0" in card


@pytest.mark.shared_native("gem.format_item_infobox")
@pytest.mark.usefixtures("check_native_calls")
def test_item_layout_is_shared_across_base_items_uniques_and_gems() -> None:
    fields = {"name": "Example", "rarity_id": "normal", "class_id": "Bow", "required_level": 0}
    for extra in (
        {},
        {"rarity_id": "unique", "explicit10_text": "Ten", "explicit2_text": "Two"},
        {"gem_format": 2, "class_id": "Active Skill Gem"},
    ):
        data = fields | extra
        result = format_item_infobox(data)
        assert (
            f"|name = Example\n|class_id = {data['class_id']}\n|rarity_id = {data['rarity_id']}\n|required_level = 0\n"
            in result
        )
        if "explicit10_text" in data:
            assert result.index("explicit2_text") < result.index("explicit10_text")


@pytest.mark.shared_native
def test_only_uncut_gems_can_have_no_skill_row(native: Native | None) -> None:
    from pypoe.game.schemas.fields import Field, TableSpec
    from pypoe.wiki.poe2.gems.source import gem_source

    base = cast(
        "DatRecordParent",
        cast(
            "object",
            SimpleNamespace(
                file_name="BaseItemTypes.dat",
                table_columns={"Id": 0, "ItemClass": 1},
                specification=TableSpec(
                    [Field("ref|string", name="Id"), Field("ref|out", name="ItemClass")]
                ),
            ),
        ),
    )
    item = DatRecord(base, 0)
    item.extend(
        [
            cast("DatCell", "Metadata/Gem"),
            cast("DatCell", cast("object", {"Id": "UncutSupportGemStackable"})),
        ]
    )
    skills = SimpleNamespace(index={"BaseItemType": {}}, ensure_index=_ignore_index)
    reader = cast(
        "RelationalReader",
        cast("object", {"BaseItemTypes.dat": base, "SkillGems.dat64": skills}),
    )
    source = gem_source(reader, item)
    assert source["variants"] == []
    tables = source["tables"]
    assert isinstance(tables, dict)
    tables_dict = cast("dict[str, object]", cast("object", tables))
    assert list(tables_dict) == ["BaseItemTypes.dat"]

    item[1] = cast("DatCell", cast("object", {"Id": "Support Skill Gem"}))
    with pytest.raises(ValueError, match="No SkillGems row"):
        expect_result(gem_source(reader, item))
    if native is not None:
        assert native("skills.source", "Metadata/Gem", "UncutSupportGemStackable", []) == [
            [],
            ["BaseItemTypes.dat"],
        ]
        assert "No SkillGems row" in native.reject(
            "skills.source", "Metadata/Gem", "Support Skill Gem", []
        )


@pytest.mark.shared_native("skills.select_gem")
@pytest.mark.usefixtures("check_native_calls")
def test_unbound_monster_has_a_readable_name_and_both_lookup_forms() -> None:
    from pypoe.wiki.poe2.gems.infobox import gem_name

    base = Record(7, Id="Metadata/Gem", Name="Spectre: {0}", ItemClass={"Id": "Active Skill Gem"})
    gem = {
        "IsVaalVariant": False,
        "GemEffects": [{"Name": "", "GrantedEffect": {"Id": "SpectrePlayer"}}],
    }
    rr = _reader([base], {7: [gem]})
    for name in ("spectre", "Spectre: {0}", "Metadata/Gem"):
        assert select_gem(rr, name, None) == (base, True)
    assert gem_name("Spectre: {0} ") == "Spectre"
    assert gem_name("Other: {1}") == "Other: {1}"
    assert gem_name("Gem {0} Power") == "Gem {0} Power"


@pytest.mark.shared_native("skills.gem_names", "skills.select_gem")
@pytest.mark.usefixtures("check_native_calls")
def test_unrendered_bases_and_aliases_do_not_shadow_an_uncut_gem() -> None:
    bases = [
        Record(1, Id="Metadata/Cut", Name="Prism", ItemClass={"Id": "Active Skill Gem"}),
        Record(2, Id="Metadata/Uncut", Name="Prism", ItemClass={"Id": "UncutSkillGemStackable"}),
        Record(3, Id="Metadata/Vaal", Name="Vaal", ItemClass={"Id": "Active Skill Gem"}),
    ]
    hidden = {"Name": "Prism", "GrantedEffect": {"Id": "VaalPlayer"}, "ItemColor": 1}
    rr = _reader(bases, {3: [{"IsVaalVariant": True, "GemEffects": [hidden]}]})
    assert gem_names(rr) == {"Prism"}
    assert select_gem(rr, "Prism", None) == (bases[1], True)
    assert select_gem(rr, "Vaal", None, include_unrendered=True) == (bases[2], True)
    assert select_gem(rr, "Prism", "VaalPlayer", include_unrendered=True) == (bases[2], False)
