"""Translate game stats using the .csd files in Metadata/StatDescriptions.

Use TranslationFile.get_translation to format a set of stat IDs and values.
TranslationFileCache reuses files and resolves includes. Request a
TranslationResult to inspect matches and missing translations.
"""

import importlib
import io
import math
import pathlib
import re
import warnings
from collections import Counter
from collections.abc import Callable, Generator, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field, replace
from enum import IntEnum
from functools import cached_property
from string import ascii_letters
from types import ModuleType
from typing import ClassVar, NamedTuple, NewType, TypeAlias, cast

from typing_extensions import override

from pypoe import DATA_DIR
from pypoe.game.formats.dat import RelationalReader, Table
from pypoe.game.formats.identity import TranslationId
from pypoe.game.storage.cache import AbstractFileCache
from pypoe.game.storage.common import AbstractFileReadOnly, ParserError, ParserWarning, ReadBuffer
from pypoe.game.storage.filesystem import FileSystem
from pypoe.support.decorators import doc

__all__ = [
    "CUSTOM_HIDDEN",
    "MarkerKind",
    "TranslationFile",
    "TranslationFileCache",
    "custom_translation_file",
    "get_custom_translation_file",
    "set_custom_translation_file",
]

CUSTOM_TRANSLATION_FILE = str(pathlib.Path(DATA_DIR) / "custom_descriptions.txt")
_POE2_SEQUEL = 2
_RANGE_LENGTH = 2
_BoolFlag: TypeAlias = bool
_DEFAULT_USE_PLACEHOLDER: _BoolFlag | Callable[[int], str] | None = False


def _option_values(
    options: Mapping[str, object], allowed: frozenset[str], owner: str
) -> dict[str, object]:
    values = dict(options)
    unknown = set(values) - allowed
    if unknown:
        key = next(iter(unknown))
        raise TypeError(f"{owner}() got an unexpected keyword argument {key!r}")
    return values


MarkerKind = NewType("MarkerKind", str)
"""Kind of marker a translation quantifier attaches to a formatted line."""

CUSTOM_HIDDEN = MarkerKind("custom_hidden")
"""Marker that hides the line from the normal stat display."""

regex_translation_string = re.compile(
    r'^\s*(?P<minmax>(?:[0-9\-\|#!]+[ \t]+)+)(?P<restriction>(?:\w+[ \t]+)*)"(?P<description>[^"]*)"(?P<quantifier>(?:[ \t]*[\w%]+)*)[ \t]*[\r\n]*$',
    re.UNICODE | re.MULTILINE,
)

regex_ids = re.compile(r"([0-9]+)\s+(\S+.*)")
regex_int = re.compile(r"[0-9]+")
regex_isnumber = re.compile(r"^-?[0-9]+$")
regex_lang = re.compile(r'^\s*lang "(?P<language>[\w ]+)"\s*$', re.MULTILINE)
regex_tokens = re.compile(
    r'^(?:"(?P<header>.*)"$|include "(?P<include>.*)"|no_description[ \t]+(?P<no_description>\S+)[ \t]*\r?$|(?P<description>description\s*(?P<identifier>\S*)\s*$))',
    re.MULTILINE,
)


def _preview_tokens(data: str) -> Iterator[re.Match[str]]:
    """Jump between candidate line starts rather than scanning localized prose.

    Yields:
        Candidate header and directive token matches.
    """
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


def enum_member_value(namespace: ModuleType, enum_name: str, member_name: str) -> int:
    """Read an enum member from a per-version constants module.

    The constants modules are supplied by pypoe.game.constants.sequel,
    so the enum type is only known at runtime.

    Returns:
        The integer value of the requested enum member.

    Raises:
        TypeError: The enum or member is missing from the namespace.
    """
    enum_type = getattr(namespace, enum_name, None)
    if not (isinstance(enum_type, type) and issubclass(enum_type, IntEnum)):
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


@dataclass(slots=True)
class Translation:
    """One description. File position is not part of its content."""

    identifier: str | None
    tf_index: int = field(compare=False)
    ids: list[TranslationId]
    languages: list["TranslationLanguage"] = field(default_factory=list)
    quality_only: bool = field(default=False, compare=False)
    localization_hash: int | None = field(default=None, compare=False)

    def get_language(self, language: str | None = "English") -> "TranslationLanguage | None":
        """Use English when the requested language is absent.

        Returns:
            The matching language or the English fallback, when present.
        """
        etr = None
        for tr in self.languages:
            if tr.language == language:
                return tr
            if tr.language == "English":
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


@dataclass(slots=True)
class TranslationLanguage:
    language: str
    strings: list["TranslationString"] = field(default_factory=list)

    def get_string(
        self,
        values: Sequence[StatInput],
        restriction: str | None,
    ) -> "tuple[TranslationString, list[StatInput]] | None":
        """Match on the upper endpoint (lower if zero), collapsing constant ranges.

        Returns:
            The selected string with its normalized inputs, or None.
        """
        test_values: list[StatNumber] = []
        short_values: list[StatInput] = []
        for item in values:
            if isinstance(item, (int, float)):
                test_values.append(item)
                short_values.append(item)
            else:
                lower, upper = item
                # Use the greater value unless it is zero.
                test_values.append(upper or lower)
                if lower == upper:
                    short_values.append(lower)
                else:
                    short_values.append(StatRange(lower, upper))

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

        return chosen, short_values


