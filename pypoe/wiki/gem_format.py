"""Compact, article-owned gem arguments for Module:Item and Module:Skill.

Repeated mechanics use delimited rows. Identity, curated fields and
free-form effect and quality descriptions keep their named Item arguments.
"""

import math
import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from pypoe.export.draft import ItemKey
from pypoe.wiki.gem_constants import GEM_CLASSES, GEM_ITEM_CLASSES

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

GEM_FORMAT = 1
_MAX_GEM_LEVELS = 200
_STAT_ROW_COLUMNS = 3

# Client/UI tooltip rules that are not columns in the exported DAT rows. The
# exporter emits support_item_level from UncutGemTiers when available; these
# shared fallbacks keep older drafts and the preview on the same rule source.
SUPPORT_ITEM_LEVELS: Mapping[int, int] = {2: 16, 3: 33, 4: 45, 5: 55}
ATTRIBUTE_FLOOR = 4
SUPPORT_ATTRIBUTE_BONUS = 5

_LEVEL = re.compile(r"level([1-9][0-9]*)(?:_(.+))?\Z")
_STAT = re.compile(r"(static|level[1-9][0-9]*)_stat([1-9][0-9]*)_id\Z")
_QUALITY_STAT = re.compile(r"quality_type([1-9][0-9]{0,2})_stat([1-9][0-9]{0,2})_id\Z")
_STAT_ID = re.compile(r"[A-Za-z0-9_.+%\-]+\Z")
_NUMBER = r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
_COST_TYPES = r"[A-Za-z0-9_]+(?:,[ \t]*[A-Za-z0-9_]+)*"
_COLUMNS = frozenset(
    [
        "level_requirement",
        "dexterity_requirement",
        "strength_requirement",
        "intelligence_requirement",
        "cost_multiplier",
        "attack_time",
        "critical_strike_chance",
        "damage_effectiveness",
        "stored_uses",
        "cooldown",
        "vaal_souls_requirement",
        "vaal_stored_uses",
        "vaal_soul_gain_prevention_time",
        "damage_multiplier",
        "attack_speed_multiplier",
        "duration",
        "cost_amounts",
        "mana_reservation_flat",
        "mana_reservation_percent",
        "life_reservation_flat",
        "life_reservation_percent",
        "spirit_reservation_flat",
        "experience",
    ]
)
_STATIC_COLUMNS = _COLUMNS | {"cost_types"}

HEADERS = {
    "gem_static": "field; value",
    "gem_levels": "level; field; value",
    "gem_stats": "level; slot; value; stat_id",
    "gem_quality_stats": "quality_type; slot; value; stat_id",
    "gem_level_text": "level; text",
}
GEM_TABLES = frozenset(HEADERS)


def support_item_level(fields: Mapping[str, str], tier: str) -> str | None:
    """
    Displayed support unlock item level, preferring an exported client value.

    Returns:
        The computed value.
    """
    value = fields.get("support_item_level")
    if bool(value):
        try:
            threshold = int(value.strip())
        except ValueError:
            pass
        else:
            if threshold > 0:
                return str(threshold)
    try:
        return str(SUPPORT_ITEM_LEVELS[int(tier)])
    except KeyError, ValueError:
        return None


_STAT_SUFFIX = re.compile(r"stat[1-9][0-9]*_(?:id|value)\Z")
_QUALITY_KEY = re.compile(r"quality_type([1-9][0-9]*)_(.+)\Z")
_SKILL_SECTION = re.compile(r"skill_section[1-9][0-9]*_(?:name|kind|text)\Z")


@dataclass(frozen=True, slots=True)
class GemField:
    """Capabilities of one gem infobox field key."""

    editable: bool = False
    owned: bool = False
    progression: bool = False
    stat_text: bool = False
    tooltip: bool = False


