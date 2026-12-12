"""Utilities for accessing Path of Exile's translation file format.

Utilities for parsing and using GGG translations.

The translation GGG provides are generally suffixed by _descriptions.csd and
can be found in the MetaData/StatDescriptions/ folder.

.. todo::

    optimize __hash__ very slow atm; or remove, but it is needed for the diffs
    reverse for non-number values?

    Fix empty translation strings

    passive_skill_stat_descriptions: tolerance vs missing stuff.

Public API
-------------------------------------------------------------------------------

API for common and every day use.

Most of the time you'll just want to import the :class:`TranslationFile` or
:class:`TranslationFileCache` classes and work with the instantiated
:meth:`TranslationFile.get_translation` and
:meth:`TranslationFile.reverse_translation` methods.

The result formats :class:`TranslationResult` and
:class:`TranslationReverseResult` provide optional wrappers around the function
results that contain extra information and utility methods.


.. autoclass:: TranslationFile
    :inherited-members:

.. autoclass:: TranslationFileCache
    :inherited-members:
    :special-members: __getitem__

.. autoclass:: TranslationResult

.. autoclass:: TranslationReverseResult

.. autofunction:: get_custom_translation_file

.. autofunction:: set_custom_translation_file

.. autofunction:: install_data_dependant_quantifiers

Internal API
-------------------------------------------------------------------------------

API for internal use, but still may be useful to work with more directly.

.. autoclass:: Translation
    :special-members: __eq__

.. autoclass:: TranslationLanguage
    :special-members: __eq__

.. autoclass:: TranslationString
    :special-members: __eq__

.. autoclass:: TranslationRange
    :special-members: __eq__

.. autoclass:: TranslationQuantifierHandler
    :special-members: __eq__

Warning Classes
===============================================================================

.. autoclass:: TranslationWarning

.. autoclass:: MissingIdentifierWarning

.. autoclass:: UnknownIdentifierWarning

.. autoclass:: DuplicateIdentifierWarning
"""

import io
import os
import re
import warnings
from collections import OrderedDict, defaultdict
from collections.abc import Callable, Generator, Iterable, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from enum import IntEnum
from functools import cached_property
from string import ascii_letters
from types import ModuleType
from typing import Generic, Literal, NamedTuple, NewType, TypeAlias, TypedDict, TypeVar, overload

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
    "install_data_dependant_quantifiers",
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

regex_ids = re.compile(r"\S+.*(?!\s[0-9]+)", re.UNICODE | re.MULTILINE)
regex_id_strings = re.compile(r"([\S]+)", re.UNICODE)
regex_strings = re.compile(r'(?:"(.+)")|([\S]+)+', re.UNICODE)
regex_int = re.compile(r"[0-9]+", re.UNICODE)
regex_isnumber = re.compile(r"^-?[0-9]+$", re.UNICODE)
regex_lang = re.compile(r'^[\s]*lang "(?P<language>[\w ]+)"[\s]*$', re.UNICODE | re.MULTILINE)
regex_tokens = re.compile(
    r'(?:^"(?P<header>.*)"$)'
    r'|(?:^include "(?P<include>.*)")'
    r"|(?:^no_description[ \t]*(?P<no_description>[\w+%]*)[ \t]*$)"
    r"|(?P<description>^description[\s]*(?P<identifier>[\S]*)[\s]*$)",
    re.UNICODE | re.MULTILINE,
)

# Warnings


# Inputs are numeric. Quantifiers can turn them into client strings or return
# no value for an unresolved lookup.
StatNumber = int | float
"""A numeric stat value, i.e. what the game data files store for a stat."""


class StatRange(NamedTuple):
    """
    Inclusive range of stat values, i.e. the minimum and maximum of a stat.

    A :class:`StatRange` is a tuple, so it can be passed wherever a
    ``(minimum, maximum)`` pair is accepted.
    """

    min: StatNumber
    max: StatNumber


StatInput = StatNumber | StatRange
"""Value to interpolate into a stat string. If a range is supplied, the range
will be displayed instead."""

StatValue = StatInput
"""Backward-compatible name of :data:`StatInput`."""

QuantifiedScalar = StatNumber | str | None
QuantifiedValue = QuantifiedScalar | tuple[QuantifiedScalar, QuantifiedScalar]

TranslationCell: TypeAlias = StatNumber | str | DatRecord | None
"""A single value read from a dat table cell (or produced by a quantifier)."""


def enum_member_value(namespace: ModuleType, enum_name: str, member_name: str) -> int:
    """Read an enum member from a per-version constants module.

    The constants modules are supplied by :func:`PyPoE.game.constants.sequel`,
    so the enum type is only known at runtime.
    """
    enum_type = getattr(namespace, enum_name, None)
    if enum_type is None:
        raise TypeError(f"Constants namespace is missing {enum_name}")
    member = enum_type.__members__.get(member_name)
    if member is None:
        raise TypeError(f"{enum_name} is missing {member_name}")
    return int(member.value)


_custom_translation_file: "TranslationFile | None" = None


class TranslationWarning(ParserWarning):
    pass


class PartialTagMatchWarning(TranslationWarning):
    """Some inputs to a composite translation are absent and default to zero."""


class MissingIdentifierWarning(TranslationWarning):
    pass


