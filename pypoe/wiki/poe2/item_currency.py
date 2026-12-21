"""Currency, flask, liquid and map behavior for the PoE 2 item parser."""

from typing import TYPE_CHECKING, cast

from pypoe.export.draft import ItemHelp
from pypoe.game.formats.dat import DatRecord, IndexMap
from pypoe.wiki import item_fields
from pypoe.wiki.columns import Column
from pypoe.wiki.game_id import game_id
from pypoe.wiki.items import Component, poe2_component
from pypoe.wiki.poe2 import parser
from pypoe.wiki.poe2.item_constants import OPTIONAL_OMEN_CURRENCY
from pypoe.wiki.poe2.item_parser_base import ItemParserBase
from pypoe.wiki.poe2.item_rows import (
    RowLike,
    as_record,
    base_item_id,
    client_label,
    index_get,
    integer,
    lookup,
    number,
    required_record,
    row_values,
    rowid,
    rowlike,
    text,
)
from pypoe.wiki.poe2.skill_stats import record_slots_field, stat_amounts, value_list

if TYPE_CHECKING:
    from collections.abc import Mapping

    from pypoe.wiki.items import ItemBuilder
    from pypoe.wiki.selection import Row

_JEWEL_RADIUS_NORMAL = 3


class ItemCurrencyMixin(ItemParserBase):
    """Currency, flask and liquid-emotion components for the item parser."""

    _item_help: ItemHelp

    def _apply_flask_buffs(
        self: ItemBuilder,
        fields: dict[str, object],
        item: Row,
        linked: Row | None = None,
    ) -> bool:
        if (flask_row := as_record(linked)) is None:
            raise TypeError(f"Expected flask record, got {type(linked).__name__}")
        if not (buffs := record_slots_field(flask_row, "UtilityBuff")):
            return True

        parts: list[str] = []
        for buff in buffs:
            if buff is None:
                raise ValueError(f"Unresolved flask utility buff for {game_id(item)}")
            # Each buff owns its values, even when two buffs use the same stat.
            definition = required_record(buff, "BuffDefinition")
            flags = record_slots_field(definition, "GrantedFlags")
            stats = stat_amounts(
                "Flask buff",
                record_slots_field(definition, "StatsKeys") + flags,
                value_list(buff, "StatValues") + [1] * len(flags),
            )
            lines = self._get_stats(stats, stats.values(), translation_file="stat_descriptions.csd")
            if text_value := parser.process_keywords(self._format_lines(lines)):
                parts.append(text_value)
        fields["buff_stat_text"] = "<br>".join(parts)
        return True

    _type_forgemark: Component = poe2_component(
        "ConquerorsCurrencyTypes",
        Column("MinimumModLevel", "crafting_mod_level_min", when=bool),
        Column("MaximumItemLevel", "crafting_item_level_max", when=bool),
        missing="warn",
    )

    def _process_currency_text(self, infobox: dict[str, object]) -> None:
        for key in ("description", "help_text"):
            value = infobox.get(key)
            if isinstance(value, str) and value:
                infobox[key] = parser.process_keywords(
                    parser.parse_and_handle_description_tags(rr=self.rr, text=value)
                )

    def _stack_description(self) -> str:
        try:
            strings = self._index_for("ClientStrings.dat64", "Id")
            hint = as_record(strings.get("ItemDisplayStackDescription"))
        except FileNotFoundError, KeyError, AttributeError, TypeError:
            return ""
        return text(hint, "Text") if hint is not None else ""

    def _attach_stack_help(self, infobox: dict[str, object], currency_row: RowLike) -> None:
        # The client displays this separately from CurrencyItems.Directions.
        # Keep the wiki's choice of whether to include it in the tooltip.
        help_text = text(infobox, "help_text")
        if (
            help_text
            and number(currency_row, "StackSize") > 1
            and (description := self._stack_description())
        ):
            self._item_help = ItemHelp(expanded=help_text + " " + description)

    def _currency_extra(
        self,
        infobox: dict[str, object],
        base_item_type: Row,
        currency: object,
    ) -> bool:
        currency_row = as_record(currency)
        if currency_row is None:
            raise TypeError(f"Expected currency record, got {type(currency).__name__}")
        self._process_currency_text(infobox)
        self._attach_stack_help(infobox, currency_row)
        action = text(currency_row, "Action")
        if action and action.startswith("conquerors_reforge_"):
            cls = type(self)
            return bool(cls.forgemark(self, infobox, base_item_type))
        if action in {"use_liquid_emotion", "use_liquid_emotion_then_fracture"}:
            try:
                lines = self._liquid_emotion_outcomes(
                    base_item_type, fractured=action == "use_liquid_emotion_then_fracture"
                )
            except (FileNotFoundError, KeyError, ValueError) as exc:
                self._item_issue(f"Incomplete liquid emotion outcomes: {exc}")
            else:
                intro = text(infobox, "description")
                infobox["description"] = (intro + "<br><br>" if intro else "") + "<br>".join(lines)
        return True

    def _liquid_rows(self, item: Row) -> list[RowLike]:
        # Both ordinary and Time-Lost jewels have outcomes. Only the former
        # also have the amulet instilling component in BlightCraftingItems.
        if isinstance(item, DatRecord):
            index = self._index_for("LiquidEmotionOutcomes.dat64", "BaseItemType")
            return row_values(index_get(index, item))
        return [
            found
            for row in self.rr["LiquidEmotionOutcomes.dat64"]
            if lookup(row, "BaseItemType") == item and (found := rowlike(row)) is not None
        ]

    def _liquid_mod_text(self, mod: RowLike, strings: IndexMap, *, fractured: bool) -> str:
        stats = self._get_stats(
            mod=mod, retained_private=frozenset({"local_jewel_effect_base_radius"})
        )
        result = self._format_lines(stats)
        if not result:
            raise ValueError(f"no text for {game_id(mod)}")
        radius = integer(mod, "RadiusJewelType")
        if radius in {1, 2}:
            wrapper = client_label(
                strings,
                "ModStatJewelAddToSmall" if radius == 1 else "ModStatJewelAddToNotable",
            )
            if "{0}" not in wrapper:
                raise ValueError("missing radius stat placeholder")
            result = wrapper.replace("{0}", result)
        elif radius != _JEWEL_RADIUS_NORMAL:
            raise ValueError(f"unknown jewel radius type {radius}")
        # The wiki lists the roll text in plain language. Several
        # internal jewel keywords have no matching wiki article.
        result = parser.strip_keywords(result)
        if fractured:
            result = "{{c|fractured|" + result + "}}"
        return result

    def _liquid_lines(
        self,
        choices: Mapping[str, tuple[RowLike | None, RowLike | None]],
        strings: IndexMap,
        *,
        fractured: bool,
    ) -> list[str]:
        lines: list[str] = []
        for jewel, pair in choices.items():
            heading = jewel
            for slot, mod in zip(("Prefix", "Suffix"), pair, strict=True):
                if mod is None:
                    continue
                mod_text = self._liquid_mod_text(mod, strings, fractured=fractured)
                # Contempt mentions the opposite affix in its effect. Use the
                # outcome slot itself, including when the first slot is empty.
                affix = client_label(strings, "UnifiedCraftingCategory" + slot)
                lines.append(f"{client_label(strings, heading)} {affix}: {mod_text}")
                heading = "LiquidEmotionAllGemsEitherMod"
        return lines

    def _liquid_emotion_outcomes(self, item: Row, *, fractured: bool) -> list[str]:
        rows = self._liquid_rows(item)
        if len(rows) != 1:
            raise ValueError(f"expected one LiquidEmotionOutcomes row, found {len(rows)}")
        row = rows[0]
        strings = self._index_for("ClientStrings.dat64", "Id")
        choices: dict[str, tuple[RowLike | None, RowLike | None]] = {
            "LiquidEmotion" + attribute: (
                as_record(lookup(row, jewel + "Prefix")),
                as_record(lookup(row, jewel + "Suffix")),
            )
            for jewel, attribute in (
                ("Ruby", "Str"),
                ("Sapphire", "Int"),
                ("Emerald", "Dex"),
                ("Diamond", "Diamond"),
            )
        }
        # An absent Diamond outcome is significant even if the other three agree.
        first = choices["LiquidEmotionStr"]
        if all(pair == first for pair in choices.values()):
            choices = {"LiquidEmotionAllGems": first}
        lines = self._liquid_lines(choices, strings, fractured=fractured)
        if not lines:
            raise ValueError("no jewel modifiers")
        return lines

    _type_currency: Component = poe2_component(
        "CurrencyItems", *item_fields.currency(), extra=_currency_extra, missing="warn"
    )

    # Some classes contain both Stack components and unrelated items. Keep
    # any explicit CurrencyItems row, but do not require one for a definition
    # with a known alternative component and no Stack.
    _optional_currency: Component = poe2_component(
        "CurrencyItems", *item_fields.currency(), extra=_currency_extra, missing="ignore"
    )

    def currency_row_exists(self, base_item_type: Row) -> bool:
        try:
            return bool(
                self._index_for("CurrencyItems.dat64", "BaseItemType").get(rowid(base_item_type))
            )
        except FileNotFoundError, KeyError:
            return False

    def _type_omen_currency(
        self: ItemBuilder,
        fields: dict[str, object],
        item: Row,
        linked: Row | None = None,
    ) -> bool:
        del linked
        currency = cast("ItemCurrencyMixin", self)
        cls = type(currency)
        if base_item_id(item) in OPTIONAL_OMEN_CURRENCY and not currency.currency_row_exists(item):
            return bool(cls.optional_currency(self, fields, item))
        return bool(cls.currency_component(self, fields, item))

    _type_tiered_currency: Component = poe2_component(
        "TieredCurrency",
        Column("MinimumModLevel", "crafting_mod_level_min", when=bool),
        missing="ignore",
    )

    _type_liquid_emotion: Component = poe2_component(
        "BlightCraftingItems",
        Column("Tier", "liquid_emotion_tier"),
        Column("EnchantedMod", "liquid_emotion_mod", game_id, when=bool),
        missing="ignore",
    )

    _type_abyss_bones: Component = poe2_component(
        "AbyssBenchTicketTypes",
        Column("MinimumModLevel", "crafting_mod_level_min", when=bool),
        Column("MaximumItemLevel", "crafting_item_level_max", when=bool),
        missing="ignore",
    )

    forgemark: Component = _type_forgemark
    flask_buffs: Component = _apply_flask_buffs
    currency_component: Component = _type_currency
    optional_currency: Component = _optional_currency
    tiered_currency: Component = _type_tiered_currency
    liquid_emotion: Component = _type_liquid_emotion
    abyss_bones: Component = _type_abyss_bones
    omen_currency: Component = _type_omen_currency