def _show_plus(spec: str, value: QuantifiedScalar) -> bool:
    return "+" in spec and isinstance(value, (int, float)) and value > 0


@dataclass(slots=True)
class _ClientRange:
    """Let each ClientStrings placeholder choose its sign, not its own range notation."""

    text: str
    upper: QuantifiedScalar

    @override
    def __format__(self, spec: str) -> str:
        if spec not in {"", "d", "+", "+d"}:
            raise ValueError(f"Unsupported ClientStrings range format: {spec!r}")
        return "+" + self.text if _show_plus(spec, self.upper) else self.text


@dataclass(slots=True)
class TranslationString:
    """One branch, compiled into (literal prefix, stat index, format) slots and a tail."""

    ids: list[TranslationId] = field(compare=False, repr=False)
    restrictions: list[str]
    range: list["TranslationRange"] = field(default_factory=list)
    slots: list[tuple[str, int, str]] = field(default_factory=list)
    tail: str = ""
    quantifier: "TranslationQuantifierHandler | None" = None

    # A numeric slot can start a colour span, e.g. <enchanted>{{{0}% increased Pack size}}.
    _re_split: ClassVar[re.Pattern[str]] = re.compile(
        r"\{(?P<id>[0-9]*)(?P<type>:[^{}]*|[+-]?[d%]?)\}"
    )

    def set_string(self, string: str) -> None:
        string = string.replace("%%", "%").replace("\\n", "\n")
        start = index = 0
        for match in self._re_split.finditer(string):
            if match["id"]:
                index = int(match["id"])
            self.slots.append(
                (string[start : match.start()], index, match["type"].removeprefix(":"))
            )
            index += 1
            start = match.end()
        self.tail = string[start:]

    @property
    def string(self) -> str:
        return (
            "".join(
                f"{prefix}{{{index}{':' + spec if spec else ''}}}"
                for prefix, index, spec in self.slots
            )
            + self.tail
        )

    def format_string(
        self,
        values: Sequence[StatInput],
        is_range: Sequence[bool] | None = None,
        use_placeholder: _BoolFlag | Callable[[int], str] | None = _DEFAULT_USE_PLACEHOLDER,
        custom_formatter: Callable[[QuantifiedScalar], str] | None = None,
        *,
        standalone: bool = False,
    ) -> TranslationStringFormatResult:
        """Render values or placeholders. Range flags are accepted for older callers;
        the values themselves determine which slots contain ranges.

        Returns:
            The rendered string and its used and unused values.

        Raises:
            IndexError: A placeholder refers to an absent value.
        """
        del is_range
        quantified, extra_strings, markers, formats = (self.quantifier or _PLAIN).handle(values)
        self._negate_standalone_ranges(quantified, values, standalone=standalone)
        pieces: list[str] = []
        formatted_values: list[tuple[str, str] | None] = [None] * len(quantified)
        used: set[int] = set()
        for i, (prefix, tagid, spec) in enumerate(self.slots):
            try:
                value = quantified[tagid]
            except IndexError:
                warnings.warn(
                    f"error getting {tagid} from {quantified} for stats {self.ids}",
                    TranslationWarning,
                    stacklevel=2,
                )
                raise
            pieces.append(prefix)
            signed_value = value[1] if isinstance(value, tuple) else value
            if _show_plus(spec, signed_value):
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
        pieces.append(self.tail)
        string = self._format_client_string(
            "".join(pieces), quantified, formats, custom_formatter, extra_strings
        )
        return TranslationStringFormatResult(
            string, unused, quantified, extra_strings, formatted_values, frozenset(markers)
        )

    @staticmethod
    def _negate_standalone_ranges(
        quantified: list[QuantifiedValue], values: Sequence[StatInput], *, standalone: bool
    ) -> None:
        # A standalone roll has no progression direction. Negating a single
        # range's bounds can also reverse the displayed magnitude (e.g.
        # -15..-10 gives 10-15% reduced). Never reorder correlated multi-roll
        # descriptions or positive progression ranges.
        if sum(isinstance(v, tuple) for v in values) != 1:
            return
        for i, pair in enumerate(quantified):
            if not isinstance(pair, tuple):
                continue
            lower, upper = pair
            source = values[i]
            negated = (
                isinstance(source, tuple)
                and len(source) == _RANGE_LENGTH
                and source[0] < 0
                and source[1] <= 0
            )
            if (
                (standalone or negated)
                and isinstance(lower, (int, float))
                and isinstance(upper, (int, float))
                and lower > upper >= 0
            ):
                quantified[i] = (upper, lower)

    @staticmethod
    def _format_client_string(
        string: str,
        quantified: list[QuantifiedValue],
        formats: Sequence["TranslationQuantifier"],
        custom_formatter: Callable[[QuantifiedScalar], str] | None,
        extra_strings: dict[str, str],
    ) -> str:
        # In custom descriptions files, a special translation quantifier
        # allows us to use a client string for the stat description.
        # This requires data dependent quantifiers to be installed.
        if "custom_client_string" not in extra_strings:
            return string
        # Keep scalar formatting and escaped braces, but never render a Python tuple.
        arguments = [
            _ClientRange(fmt.range_format(value, custom_formatter), value[1])
            if isinstance(value, tuple)
            else _ClientRange((custom_formatter or fmt.format)(value), value)
            for value, fmt in zip(quantified, formats, strict=True)
        ]
        try:
            return extra_strings["custom_client_string"].format(*arguments)
        except IndexError:
            warnings.warn(
                "Client string format expects more values than were given. Check custom descriptions file.",
                TranslationWarning,
                stacklevel=2,
            )
            raise

    def match_range(self, values: Sequence[StatNumber]) -> int:
        rating = 0
        for i, value in enumerate(values):
            score = self.range[i].in_range(value)
            if score < 0:
                return score
            rating += score
        return rating


