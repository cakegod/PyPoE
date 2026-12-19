"""Compact, article-owned gem arguments for Module:Item and Module:Skill.

Repeated mechanics use delimited rows. Identity, curated fields and
free-form effect and quality descriptions keep their named Item arguments.
"""

import math
import re
from collections.abc import Mapping
from dataclasses import dataclass

from PyPoE.export.draft import ItemKey

GEM_FORMAT = 1
_MAX_GEM_LEVELS = 200
_STAT_ROW_COLUMNS = 3
GEM_CLASSES = frozenset({"Active Skill Gem", "Meta Skill Gem", "Support Skill Gem"})
UNCUT_GEM_CLASSES = frozenset(
    {"UncutSkillGemStackable", "UncutSupportGemStackable", "UncutReservationGemStackable"}
)
GEM_ITEM_CLASSES = GEM_CLASSES | UNCUT_GEM_CLASSES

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


def gem_name(name: str) -> str:
    """
    A bound monster fills the suffix at runtime. An unbound gem has no such name.

    Returns:
        The computed value.
    """
    return name.rstrip().removesuffix(": {0}")


def support_item_level(fields: Mapping[str, str], tier: str) -> str | None:
    """
    Displayed support unlock item level, preferring an exported client value.

    Returns:
        The computed value.
    """
    value = fields.get("support_item_level")
    if value:
        try:
            threshold = int(str(value).strip())
        except ValueError:
            pass
        else:
            if threshold > 0:
                return str(threshold)
    try:
        return str(SUPPORT_ITEM_LEVELS[int(tier)])
    except (KeyError, ValueError):
        return None


def progression_field(key: str) -> bool:
    """
    Fields consumed by the compact reader, including their legacy equivalents.

    Returns:
        The computed value.
    """
    if key in GEM_TABLES or key in {
        "gem_format",
        "gem_level_count",
        "gem_fixed_level",
        "static_cost_types",
    }:
        return True
    if match := _LEVEL.fullmatch(key):
        if not match[2]:
            return True
        field = match[2]
    elif key.startswith("static_"):
        field = key.removeprefix("static_")
    else:
        return False
    return (
        field in _COLUMNS
        or field == "stat_text"
        or bool(re.fullmatch(r"stat[1-9]\d*_(?:id|value)", field))
    )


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
        if not re.fullmatch(_NUMBER, part.strip()):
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


def compact_gem(data: Mapping[str, object]) -> dict[str, object]:
    """
    Encode builder arguments using just one flat schema, including sparse levels.

    Returns:
        The computed value.

    Raises:
        ValueError: If the input is invalid.
    """
    result: dict[str, object] = {"gem_format": GEM_FORMAT}
    levels = {
        int(m[1])
        for k, v in data.items()
        if (m := _LEVEL.fullmatch(k)) and not m[2] and str(v) == "True"
    }
    fixed = data.get("gem_fixed_level")
    if fixed is not None:
        if len(levels) != 1 or str(next(iter(levels))) != str(fixed):
            msg = "gem_fixed_level must match the sole level"
            raise ValueError(msg)
    elif len(levels) > _MAX_GEM_LEVELS or max(levels, default=0) != len(levels):
        msg = "Gem progression needs consecutive levels starting at 1"
        raise ValueError(msg)
    if levels:
        result["gem_level_count"] = len(levels)
    tables: dict[str, list[list[str]]] = {k: [] for k in HEADERS}
    for key, value in data.items():
        if value is None:
            continue
        text = str(value)
        if key in GEM_TABLES or key in {"gem_level_count", "gem_format"}:
            msg = f"Unexpected packed field: {key}"
            raise ValueError(msg)
        if key.endswith("_value") and re.fullmatch(
            r"(?:level\d+|static|quality_type\d+)_stat\d+_value", key
        ):
            if data.get(key.removesuffix("_value") + "_id") is None:
                msg = f"Missing identifier for {key}"
                raise ValueError(msg)
            continue
        stat = _STAT.fullmatch(key) or _QUALITY_STAT.fullmatch(key)
        if stat:
            table = "gem_quality_stats" if key.startswith("quality") else "gem_stats"
            group = stat[1].removeprefix("level")
            amount = data.get(key.removesuffix("_id") + "_value")
            if (
                not _STAT_ID.fullmatch(text)
                or not _index(stat[2])
                or not _mechanical_value("", str(amount))
            ):
                msg = f"Invalid stat pair: {key}"
                raise ValueError(msg)
            tables[table].append([group, stat[2], str(amount), text])
        elif match := _LEVEL.fullmatch(key):
            level, field = match.groups()
            if int(level) not in levels:
                msg = f"Unknown level for {key}"
                raise ValueError(msg)
            if field == "stat_text":
                if not text.strip() or len(text.splitlines()) != 1 or "\n" in text or "\r" in text:
                    msg = f"Expected single-line text for {key}"
                    raise ValueError(msg)
                tables["gem_level_text"].append([level, text])
            elif field is not None:
                if field not in _COLUMNS or not _mechanical_value(field, text):
                    msg = f"Invalid mechanical field: {key}"
                    raise ValueError(msg)
                tables["gem_levels"].append([level, field, text])
        elif key.startswith("static_") and key != "static_stat_text":
            field = key.removeprefix("static_")
            if field not in _STATIC_COLUMNS or not _mechanical_value(field, text):
                msg = f"Invalid mechanical field: {key}"
                raise ValueError(msg)
            tables["gem_static"].append([field, text])
        else:
            result[key] = value
    for key, rows in tables.items():
        if rows:
            rows.sort(key=lambda r: _order(key, r))
            result[key] = _table(HEADERS[key], rows)
    if not decode_gem(result):
        msg = "Gem infobox has no fields to decode"
        raise ValueError(msg)
    return result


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
        msg = "Generated gem class or rarity mismatch"
        raise ValueError(msg)
    key = ItemKey.from_fields(fields)
    if kind in GEM_CLASSES:
        if not key.skill or not key.variant:
            msg = "A skill gem requires both skill_id and gem_effect_id"
            raise ValueError(msg)
    elif (
        key.skill
        or key.variant
        or any(progression_field(name) for name in fields if name != "gem_format")
    ):
        msg = "An uncut gem cannot have a skill, variant or progression"
        raise ValueError(msg)
    return key


