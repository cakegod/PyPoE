"""Generate a PyPoE schema module from poe-tool-dev/dat-schema JSON."""

import json
import re
import urllib.request
from argparse import ArgumentParser, Namespace
from collections import Counter
from collections.abc import Iterator
from dataclasses import replace
from difflib import SequenceMatcher
from itertools import groupby
from pathlib import Path
from textwrap import indent
from typing import NamedTuple, TypeAlias
from urllib.parse import urlsplit

from PyPoE.game import schemas
from PyPoE.game.constants import VERSION
from PyPoE.game.schemas.fields import Alias, Field, Game, Specification, TableSpec, VirtualField
from PyPoE.game.schemas.generator.virtual_fields import VIRTUAL_FIELDS
from PyPoE.support.atomic import atomic_output

SCHEMA_URL = "https://github.com/poe-tool-dev/dat-schema/releases/download/latest/schema.min.json"

_TYPE_MAP = {
    "bool": "bool",
    "string": "ref|string",
    "i8": "byte",
    "i16": "short",
    "i32": "int",
    "i64": "long",
    "u8": "ubyte",
    "u16": "ushort",
    "u32": "uint",
    "u64": "ulong",
    "f32": "float",
    "f64": "double",
    "foreignrow": "ref|out",
    "row": "ref|generic",
    "enumrow": "int",
}


_ENUMS = {
    ("AlternatePassiveSkills.dat", "PassiveType"): "PASSIVE_SKILL_SIZES",
    ("BaseItemTypes.dat", "ModDomainsKey"): "MOD_DOMAIN",
    ("BestiaryRecipes.dat", "GameMode"): "GAME_MODES",
    ("BestiaryRecipeComponent.dat", "RarityKey"): "RARITY",
    ("BetrayalUpgrades.dat", "BetrayalUpgradeSlotsKey"): "BETRAYAL_UPGRADE_SLOTS",
    ("DelveUpgrades.dat", "DelveUpgradeTypeKey"): "DELVE_UPGRADE_TYPE",
    ("DivinationCardArt.dat", "Effects"): "CARD_ANIMATED_EFFECTS",
    ("GemEffects.dat", "ItemColor"): "GEM_STYLES",
    ("GrantedEffects.dat", "Attribute"): "ATTRIBUTES",
    ("HarvestCraftOptions.dat", "LifeforceTypes"): "LIFEFORCE_TYPES",
    ("HarvestCraftOptions.dat", "GameMode"): "GAME_MODES",
    ("ItemVisualIdentity.dat", "Composition"): "ITEM_VISUAL_COMPOSITIONS",
    ("Maps.dat", "MapGeneration"): "MAP_GENERATION",
    ("Mods.dat", "Domain"): "MOD_DOMAIN",
    ("Mods.dat", "GenerationType"): "MOD_GENERATION_TYPE",
    ("Mods.dat", "GameMode"): "GAME_MODES",
    ("PassiveSkills.dat", "SkillType"): "PASSIVE_SKILL_TYPES",
    ("Words.dat", "Wordlist"): "WORDLISTS",
}


def add_arguments(parser: ArgumentParser) -> None:
    parser.epilog = f"Example:\n  {parser.prog} schema.json -o poe2.py"
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--upstream", action="store_true", help="Download the latest upstream schema"
    )
    source.add_argument(
        "source",
        nargs="?",
        metavar="SOURCE",
        help="Local JSON file or HTTP(S) URL",
    )
    parser.add_argument(
        "-o",
        "--output",
        metavar="FILE",
        default="-",
        help="Write one new Python module (default: stdout; - also means stdout)",
    )


def generate(args: Namespace) -> None:
    target = Path(args.output).expanduser()
    if target != Path("-") and target.is_dir():
        raise ValueError(f"Expected an output file, found a directory: {target}")
    origin = args.source or SCHEMA_URL
    if (
        "://" not in origin
        and target != Path("-")
        and Path(origin).expanduser().resolve() == target.resolve()
    ):
        raise ValueError("Choose an output file separate from the schema source.")
    if "://" in origin and target != Path("-") and (target.exists() or target.is_symlink()):
        raise ValueError(f"{target} already exists. Choose a new file before downloading.")
    data = _read_schema(origin)
    text = _module(
        f"specification = Specification({args.game}, {_literal(_tables(data, args.game))})"
    )
    if target == Path("-"):
        print(text, end="")
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    with atomic_output(target, overwrite=False) as temporary:
        temporary.write_text(text, encoding="utf-8")


def _object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key!r}")
        result[key] = value
    return result


