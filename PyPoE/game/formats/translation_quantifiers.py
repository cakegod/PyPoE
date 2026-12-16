"""Data-dependent translation quantifiers shared by both games."""

import re
from decimal import ROUND_HALF_UP, Decimal
from functools import cached_property, partial

from PyPoE.game.formats.dat import RelationalReader
from PyPoE.game.formats.translations import (
    TQClientString,
    TQNumberFormat,
    TQRelationalData,
    TQReminderString,
    TranslationQuantifier,
    TranslationQuantifierHandler,
    enum_member_value,
)

__all__ = ["install_data_dependant_quantifiers"]


# Registration order is parser order. Bind a fresh handler per reader; the
# same names are recognized even before a reader is installed.
_COMMON = {
    "mod_value_to_item_class": partial(
        TQRelationalData, table="ItemClasses.dat64", placeholder="&lt;random item class&gt;"
    ),
    "tempest_mod_text": partial(
        TQRelationalData, table="Mods.dat64", placeholder="&lt;random Tempest modifier&gt;"
    ),
    "tree_expansion_jewel_passive": partial(
        TQRelationalData, table="PassiveTreeExpansionJewelSizes.dat64"
    ),
    "passive_hash": partial(
        TQRelationalData,
        table="PassiveSkills.dat64",
        index_column="PassiveSkillGraphId",
        convert_type="short",
        placeholder="&lt;random Passive Skill&gt;",
    ),
}

# TODO: display_indexable_* and alternate_tree_version_keystone take two
# and three stat indexes respectively. Keep the current single index.
_POE1 = {
    "display_indexable_support": partial(
        TQRelationalData,
        table="IndexableSupportGems.dat64",
        index_column="Index",
        placeholder="&lt;random Support Gem&gt;",
    ),
    "affliction_reward_type": partial(
        TQRelationalData,
        table="AfflictionRewardTypeVisuals.dat64",
        index_column="AfflictionRewardTypes",
        placeholder="&lt;Delirium reward&gt;",
    ),
    "display_indexable_skill": partial(
        TQRelationalData,
        table="IndexableSkillGems.dat64",
        index_column="Index",
        placeholder="&lt;random Skill&gt;",
    ),
    "alternate_tree_version_name": partial(TQRelationalData, table="AlternateTreeVersions.dat64"),
    "alternate_tree_version_keystone": partial(
        TQRelationalData,
        table="AlternateTreeVersionKeystones.dat64",
        index_column="StatValue",
        placeholder="&lt;random Historical Figure&gt;",
    ),
    "passive_jewel_radius": partial(
        TQRelationalData,
        table="PassiveJewelRadii.dat64",
        index_start=1,
        value_column="ClientString",
        format_value=lambda v: v["Text"],
    ),
    "shaper_apparition_ability": partial(
        TQRelationalData,
        table="ShaperApparitionAbility.dat64",
        index_start=1,
        index_column="Index",
        placeholder="&lt;random Shaper Memory Skill&gt;",
    ),
    "minion_doubling_type": partial(
        TQRelationalData,
        table="MinionDoublingStatTypes.dat64",
        index_start=1,
        index_column="Index",
        placeholder="&lt;random Minion Type&gt;",
    ),
    "display_indexable_non_active_support": partial(
        TQRelationalData,
        table="IndexableNonActiveSupportGems.dat64",
        index_column="Index",
        placeholder="&lt;random Support Gem&gt;",
    ),
    "fishing_lure_type": partial(
        TQRelationalData,
        table="FishingLureTypes.dat64",
        index_column="Index",
        placeholder="&lt;random Fishing Lure&gt;",
    ),
    "fishing_hook_type": partial(
        TQRelationalData,
        table="FishingHookTypes.dat64",
        index_column="Index",
        placeholder="&lt;random Fishing Hook&gt;",
    ),
    "elder_guardian_index": partial(
        TQRelationalData,
        table="ElderGuardians.dat64",
        index_start=1,
        placeholder="&lt;random Elder Guardian&gt;",
    ),
    "atlas_exile_citadel_index": partial(
        TQRelationalData,
        table="AtlasExiles.dat64",
        index_start=1,
        value_column="CitadelName",
        placeholder="&lt;random Conqueror's Citadel&gt;",
    ),
}