_EMPTY_GEM_FIELD = GemField()
_GEM_FIELD_TABLE: Mapping[str, GemField] = {
    "gem_format": GemField(owned=True, progression=True),
    "gem_level_count": GemField(owned=True, progression=True),
    "gem_fixed_level": GemField(owned=True, progression=True),
    "gem_levels": GemField(owned=True, progression=True),
    "gem_stats": GemField(owned=True, progression=True),
    "gem_quality_stats": GemField(owned=True, progression=True),
    "gem_level_text": GemField(owned=True, progression=True),
    "gem_static": GemField(owned=True, progression=True),
    "gem_effect_id": GemField(owned=True),
    "is_vaal_skill_gem": GemField(owned=True),
    "vaal_variant_id": GemField(owned=True),
    "gem_tags": GemField(editable=True, owned=True),
    "gem_tier": GemField(editable=True, owned=True),
    "support_item_level": GemField(editable=True, owned=True),
    "gem_min_level": GemField(editable=True, owned=True, progression=True),
    "gem_description": GemField(editable=True, owned=True, tooltip=True),
    "active_skill_name": GemField(editable=True, owned=True, tooltip=True),
    "additional_skill_ids": GemField(editable=True, owned=True),
    "is_support": GemField(editable=True, owned=True),
    "support_gem_category": GemField(editable=True, owned=True),
    "item_class_id_restriction": GemField(editable=True, owned=True),
    "equipment_requirement": GemField(editable=True, owned=True),
    "cast_time": GemField(editable=True, owned=True),
    "max_level": GemField(editable=True, owned=True),
    "stat_text": GemField(editable=True, owned=True, stat_text=True),
    "strength_percent": GemField(editable=True, owned=True),
    "dexterity_percent": GemField(editable=True, owned=True),
    "intelligence_percent": GemField(editable=True, owned=True),
    "static_cost_types": GemField(editable=True, owned=True, progression=True),
}


def quality_type_number(key: str) -> int | None:
    """Return the quality type number when the key is a quality field.

    Returns:
        The number, or None when the key is not a quality field.
    """
    match = _QUALITY_KEY.fullmatch(key)
    return int(match[1]) if bool(match) else None


def _level_field(key: str) -> GemField | None:
    match = _LEVEL.fullmatch(key)
    if match is None:
        return None
    suffix = match[2]
    if suffix is None:
        return GemField(editable=True, owned=True, progression=True)
    if suffix == "stat_text":
        return GemField(editable=True, owned=True, progression=True, stat_text=True)
    if bool(suffix in _COLUMNS or _STAT_SUFFIX.fullmatch(suffix)):
        return GemField(editable=True, owned=True, progression=True)
    return GemField(editable=True)


def _static_field(key: str) -> GemField | None:
    if not key.startswith("static_"):
        return None
    name = key.removeprefix("static_")
    if name == "stat_text":
        return GemField(editable=True, owned=True, progression=True, stat_text=True)
    if bool(name in _STATIC_COLUMNS or _STAT_SUFFIX.fullmatch(name)):
        return GemField(editable=True, owned=True, progression=True)
    return GemField(editable=True)


def _quality_field(key: str) -> GemField | None:
    match = _QUALITY_KEY.fullmatch(key)
    if match is None:
        return None
    number, suffix = int(match[1]), match[2]
    if suffix == "stat_text":
        return GemField(editable=True, owned=True, progression=True, stat_text=True, tooltip=True)
    if suffix == "breakpoints":
        return GemField(editable=True, owned=number == 1, progression=True, tooltip=True)
    if bool(_STAT_SUFFIX.fullmatch(suffix)):
        return GemField(editable=True, owned=True, progression=True, tooltip=True)
    return GemField(editable=True, tooltip=True)


def _section_field(key: str) -> GemField | None:
    if bool(_SKILL_SECTION.fullmatch(key)):
        return GemField(owned=True, tooltip=True)
    if key.startswith(("skill_section", "quality_type")):
        return GemField(tooltip=True)
    return None


