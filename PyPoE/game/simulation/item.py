"""Utilities for dealing with items

Utilities for dealing with items.

.. todo::

    * ValueError -> ParserError?

Documentation
===============================================================================

.. autoclass:: ItemParser

.. autoclass:: ItemSocket

.. autoclass:: ITEM_TYPES
"""

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import Enum
from typing import TypeVar

from PyPoE.game.constants import poe1 as constants

__all__ = ["ItemParser"]

ValueConverter = Callable[[str], object]
"""Turns the text matched for an item field into the value stored on the parser."""


@dataclass(frozen=True, slots=True)
class FieldHandler:
    """
    How to recognise and convert a single field of the copied item text.

    Attributes
    ----------
    converter : ValueConverter
        Callable turning the matched text into the parsed value, i.e. ``int``,
        ``float`` or one of the ``_parse_*`` helpers.
    label : str or None
        Fixed label of a ``<label>: <value>`` line. Used to build the regular
        expression of the field.
    pattern : str or None
        Full regular expression containing a named group called after the
        field. Used instead of label for lines that are not simple labels.
    """

    converter: ValueConverter
    label: str | None = None
    pattern: str | None = None

    def expression(self, field: str) -> str:
        """
        Returns the regular expression matching the value of the given field.

        Parameters
        ----------
        field : str
            Name of the field; also the name of the group the value is in

        Returns
        -------
        str
            regular expression with a group called ``field``
        """
        if self.pattern is not None:
            return self.pattern
        if self.label is not None:
            return r"%s: (?P<%s>.*)$" % (self.label, field)
        raise ValueError(f'Field "{field}" has neither a label nor a pattern')


def _parse_percent_int(value: str) -> int:
    """Parses a percentage into a whole number, i.e. ``+15%`` into ``15``."""
    return int(value.strip("%"))


def _parse_percent_float(value: str) -> float:
    """Parses a percentage into a float, i.e. ``6.50%`` into ``6.5``."""
    return float(value.strip("%"))


def _parse_seconds_float(value: str) -> float:
    """Parses a duration, i.e. ``1.00 sec`` into ``1.0`` seconds."""
    return float(value.strip(" sec"))


def _parse_percent_fraction(value: str) -> float:
    """Parses a percentage into its fraction, i.e. ``120%`` into ``1.2``."""
    return int(value.strip("%")) / 100


def _parse_damage_range(value: str) -> list[int]:
    """Parses a min/max damage range, i.e. ``38-57`` into ``[38, 57]``."""
    return [int(part) for part in value.split("-")]


def _parse_elemental_damage(value: str) -> list[list[int]]:
    """Parses the comma separated damage ranges, i.e. ``24-43, 6-65``."""
    return [_parse_damage_range(part) for part in value.split(", ")]


def _parse_slash_ints(value: str) -> list[int]:
    """Parses a ``current/total`` pair, i.e. ``6.773/49.725`` into ``[6773, 49725]``."""
    return [int(part.replace(".", "")) for part in value.split("/")]


def _parse_gem_tags(value: str) -> list[str]:
    """Parses the comma separated gem tags, i.e. ``Cast, AoE, Duration``."""
    return value.split(", ")


_HandlerKey = TypeVar("_HandlerKey")


def _build_fields_pattern(fields: Mapping[str, FieldHandler]) -> re.Pattern[str]:
    """Compiles a single regular expression matching any of the given fields."""
    return re.compile(
        "|".join(handler.expression(field) for field, handler in fields.items()),
        re.MULTILINE | re.UNICODE,
    )


def _build_handler_patterns(
    handlers: Mapping[_HandlerKey, Mapping[str, FieldHandler]],
) -> dict[_HandlerKey, re.Pattern[str]]:
    """Compiles one regular expression per handler group, i.e. per item type."""
    return {key: _build_fields_pattern(fields) for key, fields in handlers.items()}


def _compile_fields(fields: Mapping[str, FieldHandler]) -> dict[str, re.Pattern[str]]:
    """Compiles one regular expression per field, keyed by field name."""
    return {
        field: re.compile(handler.expression(field), re.UNICODE)
        for field, handler in fields.items()
    }


class ITEM_TYPES(Enum):
    ITEM = 0
    GEM = 1
    CURRENCY = 2