class TranslationRange(NamedTuple):
    min: StatNumber | None
    max: StatNumber | None
    negated: bool

    def in_range(self, value: StatNumber) -> int:
        """A wildcard scores one; each bound adds one point. Negation excludes the interval.

        Returns:
            The specificity score, or a large negative score on mismatch.
        """
        if self.min is None and self.max is None:
            return 1
        inside = (self.min is None or self.min <= value) and (self.max is None or value <= self.max)
        if inside == self.negated:
            return -10000
        return 2 if self.min is None or self.max is None else 3


_PARTIAL_INPUTS: ContextVar[set[str] | None] = ContextVar("partial_stat_inputs", default=None)


@contextmanager
def collect_partial_inputs() -> Generator[set[str]]:
    """Record absent companion IDs for one render, independent of warning filters.

    Yields:
        The mutable set of omitted stat identifiers.
    """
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


@dataclass(slots=True)
class TranslationQuantifierHandler:
    """Parsed arguments only. Resolve handlers in the current export context at render time."""

    handlers: ClassVar[dict[str, "TranslationQuantifier"]] = {}
    index_handlers: dict[str, list[int]] = field(default_factory=dict)
    string_handlers: dict[str, list[str]] = field(default_factory=dict)
    marker_handlers: dict[MarkerKind, list[str]] = field(default_factory=dict)

    @staticmethod
    def _whole_float_to_int(value: QuantifiedScalar) -> QuantifiedScalar:
        if isinstance(value, float) and value.is_integer():
            return int(value)
        return value

    @classmethod
    def install_quantifier(cls, quantifier: "TranslationQuantifier") -> None:
        overrides = _QUANTIFIER_OVERRIDES.get()
        registry = cls.handlers if overrides is None else overrides
        registry[quantifier.id] = quantifier

    def _lookup_quantifier(self, name: str) -> "TranslationQuantifier":
        overrides = _QUANTIFIER_OVERRIDES.get()
        if overrides and name in overrides:
            return overrides[name]
        try:
            return self.handlers[name]
        except KeyError:
            raise TypeError(
                f'Encountered unrecognized quantifier "{name}" while reading translation file.'
            ) from None

    def register_from_string(self, string: str) -> None:
        """Read client names and their arguments. A marker takes no argument."""
        tokens = string.split()
        overrides = _QUANTIFIER_OVERRIDES.get() or {}
        position = 0
        while position < len(tokens):
            handler = self._lookup_quantifier(tokens[position])
            position += 1
            start = position
            while (
                position < len(tokens)
                and tokens[position] not in self.handlers
                and tokens[position] not in overrides
            ):
                position += 1
            args = tokens[start:position]
            if len(args) != handler.arg_size:
                warnings.warn(
                    f"Quantifier {handler.id} expects {handler.arg_size} argument(s), but found {len(args)}.",
                    TranslationWarning,
                    stacklevel=2,
                )
                args = args[: handler.arg_size]
            if handler.type == TranslationQuantifier.QuantifierTypes.INT:
                try:
                    self.index_handlers.setdefault(handler.id, []).extend([int(x) for x in args])
                except ValueError as exc:
                    warnings.warn(
                        f'Broken quantifier "{string}" - Error: {exc}',
                        TranslationWarning,
                        stacklevel=2,
                    )
            elif handler.type == TranslationQuantifier.QuantifierTypes.STRING:
                self.string_handlers[handler.id] = args
            else:
                self.marker_handlers[MarkerKind(handler.id)] = args

    def handle(
        self, values: Sequence[StatInput], is_range: Sequence[bool] | None = None
    ) -> tuple[
        list[QuantifiedValue],
        dict[str, str],
        frozenset[MarkerKind],
        list["TranslationQuantifier"],
    ]:
        del is_range
        quantified: list[QuantifiedValue] = list(values)
        formats = [noop_quantifier] * len(values)
        self._apply_index_handlers(quantified, formats, values)
        self._normalize_numbers(quantified)
        strings = self._apply_string_handlers()
        return quantified, strings, frozenset(self.marker_handlers), formats

    def _apply_index_handlers(
        self,
        quantified: list[QuantifiedValue],
        formats: list["TranslationQuantifier"],
        values: Sequence[StatInput],
    ) -> None:
        for name, indices in self.index_handlers.items():
            quantifier = self._lookup_quantifier(name)
            if quantifier.handler is None:
                continue
            handler = (name, quantifier)
            if quantifier.arg_size > 1:
                self._apply_composite_quantifier(indices, handler, quantified, formats, values)
            else:
                self._apply_simple_quantifier(indices, handler, quantified, formats, values)

    @staticmethod
    def _apply_composite_quantifier(
        indices: list[int],
        handler: tuple[str, "TranslationQuantifier"],
        quantified: list[QuantifiedValue],
        formats: list["TranslationQuantifier"],
        values: Sequence[StatInput],
    ) -> None:
        name, quantifier = handler
        callback = quantifier.handler
        if callback is None:
            return
        size = quantifier.arg_size
        for start in range(0, len(indices), size):
            slots = indices[start : start + size]
            if len(slots) != size or any(not 1 <= i <= len(values) for i in slots):
                raise ValueError(f"Invalid stat positions for {name}: {slots}")
            # A composite lookup replaces only its first slot. Read companion
            # keys from the raw inputs, even if a prior rule formatted them.
            target = slots[0] - 1
            quantified[target] = callback(*(values[i - 1] for i in slots))
            formats[target] = quantifier

    @staticmethod
    def _apply_simple_quantifier(
        indices: list[int],
        handler: tuple[str, "TranslationQuantifier"],
        quantified: list[QuantifiedValue],
        formats: list["TranslationQuantifier"],
        values: Sequence[StatInput],
    ) -> None:
        name, quantifier = handler
        callback = quantifier.handler
        if callback is None:
            return
        if invalid := [position for position in indices if not 1 <= position <= len(values)]:
            raise ValueError(f"Invalid stat positions for {name}: {invalid}")
        for position in indices:
            index = position - 1
            value = quantified[index]
            if isinstance(value, tuple):
                quantified[index] = (callback(value[0]), callback(value[1]))
            else:
                quantified[index] = callback(value)
            formats[index] = quantifier

    @classmethod
    def _normalize_numbers(cls, quantified: list[QuantifiedValue]) -> None:
        for i, value in enumerate(quantified):
            if isinstance(value, tuple):
                quantified[i] = (
                    cls._whole_float_to_int(value[0]),
                    cls._whole_float_to_int(value[1]),
                )
            else:
                quantified[i] = cls._whole_float_to_int(value)

    def _apply_string_handlers(self) -> dict[str, str]:
        strings: dict[str, str] = {}
        for handler_name, args in self.string_handlers.items():
            quantifier = self._lookup_quantifier(handler_name)
            if quantifier.handler is None:
                continue
            value = quantifier.handler(*args)
            if not isinstance(value, str):
                raise TypeError(f"Translation quantifier {handler_name!r} did not return text")
            strings[handler_name] = value
        return strings