def gem_field(key: str) -> GemField:
    """Return the single-source capabilities of a gem infobox field key.

    Returns:
        The field capabilities; unknown keys have no capabilities.
    """
    if key in _GEM_FIELD_TABLE:
        return _GEM_FIELD_TABLE[key]
    for resolver in (_level_field, _static_field, _quality_field, _section_field):
        field = resolver(key)
        if field is not None:
            return field
    return _EMPTY_GEM_FIELD


def progression_field(key: str) -> bool:
    """
    Fields consumed by the compact reader, including their legacy equivalents.

    Returns:
        The computed value.
    """
    return gem_field(key).progression


_FIELD_ORDER = {
    "level_requirement": 0,
    "strength_requirement": 1,
    "dexterity_requirement": 2,
    "intelligence_requirement": 3,
    "cost_types": 4,
    "cost_amounts": 5,
}


def _index(value: str) -> bool:
    return bool(re.fullmatch(r"[1-9][0-9]{0,2}", value))


# Cargo stores the other numeric fields (including stat and cost values) as integers.
_FLOAT_FIELDS = frozenset(
    [
        "cost_multiplier",
        "attack_time",
        "critical_strike_chance",
        "damage_effectiveness",
        "cooldown",
        "vaal_soul_gain_prevention_time",
        "damage_multiplier",
        "duration",
    ]
)


def _mechanical_value(column: str, value: str) -> bool:
    if column == "cost_types":
        return bool(re.fullmatch(_COST_TYPES, value))
    parts = value.split(",") if column == "cost_amounts" else [value]
    for part in parts:
        if not bool(re.fullmatch(_NUMBER, part.strip())):
            return False
        number = float(part)
        if not math.isfinite(number) or (column not in _FLOAT_FIELDS and not number.is_integer()):
            return False
    return True


def _table(header: str, rows: list[list[str]]) -> str:
    return "\n" + "\n".join([header, *("; ".join(row).rstrip() for row in rows)])


def _order(key: str, row: list[str]) -> tuple[int, int, str]:
    group = 0 if key == "gem_static" or row[0] == "static" else int(row[0])
    if key in {"gem_stats", "gem_quality_stats"}:
        return group, int(row[1]), ""
    field = row[0] if key == "gem_static" else row[1]
    return group, _FIELD_ORDER.get(field, len(_FIELD_ORDER)), field


def _presence_levels(data: Mapping[str, object]) -> set[int]:
    levels = {
        int(m[1])
        for k, v in data.items()
        if ((bool(m := _LEVEL.fullmatch(k))) and not bool(m[2]) and str(v) == "True")
    }
    fixed = data.get("gem_fixed_level")
    if fixed is not None:
        if len(levels) != 1 or str(next(iter(levels))) != str(fixed):
            raise ValueError("gem_fixed_level must match the sole level")
    elif len(levels) > _MAX_GEM_LEVELS or max(levels, default=0) != len(levels):
        raise ValueError("Gem progression needs consecutive levels starting at 1")
    return levels


