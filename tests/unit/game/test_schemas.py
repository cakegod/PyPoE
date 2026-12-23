from typing import TYPE_CHECKING, cast
lazy from pathlib import Path

import pytest

from pypoe.game.constants import VERSION
from pypoe.game.formats.dat import RelationalReader, Table
from pypoe.game.schemas import load, load_for_poe2_patch
from pypoe.game.schemas.fields import (
    Alias,
    ColumnLayout,
    Field,
    Specification,
    TableSpec,
    VirtualField,
    Zip,
)
from pypoe.game.schemas.generator.virtual_fields import VIRTUAL_FIELDS
from pypoe.game.schemas.poe2 import for_patch

if TYPE_CHECKING:
    from collections.abc import Callable, MutableMapping


@pytest.mark.parametrize("version", [VERSION.GENERATED, VERSION.POE2])
@pytest.mark.ported("schemas.goose")
def test_bundled_schema_references_and_binary_layouts(version: VERSION) -> None:
    spec = load(version=version, validate=True)
    assert spec.layout_digest() == load(version=version, reload=True, validate=True).layout_digest()
    for name in spec:
        assert Table(name, specification=spec, x64=version == VERSION.POE2) is not None


@pytest.mark.parametrize(
    ("build", "reward_size", "passive_size"),
    [("1.0.0.1", 208, 73), ("1.0.0.2.6", 224, 89), ("1.0.0.2.8", 224, 89)],
)
@pytest.mark.ported("schemas.goose")
def test_poe2_client_layouts(build: str, reward_size: int, passive_size: int) -> None:
    spec = load_for_poe2_patch(build)
    spec.validate()
    for name, size in {
        "BaseItemTypes": 365,
        "Characters": 672,
        "CharacterMeleeSkills": 48,
        "EndgameMapContentVisualIdentity": 43,
        "VeiledModArt": 104,
        "QuestRewards": reward_size,
        "PassiveSkillQuestStaticRewards": passive_size,
    }.items():
        assert Table(name + ".dat", specification=spec, x64=True).cast_size == size, name
    assert list(spec["Characters.dat"].fields)[50:52] == ["DeadRinger", "Reflection"]
    assert "VeiledModArt.dat" not in load_for_poe2_patch("0.5.5.10")


_OLD_MAP_PINS_SIZE = 226
_NEW_MAP_PINS_SIZE = 258
_BUILD_COUNT = 3


def test_default_schema_is_the_current_poe1_client(tmp_path: Path) -> None:
    current = load(version=VERSION.GENERATED)
    assert load() is current
    assert RelationalReader(path_or_file_system=str(tmp_path)).specification is current
    assert current.sequel == 1
    assert "Stats" in current["ModType.dat"].fields
    assert current["Mods.dat"].fields["HASH16"].type == "ushort"
    assert load(reload=True) is not current


@pytest.mark.parametrize("name", ["Mods", "PassiveSkills", "PassiveSkillMasteryEffects"])
def test_poe1_generator_groups_match_shipped_slots(name: str) -> None:
    shipped = load()[f"{name}.dat"].virtual_fields
    for template in VIRTUAL_FIELDS[1][name]:
        assert template.as_dict() == shipped[template.name].as_dict()


def test_poe1_legacy_stat_groups_keep_distinct_widths() -> None:
    values, floats, stats, _ = VIRTUAL_FIELDS[1]["GrantedEffectsPerLevel"]
    assert values.fields == tuple(f"Stat{i}Value" for i in range(1, 10))
    assert floats.fields == tuple(f"Stat{i}Float" for i in range(1, 9))
    assert stats.zip
    assert stats.fields == ("StatsKeys", values.name)


def test_virtual_column_views_are_independent_and_keep_disk_order() -> None:
    spec = TableSpec(
        [Field("int", name="Id", unique=True), Field("ref|list|int", name="Values")],
        [Alias("Key", "Id"), Zip("Pairs", ["Values"])],
    )
    assert list(spec.columns) == ["Key", "Pairs"]
    assert list(spec.columns_zip) == ["Id", "Key", "Pairs"]
    assert list(spec.columns_all) == ["Id", "Values", "Key", "Pairs"]
    assert list(spec.columns_data) == ["Id", "Values"]
    assert list(spec.columns_unique) == ["Id"]