_POE2 = {
    "ultimatum_wager_type_hash": partial(
        TQRelationalData,
        table="UltimatumWagerTypes.dat64",
        index_column="HASH16",
        convert_type="short",
        value_column="DisplayText",
    ),
    "specific_skill": partial(
        TQRelationalData,
        table="SkillGemsForUniqueStat.dat64",
        index_column="Index",
        value_column="SkillGems",
        placeholder="&lt;Skill Name&gt;",
        format_value=lambda r: " and ".join(skill["BaseItemType"]["Name"] for skill in r),
    ),
    "passive_keystone_index": partial(
        TQRelationalData,
        table="PassiveKeystoneList.dat64",
        index_start=1,
        value_column="DisplayText",
        placeholder="&lt;Keystone Passive Skill&gt;",
    ),
    "mages_legacy_index": partial(
        TQRelationalData,
        table="UniqueMagesLegacy.dat64",
        index_start=1,
        value_column="DisplayText",
        placeholder="&lt;Utility Flask&gt;",
    ),
}


class _DropClass(TranslationQuantifier):
    """The rare-drop choice is not a row number in PoE 2 ItemClasses."""

    def __init__(self, name, reader):
        self.reader = reader
        super().__init__(id=name, handler=self.select)

    @cached_property
    def names(self):
        # Each fixed roll names its class in the client ID. The choice IDs
        # have gaps and may refer to a category (Shields) with no single row.
        classes = {
            label.replace(" ", ""): row["Name"]
            for row in self.reader["ItemClasses.dat64"]
            for label in (row["Id"], row["Name"])
            if row["Name"]
        }
        names = {}
        for mod in self.reader["Mods.dat64"]:
            match = re.fullmatch(r"DarkshrineDrop\d+Rare([A-Za-z]+)_*", mod["Id"])
            if not match or mod["Stat2Min"] != mod["Stat2Max"]:
                continue
            stat = mod["Stat2"]
            if not stat or stat["Id"] != "unique_map_boss_class_of_rare_items_to_drop":
                continue
            key = mod["Stat2Min"]
            name = classes.get(match[1], re.sub(r"(?<!^)(?=[A-Z])", " ", match[1]))
            if names.setdefault(key, name) != name:
                raise ValueError(f"{self.id}: conflicting drop classes for {key}")
        return names

    def select(self, value):
        return self.names.get(value, f"&lt;item class {value}&gt;")

    def range_format(self, value, custom_formatter=None):
        return "&lt;random item class&gt;"


class _IndexedChoice(TranslationQuantifier):
    """Single rolls name an entry. A range selects one of several named effects."""

    def __init__(self, name, label, rows):
        self.label = label
        self.rows = rows
        super().__init__(id=name, handler=self.select)

    @cached_property
    def names(self):
        names = {}
        for index, name in self.rows():
            if not name or index in names:
                raise ValueError(f"{self.id}: missing or duplicate choice {index}")
            names[index] = name
        if sorted(names) != list(range(1, len(names) + 1)):
            raise ValueError(f"{self.id}: incomplete choice index")
        return names

    def select(self, value):
        if value not in self.names:
            raise ValueError(f"{self.id}: unknown choice {value}")
        return self.names[value]

    def range_format(self, value, custom_formatter=None):
        return self.label


