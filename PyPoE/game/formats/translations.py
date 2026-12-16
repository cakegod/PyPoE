"""Translate game stats using the .csd files in Metadata/StatDescriptions.

Use TranslationFile.get_translation to format a set of stat IDs and values.
TranslationFileCache reuses files and resolves includes. Request a
TranslationResult to inspect matches and missing translations.
"""

import importlib
import io
import os
import re
import warnings
from collections import Counter, OrderedDict, defaultdict
from collections.abc import Callable, Generator, Iterable, Mapping, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from copy import copy
from dataclasses import dataclass
from enum import IntEnum
from functools import cached_property
from string import ascii_letters
from types import ModuleType
from typing import Generic, Literal, NamedTuple, NewType, TypeAlias, TypeVar, overload

from PyPoE import DATA_DIR
from PyPoE.game.formats.common import AbstractFileReadOnly, ParserError, ParserWarning
from PyPoE.game.formats.common.cache import AbstractFileCache
from PyPoE.game.formats.dat import DatRecord, RelationalReader, Table
from PyPoE.game.formats.identity import TranslationId
from PyPoE.support.decorators import doc
from PyPoE.support.mixins import ReprMixin

__all__ = [
    "CUSTOM_HIDDEN",
    "MarkerKind",
    "TranslationFile",
    "TranslationFileCache",
    "custom_translation_file",
    "get_custom_translation_file",
    "set_custom_translation_file",
]

CUSTOM_TRANSLATION_FILE = os.path.join(DATA_DIR, "custom_descriptions.txt")

MarkerKind = NewType("MarkerKind", str)
"""Kind of marker a translation quantifier attaches to a formatted line."""

CUSTOM_HIDDEN = MarkerKind("custom_hidden")
"""Marker that hides the line from the normal stat display."""

regex_translation_string = re.compile(
    r"^"
    r"\s*"
    r"(?P<minmax>(?:[0-9\-\|#!]+[ \t]+)+)"
    r"(?P<restriction>(?:\w+[ \t]+)*)"
    r'"(?P<description>[^"]*)"'
    r"(?P<quantifier>(?:[ \t]*[\w%]+)*)"
    r"[ \t]*[\r\n]*"
    r"$",
    re.UNICODE | re.MULTILINE,
)

regex_ids = re.compile(r"([0-9]+)\s+(\S+.*)")
regex_int = re.compile(r"[0-9]+")
regex_isnumber = re.compile(r"^-?[0-9]+$")
regex_lang = re.compile(r'^\s*lang "(?P<language>[\w ]+)"\s*$', re.MULTILINE)
regex_tokens = re.compile(
    r'^(?:"(?P<header>.*)"$'
    r'|include "(?P<include>.*)"'
    r"|no_description[ \t]+(?P<no_description>\S+)[ \t]*\r?$"
    r"|(?P<description>description\s*(?P<identifier>\S*)\s*$))",
    re.MULTILINE,
)


def _preview_tokens(data: str):
    """Jump between candidate line starts rather than scanning localized prose."""
    end = 0
    if first := regex_tokens.match(data):
        yield first
        end = first.end()
    for newline in re.finditer(r'\n(?=[din"])', data):
        if newline.end() >= end and (match := regex_tokens.match(data, newline.end())):
            yield match
            end = match.end()


def _decode_descriptions(raw: bytes) -> str:
    # Even-length UTF-8 can decode as unrelated UTF-16 text, losing every stat.
    # ASCII directives in real UTF-16 contain NULs, even without a byte-order mark.
    if b"\0" not in raw and (b"description" in raw or b'include "' in raw):
        raise UnicodeError("Expected UTF-16 stat descriptions, found single-byte directives")
    return raw.decode("utf-16")


# Inputs are numeric. Quantifiers can turn them into client strings or return
# no value for an unresolved lookup.
StatNumber = int | float
"""A numeric stat value, i.e. what the game data files store for a stat."""


class StatRange(NamedTuple):
    """
    Inclusive range of stat values, i.e. the minimum and maximum of a stat.

    A StatRange is a tuple, so it can be passed wherever a
    ``(minimum, maximum)`` pair is accepted.
    """

    min: StatNumber
    max: StatNumber


StatInput = StatNumber | StatRange
"""Value to interpolate into a stat string. If a range is supplied, the range
will be displayed instead."""

QuantifiedScalar = StatNumber | str | None
QuantifiedValue = QuantifiedScalar | tuple[QuantifiedScalar, QuantifiedScalar]

TranslationCell: TypeAlias = StatNumber | str | DatRecord | None
"""A single value read from a dat table cell (or produced by a quantifier)."""


def enum_member_value(namespace: ModuleType, enum_name: str, member_name: str) -> int:
    """Read an enum member from a per-version constants module.

    The constants modules are supplied by PyPoE.game.constants.sequel,
    so the enum type is only known at runtime.
    """
    enum_type = getattr(namespace, enum_name, None)
    if enum_type is None:
        raise TypeError(f"Constants namespace is missing {enum_name}")
    member = enum_type.__members__.get(member_name)
    if member is None:
        raise TypeError(f"{enum_name} is missing {member_name}")
    return int(member.value)


class TranslationWarning(ParserWarning):
    pass


class PartialTagMatchWarning(TranslationWarning):
    """Some inputs to a composite translation are absent and default to zero."""


class MissingIdentifierWarning(TranslationWarning):
    pass


class DuplicateIdentifierWarning(TranslationWarning):
    pass


ParentT = TypeVar("ParentT")


class TranslationReprMixin(ReprMixin, Generic[ParentT]):
    _REPR_ARGUMENTS_TO_ATTRIBUTES = {
        "parent": "_parent_repr",
    }

    parent: ParentT
    """Instance this instance belongs to; declared by every concrete subclass."""

    @property
    def _parent_repr(self) -> str:
        return "%s<%s>" % (self.parent.__class__.__name__, hex(id(self.parent)))


class Translation(TranslationReprMixin["TranslationFile"]):
    """
    Representation of a single translation.

    A translation has at least one id and at least the English language (along
    with the respective strings).

    Attributes
    ----------
    languages
        List of TranslationLanguage instances for this
        Translation
    ids
        List of ids associated with this translation
    identifier
        Identifier if present else None
    tf_index
        Index within the translation file
    """

    __slots__ = ["languages", "ids", "identifier", "tf_index", "quality_only", "_localization_hash"]

    _REPR_EXTRA_ATTRIBUTES = OrderedDict((("ids", None),))

    parent: "TranslationFile"

    def __init__(self, identifier: str | None, tf_index: int, parent: "TranslationFile") -> None:
        self.languages: list[TranslationLanguage] = []
        self.ids: list[TranslationId] = []
        self.identifier: str | None = identifier
        self.tf_index: int = tf_index
        self.quality_only = False
        self._localization_hash: int | None = None
        self.parent = parent

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Translation) and (
            self.ids,
            self.languages,
            self.identifier,
        ) == (other.ids, other.languages, other.identifier)

    def __hash__(self) -> int:
        return hash((tuple(self.languages), tuple(self.ids)))

    def get_language(self, language: str | None = "English") -> "TranslationLanguage | None":
        """
        Returns the TranslationLanguage record for the specified
        language.

        As a fallback if the language is not found, the English
        TranslationLanguage record will be returned.

        Parameters
        ----------
        language : str
            The language to get.


        Returns
        -------
            Returns the TranslationLanguage record for the specified
            language or the English one if not found
        """
        etr = None
        for tr in self.languages:
            if tr.language == language:
                return tr
            elif tr.language == "English":
                etr = tr

        return etr


