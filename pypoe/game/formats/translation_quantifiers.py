"""Data-dependent translation quantifiers shared by both games."""

import re
import warnings
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from decimal import ROUND_HALF_UP, Decimal
from functools import cached_property, partial
from typing import Protocol, TypeGuard, cast, runtime_checkable

from typing_extensions import override

from pypoe.game.formats.dat import DatRecord, IndexResult, RelationalReader
from pypoe.game.formats.translations import (
    QuantifiedScalar,
    TQNumberFormat,
    TQRelationalData,
    TranslationQuantifier,
    TranslationQuantifierHandler,
    TranslationWarning,
    enum_member_value,
)

__all__ = ["install_data_dependant_quantifiers"]
_POE2_SEQUEL = 2


def _register(quantifier: TranslationQuantifier) -> None:
    TranslationQuantifierHandler.install_quantifier(quantifier)


def _text(value: object, source: str) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{source} value is not text")
    return value


def _is_mapping(value: object) -> TypeGuard[Mapping[str, object]]:
    return isinstance(value, dict)


def _is_row_sequence(value: object) -> TypeGuard[Sequence[object]]:
    return isinstance(value, (list, IndexResult))


def _field(row: object, name: str, source: str) -> object:
    if isinstance(row, DatRecord):
        return row[name]
    if isinstance(row, IndexResult):
        return row[name]
    if _is_mapping(row):
        return row[name]
    raise TypeError(f"{source} row is not a record")


def _row_text(row: object, name: str, source: str) -> str:
    return _text(_field(row, name, source), f"{source}.{name}")


def _text_field(row: object) -> str:
    return _row_text(row, "Text", "row")


def _skill_names(rows: object) -> str:
    if not _is_row_sequence(rows):
        raise TypeError("SkillGems value is not a list")
    names: list[str] = []
    for skill in rows:
        base = _field(skill, "BaseItemType", "SkillGems")
        names.append(_row_text(base, "Name", "BaseItemType"))
    return " and ".join(names)


def _row_name(row: object) -> str:
    return _row_text(row, "Name", "row")


@runtime_checkable
class _HasRowId(Protocol):
    rowid: int


def _row_id(value: object) -> int:
    if isinstance(value, IndexResult):
        return int(value.only().rowid)
    if isinstance(value, _HasRowId):
        return int(value.rowid)
    raise TypeError("Expected a record for rowid lookup")