@dataclass(slots=True)
class _CompactEncoder:
    data: Mapping[str, object]
    levels: set[int]
    result: dict[str, object] = field(init=False)
    tables: dict[str, list[list[str]]] = field(init=False)

    def __post_init__(self) -> None:
        self.result = {"gem_format": GEM_FORMAT}
        if bool(self.levels):
            self.result["gem_level_count"] = len(self.levels)
        self.tables = {key: [] for key in HEADERS}

    def add(self, key: str, value: object) -> None:
        if value is None:
            return
        text = str(value)
        if key in GEM_TABLES or key in {"gem_level_count", "gem_format"}:
            raise ValueError(f"Unexpected packed field: {key}")
        if self._consume_stat_value(key):
            return
        if self._consume_stat(key, text):
            return
        if self._consume_level(key, text):
            return
        if self._consume_static(key, text):
            return
        self.result[key] = value

    def _consume_stat_value(self, key: str) -> bool:
        if not key.endswith("_value") or not bool(
            re.fullmatch(r"(?:level\d+|static|quality_type\d+)_stat\d+_value", key)
        ):
            return False
        if self.data.get(key.removesuffix("_value") + "_id") is None:
            raise ValueError(f"Missing identifier for {key}")
        return True

    def _consume_stat(self, key: str, text: str) -> bool:
        stat = _STAT.fullmatch(key) or _QUALITY_STAT.fullmatch(key)
        if stat is None:
            return False
        table = "gem_quality_stats" if key.startswith("quality") else "gem_stats"
        group = stat[1].removeprefix("level")
        amount = self.data.get(key.removesuffix("_id") + "_value")
        if (
            not bool(_STAT_ID.fullmatch(text))
            or not _index(stat[2])
            or not _mechanical_value("", str(amount))
        ):
            raise ValueError(f"Invalid stat pair: {key}")
        self.tables[table].append([group, stat[2], str(amount), text])
        return True

    def _consume_level(self, key: str, text: str) -> bool:
        match = _LEVEL.fullmatch(key)
        if match is None:
            return False
        level, field_name = match.groups()
        if int(level) not in self.levels:
            raise ValueError(f"Unknown level for {key}")
        if field_name == "stat_text":
            self._add_level_text(key, level, text)
        elif field_name is not None:
            self._add_level_field(key, level, field_name, text)
        return True

    def _add_level_text(self, key: str, level: str, text: str) -> None:
        if not bool(text.strip()) or len(text.splitlines()) != 1 or "\n" in text or "\r" in text:
            raise ValueError(f"Expected single-line text for {key}")
        self.tables["gem_level_text"].append([level, text])

    def _add_level_field(self, key: str, level: str, field_name: str, text: str) -> None:
        if field_name not in _COLUMNS or not _mechanical_value(field_name, text):
            raise ValueError(f"Invalid mechanical field: {key}")
        self.tables["gem_levels"].append([level, field_name, text])

    def _consume_static(self, key: str, text: str) -> bool:
        if not key.startswith("static_") or key == "static_stat_text":
            return False
        field_name = key.removeprefix("static_")
        if field_name not in _STATIC_COLUMNS or not _mechanical_value(field_name, text):
            raise ValueError(f"Invalid mechanical field: {key}")
        self.tables["gem_static"].append([field_name, text])
        return True

    def finish(self) -> dict[str, object]:
        for key, rows in self.tables.items():
            if bool(rows):
                rows.sort(key=lambda row: _order(key, row))
                self.result[key] = _table(HEADERS[key], rows)
        if not bool(decode_gem(self.result)):
            raise ValueError("Gem infobox has no fields to decode")
        return self.result


def compact_gem(data: Mapping[str, object]) -> dict[str, object]:
    """
    Encode builder arguments using just one flat schema, including sparse levels.

    Returns:
        The computed value.
    """
    encoder = _CompactEncoder(data, _presence_levels(data))
    for key, value in data.items():
        encoder.add(key, value)
    return encoder.finish()


def flat_gem(data: Mapping[str, str]) -> bool:
    """
    The original wide format 1 had no level count and different table headers.

    Returns:
        The computed value.
    """
    version = data.get("gem_format")
    if version != "1":
        return version == "3"
    if "gem_level_count" in data or "gem_fixed_level" in data:
        return True
    for key in ("gem_levels", "gem_stats", "gem_quality_stats"):
        if key in data:
            header = data[key].lstrip().partition("\n")[0]
            return [cell.strip() for cell in header.split(";")] == HEADERS[key].split("; ")
    return True