class ItemSocket:
    """

    Attributes
    ----------
    'index' : int
        Index (position) of the socket
    'colour' : SOCKET_COLOUR
        Colour of the socket
    """

    __slots__ = ("index", "colour")

    def __init__(self, index, colour):
        self.index = index
        self.colour = colour

    def __repr__(self):
        return "ItemSocket(%s, %s)" % (self.index, repr(self.colour))

    def __eq__(self, other):
        if not isinstance(other, ItemSocket):
            return False

        return self.index == other.index and self.colour == other.colour


class ItemParser:
    """
    Class to parse/handle the string provided by items when using CTRL-C on
    items in game.

    .. warning::
        The available attributes may vary depending on what was given on the
        string.

    It is recommended to use this together with the game data to get accurate
    representation of items.
    The stat texts can be reversed into stats with the Translation class.

    Attributes
    ----------
    'base_item_name' : str
        Name of the base item
    'name' : str
        Name of the item. This may equal the base item name (i.e white items)
        or be different (e.x. unique items)
    'description' : str
        Description of the item if any
    'flavour_text' : str
        Flavour text (orange text) if any
    'help_text' : str
        Help text (grey text, "tooltip") if any
    'implicit_stats' : list[str]
        List of implicit stat text lines
    'stats' : list[str]
        List of explicit stat text lines
    'prefix' : str
        Prefix name of this item if any
    'suffix' : str
        Suffix name of this item if any
    'rarity' : RARITY
        rarity of the item
    'sockets' : list[ItemSocket]
        list of item sockets
    'links' : list[ItemSocket]
        list of linked sockets
    'is_corrupted' : bool
        Whether the item is corrupted

    'required_level' : int
        Required level to use the item
    'required_str' : int
        Required strength to use the item
    'required_int' : int
        Required intelligence to use the item
    'required_dex' : int
        Required dexterity to use the item

    'map_tier' : int
        Map tier
        (found on maps)
    'item_quantity' : int
        How much item quantity the item grants
        (found on maps)
    'item_rarity' : int
        How much item rarity the item grants
        (found on maps)
    'pack_size' : int
        How much pack size the item grants
        (found on maps)

    'quality' : int
        Quality of the item.
        (found on all kinds of equipment and maps)
    'armour' : int
        Armour rating of the item
        (found on armour)
    'evasion' : int
        Evasion rating of the item
        (found on armour)
    'energy_shield' : int
        Energy shield of the item
        (found on armour)
    'physical_damage' : list[int, int]
        2 element list containing the minimum/maximum physical damage of the
        item
        (found on weapons)
    'elemental_damage' : list[[int, int], [int, int], [int, int]]
        A 3 element list containing lists with 2 elements each.
        The top level list with 3 elements represents the elemental damage
        types as provided in the description.
        The bottom level list with 2 elements represents the minimum and
        maximum damage.
        (found on weapons)
    'chaos_damage' : list[int, int]
        2 element list containing the minimum/maximum chaos damage of the
        item
        (found on weapons)
    'critical_strike_chance' : float
        Critical strike chance of the item
        (found on weapons)
    'attacks_per_second' : float
        Attacks per second of the item
        (found on weapons)
    'item_class' : str
        The item class of the item.

        .. warning::

            even though all items have an item class, this is only present on
            weapons

    'gem_level' : int
        Current skill gem level
    'cost_amounts' : list[int]
        Cost of the skill gem
    'cost_types' : list[ulong]
        Cost type
    'mana_reserved' : int
        Mana reservation cost of the skill gem
    'mana_reservation_flat' : int
        Mana reservation cost of the skill gem
    'mana_reservation_percent' : int
        Mana reservation cost of the skill gem
    'life_reservation_flat' : int
        Mana reservation cost of the skill gem
    'life_reservation_percent' : int
        Mana reservation cost of the skill gem
    'mana_multiplier' : int
        mana multiplier of the skill gem
    'souls_per_use' : int
        Souls used when he skill gem is triggered
        (found on vaal skill gems)
    'stored_uses' : int
        Number of stored uses
        (found on vaal skills, traps, mines, etc)
    'cooldown_time' : float
        Cooldown in seconds of the skill gem
        (found on traps, mines, etc)
    'cast_time' : float
        Cast time in second of the skill gem
    critical_stike_chance: float
        Critical strike chance in percent of the skill gem
    'damage_effectiveness' : int
        Damage effectiveness in percent of the skill gem
    'experience' : list[int, int]
        2 Elemental list containing the current gem experience and the required
        experience for the next level respectively

    'stack_size' : int
        Current stack size of the item
        (found on currency and other stackables)

    """

    _re_split = re.compile(r"^\-{8}$", re.UNICODE | re.MULTILINE)

    _re_split_newline = re.compile("(?:(?:\r|)\n)", re.UNICODE)

    _re_replace = re.compile(r" \((augmented|unmet)\)", re.UNICODE)

    _re_rarity = re.compile(r"^Rarity: (?P<rarity>.*)$", re.UNICODE | re.MULTILINE)

    _stat_handlers: dict[ITEM_TYPES, dict[str, FieldHandler]] = {
        ITEM_TYPES.ITEM: {
            "map_tier": FieldHandler(converter=int, label="Map Tier"),
            "item_quantity": FieldHandler(converter=_parse_percent_int, label="Item Quantity"),
            "item_rarity": FieldHandler(converter=_parse_percent_int, label="Item Rarity"),
            "pack_size": FieldHandler(converter=_parse_percent_int, label="Monster Pack Size"),
            "quality": FieldHandler(converter=_parse_percent_int, label="Quality"),
            "armour": FieldHandler(converter=int, label="Armour"),
            "evasion": FieldHandler(converter=int, label="Evasion Rating"),
            "energy_shield": FieldHandler(converter=int, label="Energy Shield"),
            "physical_damage": FieldHandler(converter=_parse_damage_range, label="Physical Damage"),
            "elemental_damage": FieldHandler(
                converter=_parse_elemental_damage, label="Elemental Damage"
            ),
            "chaos_damage": FieldHandler(converter=_parse_damage_range, label="Chaos Damage"),
            "critical_strike_chance": FieldHandler(
                converter=_parse_percent_float, label="Critical Strike Chance"
            ),
            "attacks_per_second": FieldHandler(converter=float, label="Attacks per Second"),
            "item_class": FieldHandler(converter=str, pattern=r"^(?P<item_class>[^:]+)$"),
        },
        ITEM_TYPES.GEM: {
            "gem_level": FieldHandler(converter=int, label="Level"),
            "mana_cost": FieldHandler(converter=int, label="Mana Cost"),
            "mana_reserved": FieldHandler(converter=_parse_percent_int, label="Mana Reserved"),
            "mana_multiplier": FieldHandler(converter=_parse_percent_int, label="Mana Multiplier"),
            "souls_per_use": FieldHandler(converter=int, label="Souls Per Use"),
            "stored_uses": FieldHandler(
                converter=int, pattern=r"^Can Store (?P<stored_uses>[0-9]+) Use(?:|s)$"
            ),
            "cooldown_time": FieldHandler(converter=_parse_seconds_float, label="Cooldown Time"),
            "cast_time": FieldHandler(converter=_parse_seconds_float, label="Cast Time"),
            "critical_strike_chance": FieldHandler(
                converter=_parse_percent_float, label="Critical Strike Chance"
            ),
            "damage_effectiveness": FieldHandler(
                converter=_parse_percent_fraction, label="Damage Effectiveness"
            ),
            "quality": FieldHandler(converter=_parse_percent_int, label="Quality"),
            "experience": FieldHandler(converter=_parse_slash_ints, label="Experience"),
        },
        ITEM_TYPES.CURRENCY: {
            "stack_size": FieldHandler(converter=_parse_slash_ints, label="Stack Size"),
        },
    }

    _re_stat_handlers: dict[ITEM_TYPES, re.Pattern[str]] = _build_handler_patterns(_stat_handlers)

    _requirement_handlers: dict[str, FieldHandler] = {
        "required_level": FieldHandler(converter=int, label="Level"),
        "required_str": FieldHandler(converter=int, label="Str"),
        "required_dex": FieldHandler(converter=int, label="Dex"),
        "required_int": FieldHandler(converter=int, label="Int"),
    }

    _re_requirement_handlers: re.Pattern[str] = _build_fields_pattern(_requirement_handlers)

    _re_requirement = re.compile(
        "^Requirements:",
        # No multi line, match start of section
        re.UNICODE,
    )

    # Uses similar syntax, but is built for each value separately
    _singular_handlers: dict[str, FieldHandler] = {
        "limit": FieldHandler(converter=int, label="Limited to"),
        "item_level": FieldHandler(converter=int, label="Item Level"),
        "gem_tags": FieldHandler(converter=_parse_gem_tags, pattern=r"^(?P<gem_tags>[^:]+)$"),
    }
    _re_singular: dict[str, re.Pattern[str]] = _compile_fields(_singular_handlers)

    _re_sockets = re.compile(r"^Sockets: (?P<sockets>.+)$", re.UNICODE)

    _re_sockets_split = re.compile("( |-)", re.UNICODE)

    _re_help_text_item_name = re.compile("(Jewel|Map)", re.UNICODE)

    _re_is_map = re.compile("(Map)", re.UNICODE)

    _re_is_vaal_fragment = re.compile(
        "(Sacrifice at (Dawn|Midnight|Noon|Dusk)|Mortal (Rage|Hope|Ignorance|Grief))",
        re.UNICODE,
    )

    _re_is_jewel = re.compile("((Viridian|Cobalt|Crimson) Jewel)", re.UNICODE)

    _re_prefix = re.compile(
        r"^(?P<prefix>[\S]+) .+$",
        re.UNICODE,
    )

    _re_suffix = re.compile(
        r"^.+ (?P<suffix>of [\S]+)$",
        re.UNICODE,
    )

    def __init__(self, item_info_string):
        """
        Creates a new ItemParser instance and attempts to parse the given
        item string from the CTRL-C command in game.

        Parameters
        ----------
        item_info_string : str
            The complete string to parse
        """
        self._type = None

        sections = self._re_split.split(item_info_string)
        if not sections:
            raise ValueError("No description sections found - malformed input?")

        current_sec = -len(sections)

        def increment_sec(value=True):
            # Python 3 is neat
            nonlocal current_sec
            if value:
                current_sec += 1

        def section(index=None, offset=0):
            return sections[index or (current_sec + offset)].strip("\r\n")

        # Header section
        header = self._split(section())

        self.base_item_name = header[-1]
        if len(header) == 3:
            self.name = header[1]
        elif len(header) in (1, 2):
            self.name = header[-1]
        else:
            raise ValueError("Header section is of unsupported length: %s" % len(header))

        self.name = self.name

        if len(header) != 1:
            rarity = self._re_rarity.match(header[0])
            if rarity is None:
                raise ValueError("No rarity found in the item header")

            rarity = rarity.group("rarity")
            for rarity_const in constants.RARITY:
                if rarity_const.name_lower == rarity.lower():
                    self.rarity = rarity_const
                    self._type = ITEM_TYPES.ITEM
                    break

            if self._type is None:
                if rarity == "Gem":
                    self._type = ITEM_TYPES.GEM
                elif rarity == "Currency":
                    self._type = ITEM_TYPES.CURRENCY
                else:
                    raise ValueError('Unsupported value for "Rarity": %s' % rarity)
            elif self.rarity == constants.RARITY.MAGIC:
                self.prefix = None
                self.suffix = None

                match = self._re_suffix.match(self.base_item_name)
                if match:
                    self.suffix = match.group("suffix")
                    self.base_item_name = self.base_item_name.replace(" " + self.suffix, "")

                # Can't reliably detect the prefix yet. Will have to do based on
                # stats
        else:
            # case for MTX items
            self._type = ITEM_TYPES.CURRENCY

        is_map = self._re_is_map.search(self.base_item_name)
        is_jewel = self._re_is_jewel.search(self.base_item_name)
        is_vaal_fragment = self._re_is_vaal_fragment.search(self.base_item_name)

        increment_sec()

        # Base stats sections (not from mods)
        next = section()
        if self._type == ITEM_TYPES.GEM:
            next = self._re_split_newline.split(next, 1)
            self._handle_singular(next[0], "gem_tags")
            next = next[1]

        if self._type in self._stat_handlers:
            increment_sec(
                self._handle_handlers(
                    next, self._re_stat_handlers[self._type], self._stat_handlers[self._type]
                )
            )

        # Requirements section
        if self._re_requirement.match(section()):
            increment_sec(
                self._handle_handlers(
                    section(),
                    self._re_requirement_handlers,
                    self._requirement_handlers,
                )
            )

        # Sockets section
        match = self._re_sockets.match(section())
        if match:
            self.sockets = []
            self.links = []
            last_linked = False
            for i, char in enumerate(self._re_sockets_split.split(match.group("sockets"))):
                if i % 2 == 0:
                    try:
                        socket_colour = constants.SOCKET_COLOUR(char)
                    except ValueError:
                        raise ValueError("Unsupported socket colour: %s" % char) from None

                    self.sockets.append(ItemSocket(i // 2, socket_colour))

                    if last_linked:
                        self.links[-1].append(self.sockets[-1])
                else:
                    if char == " ":
                        # No links
                        last_linked = False
                    elif char == "-":
                        if not last_linked:
                            self.links.append(
                                [
                                    self.sockets[-1],
                                ]
                            )
                        last_linked = True
                    else:
                        raise ValueError("Unsupported link character: %s" % char)
            increment_sec()
        else:
            self.sockets = None
            self.links = None

        # Limited to section
        increment_sec(self._handle_singular(section(), "limit"))

        # Item level section
        increment_sec(self._handle_singular(section(), "item_level"))

        # Stack size
        # if self._type == ITEM_TYPES.CURRENCY:
        #    increment_sec(self._handle_singular(section(), 'stack_size'))

        # stats, flavour text and help text would be here.
        # Below this point we're going backwards

        # Corrupted section
        last_sec = -1
        if section(index=last_sec) == "Corrupted":
            last_sec -= 1
            self.is_corrupted = True
        else:
            self.is_corrupted = False

        # Help text
        if (
            self._type in (ITEM_TYPES.GEM, ITEM_TYPES.CURRENCY)
            or is_jewel
            or is_map
            or is_vaal_fragment
        ):
            self.help_text = section(index=last_sec)
            last_sec -= 1

        # Flavour text
        if (
            self._type == ITEM_TYPES.ITEM and self.rarity == constants.RARITY.UNIQUE
        ) or is_vaal_fragment:
            self.flavour_text = section(index=last_sec)
            # Unidentified uniques don't have a flavour text, I think setting
            # "Unidentifed" is appropriate, but still have to make sure not to
            # adjust the pointer so stats parsing works.
            if self.flavour_text != "Unidentified":
                last_sec -= 1

        # Implicit section & stats section
        # We should be left at between 0 or 2 sections
        remaining = abs((last_sec + 1) - current_sec)
        if self._type == ITEM_TYPES.ITEM:
            if remaining == 0:
                self.implicit_stats = []
                self.stats = []
            elif remaining == 2:
                self.implicit_stats = self._re_split_newline.split(section())
                self.stats = self._re_split_newline.split(section(offset=1))
            elif remaining == 1:
                # Normal items can't have explicit stats
                if self.rarity == constants.RARITY.NORMAL:
                    self.implicit_stats = self._re_split_newline.split(section())
                    self.stats = []
                # And magic/rare/unique items MUST have stats
                else:
                    self.implicit_stats = []
                    self.stats = self._re_split_newline.split(section())
            else:
                raise ValueError("Too many sections (%s) left for item stat parsing." % remaining)
        elif self._type == ITEM_TYPES.GEM:
            if remaining == 0:
                self.stats = []
            elif remaining == 1:
                self.stats = self._re_split_newline.split(section())
            else:
                raise ValueError("Too many sections (%s) left for gem stat parsing." % remaining)
        elif self._type == ITEM_TYPES.CURRENCY and remaining:
            if remaining == 1:
                self.description = section()
            else:
                raise ValueError("All sections (%s) should be parsed now." % remaining)

        # Do a final pass on the prefix for magic items
        if (
            self._type == ITEM_TYPES.ITEM
            and self.rarity == constants.RARITY.MAGIC
            and (
                (self.suffix is None and len(self.stats) >= 1)
                or (self.suffix is not None and len(self.stats) >= 2)
            )
        ):
            match = self._re_prefix.match(self.base_item_name)
            if match is None:
                raise ValueError(
                    'Could not detect the prefix of magic item "%s"' % self.base_item_name
                )
            self.prefix = match.group("prefix")
            self.base_item_name = self.base_item_name.replace(self.prefix + " ", "")

    def _split(self, section):
        return self._re_split_newline.split(section)

    def _handle_singular(self, string: str, field: str) -> bool:
        match = self._re_singular[field].match(string)
        if match:
            setattr(self, field, self._singular_handlers[field].converter(match.group(field)))
            return True

        setattr(self, field, None)
        return False

    def _handle_handlers(
        self, string: str, regex: re.Pattern[str], handlers: Mapping[str, FieldHandler]
    ) -> bool:
        for field in handlers:
            setattr(self, field, None)

        found = False
        for match in regex.finditer(string):
            found = True
            field = match.lastgroup
            if field is None:  # pragma: no cover - all groups in handlers are named
                continue
            setattr(
                self,
                field,
                handlers[field].converter(self._re_replace.sub("", match.group(field))),
            )

        return found