class UnknownIdentifierWarning(TranslationWarning):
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
        List of :class:`TranslationLanguage` instances for this
        :class:`Translation`
    ids
        List of ids associated with this translation
    identifier
        Identifier if present else None
    tf_index
        Index within the translation file
    """

    __slots__ = ["languages", "ids", "identifier", "tf_index"]

    _REPR_EXTRA_ATTRIBUTES = OrderedDict((("ids", None),))

    parent: "TranslationFile"

    def __init__(self, identifier: str | None, tf_index: int, parent: "TranslationFile") -> None:
        self.languages: list[TranslationLanguage] = []
        self.ids: list[TranslationId] = []
        self.identifier: str | None = identifier
        self.tf_index: int = tf_index
        self.parent = parent

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Translation):
            return False

        if self.ids != other.ids:
            return False

        if self.languages != other.languages:
            return False

        if self.identifier != other.identifier:
            return False

        return True

    def __hash__(self) -> int:
        return hash((tuple(self.languages), tuple(self.ids)))

    def diff(self, other: object) -> None:
        if not isinstance(other, Translation):
            raise TypeError()

        if self.ids != other.ids:
            _diff_list(self.ids, other.ids, diff=False)

        if self.languages != other.languages:
            _diff_list(self.languages, other.languages)

    def get_language(self, language: str | None = "English") -> "TranslationLanguage | None":
        """
        Returns the :class:`TranslationLanguage` record for the specified
        language.

        As a fallback if the language is not found, the English
        :class:`TranslationLanguage` record will be returned.

        Parameters
        ----------
        language : str
            The language to get.


        Returns
        -------
            Returns the :class:`TranslationLanguage` record for the specified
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
    Used for the return value of :meth:`TranslationString:format_string`.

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
    A :class:`TranslationString` that matched a set of values.

    Attributes
    ----------
    string
        The :class:`TranslationString` that should be used for formatting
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
        The parent :class:`Translation` instance
    language : str
        the language of this instance
    strings : list[TranslationString]
        List of :class:`TranslationString` instances for this language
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
        if not isinstance(other, TranslationLanguage):
            return False

        if self.language != other.language:
            return False

        if self.strings != other.strings:
            return False

        return True

    def __hash__(self) -> int:
        return hash((self.language, tuple(self.strings)))

    def diff(self, other: object) -> None:
        if not isinstance(other, TranslationLanguage):
            raise TypeError()

        if self.language != other.language:
            print("Self: %s, other: %s" % (self.language, other.language))

        if self.strings != other.strings:
            _diff_list(self.strings, other.strings)

    def get_string(
        self,
        values: Sequence[StatInput],
        restriction: str | None,
    ) -> "TranslationStringMatch | None":
        """
        Selects the :class:`TranslationString` that best matches the given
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

        temp: list[tuple[int, TranslationString]] = []
        for ts in self.strings:
            # TODO: check whether this really is a non issue now
            # if len(values) != len(ts.range):
            #   raise Exception('mismatch %s' % ts.range)

            if ts.restrictions:
                # only known restrictions are 'table_only' and 'gem_quality'
                if restriction is None:
                    continue

                # Explicit handling of known restrictions
                if restriction == "gem_quality":
                    if "gem_quality" in ts.restrictions:
                        pass
                    else:
                        continue
                else:
                    continue

            match = ts.match_range(test_values)
            temp.append((match, ts))

        # Only the highest scoring/matching translation...
        rating, ts = max(temp, key=lambda item: item[0], default=(0, None))

        if rating <= 0 or ts is None:
            return None

        return TranslationStringMatch(string=ts, values=short_values, is_range=is_range)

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
            See :meth:`TranslationString:format_string` for details.
        """
        match = self.get_string(values, restriction)
        if match is None:
            return None
        return match.string.format_string(match.values, match.is_range, use_placeholder)

    def reverse_string(self, string: str) -> list[int] | None:
        """
        Attempts to find a match for the given string and returns a list of
        reversed values if a match is found for this language.

        Parameters
        ----------
        string : str
            String to match against


        Returns
        -------
        None or list
            handled list of values or None if not found
        """
        # TODO: Should only match one at a time. But may be not?
        for ts in self.strings:
            result = ts.reverse_string(string)
            if result is None:
                continue

            return result

        return None