def gem_key(fields: Mapping[str, str]) -> ItemKey:
    """
    Read the identity shared by compact templates and normalized audit rows.

    Returns:
        The computed value.

    Raises:
        ValueError: If the input is invalid.
    """
    kind = fields.get("class_id")
    if kind not in GEM_ITEM_CLASSES or fields.get("rarity_id", "normal") != "normal":
        raise ValueError("Generated gem class or rarity mismatch")
    key = ItemKey.from_fields(fields)
    if kind in GEM_CLASSES:
        if not bool(key.skill) or not bool(key.variant):
            raise ValueError("A skill gem requires both skill_id and gem_effect_id")
    elif (
        bool(key.skill)
        or bool(key.variant)
        or any(progression_field(name) for name in fields if name != "gem_format")
    ):
        raise ValueError("An uncut gem cannot have a skill, variant or progression")
    return key


@dataclass(frozen=True, slots=True)
class CompactGem:
    """A current gem projection. Only skill gems have an effect and progression."""

    key: ItemKey
    decoded: dict[str, str]

    @classmethod
    def parse(cls, fields: Mapping[str, str]) -> CompactGem:
        if fields.get("gem_format") != str(GEM_FORMAT) or not flat_gem(fields):
            raise ValueError(f"Expected a format {GEM_FORMAT} gem")
        key = gem_key(fields)
        return cls(key, decode_gem(fields))


@dataclass(slots=True)
class _DecodeState:
    levels: dict[str, dict[str, str]]
    quality_types: set[int]
    columns: set[str]


@dataclass(slots=True)
class _StatsDecoder:
    key: str
    header: str
    fields: list[str]
    rows: list[list[str]]
    state: _DecodeState
    slots: dict[str, dict[int, int]] = field(default_factory=dict)
    seen: set[tuple[str, str]] = field(default_factory=set)

    def decode(self) -> str:
        for number, row in enumerate(self.rows, 1):
            self._decode_row(number, row)
        self._check_slots()
        self.rows.sort(key=lambda row: _order(self.key, row))
        prefix = "level" if self.key == "gem_stats" else "type"
        return _table(prefix + "; slot; stat; value", self.rows)

    def _decode_row(self, number: int, row: list[str]) -> None:
        where = f"{self.key} row {number}"
        if len(row) != len(self.fields) or not all(row):
            raise ValueError(f"{where}: expected {self.header}")
        group = row[0]
        self._check_group(group, where)
        _, slot, value, stat = row
        self._record_slot(where, group, number, slot)
        if not bool(_STAT_ID.fullmatch(stat)) or not _mechanical_value("", value):
            raise ValueError(f"{where}: invalid stat or value")
        identity = (group, stat)
        if group == "static":
            row[0] = "0"
        row[2], row[3] = stat, value
        if identity in self.seen:
            raise ValueError(f"{where}: duplicate {identity[1]} in {group}")
        self.seen.add(identity)

    def _check_group(self, group: str, where: str) -> None:
        if self.key == "gem_quality_stats":
            if not _index(group):
                raise ValueError(f"{where}: invalid quality type {group}")
            self.state.quality_types.add(int(group))
            return
        if group != "static" and group not in self.state.levels:
            raise ValueError(f"{where}: unknown level {group}")

    def _record_slot(self, where: str, group: str, number: int, slot: str) -> None:
        slots = self.slots.setdefault(group, {})
        if not _index(slot) or (slot_number := int(slot)) in slots:
            raise ValueError(f"{where}: invalid or duplicate slot {slot} in {group}")
        slots[slot_number] = number

    def _check_slots(self) -> None:
        for group, slots in self.slots.items():
            if max(slots) == len(slots):
                continue
            for expected, slot in enumerate(sorted(slots), 1):
                if slot != expected:
                    raise ValueError(
                        f"{self.key} row {slots[slot]}: {group} expected slot {expected}, found {slot}"
                    )