@dataclass(slots=True)
class TranslationStringFormatResult:
    """
    Used for the return value of TranslationString.format_string.

    string
        The formatted string. If only placeholder is specified, instead of the
        string a list of parsed values is returned.
    unused
        List of unused values
    values
        List of used values
    extra_strings
        Dictionary of extra strings
    markers
        Set of marker quantifier ids
    formatted_values
        List of formatted stat values
    """

    string: str
    unused: list[QuantifiedValue]
    values: list[QuantifiedValue]
    extra_strings: dict[str, str]
    formatted_values: list[tuple[str, str] | None]
    markers: frozenset[MarkerKind] = frozenset()


class TranslationStringMatch(NamedTuple):
    """
    A TranslationString that matched a set of values.

    Attributes
    ----------
    string
        The TranslationString that should be used for formatting
    values
        The values to format it with; ranges are kept as a single value
    is_range
        Whether the value at the same index is a range
    """

    string: "TranslationString"
    values: list[StatInput]
    is_range: list[bool]


class TranslationLanguage(TranslationReprMixin[Translation]):
    """
    Representation of a language in the translation file. Each language has
    one or multiple strings.

    Attributes
    ----------
    parent : Translation
        The parent Translation instance
    language : str
        the language of this instance
    strings : list[TranslationString]
        List of TranslationString instances for this language
    """

    __slots__ = ["parent", "language", "strings"]

    parent: Translation
    language: str
    strings: list["TranslationString"]

    def __init__(self, language: str, parent: Translation) -> None:
        parent.languages.append(self)
        self.parent = parent
        self.language = language
        self.strings: list[TranslationString] = []

    def __eq__(self, other: object) -> bool:
        return isinstance(other, TranslationLanguage) and (self.language, self.strings) == (
            other.language,
            other.strings,
        )

    def __hash__(self) -> int:
        return hash((self.language, tuple(self.strings)))

    def get_string(
        self,
        values: Sequence[StatInput],
        restriction: str | None,
    ) -> "TranslationStringMatch | None":
        """
        Selects the TranslationString that best matches the given
        values and returns it together with the values to format it with.

        Parameters
        ----------
        values
            A list of values to be used for substitution
        restriction
            Restriction to look for in translation lines

        Returns
        -------
        TranslationStringMatch or None
            the matching string with the values to format it with, or None if
            no translation string matched the given values
        """
        # Support for ranges
        is_range: list[bool] = []
        test_values: list[StatNumber] = []
        short_values: list[StatInput] = []
        for item in values:
            if isinstance(item, (int, float)):
                test_values.append(item)
                short_values.append(item)
                is_range.append(False)
            else:
                lower, upper = item
                # Use the greater value unless it is zero.
                test_values.append(upper or lower)
                if lower == upper:
                    short_values.append(lower)
                    is_range.append(False)
                else:
                    short_values.append(StatRange(lower, upper))
                    is_range.append(True)

        # A matching quality line takes precedence over ordinary wording.
        # Keep the first equally specific line in client order.
        best = (False, 0)
        chosen = None
        for ts in self.strings:
            if ts.restrictions and (
                restriction != "gem_quality" or "gem_quality" not in ts.restrictions
            ):
                continue
            rating = ts.match_range(test_values)
            score = (bool(ts.restrictions), rating)
            if rating > 0 and score > best:
                chosen, best = ts, score
        if chosen is None:
            return None

        return TranslationStringMatch(string=chosen, values=short_values, is_range=is_range)

    def format_string(
        self,
        values: Sequence[StatInput],
        use_placeholder: bool | Callable[[int], str] | None = False,
        restriction: str | None = None,
    ) -> TranslationStringFormatResult | None:
        """
        Formats the string according with the given values and
        returns the string and any left over (unused) values.

        If use_placeholder is specified, the values will be replaced with
        a placeholder instead of the actual value.


        Parameters
        ----------
        values
            A list of values to be used for substitution
        use_placeholder
            If true, Instead of values in the translations a placeholder (i.e.
            x, y, z) will be used. Values are still required however to find
            the "correct" wording of the translation.
            If a callable is specified, it will call the function with
            the index as first parameter. The callable should return a
            string to use as placeholder.
        restriction
            Restriction to look for in translation lines


        Returns
        -------
            Returns a TranslationStringFormatResult dataclass.
            See TranslationString.format_string for details.
        """
        match = self.get_string(values, restriction)
        if match is None:
            return None
        return match.string.format_string(match.values, match.is_range, use_placeholder)


def _show_plus(spec: str, value: QuantifiedScalar) -> bool:
    return "+" in spec and isinstance(value, (int, float)) and value > 0


@dataclass(slots=True)
class _ClientRange:
    """Let each ClientStrings placeholder choose its sign, not its own range notation."""

    text: str
    upper: QuantifiedScalar

    def __format__(self, spec: str) -> str:
        if spec not in ("", "d", "+", "+d"):
            raise ValueError(f"Unsupported ClientStrings range format: {spec!r}")
        return "+" + self.text if _show_plus(spec, self.upper) else self.text