def install_data_dependant_quantifiers(relational_reader: RelationalReader):
    """Bind the applicable quantifiers without loading their tables."""
    spec = relational_reader.specification
    constants = spec.constants
    is_1_0 = spec.sequel == 2 and (getattr(spec, "poe2_patch", None) or ()) >= (1, 0, 0, 1)
    TQReminderString(relational_reader=relational_reader)
    TQClientString(id="custom_client_string", relational_reader=relational_reader)
    for name, factory in _COMMON.items():
        if name == "mod_value_to_item_class" and is_1_0:
            _DropClass(name, relational_reader)
        elif name == "tempest_mod_text":
            generation = enum_member_value(constants, "MOD_GENERATION_TYPE", "TEMPEST")
            factory(name, relational_reader, predicate=("GenerationType", generation))
        else:
            factory(name, relational_reader)
    if spec.sequel == 1:
        for name, factory in _POE1.items():
            factory(name, relational_reader)

    # Patch-only names are not part of the unbound parser defaults.
    if spec.sequel == 2:
        if is_1_0:
            TQRelationalData(
                id="soul_entrapment_soul_name",
                relational_reader=relational_reader,
                table="UniqueSoulEntrapment.dat64",
                index_column="Unknown0",
                value_column="Id",
            )

            def monster_mods():
                mods = relational_reader["Mods.dat64"].table_data
                for entry in relational_reader["IndexableMonsterMods.dat64"]:
                    index = entry["ModsRow"]
                    if not 0 <= index < len(mods):
                        raise ValueError(f"Unknown monster modifier row {index}")
                    mod = mods[index]
                    yield entry["Index"], mod["Id"] if mod["Name"] == "TBD" else mod["Name"]

            _IndexedChoice(
                "headhunter_indexable_monster_mod_name", "a specific Monster Modifier", monster_mods
            )

            def affinities(tier):
                for entry in relational_reader["Affinities.dat64"]:
                    if entry["AffinityTier"]["Id"] == tier:
                        yield entry["Unknown0"], entry["Id"]

            # Affinity indices restart at one in each tier. The middle tier's
            # internal key is Medium, while all of its display names use Moderate.
            for tier, label in (
                ("Lesser", "Lesser"),
                ("Medium", "Moderate"),
                ("Greater", "Greater"),
            ):
                _IndexedChoice(
                    f"{tier.lower()}_affinity", f"a {label} Affinity", partial(affinities, tier)
                )

            TQRelationalData(
                id="conquerors_reforge_currency_hash_index",
                relational_reader=relational_reader,
                table="ConquerorsCurrencyTypes.dat64",
                value_column="BaseItemType",
                format_value=lambda row: row["Name"],
                placeholder="<Reforge Currency>",
            )

        for name, factory in _POE2.items():
            factory(name, relational_reader)

    TranslationQuantifierHandler.init()


class _RoundedRate(TQNumberFormat):
    """Use decimal ties for client time units (117/min -> 2/s, 725ms -> 0.73s)."""

    def format(self, v):
        if not self.dp:
            return super().format(v)
        rounded = Decimal(str(v)).quantize(Decimal(1).scaleb(-self.dp), rounding=ROUND_HALF_UP)
        text = format(rounded, "f")
        return text if self.fixed else text.rstrip("0").rstrip(".")


def _precision_variants(name: str, *, divisor: int) -> None:
    """Register the four client suffixes in parser order, keeping fixed trailing zeros."""
    TQNumberFormat(id=f"{name}_0dp", divisor=divisor, dp=0)
    formatter = _RoundedRate if name == "milliseconds_to_seconds" else TQNumberFormat
    for dp in (1, 2):
        formatter(id=f"{name}_{dp}dp", divisor=divisor, dp=dp, fixed=True)
    formatter(id=f"{name}_2dp_if_required", divisor=divisor, dp=2)


TQNumberFormat(
    id="30%_of_value",
    multiplier=30,
    divisor=100,
)

TQNumberFormat(
    id="60%_of_value",
    multiplier=60,
    divisor=100,
)

TQNumberFormat(
    id="deciseconds_to_seconds",
    divisor=10,
)

TQNumberFormat(
    id="divide_by_three",
    divisor=3,
)

TQNumberFormat(
    id="divide_by_five",
    divisor=5,
)

TQNumberFormat(
    id="divide_by_one_hundred",
    divisor=100,
)

TQNumberFormat(
    id="divide_by_one_hundred_and_negate",
    divisor=-100,
)

_precision_variants("divide_by_one_hundred", divisor=100)

TQNumberFormat(
    id="divide_by_two_0dp",
    divisor=2,
    dp=0,
)

TQNumberFormat(
    id="divide_by_six",
    divisor=6,
)

TQNumberFormat(
    id="divide_by_ten_0dp",
    divisor=10,
    dp=0,
)

TQNumberFormat(
    id="divide_by_ten_1dp",
    divisor=10,
    dp=1,
    fixed=True,
)

TQNumberFormat(
    id="divide_by_twelve",
    divisor=12,
)

TQNumberFormat(
    id="divide_by_fifteen_0dp",
    divisor=15,
    dp=0,
)

TQNumberFormat(
    id="divide_by_twenty_then_double_0dp",
    multiplier=2,
    divisor=20,
    dp=0,
)

TQNumberFormat(
    id="milliseconds_to_seconds",
    divisor=1000,
)