@dataclass(slots=True)
class _LevelsDecoder:
    key: str
    header: str
    fields: list[str]
    rows: list[list[str]]
    state: _DecodeState
    seen: set[tuple[str, str]] = field(default_factory=set)

    def decode(self) -> None:
        for number, row in enumerate(self.rows, 1):
            self._decode_row(number, row)

    def _decode_row(self, number: int, row: list[str]) -> None:
        where = f"{self.key} row {number}"
        if len(row) != len(self.fields) or not all(row):
            raise ValueError(f"{where}: expected {self.header}")
        group = row[0]
        if group not in self.state.levels:
            raise ValueError(f"{where}: unknown level {group}")
        field_name, value = row[-2:]
        if field_name not in _COLUMNS or not _mechanical_value(field_name, value):
            raise ValueError(f"{where}: invalid field or value: {field_name} = {value}")
        identity = (group, field_name)
        if identity in self.seen:
            raise ValueError(f"{where}: duplicate {identity[1]} in {group}")
        self.seen.add(identity)
        self.state.levels[group][field_name] = value
        self.state.columns.add(field_name)


@dataclass(slots=True)
class _SimpleTableDecoder:
    key: str
    header: str
    fields: list[str]
    rows: list[list[str]]
    state: _DecodeState

    def decode(self) -> str:
        seen: set[tuple[str, str]] = set()
        for number, row in enumerate(self.rows, 1):
            self._decode_row(number, row, seen)
        self.rows.sort(key=lambda row: _order(self.key, row))
        return _table(self.header, self.rows)

    def _decode_row(self, number: int, row: list[str], seen: set[tuple[str, str]]) -> None:
        where = f"{self.key} row {number}"
        if len(row) != len(self.fields) or not all(row):
            raise ValueError(f"{where}: expected {self.header}")
        group = row[0]
        if self.key == "gem_static":
            field_name, value = row[-2:]
            if field_name not in _STATIC_COLUMNS or not _mechanical_value(field_name, value):
                raise ValueError(f"{where}: invalid field or value: {field_name} = {value}")
            identity = (group, field_name)
        else:
            if group not in self.state.levels:
                raise ValueError(f"{where}: unknown level {group}")
            identity = (group, "text")
        if identity in seen:
            raise ValueError(f"{where}: duplicate {identity[1]} in {group}")
        seen.add(identity)


def _decode_table(key: str, block: str, state: _DecodeState) -> str | None:
    header = HEADERS[key]
    rows = gem_table_rows(key, block)
    fields = rows.pop(0) if bool(rows) else []
    if not bool(rows) or fields != header.split("; "):
        raise ValueError(f"{key}: expected {header} and at least one row")
    if key in {"gem_stats", "gem_quality_stats"}:
        return _StatsDecoder(key, header, fields, rows, state).decode()
    if key == "gem_levels":
        _LevelsDecoder(key, header, fields, rows, state).decode()
        return None
    return _SimpleTableDecoder(key, header, fields, rows, state).decode()


def _take_level_count(args: dict[str, str]) -> int:
    count = args.pop("gem_level_count", None)
    if count is not None and (not _index(count) or int(count) > _MAX_GEM_LEVELS):
        raise ValueError("gem_level_count must be between 1 and 200")
    return int(count or 0)


def _validate_fixed_level(args: Mapping[str, str], n: int, fixed: str | None) -> None:
    if fixed is not None and (
        n != 1 or not _index(fixed) or int(fixed) > _MAX_GEM_LEVELS or "gem_min_level" in args
    ):
        raise ValueError("gem_fixed_level requires exactly one level (1-200) and no gem_min_level")


def _level_keys(fixed: str | None, n: int) -> Iterable[str]:
    if bool(fixed):
        return (fixed,)
    return map(str, range(1, n + 1))


def _quality_types(args: Mapping[str, str]) -> set[int]:
    quality_types: set[int] = set()
    for name in args:
        if bool(m := re.fullmatch(r"quality_type([0-9]+)_stat_text", name)):
            if not _index(m[1]):
                raise ValueError(f"Invalid quality type: {m[1]}")
            quality_types.add(int(m[1]))
        if bool(
            bool(re.match(r"level[0-9]+(?:_|$)", name))
            or (name.startswith("static_") and name != "static_stat_text")
            or re.match(r"quality_type\d+_stat\d+_", name)
        ):
            raise ValueError(f"Unexpected legacy field in flat gem: {name}")
    return quality_types