class TranslationString(TranslationReprMixin[TranslationLanguage]):
    """
    Representation of a single translation string. Each string comes with
    it's own quantifiers and acceptable range.

    Attributes
    ----------
    parent
        parent TranslationLanguage instance
    quantifier
        the associated TranslationQuantifierHandler instance for this
        translation string
    range
        list of TranslationRange instances containing the acceptable
        ranges for this translation as a list of instances for each index
    strings
        translation string broken down into segments
    tags
        tags for value replacement between segments
    tags_types
        list of tag types
    """

    __slots__ = ["parent", "quantifier", "range", "strings", "tags", "tags_types"]

    _REPR_EXTRA_ATTRIBUTES = OrderedDict((("string", None),))

    # A numeric slot can start a colour span, e.g. <enchanted>{{{0}% increased Pack size}}.
    _re_split = re.compile(r"\{(?P<id>[0-9]*)(?P<type>:[^{}]*|[+-]?[d%]?)\}")

    parent: TranslationLanguage
    translation: Translation
    quantifier: "TranslationQuantifierHandler"
    range: list["TranslationRange"]
    tags: list[int]
    tags_types: list[str]
    strings: list[str]
    restrictions: list[str]

    def __init__(self, parent: TranslationLanguage) -> None:
        parent.strings.append(self)
        self.parent: TranslationLanguage = parent
        self.translation = parent.parent
        self.quantifier: TranslationQuantifierHandler = TranslationQuantifierHandler()
        self.range: list[TranslationRange] = []
        self.tags: list[int] = []
        self.tags_types: list[str] = []
        self.strings: list[str] = []
        self.restrictions: list[str] = []

    def __eq__(self, other: object) -> bool:
        return isinstance(other, TranslationString) and (
            self.quantifier,
            self.range,
            self.string,
            self.restrictions,
        ) == (other.quantifier, other.range, other.string, other.restrictions)

    def __hash__(self) -> int:
        return hash((self.string, tuple(self.range), self.quantifier, tuple(self.restrictions)))

    def _set_string(self, string: str) -> None:
        string = string.replace("%%", "%").replace("\\n", "\n")

        start = 0
        for match in self._re_split.finditer(string):
            self.strings.append(string[start : match.start()])
            number = match["id"]
            if number:
                self.tags.append(int(number))
            else:
                self.tags.append(self.tags[-1] + 1 if self.tags else 0)
            self.tags_types.append(match["type"].removeprefix(":"))
            start = match.end()
        self.strings.append(string[start:])

    @property
    def string(self) -> str:
        """
        Reconstructed original string that would be used for translation

        Returns
        -------
            the original string
        """
        s = []
        for i, tag in enumerate(self.tags):
            s.append(self.strings[i])
            if self.tags_types[i]:
                s.append("{%s:%s}" % (tag, self.tags_types[i]))
            else:
                s.append("{%s}" % tag)
        s.append(self.strings[-1])
        return "".join(s)

    def format_string(
        self,
        values: Sequence[StatInput],
        is_range: Sequence[bool],
        use_placeholder: bool | Callable[[int], str] | None = False,
        custom_formatter: Callable[[QuantifiedScalar], str] | None = None,
    ) -> TranslationStringFormatResult:
        """
        Formats the string for the given values.

        Optionally use_placeholder can be specified to return a string formatted
        with a placeholder in place of the real value. It will use lowercase
        ASCII starting at x. For indexes > 3, it will use uppercase ASCII.

        Parameters
        ----------
        values
            List of values to use for the formatting
        is_range
            List of bools representing whether the values at the list index is
            a range or not
        use_placeholder
            If true, Instead of values in the translations a placeholder (i.e.
            x, y, z) will be used. Values are still required however to find
            the "correct" wording of the translation.
            If a callable is specified, it will call the function with
            the index as first parameter. The callable should return a
            string to use as placeholder.

        Returns
        -------
            Returns a TranslationStringFormatResult dataclass
        """

        quantified, extra_strings, markers, formats = self.quantifier.handle(values, is_range)

        pieces: list[str] = []
        formatted_values: list[tuple[str, str] | None] = [None] * len(quantified)
        used: set[int] = set()
        for i, tagid in enumerate(self.tags):
            try:
                value = quantified[tagid]
            except IndexError:
                warnings.warn(
                    f"error getting {tagid} from {quantified} for stats {self.translation.ids}",
                    TranslationWarning,
                )
                raise

            pieces.append(self.strings[i])
            signed_value = value[1] if isinstance(value, tuple) else value
            if _show_plus(self.tags_types[i], signed_value):
                pieces.append("+")

            if use_placeholder is True:
                text = ascii_letters[23 + i]
            elif callable(use_placeholder):
                text = use_placeholder(i)
            elif isinstance(value, tuple):
                quantifier = formats[tagid]
                formatted_values[tagid] = (quantifier.format(value[0]), quantifier.format(value[1]))
                text = quantifier.range_format(value, custom_formatter)
            else:
                text = (custom_formatter or formats[tagid].format)(value)
                formatted_values[tagid] = (text, text)
            pieces.append(text)
            used.add(tagid)

        unused = [value for i, value in enumerate(quantified) if i not in used]
        string = "".join([*pieces, self.strings[-1]])

        # In custom descriptions files, a special translation quantifier
        # allows us to use a client string for the stat description.
        # This requires data dependent quantifiers to be installed.
        if "custom_client_string" in extra_strings:
            # Keep scalar formatting and escaped braces, but never render a Python tuple.
            arguments = [
                _ClientRange(fmt.range_format(value, custom_formatter), value[1])
                if isinstance(value, tuple)
                else value
                for value, fmt in zip(quantified, formats, strict=True)
            ]
            try:
                string = extra_strings["custom_client_string"].format(*arguments)
            except IndexError:
                warnings.warn(
                    "Client string format expects more values than were given. Check custom descriptions file.",
                    TranslationWarning,
                )
                raise

        return TranslationStringFormatResult(
            string, unused, quantified, extra_strings, formatted_values, frozenset(markers)
        )

    def match_range(self, values: Sequence[StatNumber]) -> int:
        """
        Returns the accumulative range rating of the specified values.

        Parameters
        ----------
        values
            List of values

        Returns
        -------
            Sum of the ratings
        """
        rating = 0
        for i, value in enumerate(values):
            rating += self.range[i].in_range(value)
        return rating


class TranslationRange(TranslationReprMixin[TranslationString]):
    """
    Object to represent the acceptable range of a translation.

    Many translation strings only apply to a given minimum or maximum number.
    In some cases there are also special strings for specific conditions.

    For example, 100 for freeze turns into "Always Freeze" whereas less is
    "chance to freeze".

    Attributes
    ----------
    parent
        parent TranslationString instance
    min
        minimum range
    max
        maximum range
    negated
        Whether the value is negated
    """

    __slots__ = ["parent", "min", "max", "negated"]

    parent: TranslationString
    min: StatNumber | None
    max: StatNumber | None
    negated: bool

    def __init__(
        self,
        min: StatNumber | None,
        max: StatNumber | None,
        parent: TranslationString,
        negated: bool = False,
    ) -> None:
        parent.range.append(self)
        self.parent: TranslationString = parent
        self.min: StatNumber | None = min
        self.max: StatNumber | None = max
        self.negated: bool = negated

    def __eq__(self, other: object) -> bool:
        return isinstance(other, TranslationRange) and (self.min, self.max, self.negated) == (
            other.min,
            other.max,
            other.negated,
        )

    def __hash__(self) -> int:
        return hash((self.min, self.max))

    def in_range(self, value: StatNumber) -> int:
        """
        Checks whether the value is in range and returns the rating/accuracy
        of the check performed.

        Parameters
        ----------
        value
            Value to check


        Returns
        -------
            Returns the rating of the value
            -10000 if mismatch (out of range)
            -100 if no match
            1 if any range is accepted
            2 if either minimum or maximum is specified
            3 if both minimum and maximum is specified
        """
        # Any range is accepted
        if self.min is None and self.max is None:
            return 1

        def f_comp(left: StatNumber, right: StatNumber) -> bool:
            return left > right if self.negated else left <= right

        def f_and(left: bool, right: bool) -> bool:
            return left or right if self.negated else left and right

        min_value = self.min
        max_value = self.max
        if min_value is None:
            if max_value is not None and f_comp(value, max_value):
                return 2
            return -10000
        if max_value is None:
            if f_comp(min_value, value):
                return 2
            return -10000
        if f_and(f_comp(min_value, value), f_comp(value, max_value)):
            return 3
        return -10000


_PARTIAL_INPUTS: ContextVar[set[str] | None] = ContextVar("partial_stat_inputs", default=None)


@contextmanager
def collect_partial_inputs() -> Generator[set[str]]:
    """Record absent companion IDs for one render, independent of warning filters."""
    keys: set[str] = set()
    token = _PARTIAL_INPUTS.set(keys)
    try:
        yield keys
    finally:
        _PARTIAL_INPUTS.reset(token)


_QUANTIFIER_OVERRIDES: ContextVar["dict[str, TranslationQuantifier] | None"] = ContextVar(
    "translation_quantifier_overrides", default=None
)


@contextmanager
def use_translation_quantifiers(
    overrides: "dict[str, TranslationQuantifier] | None",
) -> Generator[None]:
    """Use data-dependent quantifiers for one export without changing global defaults."""
    token = _QUANTIFIER_OVERRIDES.set(overrides)
    try:
        yield
    finally:
        _QUANTIFIER_OVERRIDES.reset(token)


