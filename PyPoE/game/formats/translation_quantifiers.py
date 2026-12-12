"""Data-dependent translation quantifiers shared by both games."""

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


def install_data_dependant_quantifiers(relational_reader: RelationalReader):
    """
    Install data dependant quantifiers into this class.

    Parameters
    ----------
    relational_reader : RelationalReader
        :class:`RelationalReader` instance to read the required game data
        files from.
    """

    constants = relational_reader.specification.constants

    TQReminderString(relational_reader=relational_reader)

    # Can be used in custom descriptions files to get stat description from a client string
    TQClientString(
        id="custom_client_string",
        relational_reader=relational_reader,
    )

    TQRelationalData(
        id="mod_value_to_item_class",
        relational_reader=relational_reader,
        table="ItemClasses.dat64",
        placeholder="&lt;random item class&gt;",
    )

    TQRelationalData(
        id="tempest_mod_text",
        relational_reader=relational_reader,
        table="Mods.dat64",
        predicate=(
            "GenerationType",
            enum_member_value(constants, "MOD_GENERATION_TYPE", "TEMPEST"),
        ),
        placeholder="&lt;random Tempest modifier&gt;",
    )

    TQRelationalData(
        id="tree_expansion_jewel_passive",
        relational_reader=relational_reader,
        table="PassiveTreeExpansionJewelSizes.dat64",
    )

    TQRelationalData(
        id="passive_hash",
        relational_reader=relational_reader,
        table="PassiveSkills.dat64",
        index_column="PassiveSkillGraphId",
        convert_type="short",
        placeholder="&lt;random Passive Skill&gt;",
    )

    # PoE1
    if relational_reader.specification.sequel == 1:
        # TODO: This quantifier is supposed to take 2 stat index arguments, but this doesn't work yet.
        TQRelationalData(
            id="display_indexable_support",
            relational_reader=relational_reader,
            table="IndexableSupportGems.dat64",
            index_column="Index",
            placeholder="&lt;random Support Gem&gt;",
            # arg_size=2,
        )

        TQRelationalData(
            id="affliction_reward_type",
            relational_reader=relational_reader,
            table="AfflictionRewardTypeVisuals.dat64",
            index_column="AfflictionRewardTypes",
            placeholder="&lt;Delirium reward&gt;",
        )

        # TODO: This quantifier is supposed to take 2 stat index arguments, but this doesn't work yet.
        TQRelationalData(
            id="display_indexable_skill",
            relational_reader=relational_reader,
            table="IndexableSkillGems.dat64",
            index_column="Index",
            placeholder="&lt;random Skill&gt;",
            # arg_size=2,
        )

        TQRelationalData(
            id="alternate_tree_version_name",
            relational_reader=relational_reader,
            table="AlternateTreeVersions.dat64",
            value_column="Name",
        )

        # TODO: This quantifier is supposed to take 3 stat index arguments, but this doesn't work yet.
        TQRelationalData(
            id="alternate_tree_version_keystone",
            relational_reader=relational_reader,
            table="AlternateTreeVersionKeystones.dat64",
            index_column="StatValue",
            placeholder="&lt;random Historical Figure&gt;",
            # arg_size=3,
        )

        TQRelationalData(
            id="passive_jewel_radius",
            relational_reader=relational_reader,
            table="PassiveJewelRadii.dat64",
            index_start=1,
            value_column="ClientString",
            # placeholder="&lt;random Jewel radius&gt;",
            format_value=lambda v: v["Text"],
        )

        TQRelationalData(
            id="shaper_apparition_ability",
            relational_reader=relational_reader,
            table="ShaperApparitionAbility.dat64",
            index_start=1,
            index_column="Index",
            value_column="Name",
            placeholder="&lt;random Shaper Memory Skill&gt;",
        )

        TQRelationalData(
            id="minion_doubling_type",
            relational_reader=relational_reader,
            table="MinionDoublingStatTypes.dat64",
            index_start=1,
            index_column="Index",
            value_column="Name",
            placeholder="&lt;random Minion Type&gt;",
        )

        # TODO: This quantifier is supposed to take 2 stat index arguments, but this doesn't work yet.
        TQRelationalData(
            id="display_indexable_non_active_support",
            relational_reader=relational_reader,
            table="IndexableNonActiveSupportGems.dat64",
            index_column="Index",
            placeholder="&lt;random Support Gem&gt;",
            # arg_size=2,
        )

        TQRelationalData(
            id="fishing_lure_type",
            relational_reader=relational_reader,
            table="FishingLureTypes.dat64",
            index_column="Index",
            value_column="Name",
            placeholder="&lt;random Fishing Lure&gt;",
        )

        TQRelationalData(
            id="fishing_hook_type",
            relational_reader=relational_reader,
            table="FishingHookTypes.dat64",
            index_column="Index",
            value_column="Name",
            placeholder="&lt;random Fishing Hook&gt;",
        )

        TQRelationalData(
            id="elder_guardian_index",
            relational_reader=relational_reader,
            table="ElderGuardians.dat64",
            index_start=1,
            value_column="Name",
            placeholder="&lt;random Elder Guardian&gt;",
        )

        TQRelationalData(
            id="atlas_exile_citadel_index",
            relational_reader=relational_reader,
            table="AtlasExiles.dat64",
            index_start=1,
            value_column="CitadelName",
            placeholder="&lt;random Conqueror's Citadel&gt;",
        )

    # PoE2
    if relational_reader.specification.sequel == 2:
        patch = getattr(relational_reader.specification, "poe2_patch", None) or ()
        is_1_0 = patch >= (1, 0, 0, 1)
        if is_1_0:
            TQRelationalData(
                id="soul_entrapment_soul_name",
                relational_reader=relational_reader,
                table="SoulCores.dat64",
                value_column="BaseItemType",
                format_value=lambda row: row["Name"],
                placeholder="<Soul Core>",
            )

            def indexable_monster_mod_name(row: int) -> str:
                try:
                    return relational_reader["Mods.dat64"].table_data[row]["Name"]
                except (IndexError, KeyError, TypeError):
                    return "<Monster Mod>"

            for quantifier_id in (
                "headhunter_indexable_monster_mod_name",
                "lesser_affinity",
                "medium_affinity",
                "greater_affinity",
            ):
                TQRelationalData(
                    id=quantifier_id,
                    relational_reader=relational_reader,
                    table="IndexableMonsterMods.dat64",
                    index_column="Index",
                    value_column="ModsRow",
                    format_value=indexable_monster_mod_name,
                    placeholder="<Monster Mod>",
                )

            TQRelationalData(
                id="conquerors_reforge_currency_hash_index",
                relational_reader=relational_reader,
                table="ConquerorsCurrencyTypes.dat64",
                value_column="BaseItemType",
                format_value=lambda row: row["Name"],
                placeholder="<Reforge Currency>",
            )

        TQRelationalData(
            id="ultimatum_wager_type_hash",
            relational_reader=relational_reader,
            table="UltimatumWagerTypes.dat64",
            index_column="HASH16",
            value_column="DisplayText",
        )

        TQRelationalData(
            id="specific_skill",
            relational_reader=relational_reader,
            table="SkillGemsForUniqueStat.dat64",
            index_column="Index",
            value_column="SkillGems",
            format_value=lambda r: " and ".join(skill["BaseItemType"]["Name"] for skill in r),
        )

        TQRelationalData(
            id="passive_keystone_index",
            relational_reader=relational_reader,
            table="PassiveKeystoneList.dat64",
            index_start=1,
            value_column="DisplayText",
            placeholder="&lt;Keystone Passive Skill&gt;",
        )

        TQRelationalData(
            id="mages_legacy_index",
            relational_reader=relational_reader,
            table="UniqueMagesLegacy.dat64",
            index_start=1,
            value_column="DisplayText",
            placeholder="Legacy of &lt;Utility Flask&gt;",
        )

    TranslationQuantifierHandler.init()