TQNumberFormat(
    id="milliseconds_to_seconds_halved",
    divisor=500,
)

_precision_variants("milliseconds_to_seconds", divisor=1000)

TQNumberFormat(
    id="multiplicative_damage_modifier",
    addend=100,
)

TQNumberFormat(
    id="multiplicative_permyriad_damage_modifier",
    divisor=100,
    addend=100,
)

TQNumberFormat(
    id="multiply_by_four",
    multiplier=4,
)

TQNumberFormat(
    id="multiply_by_four_and_",
    multiplier=4,
)

TQNumberFormat(
    id="negate",
    multiplier=-1,
)

TQNumberFormat(
    id="old_leech_percent",
    divisor=5,
)

TQNumberFormat(
    id="old_leech_permyriad",
    divisor=500,
)


_RoundedRate(id="per_minute_to_per_second", divisor=60, dp=1)

_precision_variants("per_minute_to_per_second", divisor=60)

TQNumberFormat(
    id="permyriad_per_minute_to_%_per_second",
    divisor=6000,
    dp=1,
)

TQNumberFormat(
    id="times_twenty",
    multiplier=20,
)

TQNumberFormat(
    id="times_one_point_five",
    multiplier=1.5,
)

TQNumberFormat(
    id="double",
    multiplier=2,
)

TQNumberFormat(
    id="negate_and_double",
    multiplier=-2,
)

TQNumberFormat(
    id="divide_by_four",
    divisor=4,
)

TQNumberFormat(
    id="divide_by_ten_1dp_if_required",
    divisor=10,
    dp=1,
)

TQNumberFormat(
    id="divide_by_fifty",
    divisor=50,
)

TQNumberFormat(
    id="multiply_by_ten",
    multiplier=10,
)

TQNumberFormat(
    id="multiply_by_one_hundred",
    multiplier=100,
)

TQNumberFormat(
    id="divide_by_one_thousand",
    divisor=1000,
)

TQNumberFormat(
    id="plus_two_hundred",
    addend=200,
)

TQNumberFormat(
    id="divide_by_twenty",
    divisor=20,
)

TQNumberFormat(
    id="locations_to_metres",
    divisor=10,
)

TQNumberFormat(
    id="invert_chance",
    multiplier=-1,
    addend=100,
)

# One orbit spans 360 degrees; the client tooltip displays seconds per orbit.
TQNumberFormat(
    id="degrees_per_second_to_degrees_2dp_if_required",
    multiplier=360,
    exponent=-1,
    dp=2,
)

TQNumberFormat(
    id="one_hundred_divide_by_value",
    multiplier=100,
    exponent=-1,
    dp=2,
)

TQNumberFormat(
    id="add_one",
    addend=1,
)

TQNumberFormat(
    id="subtract_one",
    addend=-1,
)

TQNumberFormat(
    id="divide_by_ten_thousand_1dp",
    divisor=10000,
    dp=1,
)

TranslationQuantifier(
    id="canonical_line",
    type=TranslationQuantifier.QuantifierTypes.STRING,
    arg_size=0,
)

TranslationQuantifier(
    id="markup",
    type=TranslationQuantifier.QuantifierTypes.STRING,
    arg_size=0,
)

TranslationQuantifier(
    id="weapon_tree_unique_base_type_name",
)

TranslationQuantifier(
    id="canonical_stat",
)

# This doesn't use a table lookup. Each value is mapped to a client string
# using hardcoded internal mapping in the game client.
TranslationQuantifier(
    id="pelagic_pearl_slot",
)

#
# Can be used in custom descriptions files
#
TranslationQuantifier(
    id="custom_hidden",
    type=TranslationQuantifier.QuantifierTypes.MARKER,
    arg_size=0,
)

TranslationQuantifier(
    id="custom_veiled",
    type=TranslationQuantifier.QuantifierTypes.STRING,
    handler=lambda v: v,
)

#
# These are overwritten by install_data_dependant_quantifiers
#
TranslationQuantifier(
    id="reminderstring",
    type=TranslationQuantifier.QuantifierTypes.STRING,
)

TranslationQuantifier(
    id="custom_client_string",
    type=TranslationQuantifier.QuantifierTypes.STRING,
)

for _name in (*_COMMON, *_POE1, *_POE2):
    TranslationQuantifier(id=_name)
TranslationQuantifierHandler.init()