class TranslationQuantifierHandler(TranslationReprMixin[object]):
    """
    Class to represent and handle translation quantifiers.

    In the GGG files often there are qualifiers specified to adjust the output
    of the values; for example, a value might be negated (i.e so that it would
    show "5% reduced Damage" instead of "-5% reduced Damage").

    Attributes
    ----------
    index_handlers : dict[str, list[int]]
        Mapping of the name of registered handlers to the ids they apply to

    handlers : dict[str, TranslationQuantifier]
        Class variable. Installed handlers
    """

    _REPR_EXTRA_ATTRIBUTES = OrderedDict(
        (
            ("index_handlers", None),
            ("string_handlers", None),
            ("marker_handlers", None),
        )
    )

    handlers: dict[str, "TranslationQuantifier"] = {}

    regex: re.Pattern[str] | None = None

    __slots__ = ["index_handlers", "string_handlers", "marker_handlers"]

    def __init__(self):
        self.index_handlers: dict[str, list[int]] = defaultdict(list)
        self.string_handlers: dict[str, list[str]] = defaultdict(list)
        self.marker_handlers: dict[MarkerKind, list[str]] = defaultdict(list)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, TranslationQuantifierHandler):
            return False

        return (
            self.index_handlers == other.index_handlers
            and self.string_handlers == other.string_handlers
            and self.marker_handlers == other.marker_handlers
        )

    def __hash__(self) -> int:
        return hash(
            (
                tuple(self.index_handlers),
                tuple(self.string_handlers),
                tuple(self.marker_handlers),
            )
        )

    def _warn_uncaptured(self, name: str):
        raise TypeError(f"Uncaptured quantifier {name}, add in PyPoE/poe/translations.py")

    def _whole_float_to_int(self, value: QuantifiedScalar) -> QuantifiedScalar:
        if isinstance(value, float) and value.is_integer():
            return int(value)
        return value

    @classmethod
    def install_quantifier(cls, quantifier: "TranslationQuantifier"):
        """
        Install the specified quantifier into the generic quantifier handling

        Parameters
        ----------
        quantifier - TranslationQuantifier
            TranslationQuantifier instance

        Returns
        -------
        """

        overrides = _QUANTIFIER_OVERRIDES.get()
        if overrides is not None:
            overrides[quantifier.id] = quantifier
        else:
            cls.handlers[quantifier.id] = quantifier

    @classmethod
    def init(cls):
        names = dict(cls.handlers)
        overrides = _QUANTIFIER_OVERRIDES.get()
        if overrides:
            names.update(overrides)
        cls.regex = re.compile(r"(%s)(?!\_)" % "|".join(names), re.UNICODE)

    def _lookup_quantifier(self, name: str) -> "TranslationQuantifier":
        overrides = _QUANTIFIER_OVERRIDES.get()
        if overrides is not None and name in overrides:
            return overrides[name]
        return self.handlers[name]

    def _get_handler_func(self, handler_name: str) -> "TranslationQuantifier | None":
        try:
            f = self._lookup_quantifier(handler_name)
        except KeyError:
            self._warn_uncaptured(handler_name)
            return None
        if f.handler is None:
            # TODO: Show a warning here, not an error.
            # self._warn_uncaptured(handler_name)
            return None
        return f

    def register_from_string(self, string: str):
        """
        Registers handlers from the quantifier string.

        Parameters
        ----------
        string
            quantifier string
        """
        if self.regex is None:
            self.init()
        if self.regex is None:
            raise TypeError("Translation quantifier regex was not initialized")
        values = iter(self.regex.split(string))
        for partial in values:
            partial = partial.strip()
            if partial == "":
                continue
            try:
                handler = self._lookup_quantifier(partial)
            except KeyError:
                handler = None
            if handler:
                # As of version 3.30, translation quantifiers sometimes take more than one stat index argument
                args = values.__next__().split() if handler.arg_size > 0 else []
                args_found = len(args)
                if args_found != handler.arg_size:
                    args = args[: handler.arg_size]
                    warnings.warn(
                        f"Quantifier {partial} expects {handler.arg_size} argument(s), but found {args_found}.",
                        TranslationWarning,
                    )
                if handler.type == TranslationQuantifier.QuantifierTypes.INT:
                    try:
                        self.index_handlers[handler.id].extend([int(x) for x in args])
                    except ValueError as e:
                        warnings.warn(
                            f'Broken quantifier "{string}" - Error: {e}', TranslationWarning
                        )
                elif handler.type == TranslationQuantifier.QuantifierTypes.STRING:
                    self.string_handlers[handler.id] = args
                elif handler.type == TranslationQuantifier.QuantifierTypes.MARKER:
                    self.marker_handlers[MarkerKind(handler.id)] = args
            else:
                # TODO: Throwing an error here prevents anything from being done when an
                # unrecognized quanitfier is read, whether or not we end up using that
                # translation string. Is there a way to fail more gracefully?
                raise TypeError(
                    f'Encountered unrecognized quantifier "{partial}" while '
                    "reading translation file. Add in PyPoE/game/formats/translations.py."
                )

    def handle(
        self, values: Sequence[StatInput], is_range: Sequence[bool]
    ) -> tuple[
        list[QuantifiedValue],
        dict[str, str],
        frozenset[MarkerKind],
        list["TranslationQuantifier"],
    ]:
        """
        Handle the given values based on the registered quantifiers.

        Parameters
        ----------
        values
            list of values
        is_range
            specifies whether the value at the index is a range or not. Must be
            the same length as values.

        Returns
        -------
            Returns a handled list of values, a dictionary of handled
            strings, a set of marker ids and the format strings for each value

            The keys of the dictionary refer to the translation quantifier
            string used
        """
        quantified: list[QuantifiedValue] = list(values)
        formats = [noop_quantifier] * len(is_range)
        for handler_name, indices in self.index_handlers.items():
            quantifier = self._get_handler_func(handler_name)
            if quantifier is None or quantifier.handler is None:
                continue
            for position in indices:
                index = position - 1
                value = quantified[index]
                if isinstance(value, tuple):
                    quantified[index] = (quantifier.handler(value[0]), quantifier.handler(value[1]))
                else:
                    quantified[index] = quantifier.handler(value)
                formats[index] = quantifier

        for i, value in enumerate(quantified):
            if isinstance(value, tuple):
                quantified[i] = (
                    self._whole_float_to_int(value[0]),
                    self._whole_float_to_int(value[1]),
                )
            else:
                quantified[i] = self._whole_float_to_int(value)

        strings: dict[str, str] = OrderedDict()
        for handler_name, args in self.string_handlers.items():
            quantifier = self._get_handler_func(handler_name)
            if quantifier is None or quantifier.handler is None:
                continue
            value = quantifier.handler(*args)
            if not isinstance(value, str):
                raise TypeError(f"Translation quantifier {handler_name!r} did not return text")
            strings[handler_name] = value

        return quantified, strings, frozenset(self.marker_handlers), formats