def _read_schema(source: str) -> list[object]:
    if "://" not in source:
        text = Path(source).expanduser().read_text(encoding="utf-8")
    else:
        if urlsplit(source).scheme not in {"http", "https"}:
            raise ValueError("Schema URL must use HTTP or HTTPS; pass local paths directly")
        with urllib.request.urlopen(source, timeout=60) as response:  # noqa: S310 - Scheme validated above.
            text = response.read().decode()
    data = json.loads(text, object_pairs_hook=_object)
    if not isinstance(data, dict) or not isinstance(data.get("tables"), list):
        raise ValueError(f"{source}: expected a JSON object with a tables list.")
    return data["tables"]


def _expand(name: str, interval: bool) -> tuple[str, ...]:
    if interval:
        base = name.removesuffix("Value")
        return f"{base}Min", f"{base}Max"
    return (name,)


class _Column(NamedTuple):
    field: Field
    prefix: str
    interval: bool


_Physical: TypeAlias = tuple[str, str, dict[str, object]]
_Layout: TypeAlias = tuple[list[_Physical], tuple[str, ...]]


def _column(raw: object, path: str) -> _Column:
    """Check layout-changing flags before any truth-value conversion."""
    if not isinstance(raw, dict):
        raise ValueError(f"{path}: expected a column object")
    for flag in ("interval", "array", "unique"):
        if not isinstance(raw.get(flag), bool):
            raise ValueError(f"{path}: {flag} must be a boolean")
    for key in ("name", "description", "file"):
        if raw.get(key) is not None and not isinstance(raw[key], str):
            raise ValueError(f"{path}: {key} must be a string or null")
    type_ = raw.get("type")
    if type_ == "array":
        kind = "ref|list|byte"
    elif isinstance(type_, str) and type_ in _TYPE_MAP:
        kind = ("ref|list|" if raw["array"] else "") + _TYPE_MAP[type_]
    else:
        raise ValueError(f"{path}: unknown column type {type_!r}")
    if type_ == "bool":
        prefix = "Flag"
    elif type_ == "foreignrow":
        prefix = "Keys" if raw["array"] else "Key"
    else:
        prefix = "Data" if raw["array"] else "Unknown"

    target = column = None
    ref = raw.get("references")
    if ref is not None and type_ != "enumrow":
        if not isinstance(ref, dict) or not isinstance(ref.get("table"), str) or not ref["table"]:
            raise ValueError(f"{path}: references.table must name a table")
        target = f"{ref['table']}.dat"
        if (column := ref.get("column")) is not None:
            if not isinstance(column, str) or not column:
                raise ValueError(f"{path}: references.column must name a column")
    files = raw.get("files")
    if files is not None and (
        not isinstance(files, list) or not all(isinstance(ext, str) for ext in files)
    ):
        raise ValueError(f"{path}: files must be a list of extensions")
    extension = raw.get("file") or ", ".join(files or ()) or None
    field = Field(
        kind,
        name=raw.get("name"),
        key=target,
        key_id=column,
        unique=raw["unique"],
        file_path=extension is not None,
        file_ext=extension,
        description=raw.get("description") or None,
    )
    return _Column(field, prefix, raw["interval"])


def _physical(table: str, columns: list[_Column]) -> list[Field]:
    # Reserve interval endpoints too, even when authored names occur later.
    owners: dict[str, int] = {}
    for index, col in enumerate(columns, 1):
        if col.field.name:
            for field in _expand(col.field.name, col.interval):
                if field in owners:
                    raise ValueError(
                        f"{table}: columns {owners[field]} and {index} both define {field!r}."
                    )
                owners[field] = index

    counts: Counter[str] = Counter()
    physical = []
    for col in columns:
        if col.field.name:
            names = _expand(col.field.name, col.interval)
        else:
            while True:
                names = _expand(f"{col.prefix}{counts[col.prefix]}", col.interval)
                counts[col.prefix] += 1
                if owners.keys().isdisjoint(names):
                    break
        for name in names:
            physical.append(replace(col.field, name=name, enum=_ENUMS.get((table, name))))
    return physical