def test_generated_layout_is_lazy_and_caches_the_same_fields() -> None:
    table = TableSpec(layout=(("int", "Id", {"unique": True}), ("ref|string", "Name")))
    assert isinstance(cast("object", vars(table)["_physical"]), tuple)
    assert "virtual_fields" not in vars(table)
    assert list(table.columns_unique) == ["Id"]
    assert table.fields["Id"] is table.fields["Id"]
    assert list(table.fields) == ["Id", "Name"]
    with pytest.raises(ValueError, match="unique"):
        assert TableSpec(layout=(("int", "A", "A"),)).as_dict() is not None


def _delete_field(fields: MutableMapping[str, Field], name: str) -> None:
    del fields[name]


def _set_attribute(obj: object, name: str, value: object) -> None:
    setattr(obj, name, value)


def test_shared_layouts_have_read_only_fields() -> None:
    first = load()["AbyssObjects.dat"]
    second = load(version=VERSION.POE2)["AbyssObjects.dat"]
    assert first.as_dict() == second.as_dict()
    with pytest.raises(AttributeError):
        _set_attribute(first.fields["Id"], "key", "Wrong.dat")
    with pytest.raises(TypeError):
        _delete_field(cast("MutableMapping[str, Field]", cast("object", first.fields)), "Id")
    assert first.as_dict() == second.as_dict()


@pytest.mark.ported("schemas.goose")
def test_map_pins_select_the_new_passive_lists_only_for_the_new_build() -> None:
    old = load_for_poe2_patch("1.0.0.4.3")
    updated = load_for_poe2_patch("1.0.0.5.2")
    assert Table("MapPins.dat", specification=old, x64=True).cast_size == _OLD_MAP_PINS_SIZE
    assert Table("MapPins.dat", specification=updated, x64=True).cast_size == _NEW_MAP_PINS_SIZE
    for key in ("RequiredPassiveSkills", "ExcludedPassiveSkills"):
        assert key not in old["MapPins.dat"].fields
        assert updated["MapPins.dat"].fields[key].key == "PassiveSkills.dat"


def test_direct_for_patch_normalizes_intermediate_builds_like_the_loader() -> None:
    old = for_patch((1, 0, 0, 4, 3))
    assert old.poe2_patch == (1, 0, 0, 2, 6)
    assert Table("MapPins.dat", specification=old, x64=True).cast_size == _OLD_MAP_PINS_SIZE
    later = for_patch((1, 0, 0, 2, 8))
    assert later is old is load_for_poe2_patch("1.0.0.2.6")
    assert Table("MapPins.dat", specification=later, x64=True).cast_size == _OLD_MAP_PINS_SIZE
    current = for_patch((1, 0, 0, 5, 2))
    assert current.poe2_patch == (1, 0, 0, 5, 2)
    assert Table("MapPins.dat", specification=current, x64=True).cast_size == _NEW_MAP_PINS_SIZE
    assert for_patch((0, 0, 0, 1)) is for_patch(None)
    assert for_patch((1, 0, 0, 5, 3)) is current
    assert for_patch((99, 0)) is for_patch((1, 0, 1, 1))


def test_latest_schema_is_canonical_and_patch_field_maps_are_independent() -> None:
    current = load(version=VERSION.POE2)
    assert current is load_for_poe2_patch("1.0.1.1")
    builds = [current, load_for_poe2_patch("1.0.0.1"), load_for_poe2_patch("0.5.5.10")]
    assert len({id(build["AbyssObjects.dat"].fields) for build in builds}) == _BUILD_COUNT


def test_reference_groups_default_only_the_identical_name_and_keep_unique_local() -> None:
    table = TableSpec(
        layout=(
            ("ref", "Mods", "Prefix", "Suffix"),
            ("refs", "Mods"),
            ("unique_ref", "Mods", "Special"),
            ("ref|out", "Foreign", {"key": "Mods.dat", "key_id": "Id"}),
        )
    )
    assert list(table.fields) == ["Prefix", "Suffix", "Mods", "Special", "Foreign"]
    assert {field.key for field in table.fields.values()} == {"Mods.dat"}
    assert table.fields["Mods"].type == "ref|list|ref|out"
    assert table.fields["Special"].type == "ref|out"
    assert table.fields["Foreign"].key_id == "Id"
    assert list(table.columns_unique) == ["Special"]