class TranslationQuantifier(TranslationReprMixin[object]):
    """
    Attributes
    ----------
    id
        string identifier of the handler
    arg_size
        number of arguments this handler accepts (excluding self)
    type
        type of the quantifier
    handler
        function that handles the values, if any
    """

    class QuantifierTypes(IntEnum):
        INT = 1
        STRING = 2
        MARKER = 3

    __slots__ = [
        "id",
        "arg_size",
        "type",
        "handler",
    ]

    def __init__(
        self,
        id: str,
        arg_size: int = 1,
        type: QuantifierTypes = QuantifierTypes.INT,
        handler: Callable[..., QuantifiedScalar] | None = None,
        format: Callable[[QuantifiedScalar], str] = str,
    ):
        """
        Parameters
        ----------
        id
            string identifier of the handler
        arg_size
            number of arguments this handler accepts (excluding self)
        type
            type of the quantifier
        handler
            function that handles the values, if any
        format
            function that converts the value to a string
        range_format
            function that converts two values to a range string
        """
        self.id: str = id
        self.arg_size: int = arg_size
        if not isinstance(type, self.QuantifierTypes):
            raise ValueError("Type must be a QuantifierTypes instance")
        self.type: TranslationQuantifier.QuantifierTypes = type
        self.handler = handler
        self.format = format
        TranslationQuantifierHandler.install_quantifier(self)

    def range_format(
        self,
        value: tuple[QuantifiedScalar, QuantifiedScalar],
        custom_formatter: Callable[[QuantifiedScalar], str] | None = None,
    ) -> str:
        formatter = custom_formatter or self.format
        lower, upper = value
        if isinstance(lower, (int, float)) and isinstance(upper, (int, float)) and upper < 0:
            return f"-({formatter(-lower)}-{formatter(-upper)})"
        return f"({formatter(lower)}-{formatter(upper)})"


noop_quantifier = TranslationQuantifier(id="tq_noop")


class TQReminderString(TranslationQuantifier):
    def __init__(self, relational_reader, *args, **kwargs):
        self.relational_reader = relational_reader
        super().__init__(
            id="reminderstring",
            type=self.QuantifierTypes.STRING,
            handler=self.handle,
        )

    def handle(self, *args):
        table = self.relational_reader["ReminderText.dat64"]
        table.ensure_index("Id")
        return table.index["Id"][args[0].strip()]["Text"]


class TQNumberFormat(TranslationQuantifier):
    def __init__(self, id, multiplier=1, divisor=1, addend=0, exponent=1, dp=None, fixed=False):
        self.multiplier = multiplier
        self.divisor = divisor
        self.addend = addend
        self.exponent = exponent
        self.dp = dp
        self.fixed = fixed
        super().__init__(
            id=id,
            format=self.format,
            handler=self.handle,
        )

    def handle(self, v):
        return v**self.exponent * self.multiplier / self.divisor + self.addend

    def format(self, v):
        if self.dp is None:
            return f"{v:n}"
        elif self.dp == 0:
            return f"{int(v):n}"
        else:
            formatted = "{0:.{dp}f}".format(v, dp=self.dp)
            if self.fixed:
                return formatted
            else:
                return re.sub(r"\.?0+$", "", formatted)


class TQRelationalData(TranslationQuantifier):
    def __init__(
        self,
        id: str,
        relational_reader: RelationalReader,
        table: str,
        index_column: str | None = None,
        value_column: str = "Name",
        predicate: tuple[str, object] | None = None,
        placeholder: str | None = None,
        convert_type: str | None = None,
        format_value: Callable | None = None,
        index_start: int = 0,
        arg_size: int = 1,
    ):
        self._reader = relational_reader
        self._table_name = table
        self.index_column = index_column
        self.value_column = value_column
        self.predicate = predicate
        self.placeholder = placeholder
        self.convert_type = convert_type
        self.format_value = format_value or str
        self.index_start = index_start
        super().__init__(
            id=id,
            handler=self.handle,
            arg_size=arg_size,
        )

    @cached_property
    def table(self) -> Table:
        # Installing a quantifier need not load its table unless it is used.
        table = self._reader[self._table_name]
        if self.index_column:
            table.ensure_index(self.index_column)
        return table

    def range_format(
        self,
        value: tuple[QuantifiedScalar, QuantifiedScalar],
        custom_formatter: Callable[[QuantifiedScalar], str] | None = None,
    ) -> str:
        lower, upper = value
        if lower == upper:
            return str(lower)
        if self.placeholder:
            return self.placeholder
        return f"({lower}-{upper})"

    def handle(self, v):
        try:
            if self.convert_type == "short" and v and v < 0:
                v = v + 0x10000

            v = v - self.index_start

            if self.index_column:
                result = self.table.index[self.index_column][v]
                value = self.get_value(result, self.value_column)
            else:
                value = self.table[v][self.value_column]

            return self.format_value(value)
        except KeyError as exc:
            if self.placeholder is not None:
                return self.placeholder
            raise ValueError(f"{self.id}: no {self._table_name} entry for {v}") from exc

    def get_value(
        self,
        result: DatRecord | list[DatRecord],
        column: str | None = None,
        convert_type: str | None = None,
    ) -> TranslationCell | list[TranslationCell]:
        rows = [result] if isinstance(result, DatRecord) else list(result)

        if self.predicate:
            rows = [r for r in rows if r[self.predicate[0]] == self.predicate[1]]

        values: list[TranslationCell] = [r[column] if column else r.rowid for r in rows]

        if convert_type == "short":
            values = [v - 0x10000 if isinstance(v, int) and v & 0x8000 else v for v in values]

        # Non-unique DAT indexes return an empty list for a missing key.
        # Neither [] nor a Python list of alternatives is a display value.
        if not values:
            raise KeyError(self.index_column)
        if len(values) != 1:
            raise ValueError(f"{self.id}: ambiguous {self._table_name} lookup")
        return values[0]


class TQClientString(TranslationQuantifier):
    def __init__(
        self,
        id: str,
        relational_reader: RelationalReader,
    ):
        self._reader = relational_reader
        super().__init__(
            id=id,
            type=self.QuantifierTypes.STRING,
            handler=self.handle,
        )

    @cached_property
    def table(self) -> Table:
        table = self._reader["ClientStrings.dat64"]
        table.ensure_index("Id")
        return table

    def handle(self, cs_id):
        try:
            cs = self.table.index["Id"][cs_id]["Text"]
        except KeyError:
            warnings.warn(
                '"%s" not found in ClientStrings.dat. Check custom descriptions file.' % cs_id,
                TranslationWarning,
            )
            raise
        return cs


class TranslationResult(TranslationReprMixin[object]):
    """
    Translation result of TranslationFile.get_translation.

    Attributes
    ----------
    found
        List of found Translation instances (in order)
    found_lines
        List of related translated strings (in order)
    lines
        List of translated strings (minus missing ones)
    missing_ids
        List of missing identifier tags
    missing_values
        List of missing identifier values
    partial
        List of partial matches of translation tags (in order)
    values
        List of values (in order)
    values_unused
        List of unused values
    values_parsed
        List of parsed values (i.e. with quantifier applied)
    source_ids
        List of the original tags passed before the translation occurred
    source_values
        List of the original values passed before the translation occurred
    extra_strings
        List of dictionaries containing extra strings returned.
        The key is the quantifier id used and the value is the string returned.
    markers
        List of marker id sets returned for each translation.
    string_instances
        List of TranslationString instances corresponding to each of the found
        translations in the working language
    """

    __slots__ = [
        "found",
        "found_lines",
        "lines",
        "missing_ids",
        "missing_values",
        "partial",
        "values",
        "values_unused",
        "values_parsed",
        "source_ids",
        "source_values",
        "extra_strings",
        "markers",
        "string_instances",
    ]

    def __init__(
        self,
        found,
        found_lines,
        lines,
        missing_ids,
        missing_values,
        partial,
        values: list[list[StatInput]],
        values_unused,
        values_parsed,
        source_ids,
        source_values,
        extra_strings,
        string_instances,
        markers: list[frozenset[MarkerKind]] | None = None,
    ):
        self.found: list[Translation] = found
        self.found_lines: list[str] = found_lines
        self.lines: list[str] = lines
        self.missing_ids: list[TranslationId] = missing_ids
        self.missing_values: list[int] = missing_values
        self.partial: list[Translation] = partial
        self.values = values
        self.values_unused: list[int] = values_unused
        self.values_parsed: list[str] = values_parsed
        self.source_ids: list[TranslationId] = source_ids
        self.source_values: Mapping[str, StatInput] = source_values
        self.extra_strings: list[dict[str, str]] = extra_strings
        self.markers: list[frozenset[MarkerKind]] = markers if markers is not None else []
        self.string_instances: list[TranslationString] = string_instances

    @property
    def tf_indices(self) -> list[int]:
        """
        Get list of indices of translations that were used from the translation file
        """
        return [tr.tf_index for tr in self.found]

    @property
    def found_ids(self) -> list[list[TranslationId]]:
        """
        Generates a list of found ids and returns it.

        Returns
        -------
        list[list[str]]
            List of found ids
        """
        return [tr.ids for tr in self.found]

    @property
    def missing(self):
        """
        Zips missing_ids and missing_values.

        Returns
        -------
        zip
        """
        return zip(self.missing_ids, self.missing_values, strict=False)