_PLAIN = TranslationQuantifierHandler()


@dataclass(slots=True, eq=False)
class TranslationQuantifier:
    """One client operation, registered globally or for the current export."""

    class QuantifierTypes(IntEnum):
        INT = 1
        STRING = 2
        MARKER = 3

    id: str
    arg_size: int = 1
    type: QuantifierTypes | str = QuantifierTypes.INT
    handler: Callable[..., QuantifiedScalar] | None = None
    format: Callable[[QuantifiedScalar], str] = str

    def __post_init__(self) -> None:
        if not isinstance(self.type, self.QuantifierTypes):
            raise TypeError("Type must be a QuantifierTypes instance")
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


_NUMBER_FORMAT_OPTIONS = frozenset(("multiplier", "divisor", "addend", "exponent", "dp", "fixed"))


class TQNumberFormat(TranslationQuantifier):
    multiplier: float
    divisor: float
    addend: float
    exponent: float
    dp: int | None
    fixed: bool

    def __init__(self, identifier: str, **options: object) -> None:
        values = _option_values(options, _NUMBER_FORMAT_OPTIONS, "TQNumberFormat")
        self.multiplier = cast("float", values.get("multiplier", 1))
        self.divisor = cast("float", values.get("divisor", 1))
        self.addend = cast("float", values.get("addend", 0))
        self.exponent = cast("float", values.get("exponent", 1))
        self.dp = cast("int | None", values.get("dp"))
        self.fixed = cast("bool", values.get("fixed", False))
        super().__init__(
            id=identifier,
            format=self._format_number,
            handler=self.handle,
        )

    def handle(self, v: StatInput) -> QuantifiedScalar:
        if not isinstance(v, (int, float)):
            raise TypeError("Numeric quantifier requires a scalar input")
        return math.pow(float(v), self.exponent) * self.multiplier / self.divisor + self.addend

    def _format_number(self, v: QuantifiedScalar) -> str:
        if self.dp is None:
            return str(v) if isinstance(v, int) else f"{v:g}" if isinstance(v, float) else str(v)
        if self.dp == 0:
            return str(int(v)) if isinstance(v, (int, float)) else str(v)
        formatted = format(v, f".{self.dp}f")
        if self.fixed:
            return formatted
        return re.sub(r"\.?0+$", "", formatted)


_RELATIONAL_OPTIONS = frozenset(
    (
        "index_column",
        "value_column",
        "predicate",
        "placeholder",
        "convert_type",
        "format_value",
        "index_start",
        "arg_size",
    )
)


