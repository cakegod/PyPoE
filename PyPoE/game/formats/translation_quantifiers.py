"""Data-dependent translation quantifiers shared by both games."""

from PyPoE.game.formats.dat import RelationalReader
from PyPoE.game.formats.translations import (
    TQClientString,
    TQRelationalData,
    TQReminderString,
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