def _tables(data: list[object], game: Game) -> dict[str, _Layout]:
    version = VERSION.POE2 if game == 2 else VERSION.GENERATED
    schema = schemas.load(version=version)
    candidate = Specification(game)
    for index, table in enumerate(data, 1):
        if (
            not isinstance(table, dict)
            or type(table.get("validFor")) is not int
            or table["validFor"] not in (1, 2, 3)
        ):
            raise ValueError(f"Table {index}: validFor must be 1, 2 or 3")
        if not table["validFor"] & game:
            continue
        stem = table.get("name")
        if not isinstance(stem, str) or not stem or not isinstance(table.get("columns"), list):
            raise ValueError(f"Table {index}: expected a name and a list of columns")
        name = f"{stem}.dat"
        if name in candidate:
            raise ValueError(f"{name}: duplicate table definition for game {game}.")
        columns = _physical(
            name, [_column(c, f"{name} column {i}") for i, c in enumerate(table["columns"], 1)]
        )
        virtual = _virtual_fields(stem, {c.name for c in columns if c.name}, schema)
        candidate[name] = TableSpec(columns, tuple(virtual.values()))
    candidate.validate()
    return dict(sorted(_installed(candidate).items()))


def _group(kind: str, names: list[str], options: dict[str, object]) -> str:
    if kind == "ref|string":
        if names == ["Id"] and options == {"unique": True}:
            return "UNIQUE_ID"
        if not options and names in (["Id"], ["Name"]):
            return names[0].upper()
    key = options.get("key")
    if kind in ("ref|out", "ref|list|ref|out") and isinstance(key, str) and key.endswith(".dat"):
        target = key.removesuffix(".dat")
        args = [target] if names == [target] else [target, *names]
        if options.keys() == {"key"}:
            return repr(("ref" if kind == "ref|out" else "refs", *args))
        if kind == "ref|out" and options.keys() == {"key", "unique"} and options["unique"]:
            return repr(("unique_ref", *args))
    if (
        kind == "ref|string"
        and options.keys() == {"file_path", "file_ext"}
        and options["file_path"]
    ):
        return f"file({options['file_ext']!r}, {', '.join(map(repr, names))})"
    if not options and len(names) >= 4 and (match := re.fullmatch(r"(.*?)([0-9]+)", names[0])):
        prefix, start = match[1], int(match[2])
        if names == [f"{prefix}{i}" for i in range(start, start + len(names))]:
            offset = f", start={start}" if start else ""
            return f"numbered({kind!r}, {prefix!r}, {len(names)}{offset})"
    return repr((kind, *names, options) if options else (kind, *names))


def _groups(columns: list[_Physical]) -> Iterator[str]:
    for (kind, options), group in groupby(columns, key=lambda column: column[1:]):
        yield _group(kind, [column[0] for column in group], options)


def _virtual(field: VirtualField) -> str:
    if target := field.target:
        return f"Alias({field.name!r}, {target!r})"
    if field.zip:
        return f"Zip({field.name!r}, {field.fields!r})"
    alias = ", alias=True" if field.alias else ""
    return f"VirtualField({field.name!r}, {field.fields!r}{alias})"


def _table(layout: _Layout) -> str:
    columns, virtual = layout
    args = list(_groups(columns))
    if virtual:
        args.append(f"virtual_fields=({', '.join(virtual)},)")
    return f"table({', '.join(args)})"


def _installed(schema: Specification) -> dict[str, _Layout]:
    """Normalize bundled definitions exactly like upstream columns, including field order."""
    defaults = {}
    layouts = {}
    for key, spec in schema.items():
        columns = []
        for name, field in spec.fields.items():
            if field.type not in defaults:
                defaults[field.type] = Field(field.type).as_dict()
            default = defaults[field.type]
            options = {k: v for k, v in field.as_dict().items() if v != default[k]}
            columns.append((name, field.type, options))
        layouts[key] = columns, tuple(map(_virtual, spec.virtual_fields.values()))
    return layouts


def _literal(tables: dict[str, _Layout]) -> str:
    return (
        "{\n"
        + "".join(f"    {name!r}: {_table(layout)},\n" for name, layout in tables.items())
        + "}"
    )


def _module(body: str) -> str:
    names = (
        "Alias",
        "Specification",
        "ColumnLayout",
        "ID",
        "NAME",
        "UNIQUE_ID",
        "VirtualField",
        "Zip",
        "file",
        "numbered",
        "table",
    )
    used = ", ".join(name for name in names if re.search(rf"\b{name}\b", body))
    return (
        '"""Generated from poe-tool-dev/dat-schema."""\n\n'
        f"from PyPoE.game.schemas.fields import {used}\n\n{body}\n"
    )