class TranslationString(TranslationReprMixin[TranslationLanguage]):
    """
    Representation of a single translation string. Each string comes with
    it's own quantifiers and acceptable range.

    Attributes
    ----------
    parent
        parent :class:`TranslationLanguage` instance
    quantifier
        the associated :class:`TranslationQuantifierHandler` instance for this
        translation string
    range
        list of :class:`TranslationRange` instances containing the acceptable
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

    # replacement tags used in translations
    _re_split = re.compile(r"(?<!>|\{)(?:\{(?P<id>[0-9]*)(?:[\:]*)(?P<type>[^\}]*)\})", re.UNICODE)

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
        if not isinstance(other, TranslationString):
            return False

        if self.quantifier != other.quantifier:
            return False

        if self.range != other.range:
            return False

        if self.string != other.string:
            return False

        return True

    def __hash__(self) -> int:
        return hash((self.string, tuple(self.range), self.quantifier))

    def _set_string(self, string: str) -> None:
        string = string.replace("%%", "%").replace("\\n", "\n")

        start = None
        for match in self._re_split.finditer(string):
            self.strings.append(string[start : match.start()])
            intid = match.group("id")
            if intid:
                self.tags.append(int(intid))
            # Empty values appear in order
            else:
                if len(self.tags):
                    self.tags.append(self.tags[-1] + 1)
                else:
                    self.tags.append(0)

            self.tags_types.append(match.group("type"))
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

    @property
    def as_format_string(self) -> str:
        """
        The translation string as python str.format string

        Returns
        -------
        str
            str.format string
        """
        s = []
        for i, tag in enumerate(self.tags):
            s.append(self.strings[i])
            s.append("{%s}" % tag)
        s.append(self.strings[-1])
        return "".join(s)

    def diff(self, other: object) -> None:
        if not isinstance(other, TranslationString):
            raise TypeError()

        if self.quantifier != other.quantifier:
            self.quantifier.diff(other.quantifier)

        if self.range != other.range:
            _diff_list(self.range, other.range)

        if self.string != other.string:
            print("String mismatch: %s vs %s" % (self.string, other.string))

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
            if (
                "+" in self.tags_types[i]
                and isinstance(signed_value, (int, float))
                and signed_value > 0
            ):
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
            # TODO: This error handling is not very useful for tracking down problems
            try:
                string = extra_strings["custom_client_string"].format(*quantified)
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

    def reverse_string(self, string: str) -> list[int] | None:
        """
        Attempts to match this :class:`TranslationString` against the given
        string.

        If a match is found, it will attempt to cast and reverse all values
        found in the string itself.

        For missing values, it will try to insert the range maximum/minimum
        values if set, otherwise None.

        Parameters
        ----------
        string
            string to match against


        Returns
        -------
            handled list of values or None if no match
        """
        index = 0
        values_indexes = []
        for i, partial in enumerate(self.strings):
            match = string.find(partial, index)
            if match == -1:
                return None
            # Matched at the start of string, no preceeding value

            # Fix for TR strings starting with value
            if i == 1 and self.strings[0] == "":
                values_indexes.append(match)
            index = match + len(partial)
            values_indexes.append(index)

        # Fix for TR strings ending with value
        if self.strings[-1] == "":
            values_indexes[-1] = None

        matched_values = []
        for i in range(0, len(values_indexes) - 1):
            j = i + 1
            matched_values.append(string[values_indexes[i] : values_indexes[j]])

        # tags may appear multiple times, reduce to one tag per value
        tags: dict[int, str] = {}
        for i, tag in enumerate(self.tags):
            tags[tag] = matched_values[i]

        values: list[StatNumber | str] = []
        values.extend(range(0, len(self.range)))
        for i in range(0, len(self.range)):
            if i in tags:
                # Fix for %1$+d
                values[i] = tags[i].strip("%")
            else:
                # The only definitive case
                r = self.range[i]
                warn = True
                min_value = r.min
                max_value = r.max
                if r.negated:
                    if max_value is not None:
                        val = max_value + 1
                    elif min_value is not None:
                        val = min_value - 1
                    else:
                        val = 1
                elif max_value is not None:
                    val = max_value
                    if min_value is not None and min_value == max_value:
                        val = min_value
                        warn = False
                elif min_value is not None:
                    val = min_value
                else:
                    val = 0

                if warn:
                    warnings.warn(
                        'Can not safely find a value at index "%s", using range value "%s" instead'
                        % (i, val),
                        TranslationWarning,
                    )

                values[i] = val
        return self.quantifier.handle_reverse(values)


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
        parent :class:`TranslationString` instance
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
        if not isinstance(other, TranslationRange):
            return False

        if self.min != other.min:
            return False

        if self.max != other.max:
            return False

        if self.negated != other.negated:
            return False

        return True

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


_QUANTIFIER_OVERRIDES: ContextVar["dict[str, TranslationQuantifier] | None"] = ContextVar(
    "translation_quantifier_overrides", default=None
)


@contextmanager
def use_translation_quantifiers(
    overrides: "dict[str, TranslationQuantifier]",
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

    reverse_handlers : dict[str, TranslationQuantifier]
        Class variable. Installed reverse handlers.
    """

    _REPR_EXTRA_ATTRIBUTES = OrderedDict(
        (
            ("index_handlers", None),
            ("string_handlers", None),
            ("marker_handlers", None),
        )
    )

    handlers: dict[str, "TranslationQuantifier"] = {}

    reverse_handlers: dict[str, "TranslationQuantifier"] = {}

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
            :class:`TranslationQuantifier` instance

        Returns
        -------
        """

        overrides = _QUANTIFIER_OVERRIDES.get()
        if overrides is not None:
            overrides[quantifier.id] = quantifier
        else:
            cls.handlers[quantifier.id] = quantifier
            cls.reverse_handlers[quantifier.id] = quantifier

    @classmethod
    def init(cls):
        names = dict(cls.handlers)
        overrides = _QUANTIFIER_OVERRIDES.get()
        if overrides:
            names.update(overrides)
        cls.regex = re.compile(r"(%s)(?!\_)" % "|".join(names), re.UNICODE)

    def diff(self, other: "TranslationQuantifierHandler") -> None:
        if not isinstance(other, TranslationQuantifierHandler):
            raise TypeError

        # if self.registered_handlers != other.registered_handlers:
        _diff_dict(self.index_handlers, other.index_handlers)
        _diff_dict(self.string_handlers, other.string_handlers)
        _diff_dict(self.marker_handlers, other.marker_handlers)

    def _lookup_quantifier(self, name: str, reverse: bool = False) -> "TranslationQuantifier":
        overrides = _QUANTIFIER_OVERRIDES.get()
        if overrides is not None and name in overrides:
            return overrides[name]
        return (self.reverse_handlers if reverse else self.handlers)[name]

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
                    "reading translation file. Add in PyPoE/poe/translations.py."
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

    def handle_reverse(self, values: list[StatNumber | str]) -> list[int]:
        """
        Reverses the quantifier for the given values.

        Parameters
        ----------
        values
            list of values

        Returns
        -------
            handled list of values
        """
        indexes = set(range(0, len(values)))
        for handler_name in self.index_handlers:
            try:
                f = self._lookup_quantifier(handler_name, reverse=True).reverse_handler
            except KeyError:
                self._warn_uncaptured(handler_name)
                break
            if f is None:
                self._warn_uncaptured(handler_name)
                continue
            for index in self.index_handlers[handler_name]:
                index -= 1
                indexes.remove(index)
                # TODO: handle string values
                values[index] = f(values[index])

        for index in indexes:
            values[index] = int(values[index])

        return [int(value) for value in values]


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
    reverse_handler
        function that reverses handles the values, if any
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
        "reverse_handler",
    ]

    def __init__(
        self,
        id: str,
        arg_size: int = 1,
        type: QuantifierTypes = QuantifierTypes.INT,
        handler: Callable[..., QuantifiedScalar] | None = None,
        reverse_handler: Callable | None = None,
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
        reverse_handler
            function that reverses handles the values, if any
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
        self.reverse_handler: Callable | None = reverse_handler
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
            reverse_handler=None,
        )

    def handle(self, *args):
        return self.relational_reader["ReminderText.dat64"].index["Id"][args[0].strip()]["Text"]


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
            reverse_handler=self.reverse,
        )

    def handle(self, v):
        return v**self.exponent * self.multiplier / self.divisor + self.addend

    def reverse(self, v):
        return ((float(v) - self.addend) * self.divisor / self.multiplier) ** (1 / self.exponent)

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
            reverse_handler=None if format_value else self.reverse,
            arg_size=arg_size,
        )

    @cached_property
    def table(self) -> Table:
        # Installing a quantifier need not load its table unless it is used.
        table = self._reader[self._table_name]
        if self.index_column and self.index_column not in table.index:
            table.build_index(self.index_column)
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
        except KeyError:
            return self.placeholder

    def reverse(self, v):
        reader = self.table
        if self.value_column not in reader.index:
            reader.build_index(self.value_column)
        result = reader.index[self.value_column][v]
        return self.get_value(result, self.index_column, self.convert_type)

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

        if len(values) == 1:
            return values[0]
        return values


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
            reverse_handler=None,
        )

    @cached_property
    def table(self) -> Table:
        table = self._reader["ClientStrings.dat64"]
        if "Id" not in table.index:
            table.build_index("Id")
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
    Translation result of :meth:`TranslationFile:get_translation`.

    Attributes
    ----------
    found
        List of found :class:`Translation` instances (in order)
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
        values: list[list[StatInput | None]],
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
        self.values: list[list[StatInput]] = [
            [0 if value is None else value for value in row] for row in values
        ]
        self.values_unused: list[int] = values_unused
        self.values_parsed: list[str] = values_parsed
        self.source_ids: list[TranslationId] = source_ids
        self.source_values: list[int] | list[tuple[int, int]] = source_values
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
        Zips :attr:`missing_ids` and :attr:`missing_values`.

        Returns
        -------
        zip
        """
        return zip(self.missing_ids, self.missing_values, strict=False)