class TQRelationalData(TranslationQuantifier):
    _reader: RelationalReader
    _table_name: str
    index_column: str | None
    value_column: str
    predicate: tuple[str, object] | None
    placeholder: str | None
    convert_type: str | None
    format_value: Callable[[object], str]
    index_start: int

    def __init__(
        self, identifier: str, relational_reader: RelationalReader, table: str, **options: object
    ) -> None:
        values = _option_values(options, _RELATIONAL_OPTIONS, "TQRelationalData")
        self._reader = relational_reader
        self._table_name = table
        self.index_column = cast("str | None", values.get("index_column"))
        self.value_column = cast("str", values.get("value_column", "Name"))
        self.predicate = cast("tuple[str, object] | None", values.get("predicate"))
        self.placeholder = cast("str | None", values.get("placeholder"))
        self.convert_type = cast("str | None", values.get("convert_type"))
        self.format_value = (
            cast("Callable[[object], str] | None", values.get("format_value")) or str
        )
        self.index_start = cast("int", values.get("index_start", 0))
        super().__init__(
            id=identifier,
            handler=self.handle,
            arg_size=cast("int", values.get("arg_size", 1)),
        )

    @cached_property
    def table(self) -> Table:
        # Installing a quantifier need not load its table unless it is used.
        table = self._reader[self._table_name]
        if self.index_column:
            table.ensure_index(self.index_column)
        return table

    @override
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

    def handle(self, v: int) -> str:
        if self.convert_type == "short" and v < 0:
            v += 0x10000
        key = v - self.index_start
        if self.index_column:
            rows = self.table.index[self.index_column].get(key, ())
            if self.predicate:
                column, expected = self.predicate
                rows = [row for row in rows if row[column] == expected]
            if len(rows) > 1:
                raise ValueError(f"{self.id}: ambiguous {self._table_name} lookup")
            row = rows[0] if rows else None
        else:
            # A missing one-based ID must not select Python's last row.
            row = self.table[key] if 0 <= key < self.table.table_rows else None
        if row is not None:
            return self.format_value(row[self.value_column])
        if self.placeholder is not None:
            return self.placeholder
        raise ValueError(f"{self.id}: no {self._table_name} entry for {key}")


@dataclass(slots=True)
class TranslationMatch:
    """One description and its inputs, even if no language branch rendered."""

    translation: Translation
    inputs: list[StatInput]
    omitted: tuple[TranslationId, ...]
    string: TranslationString | None
    output: TranslationStringFormatResult | None

    @property
    def text(self) -> str:
        return self.output.string if self.output else ""


@dataclass(slots=True)
class TranslationResult:
    source_ids: list[TranslationId]
    source_values: Mapping[str, StatInput]
    matches: list[TranslationMatch]
    missing: list[tuple[TranslationId, StatInput]]

    @property
    def lines(self) -> list[str]:
        return [match.text for match in self.matches if match.output]

    @property
    def formatted_values(self) -> dict[str, tuple[str, str]]:
        return {
            stat: value
            for match in self.matches
            if match.output
            for stat, value in zip(
                match.translation.ids, match.output.formatted_values, strict=False
            )
            if value
        }

    @property
    def string_instances(self) -> list[TranslationString]:
        return [match.string for match in self.matches if match.string]

    @property
    def tf_indices(self) -> list[int]:
        return [match.translation.tf_index for match in self.matches]


# Keep the original order, with constant-time removal by object identity.
@dataclass(frozen=True, slots=True)
class _FormatContext:
    lang: str | None
    restriction: str | None
    use_placeholder: _BoolFlag | Callable[[int], str] | None
    standalone: bool


_TRANSLATION_ARG_NAMES = ("lang", "restriction", "use_placeholder")
_TRANSLATION_OPTION_NAMES = frozenset((*_TRANSLATION_ARG_NAMES, "standalone"))


def _translation_context(args: tuple[object, ...], options: Mapping[str, object]) -> _FormatContext:
    if len(args) > len(_TRANSLATION_ARG_NAMES):
        raise TypeError(
            f"get_translation() takes at most {2 + len(_TRANSLATION_ARG_NAMES)} positional arguments"
        )
    values = dict(options)
    unknown = set(values) - _TRANSLATION_OPTION_NAMES
    if unknown:
        key = next(iter(unknown))
        raise TypeError(f"get_translation() got an unexpected keyword argument {key!r}")
    for name, value in zip(_TRANSLATION_ARG_NAMES, args, strict=False):
        if name in values:
            raise TypeError(f"get_translation() got multiple values for argument {name!r}")
        values[name] = value
    return _FormatContext(
        cast("str | None", values.get("lang", "English")),
        cast("str | None", values.get("restriction")),
        cast(
            "_BoolFlag | Callable[[int], str] | None",
            values.get("use_placeholder", _DEFAULT_USE_PLACEHOLDER),
        ),
        cast("bool", values.get("standalone", False)),
    )