#


# Translation Quantifiers
#

# Notes:
# * It's hardly possible to reverse rounding accurately


"""
TranslationQuantifier(
    id='',
    handler=lambda v: ,
)
"""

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

TQNumberFormat(
    id="divide_by_one_hundred_0dp",
    divisor=100,
    dp=0,
)

TQNumberFormat(
    id="divide_by_one_hundred_1dp",
    divisor=100,
    dp=1,
    fixed=True,
)
TQNumberFormat(
    id="divide_by_one_hundred_2dp",
    divisor=100,
    dp=2,
    fixed=True,
)

TQNumberFormat(
    id="divide_by_one_hundred_2dp_if_required",
    divisor=100,
    dp=2,
)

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

TQNumberFormat(
    id="milliseconds_to_seconds_0dp",
    divisor=1000,
    dp=0,
)
TQNumberFormat(
    id="milliseconds_to_seconds_1dp",
    divisor=1000,
    dp=1,
    fixed=True,
)

TQNumberFormat(
    id="milliseconds_to_seconds_2dp",
    divisor=1000,
    dp=2,
    fixed=True,
)

TQNumberFormat(
    id="milliseconds_to_seconds_2dp_if_required",
    divisor=1000,
    dp=2,
)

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

TQNumberFormat(
    id="per_minute_to_per_second",
    divisor=60,
    dp=1,
)

TQNumberFormat(
    id="per_minute_to_per_second_0dp",
    divisor=60,
    dp=0,
)

TQNumberFormat(
    id="per_minute_to_per_second_1dp",
    divisor=60,
    dp=1,
    fixed=True,
)

TQNumberFormat(
    id="per_minute_to_per_second_2dp",
    divisor=60,
    dp=2,
    fixed=True,
)

TQNumberFormat(
    id="per_minute_to_per_second_2dp_if_required",
    divisor=60,
    dp=2,
)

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

TranslationQuantifier(
    id="mod_value_to_item_class",
)

TranslationQuantifier(
    id="tempest_mod_text",
)

TranslationQuantifier(
    id="tree_expansion_jewel_passive",
)

TranslationQuantifier(
    id="passive_hash",
)

TranslationQuantifier(
    id="display_indexable_support",
)

TranslationQuantifier(
    id="affliction_reward_type",
)

TranslationQuantifier(
    id="display_indexable_skill",
)

TranslationQuantifier(
    id="alternate_tree_version_name",
)

TranslationQuantifier(
    id="alternate_tree_version_keystone",
)

TranslationQuantifier(
    id="passive_jewel_radius",
)

TranslationQuantifier(
    id="shaper_apparition_ability",
)

TranslationQuantifier(
    id="minion_doubling_type",
)

TranslationQuantifier(
    id="display_indexable_non_active_support",
)

TranslationQuantifier(
    id="fishing_lure_type",
)

TranslationQuantifier(
    id="fishing_hook_type",
)

TranslationQuantifier(
    id="elder_guardian_index",
)

TranslationQuantifier(
    id="atlas_exile_citadel_index",
)

TranslationQuantifier(
    id="ultimatum_wager_type_hash",
)

TranslationQuantifier(
    id="specific_skill",
)

TranslationQuantifier(
    id="passive_keystone_index",
)

TranslationQuantifier(
    id="mages_legacy_index",
)

TranslationQuantifierHandler.init()