def _finish_levels(args: dict[str, str], state: _DecodeState, n: int) -> None:
    if max(state.quality_types, default=0) != len(state.quality_types):
        raise ValueError("gem_quality_stats needs consecutive quality types starting at 1")
    if not bool(n):
        return
    ordered = sorted(state.columns, key=lambda field_name: _order("gem_static", [field_name]))
    args["gem_levels"] = _table(
        "; ".join(["level", *ordered]),
        [
            [i, *(values.get(column, "") for column in ordered)]
            for i, values in state.levels.items()
        ],
    )


def _passthrough(args: Mapping[str, str]) -> bool:
    version = args.get("gem_format")
    if version not in {"1", "3"}:
        for key in ("gem_level_count", "gem_fixed_level"):
            if key in args:
                raise ValueError(f"{key} requires gem_format = 1 or 3")
        if version is None or version == "2":
            return True
        raise ValueError(f"Unsupported gem_format: {version}")
    return version == "1" and not flat_gem(args)


def decode_gem(data: Mapping[str, object]) -> dict[str, str]:
    """
    Validate flat tables, then project to the same semantic tables as legacy readers.

    Returns:
        The computed value.
    """
    args = {key: str(value) for key, value in data.items() if value is not None}
    if _passthrough(args):
        return args
    n = _take_level_count(args)
    fixed = args.get("gem_fixed_level")
    _validate_fixed_level(args, n, fixed)
    state = _DecodeState(
        {level: {} for level in _level_keys(fixed, n)},
        _quality_types(args),
        set(),
    )
    for key in HEADERS:
        block = args.pop(key, None)
        if block is None:
            continue
        decoded = _decode_table(key, block, state)
        if decoded is not None:
            args[key] = decoded
    _finish_levels(args, state, n)
    return args


def gem_table_rows(key: str, block: str) -> list[list[str]]:
    """
    Split a known table; everything after the first semicolon is text in gem_level_text.

    Returns:
        The computed value.
    """
    limit = 1 if key == "gem_level_text" else -1
    rows = [
        [cell.strip() for cell in line.split(";", limit)]
        for line in block.splitlines()
        if bool(line.strip())
    ]
    if key == "gem_stats" and bool(rows) and rows[0] == ["stat_id"]:
        return _legacy_grouped_stats(rows)
    return rows


def _valid_grouped_row(row: list[str]) -> bool:
    if len(row) != _STAT_ROW_COLUMNS:
        return False
    if row[0] != "static" and not _index(row[0]):
        return False
    return _index(row[1]) and _mechanical_value("", row[2])


def _legacy_grouped_stats(rows: list[list[str]]) -> list[list[str]]:
    """
    Normalize the grouped format-2 variant for article comparisons.

    Returns:
        The computed value.

    Raises:
        ValueError: If the input is invalid.
    """
    if rows[1:2] != [["level", "slot", "value"]]:
        msg = "Invalid grouped gem_stats header"
        raise ValueError(msg)
    stat = None
    populated = False
    result = [["level", "slot", "stat", "value"]]
    for row in rows[2:]:
        if bool(len(row) == 1 and _STAT_ID.fullmatch(row[0])):
            if bool(stat) and not populated:
                msg = "Empty gem_stats group"
                raise ValueError(msg)
            stat, populated = row[0], False
        elif bool(stat) and _valid_grouped_row(row):
            result.append(["0" if row[0] == "static" else row[0], row[1], stat, row[2]])
            populated = True
        else:
            msg = f"Invalid gem_stats row: {row}"
            raise ValueError(msg)
    if not populated:
        msg = "Empty gem_stats group"
        raise ValueError(msg)
    return result