class TranslationFile(AbstractFileReadOnly[None]):
    """Stat descriptions indexed by ID, with local entries overriding a shared include.

    Pass one source or an iterable of sources to merge in order. Includes are
    relative to the game root; supply either base_dir or a shared file cache.
    """

    _VIRTUAL_STAT_LOOKUP: ClassVar[dict[str, str]] = {
        "corrosive_shroud_maximum_stored_poison_damage": "virtual_plague_bearer_maximum_stored_poison_damage"
    }

    def __init__(
        self,
        file_path: Iterable[str] | str | bytes | io.BytesIO | None = None,
        base_dir: str | None = None,
        parent: object = None,
    ) -> None:
        self._pending: dict[TranslationId, tuple[re.Match[str], int, int]] = {}
        self.next_index: int = 0
        self._included: TranslationFile | None = None
        self.suppressed: set[TranslationId] = set()
        self._hash: dict[TranslationId, list[Translation]] = {}
        self._base_dir: str | None = base_dir

        if parent is not None:
            if not isinstance(parent, TranslationFileCache):
                raise TypeError("Parent must be a TranslationFileCache.")
            if base_dir is not None:
                raise ValueError("Set either parent or base_dir, but not both.")

        self._parent: TranslationFileCache | None = (
            parent if isinstance(parent, TranslationFileCache) else None
        )

        # Note str must be first since strings are iterable as well
        if isinstance(file_path, (str, bytes, io.BytesIO)):
            self.read(file_path)
        elif isinstance(file_path, Iterable):
            for path in file_path:
                self.merge(TranslationFile(path))

    @staticmethod
    def _read_strings(
        data: str, offset: int, end: int, language: TranslationLanguage, ids: list[TranslationId]
    ) -> None:
        count = regex_int.search(data, offset, end)
        if count is None:
            raise ParserError(f"Missing translation string count near offset {offset}")
        offset = count.end()
        for _ in range(int(count.group())):
            match = regex_translation_string.search(data, offset, end)
            if not match:
                line = data.count("\n", 0, offset) + 1
                raise ParserError(f"Malformed translation string near line {line} for {ids}")
            offset = match.end()
            text = TranslationString(ids, match["restriction"].split())
            language.strings.append(text)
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
                            stacklevel=2,
                        )
                text.range.append(TranslationRange(minimum, maximum, limit.startswith("!")))

            # Physical line breaks are for readability. Escaped newlines belong to the text.
            text.set_string("".join(line.strip() for line in match["description"].splitlines()))
            if match["quantifier"]:
                text.quantifier = TranslationQuantifierHandler()
                text.quantifier.register_from_string(match["quantifier"])

    def _read_description(
        self, data: str, header: re.Match[str], end: int, index: int
    ) -> Translation | None:
        ids = regex_ids.search(data, header.end(), end)
        if ids is None:
            raise ValueError(f"Missing translation IDs near offset {header.end()}")
        translation = Translation(
            header["identifier"], index, [TranslationId(value) for value in ids[2].split()]
        )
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
                translation.localization_hash = hash(data[following.start() : end].strip())
            if selected is None or language in {"English", selected}:
                group = TranslationLanguage(language)
                translation.languages.append(group)
                self._read_strings(
                    data, offset, following.start() if following else end, group, translation.ids
                )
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

    @override
    def _read(
        self,
        buffer: ReadBuffer,
        *args: object,
        **kwargs: object,
    ) -> None:
        del args
        defer_descriptions = bool(kwargs.get("defer_descriptions"))
        self.next_index = 0
        self._pending.clear()
        self._hash.clear()
        self.suppressed.clear()
        self._included = None
        data = _decode_descriptions(buffer.read())
        tokens, deferred, counts = self._tokens_and_deferred(
            data, defer_descriptions=defer_descriptions
        )
        match = next(tokens, None)
        while match is not None:
            match_next = next(tokens, None)
            if match["description"]:
                self._read_description_token(data, match, match_next, deferred, counts)
            elif match.group("no_description"):
                self._suppress(TranslationId(match["no_description"]))
            elif match.group("include"):
                self._read_include(data, match)
            match = match_next

    def _tokens_and_deferred(
        self, data: str, *, defer_descriptions: bool
    ) -> tuple[Iterator[re.Match[str]], dict[int, str], Counter[str]]:
        # Browser readers usually need just a handful of the 11k descriptions.
        # Only independent, single-ID blocks can be postponed. Keep compound
        # IDs, duplicates, removals and non-leading merges in source order.
        tokens = regex_tokens.finditer(data)
        deferred: dict[int, str] = {}
        counts: Counter[str] = Counter()
        parent = self._parent
        if not (defer_descriptions and parent and parent.share_includes):
            return tokens, deferred, counts
        headers = list(_preview_tokens(data))
        if any(header["include"] for header in headers[1:]):
            return iter(headers), deferred, counts
        for header in headers:
            self._count_preview_header(data, header, deferred, counts)
        return iter(headers), deferred, counts

    @staticmethod
    def _count_preview_header(
        data: str,
        header: re.Match[str],
        deferred: dict[int, str],
        counts: Counter[str],
    ) -> None:
        if header["no_description"]:
            counts[header["no_description"]] += 1
        elif header["description"] and (ids := regex_ids.search(data, header.end())):
            names = ids[2].split()
            counts.update(names)
            if len(names) == 1:
                deferred[header.start()] = names[0]

    def _read_description_token(
        self,
        data: str,
        match: re.Match[str],
        match_next: re.Match[str] | None,
        deferred: dict[int, str],
        counts: Counter[str],
    ) -> None:
        end = match_next.start() if match_next else len(data)
        key = deferred.get(match.start())
        if key and counts[key] == 1:
            self._pending[TranslationId(key)] = (match, end, self.next_index)
        else:
            translation = self._read_description(data, match, end, self.next_index)
            if translation is not None:
                self._add(translation)
        self.next_index += 1

    def _read_include(self, data: str, match: re.Match[str]) -> None:
        if self._parent:
            include_file = match.group("include").replace("\\", "/")
            other = self._parent.get_file(include_file)
            # Skill-specific files typically start with the same huge
            # dictionary. Keep only local overrides for forward lookups.
            if (
                self._parent.share_includes
                and not self.next_index
                and not self.suppressed
                and data.count('include "') == 1
            ):
                self._included = other
                self.suppressed.update(other.suppressed)
                self.next_index = other.next_index
            else:
                self.merge(other)
        elif self._base_dir:
            path = str(pathlib.Path(self._base_dir) / match.group("include"))
            self.merge(TranslationFile(path, base_dir=self._base_dir))
        else:
            warnings.warn(
                "Translation file includes other file, but no base_dir or parent specified. Skipping.",
                TranslationWarning,
                stacklevel=3,
            )

    def suppresses(self, stat: str) -> bool:
        """Explicit no_description is different from an unresolved dictionary key.

        Returns:
            True when the stat is explicitly suppressed.
        """
        return TranslationId(stat) in self.suppressed and not self.describes(stat)

    def describes(self, stat: str) -> bool:
        """Check one stat without copying the index of every included file.

        Returns:
            True when the stat has a description.
        """
        return bool(self.lookup(TranslationId(stat)))

    def lookup(self, key: TranslationId) -> list[Translation] | None:
        if key in self._pending:
            header, end, index = self._pending[key]
            entry = self._read_description(header.string, header, end, index)
            del self._pending[key]
            if entry is not None:
                self._add(entry)
        if key not in self._hash and self._included is not None:
            return self._included.lookup(key)
        return self._hash.get(key)

    @property
    def translations_hash(self) -> dict[TranslationId, list[Translation]]:
        """Expand deferred entries and inherited keys only for full enumeration."""
        for key in list(self._pending):
            resolved = self.lookup(key)
            if resolved is None:
                continue
        if self._included is not None:
            # Empty local lists mask inherited descriptions. Never mutate the base.
            inherited = self._included.translations_hash
            self._hash = {
                key: values.copy() for key, values in (inherited | self._hash).items() if values
            }
            self._included = None
        return self._hash

    @property
    def translations(self) -> list[Translation]:
        """A compound description occurs under multiple IDs but has one source position."""
        entries = {t.tf_index: t for group in self.translations_hash.values() for t in group}
        return [entries[i] for i in sorted(entries)]

    @override
    def __eq__(self, other: object) -> bool:
        return (
            isinstance(other, TranslationFile)
            and self.translations == other.translations
            and self.translations_hash == other.translations_hash
        )

    @override
    def __hash__(self) -> int:
        raise TypeError("unhashable type")

    def _suppress(self, stat: TranslationId) -> None:
        self.suppressed.add(stat)
        for old in self.lookup(stat) or ():
            for key in old.ids:
                remaining = [entry for entry in self.lookup(key) or () if entry is not old]
                if remaining or self._included is not None:
                    self._hash[key] = remaining
                elif key in self._hash:
                    del self._hash[key]

    def _add(self, entry: Translation) -> None:
        for key in entry.ids:
            group = self.lookup(key) or []
            for old in group:
                if old.quality_only != entry.quality_only:
                    continue
                if old.ids == entry.ids:
                    if old != entry or old.localization_hash != entry.localization_hash:
                        self._hash[key] = [entry if t is old else t for t in group]
                    break
                warnings.warn(f'Duplicate id "{key}"', DuplicateIdentifierWarning, stacklevel=2)
            else:
                self._hash[key] = [*group, entry]

    def merge(self, other: "TranslationFile") -> None:
        """Append descriptions, counting even the slots of hidden or replaced entries."""
        for key in other.suppressed:
            if other.suppresses(key):
                self._suppress(key)
        for entry in other.translations:
            if any(key in self.suppressed for key in entry.ids):
                continue
            merged = (
                replace(entry, tf_index=entry.tf_index + self.next_index)
                if self.next_index
                else entry
            )
            self._add(merged)
        self.next_index += other.next_index

    def get_translation(
        self,
        tags: Sequence[str],
        values: Mapping[str, StatInput] | list[StatInput],
        *args: object,
        **options: object,
    ) -> TranslationResult:
        """Format nonzero stats in the requested language.

        Supply values in tag order or by ID. A mapping can include companion
        values for a multi-stat description. Missing companions count as zero.
        On a complete standalone modifier, absent stats can select a branch
        (e.g. no damage override), but never supply a displayed number.
        Read result.lines for text or result.formatted_values for individual amounts.

        Returns:
            The matched translations, formatted output, and missing inputs.
        """
        context = _translation_context(args, options)
        tag_ids, normalized = self._normalize_translations(tags, values)
        found, missing = self._collect_translations(tag_ids, normalized, context.restriction)
        partial: list[str] = []
        results = [self._format_match(tr, normalized, context, partial) for tr in found]
        if partial:
            warnings.warn(
                "Partial tag match (omitted inputs treated as zero): " + "; ".join(partial),
                PartialTagMatchWarning,
                stacklevel=2,
            )
        return TranslationResult(tag_ids, normalized, results, missing)

    def _normalize_translations(
        self, tags: Sequence[str], values: Mapping[str, StatInput] | list[StatInput]
    ) -> tuple[list[TranslationId], Mapping[str, StatInput]]:
        if isinstance(tags, str):
            tags = [tags]
        normalized: Mapping[str, StatInput] = (
            dict(zip(tags, values, strict=False)) if isinstance(values, list) else values
        )
        aliases = self._VIRTUAL_STAT_LOOKUP
        tag_ids = [TranslationId(aliases.get(tag, tag)) for tag in tags]
        for key, alias in aliases.items():
            if key in normalized:
                normalized = {**normalized, alias: normalized[key]}
        return tag_ids, normalized

    def _collect_translations(
        self, tag_ids: list[TranslationId], values: Mapping[str, StatInput], restriction: str | None
    ) -> tuple[list[Translation], list[tuple[TranslationId, StatInput]]]:
        found: list[Translation] = []
        missing: list[tuple[TranslationId, StatInput]] = []
        for tag in tag_ids:
            if tag not in values:
                warnings.warn(
                    f"tag {tag} not present in supplied values {values}",
                    TranslationWarning,
                    stacklevel=3,
                )
                continue
            value = values[tag]
            if value in {0, (0, 0)}:
                continue
            matches = self.lookup(tag)
            if matches and (len(matches) > 1 or matches[0].quality_only):
                quality = restriction == "gem_quality" and any(t.quality_only for t in matches)
                matches = [t for t in matches if t.quality_only == quality]
            if not matches:
                missing.append((tag, value))
                continue
            found.extend(tr for tr in matches if tr not in found)
        return found, missing

    @staticmethod
    def _format_match(
        tr: Translation,
        values: Mapping[str, StatInput],
        context: _FormatContext,
        partial: list[str],
    ) -> TranslationMatch:
        omitted = tuple(key for key in tr.ids if values.get(key) is None)
        if omitted and not context.standalone:
            partial.append(", ".join(tr.ids))
            if (missing_inputs := _PARTIAL_INPUTS.get()) is not None:
                missing_inputs.update(omitted)
        numbers = [0 if (number := values.get(key)) is None else number for key in tr.ids]
        language = tr.get_language(context.lang)
        match = language.get_string(numbers, context.restriction) if language else None
        output = None
        branch = None
        if match:
            candidate, inputs = match
            if not (
                context.standalone
                and omitted
                and any(tr.ids[i] in omitted for _, i, _ in candidate.slots)
            ):
                branch = candidate
                output = branch.format_string(
                    inputs, use_placeholder=context.use_placeholder, standalone=context.standalone
                )
        return TranslationMatch(
            tr,
            numbers,
            () if context.standalone else omitted,
            branch,
            output,
        )