class TranslationReverseResult(TranslationReprMixin[object]):
    """
    Result of :meth:`TranslationFile.reverse_translation`

    Attributes
    ----------
    translations
        List of :class:`Translation` instances
    values
        List of values
    """

    __slots__ = [
        "translations",
        "values",
    ]

    def __init__(self, translations: list[Translation], values: list[list[int]]):
        self.translations: list[Translation] = translations
        self.values: list[list[int]] = values


class _TranslationEntries:
    """An ordered list during parsing, indexed by stat IDs for cheap overrides."""

    def __init__(self) -> None:
        self.ordered: dict[int, Translation] = {}
        self.by_ids: dict[tuple[TranslationId, ...], dict[int, Translation]] = {}
        self.next_index = 0

    def append(self, entry: Translation) -> None:
        index = self.next_index
        self.next_index += 1
        self.ordered[index] = entry
        self.by_ids.setdefault(tuple(entry.ids), {})[index] = entry

    def remove(self, entry: Translation) -> None:
        matches = self.by_ids.get(tuple(entry.ids), {})
        for index, candidate in matches.items():
            if candidate == entry:
                del self.ordered[index]
                del matches[index]
                return


class TranslationFile(AbstractFileReadOnly[None]):
    """
    Translation file reader.

    Translation files can be found in the following folder in the content.ggpk:

    Metadata/StatDescriptions/xxx_descriptions.csd

    Attributes
    ----------
    translations : list[Translation]
        List of parsed :class:`Translation` instances (in order)
    translations_hash   : dict[str, list[Translation]]
        Mapping of parsed :class:`Translation` instances with their id(s) as
        key.

        Each value is a list of :class:`Translation` instances, even if there
        is only one.
    """

    __slots__ = ["_translations", "_hash", "_base_dir", "_parent", "_included", "_removed"]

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
        takes the same arguments as :meth:`TranslationFile.read`.

        Some translation files have an "include" tag which includes the
        translation strings of another translation file automatically. By
        default that behaviour is ignored and a warning is raised.
        To enable the automatic include, specify either of the base_dir or
        parent variables.

        .. note::
            the inclusion paths for other translation files are relative to
            root of the content.ggpk and if using a file system it is expected
            to mirror this behaviour

        Parameters
        ----------
        file_path : Iterable or str or None
            The file to read. Can also accept an iterable of files to read
            which will all be merged into one file. Also see
            :meth:`read`
        base_dir : str or None
            Base directory from where other translation files that contain the
            "include" tag will be included
        parent : :class:`TranslationFileCache` or None
            parent :class:`TranslationFileCache` that will be used for inclusion

        Raises
        ------
        ValueError
            if both parent and base_dir are specified
        TypeError
            if parent is not a :class:`TranslationFileCache`
        """
        self._translations: list[Translation] = []
        self._included: TranslationFile | None = None
        self._removed: set[int] = set()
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

    def _read(self, buffer, *args, **kwargs):
        translation_index = 0
        entries = _TranslationEntries()
        self._hash.clear()
        self._included = None
        self._removed.clear()
        language_filter = self._parent.language if self._parent else None
        data = buffer.read().decode("utf-16")

        # starts with bom?
        offset = 0
        match = regex_tokens.search(data, offset)
        while match is not None:
            offset = match.end()
            match_next = regex_tokens.search(data, offset)
            offset_max = match_next.start() if match_next else len(data)
            if match.group("description"):
                translation = Translation(
                    identifier=match.group("identifier"), tf_index=translation_index, parent=self
                )

                # Parse the IDs for the translations
                id_count = regex_int.search(data, offset, offset_max)
                if id_count is None:
                    raise ValueError(
                        "Couldn't find id count between offset %s and %s" % (offset, offset_max)
                    )
                offset = id_count.end()
                id_count = int(id_count.group())

                id_string = regex_ids.search(data, offset, offset_max)
                if id_string is None:
                    raise ValueError(
                        "Couldn't find id count between offset %s and %s" % (offset, offset_max)
                    )

                # Actually extract the individual ids
                translation.ids = [
                    TranslationId(value) for value in regex_id_strings.findall(id_string.group(0))
                ]

                if len(translation.ids) != id_count:
                    print(data[offset:offset_max])
                    raise ValueError(
                        "Mismatched number of id strings found (%s found vs %s "
                        "expected) between offset %s and %s"
                        % (len(translation.ids), id_count, offset, offset_max)
                    )

                offset = id_string.end()

                t = True
                language = "English"
                while t:
                    all_strings_restricted = False
                    current_language = language
                    tcount = regex_int.search(data, offset, offset_max)
                    if tcount is None:
                        raise ParserError(f"Missing translation string count near offset {offset}")
                    offset = tcount.end()
                    language_match = regex_lang.search(data, offset, offset_max)

                    if language_match is None:
                        offset_next_lang = offset_max
                        t = False
                    else:
                        offset_next_lang = language_match.start()
                        language = language_match.group("language") or language

                    # English is also needed for the missing-language fallback.
                    if language_filter is not None and current_language not in (
                        "English",
                        language_filter,
                    ):
                        offset = offset_next_lang
                        continue

                    tl = TranslationLanguage(current_language, parent=translation)
                    for _i in range(0, int(tcount.group())):
                        ts_match = regex_translation_string.search(data, offset, offset_next_lang)
                        if not ts_match:
                            context = 20
                            line_number = data.count("\n", 0, offset)
                            before = data[max(offset - context, 0) : offset]
                            match = data[offset : offset_next_lang + 1]
                            after = data[
                                offset_next_lang + 1 : min(offset_next_lang + context, offset_max)
                            ]
                            raise ParserError(
                                f"Malformed translation string near line {line_number}"
                                f" @ ids {translation.ids}: \u2018...{before}[{match}]{after}...\u2019"
                            )

                        offset = ts_match.end()

                        ts = TranslationString(parent=tl)

                        if ts_match.group("restriction"):
                            ts.restrictions = ts_match.group("restriction").strip().split()

                        # Min/Max limiter
                        limiter = ts_match.group("minmax").strip().split()
                        for j in range(0, id_count):
                            matchstr = limiter[j]
                            if matchstr.startswith("!"):
                                matchstr = matchstr[1:]
                                negated = True
                            else:
                                negated = False

                            if matchstr == "#":
                                TranslationRange(None, None, parent=ts, negated=negated)
                            elif regex_isnumber.match(matchstr):
                                value = int(matchstr)
                                TranslationRange(value, value, parent=ts, negated=negated)
                            elif "|" in matchstr:
                                minmax = matchstr.split("|")
                                min_val = (
                                    int(minmax[0]) if regex_isnumber.match(minmax[0]) else None
                                )
                                max_val = (
                                    int(minmax[1]) if regex_isnumber.match(minmax[1]) else None
                                )
                                TranslationRange(min_val, max_val, parent=ts, negated=negated)
                            else:
                                TranslationRange(None, None, parent=ts, negated=negated)
                                warnings.warn(
                                    'Malformed quantifier string "%s" near index %s (parent %s).'
                                    " Assuming # instead."
                                    % (matchstr, ts_match.start("minmax"), translation.ids),
                                    TranslationWarning,
                                )

                        # assuming that line breaks within the description are just for dev legibility,
                        # as they seem to be preceded by escaped newlines (literal \n) anyway
                        ts._set_string(
                            "".join(s.strip() for s in ts_match.group("description").splitlines())
                        )

                        ts.quantifier.register_from_string(
                            ts_match.group("quantifier"),
                        )

                    if not [s for s in tl.strings if not s.restrictions] and language == "English":
                        all_strings_restricted = True
                    offset = offset_next_lang

                # since translation strings with restrictions are skipped when resolving translations,
                # don't track the root translation at all in order to allow a subsequent unrestricted
                # translation to be matched
                if not all_strings_restricted:
                    entries.append(translation)
                    for translation_id in translation.ids:
                        self._add_translation_hashed(translation_id, translation, entries)
                translation_index += 1

            elif match.group("no_description"):
                self._remove_translation_hashed(
                    TranslationId(match.group("no_description")), entries
                )
                pass
            elif match.group("include"):
                if self._parent:
                    # Not sure if \ instead of / in include file path is valid - only seen in unused files
                    # Normalizing all path separators to / seems safe though
                    include_file = match.group("include").replace("\\", "/")
                    other_tf = self._parent.get_file(include_file)
                    # Skill-specific files typically start with the same huge
                    # dictionary. Keep only local overrides for forward lookups.
                    if (
                        self._parent.share_includes
                        and not translation_index
                        and data.count('include "') == 1
                    ):
                        self._included = other_tf
                        translation_index = other_tf._size()
                    else:
                        self._merge(other_tf, entries)
                        translation_index += len(other_tf.translations)
                elif self._base_dir:
                    real_path = os.path.join(self._base_dir, match.group("include"))
                    other_tf = TranslationFile(real_path, base_dir=self._base_dir)
                    self._merge(other_tf, entries)
                    translation_index += len(other_tf.translations)
                else:
                    warnings.warn(
                        "Translation file includes other file, but no base_dir "
                        "or parent specified. Skipping.",
                        TranslationWarning,
                    )
            elif match.group("header"):
                pass

            # Done, search next
            match = match_next
        self._translations = list(entries.ordered.values())

    def _size(self) -> int:
        inherited = self._included._size() if self._included is not None else 0
        return inherited - len(self._removed) + len(self._translations)

    def _lookup(self, key: TranslationId) -> list[Translation] | None:
        local = self._hash.get(key)
        if local is None and self._included is not None:
            return self._included._lookup(key)
        return local

    def _materialize(self) -> None:
        # Enumeration, reverse translation and explicit merges need the full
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
        for old_translation in self._lookup(translation_id) or ():
            self._discard(old_translation, entries)
        if self._included is not None:
            self._hash[translation_id] = []
        else:
            self._hash.pop(translation_id, None)

    def _discard(self, old: Translation, entries: _TranslationEntries) -> None:
        if self._included is not None and old.parent is not self:
            self._removed.add(id(old))
        else:
            entries.remove(old)

    def _add_translation_hashed(
        self, translation_id: TranslationId, translation: Translation, entries: _TranslationEntries
    ) -> None:
        if existing := self._lookup(translation_id):
            for old_translation in existing:
                # Identical, ignore
                if translation == old_translation:
                    return

                # Identical ids, but more recent - update
                if translation.ids == old_translation.ids:
                    self._hash[translation_id] = [translation]
                    self._discard(old_translation, entries)

                    return

                """print('Diff for id: %s' % translation_id)
                translation.diff(other)
                print('')"""

                warnings.warn(f'Duplicate id "{translation_id}"', DuplicateIdentifierWarning)
                self._hash[translation_id] = [*existing, translation]
        else:
            self._hash[translation_id] = [translation]

    def copy(self):
        """
        Creates a shallow copy of this TranslationFile.

        Note that the same objects will still be referenced.

        Returns
        -------
        :class:`TranslationFile`
            copy of self
        """
        t = TranslationFile()
        for name in self.__slots__:
            setattr(t, name, getattr(self, name))

        return t

    def merge(self, other: "TranslationFile"):
        """
        Merges the current translation file with another translation file.

        Parameters
        ----------
        other : :class:`TranslationFile`
            other :class:`TranslationFile` object to merge with


        Returns
        -------
        None
        """

        if not isinstance(other, TranslationFile):
            TypeError("Wrong type: %s" % type(other))
        entries = _TranslationEntries()
        for trans in self.translations:
            entries.append(trans)
        self._merge(other, entries)
        self.translations[:] = entries.ordered.values()

    def _merge(self, other: "TranslationFile", entries: _TranslationEntries) -> None:
        translation_count = len(entries.ordered)
        for trans in other.translations:
            entries.append(trans)
        for trans_id, values in other.translations_hash.items():
            if len(values) == 0:
                self._remove_translation_hashed(trans_id, entries)
            for trans in values:
                trans.tf_index += translation_count
                self._add_translation_hashed(trans_id, trans, entries)

        # self.translations_hash.update(other.translations_hash)

    @overload
    def get_translation(
        self,
        tags: Sequence[str],
        values: dict[str, StatInput] | list[StatInput],
        *,
        full_result: Literal[True],
        lang: str | None = "English",
        restriction: str | None = None,
        use_placeholder: bool | Callable[[int], str] | None = False,
    ) -> TranslationResult: ...

    @overload
    def get_translation(
        self,
        tags: Sequence[str],
        values: dict[str, StatInput] | list[StatInput],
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
        values: dict[str, StatInput] | list[StatInput],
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
        values: dict[str, StatInput] | list[StatInput],
        lang: str | None = "English",
        restriction: str | None = None,
        full_result: bool = False,
        use_placeholder: bool | Callable[[int], str] | None = False,
        only_values: bool = False,
    ) -> TranslationResult | dict[str, tuple[str, str] | None] | list[str]:
        """
        Attempts to retrieve a translation from the loaded translation file for
        the specified language with the given tags and values.

        Generally the list of values should be the size of the number of tags.

        If instead of the real value a placeholder is desired use_placeholder
        can be used.

        Parameters
        ----------
        tags
            A list of identifiers for the tags
        values
            A list of integer values to use for the translations. It is also
            possible to use a list of size 2 for each element, which then
            will be treated as range of acceptable value and formatted
            accordingly (i.e. (x to y) instead of just x).
        lang
            Language to use. If it doesn't exist, English will be used as
            fallback.
        restriction
            Restriction to look for in translation lines
        full_result
            If true, a :class:`TranslationResult` object will  be returned
        use_placeholder
            If true, Instead of values in the translations a placeholder (i.e.
            x, y, z) will be used. Values are still required however to find
            the "correct" wording of the translation.
            If a callable is specified, it will call the function with
            the index as first parameter. The callable should return a
            string to use as placeholder.
        only_values
            If true, only the handled values instead of the string are returned


        Returns
        -------
            Returns a list of found translation strings. The list may be empty
            if none are found. If full_result is specified, a
            :class:`TranslationResult` object is returned instead
        """
        # A single translation might have multiple references
        # I.e. the case for always_freeze

        if isinstance(tags, str):
            tags = [tags]
        tag_ids = [TranslationId(tag) for tag in tags]

        if isinstance(values, list):
            values = dict(zip(tag_ids, values, strict=False))

        tag_ids = [TranslationId(self._VIRTUAL_STAT_LOOKUP.get(tag, tag)) for tag in tag_ids]

        for k, v in self._VIRTUAL_STAT_LOOKUP.items():
            if k in values:
                values[v] = values[k]

        trans_found: list[Translation] = []
        trans_missing = []
        trans_missing_values = []
        trans_found_values = []
        for tag in tag_ids:
            # stats that are zero are not displayed
            try:
                if tag not in values:
                    warnings.warn(
                        f"tag {tag} not present in supplied values {values}", TranslationWarning
                    )
                    continue
                value = values[tag]
                if isinstance(value, tuple):
                    if value[0] == 0 and value[1] == 0:
                        continue
                elif value == 0:
                    continue
            except TypeError:
                if values[tag] == 0:
                    continue

            # TODO: We don't normally want to display zero value stats, but
            # should they still be counted as missing if they're not found
            # in the translation hash?
            if not (matches := self._lookup(tag)):
                trans_missing.append(tag)
                trans_missing_values.append(values[tag])
                continue

            for tr in matches:
                tr.ids.index(tag)
                if tr not in trans_found:
                    trans_found.append(tr)
                    v = [values.get(id) for id in tr.ids]
                    trans_found_values.append(v)

        # It seems that partial matches for the tags are indeed allowed and not
        # invalid.
        # Cases are base_chance_to_freeze_% and always_freeze for example
        partial = []
        for i, found_values in enumerate(trans_found_values):
            if any(value is None for value in found_values):
                partial.append(trans_found[i])

        complete_values: list[list[StatInput]] = [
            [0 if value is None else value for value in found_values]
            for found_values in trans_found_values
        ]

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
        for i, tr in enumerate(trans_found):
            tl = tr.get_language(lang)
            match = tl.get_string(complete_values[i], restriction) if tl is not None else None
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

    def reverse_translation(self, string: str, lang: str = "English") -> TranslationReverseResult:
        """
        Attempt to reverse a translation string and return probable candidates
        as well as probable values the translation string was used with.

        .. warning::
            During translation there is a loss of information incurred and
            there are cases where it might be impossible reconstruct the string.

        .. warning::
            The method can only work of **exact** translation strings, so
            minor differences already might result in failure detection. As
            such strings from previous versions of Path of Exile may not work.

        Parameters
        ----------
        string
            The translation string to reverse
        lang
            The language the string is in

        Returns
        -------
        TranslationReverseResult
            :class:`TranslationReverseResult` instance containing any found
            translation instances as well as the values.
        """
        translations_found = []
        values_found = []

        for tr in self.translations:
            tl = tr.get_language(lang)
            if tl is None:
                continue
            values = tl.reverse_string(string)
            if values is not None:
                translations_found.append(tr)
                values_found.append(values)

        return TranslationReverseResult(translations_found, values_found)


class TranslationOptions(TypedDict, total=False):
    """Options that select which translations a wiki builder needs."""

    merge_with_custom_file: bool
    share_includes: bool
    language: str


@doc(append=AbstractFileCache)
class TranslationFileCache(AbstractFileCache[TranslationFile, TranslationFile]):
    """
    Creates a memory cache of :class:`TranslationFile` objects.

    It will store any loaded file in the cache and return it as needed.
    The advantage is that there is only one object that will handle all
    translation files and only load them if they're not in the cache already.

    In particular this is useful as many translation files include other
    files which will only be read once and then passed to the other file
    accordingly - separately loading those files would read any included
    file multiple times, as such there is a fairly significant performance
    improvement over using single files.
    """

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
        """
        Parameters
        ----------
        merge_with_custom_file : None, bool or TranslationFile
            If this option is specified, each file will be merged with a custom
            translation file. If set to True, it will load the default
            translation file located in PyPoE's data directory. Alternatively a
            TranslationFile instance can be passed which then will be used.
        share_includes : bool
            Share a leading include for forward lookups in read-only caches.
        language : str or None
            Parse only this language and the English fallback. The default
            parses every language. Included files use the same setting.
        """
        self.share_includes = share_includes
        self.sequel = sequel
        self.language = language
        if merge_with_custom_file is None or merge_with_custom_file is False:
            self._custom_file = None
        elif merge_with_custom_file is True:
            self._custom_file = get_custom_translation_file(sequel=sequel)
        elif isinstance(merge_with_custom_file, TranslationFile):
            self._custom_file = merge_with_custom_file
        else:
            raise TypeError(
                "Argument merge_with_custom_file is of wrong type. %(type)s"
                % {"type": type(merge_with_custom_file)}
            )

        # Call order matters here
        super().__init__(*args, **kwargs)

    def __getitem__(self, item: str) -> TranslationFile:
        """
        Shortcut for :meth:`TranslationFileCache.get_file` that will also
        added Metadata automatically.

        That means the following is equivalent:
        obj['stat_descriptions.csd']
        obj.get_file('Metadata/StatDescriptions/stat_descriptions.csd')

        Parameters
        ----------
        item :  str
            file name/path relative to the Metadata/StatDescriptions/ directory


        Returns
        -------
        TranslationFile
            the specified TranslationFile
        """
        dir_name = "Data/StatDescriptions/" if self.sequel == 2 else "Metadata/StatDescriptions/"
        if not item.startswith(dir_name):
            item = dir_name + item
        return self.get_file(item)

    @doc(doc=AbstractFileCache._get_file_instance_args)
    def _get_file_instance_args(self, file_name: str) -> dict[str, object]:
        return {"parent": self}

    def _create_instance(self, file_name: str) -> TranslationFile:
        tf = super()._create_instance(file_name)
        if self._custom_file:
            tf.merge(self._custom_file)
        return tf


def _diff_list(self, other, diff=True):
    len_self = len(self)
    len_other = len(other)
    if len_self != len_other:
        print("Different length, %s vs %s" % (len_self, len_other))

        set_self = set(self)
        set_other = set(other)
        print("Extra items in self: %s" % set_self.difference(set_other))
        print("Extra item in other: %s" % set_other.difference(set_self))
        return

    if diff:
        for i in range(0, len_self):
            self[i].diff(other[i])


def _diff_dict(self, other):
    key_self = set(self.keys())
    key_other = set(other.keys())

    kdiff_self = key_self.difference(key_other)
    kdiff_other = key_other.difference(key_self)

    if kdiff_self:
        print("Extra keys in self:")
        for key in kdiff_self:
            print('Key "%s": Value "%s"' % (key, self[key]))

    if kdiff_other:
        print("Extra keys in other:")
        for key in kdiff_other:
            print('Key "%s": Value "%s"' % (key, other[key]))


def get_custom_translation_file(sequel=1) -> TranslationFile:
    """
    Returns the currently loaded custom translation file.

    Loads the default file if none is loaded.

    Parameters
    ----------
    sequel : int
        Should use poe1 or poe2 files?
        default to poe1

    Returns
    -------
    TranslationFile
        the currently loaded custom translation file
    """
    global _custom_translation_file
    if _custom_translation_file is None:
        set_custom_translation_file(sequel=sequel)
    translation_file = _custom_translation_file
    if translation_file is None:
        raise RuntimeError("Custom translation file could not be loaded")
    return translation_file


def set_custom_translation_file(file: str | None = None, sequel=1):
    """
    Sets the custom translation file.

    Parameters
    ----------
    file : str
        Path where the custom translation file is located. If None,
        the default file will be loaded

    sequel : int
        Should use poe1 or poe2 files?
        default to poe1
    """
    global _custom_translation_file
    wiki = "poe1" if sequel == 1 else "poe2"

    custom_file = os.path.join(
        os.path.dirname(CUSTOM_TRANSLATION_FILE), wiki, os.path.basename(CUSTOM_TRANSLATION_FILE)
    )
    _custom_translation_file = TranslationFile(file_path=file or custom_file)


custom_translation_file = property(
    fget=get_custom_translation_file,
    fset=set_custom_translation_file,
)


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
    reverse_handler=lambda v: ,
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