@dataclass(frozen=True, slots=True)
class CompactGem:
    """A current gem projection. Only skill gems have an effect and progression."""

    key: ItemKey
    decoded: dict[str, str]

    @classmethod
    def parse(cls, fields: Mapping[str, str]) -> "CompactGem":
        if fields.get("gem_format") != str(GEM_FORMAT) or not flat_gem(fields):
            msg = f"Expected a format {GEM_FORMAT} gem"
            raise ValueError(msg)
        key = gem_key(fields)
        return cls(key, decode_gem(fields))


def decode_gem(data: Mapping[str, object]) -> dict[str, str]:
    """
    Validate flat tables, then project to the same semantic tables as legacy readers.

    Returns:
        The computed value.

    Raises:
        ValueError: If the input is invalid.
    """
    args = {k: str(v) for k, v in data.items() if v is not None}
    version = args.get("gem_format")
    for key in ("gem_level_count", "gem_fixed_level"):
        if version not in {"1", "3"} and key in args:
            msg = f"{key} requires gem_format = 1 or 3"
            raise ValueError(msg)
    if version in {None, "2"} or (version == "1" and not flat_gem(args)):
        return args
    if version not in {"1", "3"}:
        msg = f"Unsupported gem_format: {version}"
        raise ValueError(msg)
    count = args.pop("gem_level_count", None)
    if count is not None and (not _index(count) or int(count) > _MAX_GEM_LEVELS):
        msg = "gem_level_count must be between 1 and 200"
        raise ValueError(msg)
    n = int(count or 0)
    fixed = args.get("gem_fixed_level")
    if fixed is not None and (
        n != 1 or not _index(fixed) or int(fixed) > _MAX_GEM_LEVELS or "gem_min_level" in args
    ):
        msg = "gem_fixed_level requires exactly one level (1-200) and no gem_min_level"
        raise ValueError(msg)
    level_keys = [fixed] if fixed else map(str, range(1, n + 1))
    quality_types: set[int] = set()
    for name in args:
        if m := re.fullmatch(r"quality_type([0-9]+)_stat_text", name):
            if not _index(m[1]):
                msg = f"Invalid quality type: {m[1]}"
                raise ValueError(msg)
            quality_types.add(int(m[1]))
        if (
            re.match(r"level[0-9]+(?:_|$)", name)
            or (name.startswith("static_") and name != "static_stat_text")
            or re.match(r"quality_type\d+_stat\d+_", name)
        ):
            msg = f"Unexpected legacy field in flat gem: {name}"
            raise ValueError(msg)
    levels: dict[str, dict[str, str]] = {i: {} for i in level_keys}
    columns: set[str] = set()
    for key, header in HEADERS.items():
        if (block := args.pop(key, None)) is None:
            continue
        rows = gem_table_rows(key, block)
        fields = rows.pop(0) if rows else []
        if not rows or fields != header.split("; "):
            msg = f"{key}: expected {header} and at least one row"
            raise ValueError(msg)
        stats = key in {"gem_stats", "gem_quality_stats"}
        static = key == "gem_static"
        allowed = _STATIC_COLUMNS if static else _COLUMNS
        seen: set[tuple[str, str]] = set()
        groups: dict[str, dict[int, int]] = {}
        for i, row in enumerate(rows, 1):
            where = f"{key} row {i}"
            if len(row) != len(fields) or not all(row):
                msg = f"{where}: expected {header}"
                raise ValueError(msg)
            group = row[0]
            if key == "gem_quality_stats":
                if not _index(group):
                    msg = f"{where}: invalid quality type {group}"
                    raise ValueError(msg)
                quality_types.add(int(group))
            elif not static and group not in levels and (not stats or group != "static"):
                msg = f"{where}: unknown level {group}"
                raise ValueError(msg)
            if stats:
                _, slot, value, stat = row
                slots = groups.setdefault(group, {})
                if not _index(slot) or (slot_number := int(slot)) in slots:
                    msg = f"{where}: invalid or duplicate slot {slot} in {group}"
                    raise ValueError(msg)
                if not _STAT_ID.fullmatch(stat) or not _mechanical_value("", value):
                    msg = f"{where}: invalid stat or value"
                    raise ValueError(msg)
                slots[slot_number] = i
                identity = (group, stat)
                # Normalize the freshly parsed row to the legacy reader's layout.
                if group == "static":
                    row[0] = "0"
                row[2], row[3] = stat, value
            elif key in {"gem_levels", "gem_static"}:
                field, value = row[-2:]
                if field not in allowed or not _mechanical_value(field, value):
                    msg = f"{where}: invalid field or value: {field} = {value}"
                    raise ValueError(msg)
                identity = (group, field)
                if key == "gem_levels":
                    levels[group][field] = value
                    columns.add(field)
            else:
                identity = (group, "text")
            if identity in seen:
                msg = f"{where}: duplicate {identity[1]} in {group}"
                raise ValueError(msg)
            seen.add(identity)
        for group, slots in groups.items():
            # Unique positive indices are contiguous iff the largest equals their count.
            if max(slots) == len(slots):
                continue
            for expected, slot in enumerate(sorted(slots), 1):
                if slot != expected:
                    msg = f"{key} row {slots[slot]}: {group} expected slot {expected}, found {slot}"
                    raise ValueError(msg)
        if key != "gem_levels":
            if stats:
                expected_header = (
                    "level" if key == "gem_stats" else "type"
                ) + "; slot; stat; value"
            else:
                expected_header = header
            rows.sort(key=lambda r: _order(key, r))
            args[key] = _table(expected_header, rows)
    if max(quality_types, default=0) != len(quality_types):
        msg = "gem_quality_stats needs consecutive quality types starting at 1"
        raise ValueError(msg)
    if n:
        ordered = sorted(columns, key=lambda field: _order("gem_static", [field]))
        args["gem_levels"] = _table(
            "; ".join(["level", *ordered]),
            [[i, *(values.get(c, "") for c in ordered)] for i, values in levels.items()],
        )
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
        if line.strip()
    ]
    if key == "gem_stats" and rows and rows[0] == ["stat_id"]:
        return _legacy_grouped_stats(rows)
    return rows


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
        if len(row) == 1 and _STAT_ID.fullmatch(row[0]):
            if stat and not populated:
                msg = "Empty gem_stats group"
                raise ValueError(msg)
            stat, populated = row[0], False
        elif (
            stat
            and len(row) == _STAT_ROW_COLUMNS
            and (row[0] == "static" or _index(row[0]))
            and _index(row[1])
            and _mechanical_value("", row[2])
        ):
            result.append(["0" if row[0] == "static" else row[0], row[1], stat, row[2]])
            populated = True
        else:
            msg = f"Invalid gem_stats row: {row}"
            raise ValueError(msg)
    if not populated:
        msg = "Empty gem_stats group"
        raise ValueError(msg)
    return result