# Keep the original order, with constant-time removal by object identity.
_TranslationEntries = dict[int, Translation]


class TranslationFile(AbstractFileReadOnly[None]):
    """
    Translation file reader.

    Translation files can be found in the following folder in the content.ggpk:

    Metadata/StatDescriptions/xxx_descriptions.csd

    Attributes
    ----------
    translations : list[Translation]
        List of parsed Translation instances (in order)
    translations_hash   : dict[str, list[Translation]]
        Mapping of parsed Translation instances with their id(s) as
        key.

        Each value is a list of Translation instances, even if there
        is only one.
    """

    __slots__ = [
        "_translations",
        "_hash",
        "_base_dir",
        "_parent",
        "_included",
        "_removed",
        "_suppressed",
        "_next_index",
        "_pending",
    ]

    _VIRTUAL_STAT_LOOKUP = {
        "corrosive_shroud_maximum_stored_poison_damage": "virtual_plague_bearer_maximum_stored_poison_damage"
    }

    def __init__(
        self,
        file_path: Iterable[str] | str | None = None,
        base_dir: str | None = None,
        parent: "TranslationFileCache | None" = None,
    ):
        """
        Creates a new TranslationFile instance from the given translation
        file(s).

        file_path can be specified to initialize the file(s) right away. It
        takes the same arguments as TranslationFile.read.

        Some translation files have an "include" tag which includes the
        translation strings of another translation file automatically. By
        default that behaviour is ignored and a warning is raised.
        To enable the automatic include, specify either of the base_dir or
        parent variables.

        Includes are relative to the root of Content.ggpk. Keep the same
        directory structure when using extracted files.

        Parameters
        ----------
        file_path : Iterable or str or None
            The file to read. Can also accept an iterable of files to read
            which will all be merged into one file. Also see
            read
        base_dir : str or None
            Base directory from where other translation files that contain the
            "include" tag will be included
        parent : TranslationFileCache or None
            parent TranslationFileCache that will be used for inclusion

        Raises
        ------
        ValueError
            if both parent and base_dir are specified
        TypeError
            if parent is not a TranslationFileCache
        """
        self._pending: dict[TranslationId, tuple[re.Match[str], int, int]] = {}
        self._translations: list[Translation] = []
        self._next_index = 0
        self._included: TranslationFile | None = None
        self._removed: set[int] = set()
        self._suppressed: set[TranslationId] = set()
        self._hash: dict[TranslationId, list[Translation]] = {}
        self._base_dir: str | None = base_dir

        if parent is not None:
            if not isinstance(parent, TranslationFileCache):
                raise TypeError("Parent must be a TranslationFileCache.")
            if base_dir is not None:
                raise ValueError("Set either parent or base_dir, but not both.")

        self._parent: TranslationFileCache | None = parent

        # Note str must be first since strings are iterable as well
        if isinstance(file_path, (str, bytes, io.BytesIO)):
            self.read(file_path)
        elif isinstance(file_path, Iterable):
            for path in file_path:
                self.merge(TranslationFile(path))

    @staticmethod
    def _read_strings(data: str, offset: int, end: int, language: TranslationLanguage) -> None:
        count = regex_int.search(data, offset, end)
        if count is None:
            raise ParserError(f"Missing translation string count near offset {offset}")
        offset = count.end()
        ids = language.parent.ids
        for _ in range(int(count.group())):
            match = regex_translation_string.search(data, offset, end)
            if not match:
                line = data.count("\n", 0, offset) + 1
                raise ParserError(f"Malformed translation string near line {line} for {ids}")
            offset = match.end()
            text = TranslationString(parent=language)
            text.restrictions = match["restriction"].split()
            limits = match["minmax"].split()
            if len(limits) < len(ids):
                raise ParserError(f"Missing translation range for {ids} at offset {match.start()}")
            for limit in limits[: len(ids)]:
                low, separator, high = limit.removeprefix("!").partition("|")
                minimum = int(low) if regex_isnumber.match(low) else None
                if separator:
                    maximum = int(high) if regex_isnumber.match(high) else None
                else:
                    maximum = minimum
                    if minimum is None and low != "#":
                        warnings.warn(
                            f"Malformed translation range {limit!r} for {ids}. Assuming # instead.",
                            TranslationWarning,
                        )
                TranslationRange(minimum, maximum, parent=text, negated=limit.startswith("!"))

            # Physical line breaks are for readability. Escaped newlines belong to the text.
            text._set_string("".join(line.strip() for line in match["description"].splitlines()))
            if match["quantifier"]:
                text.quantifier.register_from_string(match["quantifier"])

    def _read_description(
        self, data: str, header: re.Match[str], end: int, index: int
    ) -> Translation | None:
        ids = regex_ids.search(data, header.end(), end)
        if ids is None:
            raise ValueError(f"Missing translation IDs near offset {header.end()}")
        translation = Translation(identifier=header["identifier"], tf_index=index, parent=self)
        translation.ids = [TranslationId(value) for value in ids[2].split()]
        if len(translation.ids) != int(ids[1]):
            raise ValueError(
                f"Expected {ids[1]} translation IDs at offset {ids.start()}, got {translation.ids}"
            )

        # Every block starts in English. Stop once we have the requested language
        # and its fallback instead of scanning the remaining localizations.
        selected = self._parent.language if self._parent else None
        language = "English"
        offset = ids.end()
        while True:
            following = regex_lang.search(data, offset, end)
            # A change in another language makes this an override, even if the
            # selected text is identical. Its position determines skill stat order.
            if selected and language == "English" and following:
                translation._localization_hash = hash(data[following.start() : end].strip())
            if selected is None or language in ("English", selected):
                group = TranslationLanguage(language, parent=translation)
                self._read_strings(data, offset, following.start() if following else end, group)
                if language == "English" and all(text.restrictions for text in group.strings):
                    # Some files add just the gem_quality description for a
                    # stat whose ordinary translation lives in a shared include.
                    if any("gem_quality" in text.restrictions for text in group.strings):
                        translation.quality_only = True
                    elif not following:
                        return None
            if following is None or language == selected:
                return translation
            offset = following.end()
            language = following["language"]

    def _read(self, buffer, *args, defer_descriptions=False, **kwargs):
        self._next_index = 0
        entries: _TranslationEntries = {}
        self._pending.clear()
        self._hash.clear()
        self._suppressed.clear()
        self._included = None
        self._removed.clear()
        data = _decode_descriptions(buffer.read())

        # Browser readers usually need just a handful of the 11k descriptions.
        # Only independent, single-ID blocks can be postponed. Keep compound
        # IDs, duplicates, removals and non-leading merges in source order.
        deferred = {}
        counts: Counter[str] = Counter()
        tokens = regex_tokens.finditer(data)
        if defer_descriptions and self._parent and self._parent.share_includes:
            headers = list(_preview_tokens(data))
            tokens = iter(headers)
            if not any(h["include"] for h in headers[1:]):
                for header in headers:
                    if header["no_description"]:
                        counts[header["no_description"]] += 1
                    elif header["description"] and (ids := regex_ids.search(data, header.end())):
                        names = ids[2].split()
                        counts.update(names)
                        if len(names) == 1:
                            deferred[header.start()] = names[0]

        match = next(tokens, None)
        while match is not None:
            match_next = next(tokens, None)
            if match["description"]:
                end = match_next.start() if match_next else len(data)
                key = deferred.get(match.start())
                if key and counts[key] == 1:
                    self._pending[TranslationId(key)] = (match, end, self._next_index)
                else:
                    translation = self._read_description(data, match, end, self._next_index)
                    if translation is not None:
                        self._add(translation, entries)
                self._next_index += 1
            elif match.group("no_description"):
                self._remove_translation_hashed(
                    TranslationId(match.group("no_description")), entries
                )
            elif match.group("include"):
                if self._parent:
                    include_file = match.group("include").replace("\\", "/")
                    other = self._parent.get_file(include_file)
                    # Skill-specific files typically start with the same huge
                    # dictionary. Keep only local overrides for forward lookups.
                    if (
                        self._parent.share_includes
                        and not self._next_index
                        and data.count('include "') == 1
                    ):
                        self._included = other
                        self._suppressed.update(other._suppressed)
                        self._next_index = other._next_index
                    else:
                        self._merge(other, entries)
                elif self._base_dir:
                    path = os.path.join(self._base_dir, match.group("include"))
                    self._merge(TranslationFile(path, base_dir=self._base_dir), entries)
                else:
                    warnings.warn(
                        "Translation file includes other file, but no base_dir "
                        "or parent specified. Skipping.",
                        TranslationWarning,
                    )
            match = match_next
        self._translations = list(entries.values())

    def suppresses(self, stat: str) -> bool:
        """Explicit no_description is different from an unresolved dictionary key."""
        return TranslationId(stat) in self._suppressed and not self.describes(stat)

    def describes(self, stat: str) -> bool:
        """Check one stat without copying the index of every included file."""
        return bool(self._lookup(TranslationId(stat)))

    def _lookup(self, key: TranslationId) -> list[Translation] | None:
        if key in self._pending:
            header, end, index = self._pending[key]
            entry = self._read_description(header.string, header, end, index)
            del self._pending[key]
            if entry is not None:
                added: _TranslationEntries = {}
                self._add(entry, added)
                self._translations.extend(added.values())
        local = self._hash.get(key)
        if local is None and self._included is not None:
            return self._included._lookup(key)
        return local

    def _finish_pending(self) -> None:
        for key in list(self._pending):
            self._lookup(key)
        self._translations.sort(key=lambda t: t.tf_index)

    def _materialize(self) -> None:
        if self._parent and self._parent.read_options.get("defer_descriptions"):
            self._finish_pending()
        # Enumeration and explicit merges need the full
        # ordered data. Empty local lists mask inherited no_description IDs.
        if self._included is None:
            return
        self._translations = [
            t for t in self._included.translations if id(t) not in self._removed
        ] + self._translations
        combined = {k: v.copy() for k, v in self._included.translations_hash.items()}
        for key, values in self._hash.items():
            if values:
                combined[key] = values
            else:
                combined.pop(key, None)
        self._hash = combined
        self._included = None
        self._removed.clear()

    @property
    def translations(self) -> list[Translation]:
        self._materialize()
        return self._translations

    @property
    def translations_hash(self) -> dict[TranslationId, list[Translation]]:
        self._materialize()
        return self._hash

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, TranslationFile):
            return False

        for attr in ("translations", "translations_hash"):
            if getattr(self, attr) != getattr(other, attr):
                return False

        return True

    def _remove_translation_hashed(
        self, translation_id: TranslationId, entries: _TranslationEntries
    ) -> None:
        self._suppressed.add(translation_id)
        for old in self._lookup(translation_id) or ():
            self._discard(old, entries)
            # A compound description must disappear from every lookup.
            for key in old.ids:
                remaining = [entry for entry in self._lookup(key) or () if entry is not old]
                if remaining or self._included is not None:
                    self._hash[key] = remaining
                else:
                    self._hash.pop(key, None)

    def _discard(self, old: Translation, entries: _TranslationEntries) -> None:
        if self._included is not None and old.parent is not self:
            self._removed.add(id(old))
        else:
            entries.pop(id(old), None)

    def _add(self, entry: Translation, entries: _TranslationEntries) -> None:
        entries[id(entry)] = entry
        for key in entry.ids:
            self._add_translation_hashed(key, entry, entries)

    def _add_translation_hashed(
        self, translation_id: TranslationId, translation: Translation, entries: _TranslationEntries
    ) -> None:
        existing = self._lookup(translation_id) or []
        for previous in existing:
            if previous is translation:
                return
            if previous.quality_only != translation.quality_only:
                continue
            if (
                translation == previous
                and translation._localization_hash == previous._localization_hash
            ):
                entries.pop(id(translation), None)
                return
            if translation.ids == previous.ids:
                self._hash[translation_id] = [
                    translation if entry is previous else entry for entry in existing
                ]
                self._discard(previous, entries)
                return
            warnings.warn(f'Duplicate id "{translation_id}"', DuplicateIdentifierWarning)
        self._hash[translation_id] = [*existing, translation]

    def merge(self, other: "TranslationFile") -> None:
        """Append descriptions in source order without changing the source file."""
        if not isinstance(other, TranslationFile):
            raise TypeError("Expected a TranslationFile")
        if self._pending:
            self._finish_pending()
        entries = {id(t): t for t in self._translations}
        self._merge(other, entries)
        self._translations[:] = entries.values()

    def _merge(self, other: "TranslationFile", entries: _TranslationEntries) -> None:
        # A description can cover several stat IDs. Offset it once, counting
        # even the slots of hidden or overridden descriptions in both files.
        for key in other._suppressed:
            if other.suppresses(key):
                self._remove_translation_hashed(key, entries)
        for entry in other.translations:
            if self._next_index or self._included is not None:
                entry = copy(entry)
                entry.parent = self
                entry.tf_index += self._next_index
            self._add(entry, entries)
        self._next_index += other._next_index

    @overload
    def get_translation(
        self,
        tags: Sequence[str],
        values: Mapping[str, StatInput] | list[StatInput],
        *,
        full_result: Literal[True],
        lang: str | None = "English",
        restriction: str | None = None,
        use_placeholder: bool | Callable[[int], str] | None = False,
        standalone: bool = False,
    ) -> TranslationResult: ...

    @overload
    def get_translation(
        self,
        tags: Sequence[str],
        values: Mapping[str, StatInput] | list[StatInput],
        *,
        only_values: Literal[True],
        lang: str | None = "English",
        restriction: str | None = None,
        use_placeholder: bool | Callable[[int], str] | None = False,
    ) -> dict[str, tuple[str, str] | None]: ...

    @overload
    def get_translation(
        self,
        tags: Sequence[str],
        values: Mapping[str, StatInput] | list[StatInput],
        lang: str | None = "English",
        restriction: str | None = None,
        *,
        full_result: bool = False,
        use_placeholder: bool | Callable[[int], str] | None = False,
        only_values: bool = False,
    ) -> list[str]: ...

    def get_translation(
        self,
        tags: Sequence[str],
        values: Mapping[str, StatInput] | list[StatInput],
        lang: str | None = "English",
        restriction: str | None = None,
        full_result: bool = False,
        use_placeholder: bool | Callable[[int], str] | None = False,
        only_values: bool = False,
        *,
        standalone: bool = False,
    ) -> TranslationResult | dict[str, tuple[str, str] | None] | list[str]:
        """Format nonzero stats in the requested language.

        Supply values in tag order or by ID. A mapping can include companion
        values for a multi-stat description. Missing companions count as zero.
        On a complete standalone modifier, absent stats can select a branch
        (e.g. no damage override), but never supply a displayed number.
        Use full_result for the matched descriptions and any missing tags,
        only_values for formatted numbers, or use_placeholder to label slots.
        """
        if isinstance(tags, str):
            tags = [tags]
        if isinstance(values, list):
            values = dict(zip(tags, values, strict=False))

        aliases = self._VIRTUAL_STAT_LOOKUP
        tag_ids = [TranslationId(aliases.get(tag, tag)) for tag in tags]
        for key, alias in aliases.items():
            if key in values:
                values = {**values, alias: values[key]}

        trans_found: list[Translation] = []
        trans_missing = []
        trans_missing_values = []
        trans_found_values: list[list[StatInput]] = []
        partial = []
        for tag in tag_ids:
            if tag not in values:
                warnings.warn(
                    f"tag {tag} not present in supplied values {values}", TranslationWarning
                )
                continue
            value = values[tag]
            if value == 0 or value == (0, 0):
                continue

            matches = self._lookup(tag)
            if matches and (len(matches) > 1 or matches[0].quality_only):
                quality = restriction == "gem_quality" and any(t.quality_only for t in matches)
                matches = [t for t in matches if t.quality_only == quality]
            if not matches:
                trans_missing.append(tag)
                trans_missing_values.append(value)
                continue

            for tr in matches:
                if tr in trans_found:
                    continue
                trans_found.append(tr)
                # Several tags can point to the same description. Fill its
                # inputs once for both the formatter and the detailed result.
                numbers = []
                incomplete = False
                for key in tr.ids:
                    number = values.get(key)
                    if number is None:
                        if not standalone:
                            if (missing_inputs := _PARTIAL_INPUTS.get()) is not None:
                                missing_inputs.add(key)
                            incomplete = True
                        number = 0
                    numbers.append(number)
                if incomplete:
                    partial.append(tr)
                trans_found_values.append(numbers)

        if partial:
            warnings.warn(
                "Partial tag match (omitted inputs treated as zero): "
                + "; ".join(", ".join(tr.ids) for tr in partial),
                PartialTagMatchWarning,
            )

        trans_lines = []
        trans_found_lines = []
        unused = []
        values_parsed = []
        extra_strings = []
        markers: list[frozenset[MarkerKind]] = []
        string_instances = []
        formatted_values = {}
        for tr, numbers in zip(trans_found, trans_found_values, strict=True):
            tl = tr.get_language(lang)
            match = tl.get_string(numbers, restriction) if tl is not None else None
            if (
                standalone
                and match
                and any(values.get(tr.ids[i]) is None for i in match.string.tags)
            ):
                match = None
            if match is not None:
                ts = match.string
                string_instances.append(ts)
                result = ts.format_string(match.values, match.is_range, use_placeholder)
                trans_lines.append(result.string)
                trans_found_lines.append(result.string)
                values_parsed.append(result.values)

                if only_values:
                    for stat, val in zip(tr.ids, result.formatted_values, strict=False):
                        if val:
                            formatted_values[stat] = val

                if full_result:
                    unused.append(result.unused)
                    extra_strings.append(result.extra_strings)
                    markers.append(result.markers)
            else:
                trans_found_lines.append("")
                values_parsed.append([])

        if full_result:
            return TranslationResult(
                found=trans_found,
                found_lines=trans_found_lines,
                lines=trans_lines,
                missing_ids=trans_missing,
                missing_values=trans_missing_values,
                partial=partial,
                values=trans_found_values,
                values_unused=unused,
                values_parsed=values_parsed,
                source_ids=tag_ids,
                source_values=values,
                extra_strings=extra_strings,
                markers=markers,
                string_instances=string_instances,
            )
        if only_values:
            return formatted_values
        return trans_lines