_CACHE_OPTIONS = frozenset(
    (
        "files_shortcut",
        "instance_options",
        "read_options",
        "merge_with_custom_file",
        "sequel",
        "share_includes",
        "language",
    )
)


@doc(append=AbstractFileCache)
class TranslationFileCache(AbstractFileCache[TranslationFile, TranslationFile]):
    """Read each translation file once and resolve includes from the same cache."""

    FILE_TYPE: type[TranslationFile] | None = TranslationFile
    share_includes: bool
    sequel: int
    language: str | None
    _custom_file: TranslationFile | None

    @doc(prepend=AbstractFileCache[TranslationFile, TranslationFile].__init__)
    def __init__(
        self,
        path_or_file_system: str | FileSystem | None = None,
        files: Iterable[str] | None = None,
        **options: object,
    ) -> None:
        """Select one language plus English, or leave language unset to parse all.

        Read-only exporters can share a leading include. Pass a custom file
        for overrides, or True for the bundled descriptions.

        Raises:
            TypeError: The custom file option is not a supported value.
        """
        values = _option_values(options, _CACHE_OPTIONS, "TranslationFileCache")
        self.share_includes = cast("bool", values.get("share_includes", False))
        self.sequel = cast("int", values.get("sequel", 1))
        self.language = cast("str | None", values.get("language"))
        custom_file = values.get("merge_with_custom_file")
        custom: TranslationFile | None
        if custom_file is True:
            custom = get_custom_translation_file(sequel=self.sequel)
        elif isinstance(custom_file, TranslationFile):
            custom = custom_file
        elif custom_file is None or custom_file is False:
            custom = None
        else:
            msg = "Expected a TranslationFile or a boolean"
            raise TypeError(msg)
        self._custom_file = custom
        # Preloading uses the options set above.
        super().__init__(
            path_or_file_system,
            files,
            files_shortcut=cast("bool", values.get("files_shortcut", True)),
            instance_options=cast("Mapping[str, object] | None", values.get("instance_options")),
            read_options=cast("Mapping[str, object] | None", values.get("read_options")),
        )

    @override
    def __getitem__(self, item: str) -> TranslationFile:
        """Accept paths relative to the selected game's StatDescriptions folder.

        Returns:
            The cached translation file.
        """
        dir_name = (
            "Data/StatDescriptions/"
            if self.sequel == _POE2_SEQUEL
            else "Metadata/StatDescriptions/"
        )
        if not item.startswith(dir_name):
            item = dir_name + item
        return self.get_file(item)

    @override
    def _get_file_instance_args(self, file_name: str) -> dict[str, object]:
        del file_name
        return {"parent": self}

    @override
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
    """Load each game's bundled stat descriptions once, unless explicitly overridden.

    Returns:
        The cached custom translation file.
    """
    if sequel not in _custom_translation_files:
        set_custom_translation_file(sequel=sequel)
    return _custom_translation_files[sequel]


def set_custom_translation_file(file: str | None = None, sequel: int = 1) -> None:
    """Set one game's custom descriptions, or restore its bundled file if omitted."""
    wiki = "poe1" if sequel == 1 else "poe2"

    custom_path = pathlib.Path(CUSTOM_TRANSLATION_FILE)
    custom_file = str(custom_path.parent / wiki / custom_path.name)
    _custom_translation_files[sequel] = TranslationFile(file_path=file or custom_file)


custom_translation_file = property(
    fget=get_custom_translation_file,
    fset=set_custom_translation_file,
)

# The declarative handlers register themselves when their module loads.
module = importlib.import_module(f"{__package__}.translation_quantifiers")
if module.__name__ != f"{__package__}.translation_quantifiers":
    msg = "Unexpected translation quantifier module"
    raise ImportError(msg)