def _integer(value: object, source: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        raise TypeError(f"{source} value is not an integer")
    return value


class _Factory(Protocol):
    def __call__(
        self,
        name: str,
        reader: RelationalReader,
        *,
        predicate: tuple[str, object] | None = None,
    ) -> TranslationQuantifier: ...


_LOOKUP_OPTIONS = frozenset(
    ("index_column", "convert_type", "index_start", "value_column", "format_value")
)


def _lookup(table: str, label: str | None = None, **options: object) -> _Factory:
    """Bind a fresh reader later. Client range labels are escaped wiki text.

    Returns:
        A factory that builds the translation quantifier.

    Raises:
        TypeError: Unsupported options are supplied.
    """
    values = dict(options)
    unknown = set(values) - _LOOKUP_OPTIONS
    if unknown:
        key = next(iter(unknown))
        raise TypeError(f"_lookup() got an unexpected keyword argument {key!r}")
    index_column = cast("str | None", values.get("index_column"))
    convert_type = cast("str | None", values.get("convert_type"))
    index_start = cast("int", values.get("index_start", 0))
    value_column = cast("str", values.get("value_column", "Name"))
    format_value = cast("Callable[[object], str] | None", values.get("format_value"))
    placeholder = f"&lt;{label}&gt;" if label else None

    def factory(
        name: str,
        reader: RelationalReader,
        *,
        predicate: tuple[str, object] | None = None,
    ) -> TranslationQuantifier:
        return TQRelationalData(
            identifier=name,
            relational_reader=reader,
            table=f"{table}.dat64",
            index_column=index_column,
            value_column=value_column,
            predicate=predicate,
            placeholder=placeholder,
            convert_type=convert_type,
            format_value=format_value,
            index_start=index_start,
        )

    return factory


# Registration order is parser order, even before a reader is installed.
_COMMON = {
    "mod_value_to_item_class": _lookup("ItemClasses", "random item class"),
    "tempest_mod_text": _lookup("Mods", "random Tempest modifier"),
    "tree_expansion_jewel_passive": _lookup("PassiveTreeExpansionJewelSizes"),
    "passive_hash": _lookup(
        "PassiveSkills",
        "random Passive Skill",
        index_column="PassiveSkillGraphId",
        convert_type="short",
    ),
}


def _keystone(name: str, reader: RelationalReader) -> TranslationQuantifier:
    def conqueror(stat: int, version: int, revision: int) -> str:
        # A roll range or a missing key does not identify a particular person.
        matches: list[str] = [
            _row_text(row, "Conqueror", "Conqueror")
            for row in reader["AlternateTreeVersionKeystones.dat64"]
            if row["StatValue"] == stat
            and _row_id(row["Version"]) == version
            and row["InternalVersion"] == revision
        ]
        if len(matches) > 1:
            raise ValueError(f"{name}: ambiguous keystone {(stat, version, revision)}")
        if not matches:
            return "&lt;random Historical Figure&gt;"
        return matches[0]

    return TranslationQuantifier(name, arg_size=3, handler=conqueror)


# Note: display_indexable_* takes two stat indexes. Keep the current single index.
_POE1 = {
    "display_indexable_support": _lookup(
        "IndexableSupportGems", "random Support Gem", index_column="Index"
    ),
    "affliction_reward_type": _lookup(
        "AfflictionRewardTypeVisuals", "Delirium reward", index_column="AfflictionRewardTypes"
    ),
    "display_indexable_skill": _lookup("IndexableSkillGems", "random Skill", index_column="Index"),
    "alternate_tree_version_name": _lookup("AlternateTreeVersions"),
    "alternate_tree_version_keystone": _keystone,
    "passive_jewel_radius": _lookup(
        "PassiveJewelRadii",
        index_start=1,
        value_column="ClientString",
        format_value=_text_field,
    ),
    "shaper_apparition_ability": _lookup(
        "ShaperApparitionAbility", "random Shaper Memory Skill", index_start=1, index_column="Index"
    ),
    "minion_doubling_type": _lookup(
        "MinionDoublingStatTypes", "random Minion Type", index_start=1, index_column="Index"
    ),
    "display_indexable_non_active_support": _lookup(
        "IndexableNonActiveSupportGems", "random Support Gem", index_column="Index"
    ),
    "fishing_lure_type": _lookup("FishingLureTypes", "random Fishing Lure", index_column="Index"),
    "fishing_hook_type": _lookup("FishingHookTypes", "random Fishing Hook", index_column="Index"),
    "elder_guardian_index": _lookup("ElderGuardians", "random Elder Guardian", index_start=1),
    "atlas_exile_citadel_index": _lookup(
        "AtlasExiles", "random Conqueror's Citadel", index_start=1, value_column="CitadelName"
    ),
}

_POE2 = {
    "ultimatum_wager_type_hash": _lookup(
        "UltimatumWagerTypes",
        index_column="HASH16",
        convert_type="short",
        value_column="DisplayText",
    ),
    "specific_skill": _lookup(
        "SkillGemsForUniqueStat",
        "Skill Name",
        index_column="Index",
        value_column="SkillGems",
        format_value=_skill_names,
    ),
    "passive_keystone_index": _lookup(
        "PassiveKeystoneList", "Keystone Passive Skill", index_start=1, value_column="DisplayText"
    ),
    "mages_legacy_index": _lookup(
        "UniqueMagesLegacy", "Utility Flask", index_start=1, value_column="DisplayText"
    ),
}


def _item_class_names(reader: RelationalReader) -> dict[str, str]:
    classes: dict[str, str] = {}
    for row in reader["ItemClasses.dat64"]:
        name = row["Name"]
        if not isinstance(name, str) or not name:
            continue
        for label in (row["Id"], name):
            if isinstance(label, str):
                classes[label.replace(" ", "")] = name
    return classes


def _drop_class_entry(
    mod: DatRecord, classes: dict[str, str], owner: str
) -> tuple[int, str] | None:
    mod_id = mod["Id"]
    if not isinstance(mod_id, str):
        return None
    match = re.fullmatch(r"DarkshrineDrop\d+Rare([A-Za-z]+)_*", mod_id)
    if not match or mod["Stat2Min"] != mod["Stat2Max"]:
        return None
    stat = mod["Stat2"]
    if not stat or _row_text(stat, "Id", "Stat2") != "unique_map_boss_class_of_rare_items_to_drop":
        return None
    key = mod["Stat2Min"]
    if not isinstance(key, int):
        raise TypeError(f"{owner}: drop class key is not an integer")
    name = classes.get(match[1], re.sub(r"(?<!^)(?=[A-Z])", " ", match[1]))
    return key, name


class _DropClass(TranslationQuantifier):
    """The rare-drop choice is not a row number in PoE 2 ItemClasses."""

    reader: RelationalReader

    def __init__(self, name: str, reader: RelationalReader) -> None:
        self.reader = reader
        super().__init__(id=name, handler=self.select)

    @cached_property
    def names(self) -> dict[int, str]:
        classes = _item_class_names(self.reader)
        names: dict[int, str] = {}
        for mod in self.reader["Mods.dat64"]:
            entry = _drop_class_entry(mod, classes, self.id)
            if entry is None:
                continue
            key, name = entry
            if names.setdefault(key, name) != name:
                raise ValueError(f"{self.id}: conflicting drop classes for {key}")
        return names

    def select(self, value: int) -> str:
        return self.names.get(value, f"&lt;item class {value}&gt;")

    @override
    def range_format(
        self,
        value: tuple[QuantifiedScalar, QuantifiedScalar],
        custom_formatter: Callable[[QuantifiedScalar], str] | None = None,
    ) -> str:
        return "&lt;random item class&gt;"


class _IndexedChoice(TranslationQuantifier):
    """Single rolls name an entry. A range selects one of several named effects."""

    label: str
    rows: Callable[[], Iterable[tuple[int, str]]]

    def __init__(
        self, name: str, label: str, rows: Callable[[], Iterable[tuple[int, str]]]
    ) -> None:
        self.label = label
        self.rows = rows
        super().__init__(id=name, handler=self.select)

    @cached_property
    def names(self) -> dict[int, str]:
        names: dict[int, str] = {}
        for index, name in self.rows():
            if not name or index in names:
                raise ValueError(f"{self.id}: missing or duplicate choice {index}")
            names[index] = name
        if sorted(names) != list(range(1, len(names) + 1)):
            raise ValueError(f"{self.id}: incomplete choice index")
        return names

    def select(self, value: int) -> str:
        if value not in self.names:
            raise ValueError(f"{self.id}: unknown choice {value}")
        return self.names[value]

    @override
    def range_format(
        self,
        value: tuple[QuantifiedScalar, QuantifiedScalar],
        custom_formatter: Callable[[QuantifiedScalar], str] | None = None,
    ) -> str:
        return self.label


def _install_text_quantifiers(relational_reader: RelationalReader) -> None:
    def reminder(key: str) -> str:
        return _text(
            relational_reader["ReminderText.dat64"].one("Id", key.strip())["Text"],
            "ReminderText",
        )

    def client_string(key: str) -> str:
        try:
            return _text(
                relational_reader["ClientStrings.dat64"].one("Id", key)["Text"],
                "ClientStrings",
            )
        except KeyError:
            warnings.warn(
                f'"{key}" not found in ClientStrings.dat. Check custom descriptions file.',
                TranslationWarning,
                stacklevel=2,
            )
            raise

    text = TranslationQuantifier.QuantifierTypes.STRING
    _register(TranslationQuantifier("reminderstring", type=text, handler=reminder))
    _register(TranslationQuantifier("custom_client_string", type=text, handler=client_string))


def _install_common(relational_reader: RelationalReader, *, is_1_0: bool) -> None:
    constants = relational_reader.specification.constants
    for name, factory in _COMMON.items():
        if name == "mod_value_to_item_class" and is_1_0:
            _register(_DropClass(name, relational_reader))
        elif name == "tempest_mod_text":
            generation = enum_member_value(constants, "MOD_GENERATION_TYPE", "TEMPEST")
            _register(factory(name, relational_reader, predicate=("GenerationType", generation)))
        else:
            _register(factory(name, relational_reader))


def _monster_mods(relational_reader: RelationalReader) -> Iterator[tuple[int, str]]:
    mods = relational_reader["Mods.dat64"].table_data
    for entry in relational_reader["IndexableMonsterMods.dat64"]:
        index = _integer(entry["ModsRow"], "ModsRow")
        if not 0 <= index < len(mods):
            raise ValueError(f"Unknown monster modifier row {index}")
        mod = mods[index]
        name = _text(mod["Id"] if mod["Name"] == "TBD" else mod["Name"], "Mods")
        yield _integer(entry["Index"], "Index"), name


def _affinities(relational_reader: RelationalReader, tier: str) -> Iterator[tuple[int, str]]:
    for entry in relational_reader["Affinities.dat64"]:
        if _row_text(entry["AffinityTier"], "Id", "AffinityTier") == tier:
            yield (
                _integer(entry["Unknown0"], "Unknown0"),
                _text(entry["Id"], "Affinities"),
            )


def _install_poe2_1_0(relational_reader: RelationalReader) -> None:
    _register(
        TQRelationalData(
            identifier="soul_entrapment_soul_name",
            relational_reader=relational_reader,
            table="UniqueSoulEntrapment.dat64",
            index_column="Unknown0",
            value_column="Id",
        )
    )
    _register(
        _IndexedChoice(
            "headhunter_indexable_monster_mod_name",
            "a specific Monster Modifier",
            partial(_monster_mods, relational_reader),
        )
    )
    # Affinity indices restart at one in each tier. The middle tier's
    # internal key is Medium, while all of its display names use Moderate.
    for tier, label in (
        ("Lesser", "Lesser"),
        ("Medium", "Moderate"),
        ("Greater", "Greater"),
    ):
        _register(
            _IndexedChoice(
                f"{tier.lower()}_affinity",
                f"a {label} Affinity",
                partial(_affinities, relational_reader, tier),
            )
        )
    _register(
        TQRelationalData(
            identifier="conquerors_reforge_currency_hash_index",
            relational_reader=relational_reader,
            table="ConquerorsCurrencyTypes.dat64",
            value_column="BaseItemType",
            format_value=_row_name,
            placeholder="&lt;Reforge Currency&gt;",
        )
    )


def _install_poe1(relational_reader: RelationalReader) -> None:
    for name, factory in _POE1.items():
        _register(factory(name, relational_reader))


def _install_poe2(relational_reader: RelationalReader) -> None:
    for name, factory in _POE2.items():
        _register(factory(name, relational_reader))


def install_data_dependant_quantifiers(relational_reader: RelationalReader) -> None:
    """Bind the applicable quantifiers without loading their tables."""
    spec = relational_reader.specification
    is_1_0 = spec.sequel == _POE2_SEQUEL and (getattr(spec, "poe2_patch", None) or ()) >= (
        1,
        0,
        0,
        1,
    )
    _install_text_quantifiers(relational_reader)
    _install_common(relational_reader, is_1_0=is_1_0)
    if spec.sequel == 1:
        _install_poe1(relational_reader)
    elif spec.sequel == _POE2_SEQUEL:
        # Patch-only names are not part of the unbound parser defaults.
        if is_1_0:
            _install_poe2_1_0(relational_reader)
        _install_poe2(relational_reader)


class _RoundedRate(TQNumberFormat):
    """Use decimal ties for client time units (117/min -> 2/s, 725ms -> 0.73s)."""

    @override
    def _format_number(self, v: QuantifiedScalar) -> str:
        if not self.dp:
            return super()._format_number(v)
        rounded = Decimal(str(v)).quantize(Decimal(1).scaleb(-self.dp), rounding=ROUND_HALF_UP)
        text = format(rounded, "f")
        return text if self.fixed else text.rstrip("0").rstrip(".")


def _precision_variants(name: str, *, divisor: int) -> None:
    """Register the four client suffixes in parser order, keeping fixed trailing zeros."""
    _register(TQNumberFormat(identifier=f"{name}_0dp", divisor=divisor, dp=0))
    formatter = (
        _RoundedRate
        if name in {"milliseconds_to_seconds", "per_minute_to_per_second"}
        else TQNumberFormat
    )
    for dp in (1, 2):
        _register(formatter(identifier=f"{name}_{dp}dp", divisor=divisor, dp=dp, fixed=True))
    _register(formatter(identifier=f"{name}_2dp_if_required", divisor=divisor, dp=2))


_register(TQNumberFormat("30%_of_value", multiplier=30, divisor=100))
_register(TQNumberFormat("60%_of_value", multiplier=60, divisor=100))
_register(TQNumberFormat("deciseconds_to_seconds", divisor=10))
_register(TQNumberFormat("divide_by_three", divisor=3))
_register(TQNumberFormat("divide_by_five", divisor=5))
_register(TQNumberFormat("divide_by_one_hundred", divisor=100))
_register(TQNumberFormat("divide_by_one_hundred_and_negate", divisor=-100))

_precision_variants("divide_by_one_hundred", divisor=100)
_register(TQNumberFormat("divide_by_two_0dp", divisor=2, dp=0))
_register(TQNumberFormat("divide_by_six", divisor=6))
_register(TQNumberFormat("divide_by_ten_0dp", divisor=10, dp=0))
_register(TQNumberFormat("divide_by_ten_1dp", divisor=10, dp=1, fixed=True))
_register(TQNumberFormat("divide_by_twelve", divisor=12))
_register(TQNumberFormat("divide_by_fifteen_0dp", divisor=15, dp=0))
_register(TQNumberFormat("divide_by_twenty_then_double_0dp", multiplier=2, divisor=20, dp=0))
_register(TQNumberFormat("milliseconds_to_seconds", divisor=1000))
_register(TQNumberFormat("milliseconds_to_seconds_halved", divisor=500))

_precision_variants("milliseconds_to_seconds", divisor=1000)
_register(TQNumberFormat("multiplicative_damage_modifier", addend=100))
_register(TQNumberFormat("multiplicative_permyriad_damage_modifier", divisor=100, addend=100))
_register(TQNumberFormat("multiply_by_four", multiplier=4))
_register(TQNumberFormat("multiply_by_four_and_", multiplier=4))
_register(TQNumberFormat("negate", multiplier=-1))
_register(TQNumberFormat("old_leech_percent", divisor=5))
_register(TQNumberFormat("old_leech_permyriad", divisor=500))


_register(_RoundedRate("per_minute_to_per_second", divisor=60, dp=1))

_precision_variants("per_minute_to_per_second", divisor=60)
_register(TQNumberFormat("permyriad_per_minute_to_%_per_second", divisor=6000, dp=1))
_register(TQNumberFormat("times_twenty", multiplier=20))
_register(TQNumberFormat("times_one_point_five", multiplier=1.5))
_register(TQNumberFormat("double", multiplier=2))
_register(TQNumberFormat("negate_and_double", multiplier=-2))
_register(TQNumberFormat("divide_by_four", divisor=4))
_register(TQNumberFormat("divide_by_ten_1dp_if_required", divisor=10, dp=1))
_register(TQNumberFormat("divide_by_fifty", divisor=50))
_register(TQNumberFormat("multiply_by_ten", multiplier=10))
_register(TQNumberFormat("multiply_by_one_hundred", multiplier=100))
_register(TQNumberFormat("divide_by_one_thousand", divisor=1000))
_register(TQNumberFormat("plus_two_hundred", addend=200))
_register(TQNumberFormat("divide_by_twenty", divisor=20))
_register(TQNumberFormat("locations_to_metres", divisor=10))
_register(TQNumberFormat("invert_chance", multiplier=-1, addend=100))

# One orbit spans 360 degrees; the client tooltip displays seconds per orbit.
_register(
    TQNumberFormat(
        "degrees_per_second_to_degrees_2dp_if_required", multiplier=360, exponent=-1, dp=2
    )
)
_register(TQNumberFormat("one_hundred_divide_by_value", multiplier=100, exponent=-1, dp=2))
_register(TQNumberFormat("add_one", addend=1))
_register(TQNumberFormat("subtract_one", addend=-1))
_register(TQNumberFormat("divide_by_ten_thousand_1dp", divisor=10000, dp=1))
_register(
    TranslationQuantifier(
        "canonical_line", type=TranslationQuantifier.QuantifierTypes.STRING, arg_size=0
    )
)
_register(
    TranslationQuantifier("markup", type=TranslationQuantifier.QuantifierTypes.STRING, arg_size=0)
)
_register(TranslationQuantifier("weapon_tree_unique_base_type_name"))
_register(TranslationQuantifier("canonical_stat"))

# This doesn't use a table lookup. Each value is mapped to a client string
# using hardcoded internal mapping in the game client.
_register(TranslationQuantifier("pelagic_pearl_slot"))

#
# Can be used in custom descriptions files
#
_register(
    TranslationQuantifier(
        "custom_hidden", type=TranslationQuantifier.QuantifierTypes.MARKER, arg_size=0
    )
)


def _identity(value: QuantifiedScalar) -> QuantifiedScalar:
    return value


_register(
    TranslationQuantifier(
        "custom_veiled", type=TranslationQuantifier.QuantifierTypes.STRING, handler=_identity
    )
)

#
# These are overwritten by install_data_dependant_quantifiers
#
_register(
    TranslationQuantifier("reminderstring", type=TranslationQuantifier.QuantifierTypes.STRING)
)
_register(
    TranslationQuantifier("custom_client_string", type=TranslationQuantifier.QuantifierTypes.STRING)
)

for _name in (*_COMMON, *_POE1, *_POE2):
    _register(
        TranslationQuantifier(
            id=_name, arg_size=3 if _name == "alternate_tree_version_keystone" else 1
        )
    )