def _changes(current: dict[str, _Layout], earlier: dict[str, _Layout]) -> Iterator[str]:
    """Reverse physical edits from right to left so later offsets cannot shift."""
    for name, old in earlier.items():
        if name not in current or current[name][1] != old[1]:
            yield f"tables[{name!r}] = {_table(old)}"
            continue
        columns = current[name][0]
        if columns == old[0]:
            continue
        before = list(_groups(columns))
        after = list(_groups(old[0]))
        changes = SequenceMatcher(None, before, after, autojunk=False)
        for op, start, end, a, b in reversed(changes.get_opcodes()):
            if op == "equal":
                continue
            # Include an unchanged neighbour so insertions also check their location.
            if op == "insert" and before:
                if start:
                    start -= 1
                    a -= 1
                else:
                    end += 1
                    b += 1
            expected = _tuple(before[start:end])
            replacement = f", {_tuple(after[a:b])}" if a != b else ""
            yield f"edit({name!r}, {start}, {expected}{replacement})"


def _tuple(groups: list[str]) -> str:
    comma = "," if len(groups) == 1 else ""
    return f"({', '.join(groups)}{comma})"


def _poe2(
    current: dict[str, _Layout],
    shared: dict[str, _Layout],
    legacy: dict[str, _Layout],
    initial: dict[str, _Layout],
) -> str:
    local = {n: t for n, t in current.items() if n not in shared}
    additions = sorted((initial.keys() | current.keys()) - legacy.keys())

    early = list(_changes(current, initial))
    early.extend(f"del tables[{n!r}]" for n in current if n not in initial)

    def edits(lines):
        return indent("\n".join(lines) or "pass", "        ")

    return _module(f"""from functools import cache
from PyPoE.game.schemas.shared import shared_tables

@cache
def for_patch(patch: tuple[int, ...] | None) -> Specification:
    tables = shared_tables() | {_literal(local)}

    def edit(name: str, start: int, expected: tuple[ColumnLayout, ...], replacement: tuple[ColumnLayout, ...] = ()) -> None:
        tables[name] = tables[name].replace_groups(start, expected, replacement)

    if patch is None:
{edits(_changes(current, legacy))}
    elif patch == (1, 0, 0, 1):
{edits(early)}

    # Original tables precede 1.0 additions, including restored and shared tables.
    schema = Specification(2, sorted(tables.items()))
    for name in {tuple(additions)!r}:
        if name in schema:
            added = schema.pop(name)
            if patch is not None:
                schema[name] = added
    schema.poe2_patch = patch
    return schema

specification = for_patch((1, 0, 0, 2, 6))""")


def bundled_modules(source: str | None = None) -> dict[str, str]:
    """Regenerate current layouts and derive historical deltas from verified builds."""
    legacy = _installed(schemas.load_for_poe2_patch("0.5.5.10"))
    initial = _installed(schemas.load_for_poe2_patch("1.0.0.1"))
    if source is None:
        first = _installed(schemas.load())
        second = _installed(schemas.load_for_poe2_patch("1.0.0.2.6"))
    else:
        data = _read_schema(source)
        first, second = _tables(data, 1), _tables(data, 2)
    common = {k: v for k, v in first.items() if second.get(k) == v}
    first_only = {k: v for k, v in first.items() if k not in common}
    return {
        "shared.py": _module(f"def shared_tables():\n    return {_literal(common)}"),
        "poe1.py": _module(
            "from PyPoE.game.schemas.shared import shared_tables\n\n"
            f"_tables = shared_tables() | {_literal(first_only)}\nspecification = Specification(1, sorted(_tables.items()))"
        ),
        "poe2.py": _poe2(second, common, legacy, initial),
    }


def _common_aliases(name: str) -> Iterator[str]:
    base = name.rstrip("0123456789")
    number = name[len(base) :]
    for suffix in ("Key", "Keys", "sKey", "sKeys", "esKey", "esKeys", "s"):
        if base.endswith(suffix):
            yield base.removesuffix(suffix) + number


def _virtual_fields(table: str, source: set[str], schema: Specification) -> dict[str, VirtualField]:
    """Carry the selected game's aliases forward when their columns still exist."""
    spec = schema.get(f"{table}.dat")
    # Keep existing column order when replacing a definition or adding a new slot.
    virtual = spec.virtual_fields.copy() if spec else {}
    virtual.update((field.name, field) for field in VIRTUAL_FIELDS[schema.sequel].get(table, ()))
    if spec:
        for name in spec.fields:
            if name in source or name in virtual:
                continue
            matches = source.intersection(_common_aliases(name))
            if len(matches) == 1:
                virtual[name] = Alias(name, matches.pop())

    # Each virtual column must ultimately resolve to physical columns. A schema
    # can omit whole groups, or supply a real column with a former alias's name.
    available = source.copy()
    while ready := {
        name
        for name, field in virtual.items()
        if name not in available and all(key in available for key in field.fields)
    }:
        available.update(ready)
    return {
        name: field for name, field in virtual.items() if name in available and name not in source
    }