@doc(append=AbstractFileCache)
class TranslationFileCache(AbstractFileCache[TranslationFile, TranslationFile]):
    """Read each translation file once and resolve includes from the same cache."""

    FILE_TYPE = TranslationFile

    @doc(prepend=AbstractFileCache.__init__)
    def __init__(
        self,
        *args,
        merge_with_custom_file: bool | TranslationFile | None = None,
        sequel=1,
        share_includes: bool = False,
        language: str | None = None,
        **kwargs,
    ):
        """Select one language plus English, or leave language unset to parse all.

        Read-only exporters can share a leading include. Pass a custom file
        for overrides, or True for the bundled descriptions.
        """
        self.share_includes = share_includes
        self.sequel = sequel
        self.language = language
        if merge_with_custom_file is True:
            self._custom_file = get_custom_translation_file(sequel=sequel)
        elif isinstance(merge_with_custom_file, TranslationFile):
            self._custom_file = merge_with_custom_file
        elif merge_with_custom_file is None or merge_with_custom_file is False:
            self._custom_file = None
        else:
            raise TypeError("Expected a TranslationFile or a boolean")
        # Preloading uses the options set above.
        super().__init__(*args, **kwargs)

    def __getitem__(self, item: str) -> TranslationFile:
        """Accept paths relative to the selected game's StatDescriptions folder."""
        dir_name = "Data/StatDescriptions/" if self.sequel == 2 else "Metadata/StatDescriptions/"
        if not item.startswith(dir_name):
            item = dir_name + item
        return self.get_file(item)

    @doc(doc=AbstractFileCache._get_file_instance_args)
    def _get_file_instance_args(self, file_name: str) -> dict[str, object]:
        return {"parent": self}

    def _create_instance(self, file_name: str) -> TranslationFile:
        try:
            tf = super()._create_instance(file_name)
        except UnicodeError as exc:
            raise ValueError(f"{file_name}: {exc}") from exc
        if self._custom_file:
            tf.merge(self._custom_file)
        return tf


_custom_translation_files: dict[int, TranslationFile] = {}


def get_custom_translation_file(sequel: int = 1) -> TranslationFile:
    """Load each game's bundled stat descriptions once, unless explicitly overridden."""
    if sequel not in _custom_translation_files:
        set_custom_translation_file(sequel=sequel)
    return _custom_translation_files[sequel]


def set_custom_translation_file(file: str | None = None, sequel: int = 1) -> None:
    """Set one game's custom descriptions, or restore its bundled file if omitted."""
    wiki = "poe1" if sequel == 1 else "poe2"

    custom_file = os.path.join(
        os.path.dirname(CUSTOM_TRANSLATION_FILE), wiki, os.path.basename(CUSTOM_TRANSLATION_FILE)
    )
    _custom_translation_files[sequel] = TranslationFile(file_path=file or custom_file)


custom_translation_file = property(
    fget=get_custom_translation_file,
    fset=set_custom_translation_file,
)

# The declarative handlers register themselves when their module loads.
importlib.import_module(f"{__package__}.translation_quantifiers")