@pytest.mark.parametrize("group", [("refs",), ("ref", ""), ("unique_ref", {"key": "Mods.dat"})])
def test_malformed_reference_groups_fail_before_decoding(group: tuple[object, ...]) -> None:
    layout = cast("tuple[ColumnLayout, ...]", (group,))
    with pytest.raises(ValueError, match=r"column group|target table"):
        assert TableSpec(layout=layout).as_dict() is not None


@pytest.mark.parametrize("game", [True, 0, 3, "1", None])
def test_invalid_game_cannot_silently_select_poe2_constants(game: object) -> None:
    with pytest.raises(ValueError, match="Unknown schema game"):
        assert Specification(cast("int", game)) is not None


def test_duplicate_derived_columns_cannot_silently_replace_an_alias() -> None:
    spec = TableSpec(virtual_fields=[Alias("Key", "A"), Alias("Key", "B")])
    with pytest.raises(ValueError, match=r"unique.*Key"):
        assert spec.as_dict() is not None


def test_virtual_operations_are_exclusive() -> None:
    constructor = cast("Callable[..., VirtualField]", VirtualField)
    with pytest.raises(ValueError, match="both an alias and a zip"):
        assert constructor("Broken", ("A", "B"), alias=True, zip=True) is not None


def test_virtual_inputs_cannot_split_a_column_name_into_characters() -> None:
    with pytest.raises(TypeError, match="sequence"):
        assert Zip("Pair", "Id") is not None


def test_historical_edit_checks_name_type_target_and_order_before_decoding() -> None:
    original = (("int", "Min", "Max"), ("ref", "Mods", "Key"))
    table = TableSpec(layout=original)
    for wrong in (
        (("int", "Max", "Min"), original[1]),
        (("uint", "Min", "Max"), original[1]),
        (original[0], ("ref", "Tags", "Key")),
    ):
        with pytest.raises(ValueError, match="Stale schema"):
            assert table.replace_groups(0, wrong, ()) is not None
    previous = table.replace_groups(0, original, (("int", "Value"),))
    assert isinstance(cast("object", vars(previous)["_physical"]), tuple)
    assert isinstance(cast("object", vars(table)["_physical"]), tuple)
    assert list(previous.fields) == ["Value"]
    assert list(table.fields) == ["Min", "Max", "Key"]
    with pytest.raises(ValueError, match="Stale schema"):
        assert table.replace_groups(0, original, ()) is not None


def test_layout_digest_distinguishes_same_width_swaps_and_retargeted_keys() -> None:
    def layout(*fields: Field) -> str:
        return Specification(2, {"Pair.dat": TableSpec(fields)}).layout_digest()

    first = Field("int", name="First", key="A.dat")
    second = Field("int", name="Second")
    assert layout(first, second) != layout(second, first)
    assert layout(first, second) != layout(Field("int", name="First", key="B.dat"), second)


def test_shared_field_identity_includes_its_reference_and_uniqueness() -> None:
    def column(kind: str, target: str) -> Field:
        return TableSpec(layout=((kind, target, "Source"),)).fields["Source"]

    regular = column("ref", "Mods")
    assert regular is column("ref", "Mods")
    assert regular.key == "Mods.dat"
    assert not regular.unique
    assert column("unique_ref", "Mods").unique
    assert column("ref", "Stats").key == "Stats.dat"
    assert column("refs", "Mods").type == "ref|list|ref|out"


def test_patch_loader_accepts_tuples_and_rejects_malformed_builds() -> None:
    current = load(version=VERSION.POE2)
    assert load_for_poe2_patch((1, 0, 1, 1)) is current
    assert load_for_poe2_patch((1, 0, 0, 4, 3)) is load_for_poe2_patch("1.0.0.2.6")
    assert load_for_poe2_patch((1, 0, 0, 1)) is load_for_poe2_patch("1.0.0.1")
    for invalid in ((), (1,), (1, "0"), "nonsense", "1..0", 123):
        with pytest.raises(ValueError, match="patch"):
            assert load_for_poe2_patch(invalid) is not None
