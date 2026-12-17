"""Generate a PyPoE schema module from poe-tool-dev/dat-schema JSON."""

import json
import re
import urllib.request
from argparse import ArgumentParser, Namespace
from collections import Counter
from collections.abc import Iterator
from difflib import SequenceMatcher
from itertools import groupby
from pathlib import Path
from textwrap import indent
from types import SimpleNamespace
from urllib.parse import urlsplit

from PyPoE.game import schemas
from PyPoE.game.constants import VERSION
from PyPoE.game.schemas.fields import Alias, Field, Specification, VirtualField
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
    if not isinstance(getattr(data, "tables", None), list):
        raise ValueError(f"{origin}: expected a JSON object with a tables list.")
    text = _module(
        f"specification = Specification({args.game}, {_literal(_tables(data, args.game))})"
    )
    if target == Path("-"):
        print(text, end="")
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    with atomic_output(target, overwrite=False) as temporary:
        temporary.write_text(text, encoding="utf-8")


def _read_schema(source: str) -> SimpleNamespace:
    if "://" not in source:
        text = Path(source).expanduser().read_text(encoding="utf-8")
    else:
        if urlsplit(source).scheme not in {"http", "https"}:
            raise ValueError("Schema URL must use HTTP or HTTPS; pass local paths directly")
        with urllib.request.urlopen(source, timeout=60) as response:  # noqa: S310 - Scheme validated above.
            text = response.read().decode()
    return json.loads(text, object_hook=lambda d: SimpleNamespace(**d))


def _expand(name: str, interval: bool) -> tuple[str, ...]:
    if interval:
        base = name.removesuffix("Value")
        return f"{base}Min", f"{base}Max"
    return (name,)


def _declared_names(table: SimpleNamespace) -> set[str]:
    """Reserve final names even when a named column follows an unnamed one."""
    owners: dict[str, int] = {}
    for index, column in enumerate(table.columns, 1):
        if not column.name:
            continue
        for field in _expand(column.name, column.interval):
            if field in owners:
                raise ValueError(
                    f"{table.name}.dat: columns {owners[field]} and {index} both define {field!r}."
                )
            owners[field] = index
    return set(owners)


def _column_names(
    column: SimpleNamespace, counts: Counter[str], reserved: set[str]
) -> tuple[str, ...]:
    if column.name:
        return _expand(column.name, column.interval)
    if column.type == "bool":
        prefix = "Flag"
    elif column.type == "foreignrow":
        prefix = "Keys" if column.array else "Key"
    else:
        prefix = "Data" if column.array else "Unknown"
    while True:
        fields = _expand(f"{prefix}{counts[prefix]}", column.interval)
        counts[prefix] += 1
        if reserved.isdisjoint(fields):
            return fields


def _tables(data: SimpleNamespace, game: int):
    tables = sorted((t for t in data.tables if t.validFor & game), key=lambda t: t.name)
    version = VERSION.POE2 if game == 2 else VERSION.GENERATED
    schema = schemas.load(version=version)
    layouts = {}
    for table in tables:
        name = f"{table.name}.dat"
        if name in layouts:
            raise ValueError(f"{name}: duplicate table definition for game {game}.")
        counts: Counter[str] = Counter()
        source = _declared_names(table)
        columns = []
        for column in table.columns:
            for field in _column_names(column, counts, source):
                source.add(field)
                columns.append(_field(name, field, column))
        virtual = _virtual_fields(table.name, source, schema)
        layouts[name] = columns, tuple(map(_virtual, virtual.values()))
    return layouts


def _group(kind, names, options):
    if kind == "ref|string":
        if names == ["Id"] and options == {"unique": True}:
            return "UNIQUE_ID"
        if not options and names in (["Id"], ["Name"]):
            return names[0].upper()
    if kind in ("ref|out", "ref|list|ref|out") and "key" in options:
        target = options["key"].removesuffix(".dat")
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


def _groups(columns):
    for (kind, options), group in groupby(columns, key=lambda column: column[1:]):
        yield _group(kind, [column[0] for column in group], options)


def _virtual(field: VirtualField) -> str:
    if field.alias and not field.zip and len(field.fields) == 1:
        return f"Alias({field.name!r}, {field.fields[0]!r})"
    if field.zip and not field.alias:
        return f"Zip({field.name!r}, {field.fields!r})"
    flags = ", ".join(f"{k}={v!r}" for k, v in field.as_dict().items() if v is not False)
    return f"VirtualField({flags})"


def _table(layout) -> str:
    columns, virtual = layout
    args = list(_groups(columns))
    if virtual:
        args.append(f"virtual_fields=({', '.join(virtual)},)")
    return f"table({', '.join(args)})"


def _installed(schema):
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


def _literal(tables):
    return (
        "{\n"
        + "".join(f"    {name!r}: {_table(layout)},\n" for name, layout in tables.items())
        + "}"
    )


def _module(body: str) -> str:
    names = (
        "Alias",
        "Specification",
        "TableSpec",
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


def _changes(current, earlier):
    """Reverse physical edits from right to left so later offsets cannot shift."""
    for name, old in earlier.items():
        if name not in current or current[name][1] != old[1]:
            yield f"tables[{name!r}] = {_table(old)}"
            continue
        columns = current[name][0]
        if columns == old[0]:
            continue
        changes = SequenceMatcher(
            None, list(map(repr, columns)), list(map(repr, old[0])), autojunk=False
        )
        edits = []
        for op, start, end, a, b in reversed(changes.get_opcodes()):
            if op != "equal":
                args = ", ".join([str(start), str(end), *_groups(old[0][a:b])])
                edits.append(f"({args})")
        yield f"edit({name!r}, {', '.join(edits)})"


def _poe2(current, shared, legacy, initial):
    local = {n: t for n, t in current.items() if n not in shared}
    additions = sorted((initial.keys() | current.keys()) - legacy.keys())

    early = list(_changes(current, initial))
    early.extend(f"del tables[{n!r}]" for n in current if n not in initial)

    def edits(lines):
        return indent("\n".join(lines) or "pass", "        ")

    return _module(f"""from functools import cache
from PyPoE.game.schemas.shared import shared_tables

@cache
def for_patch(patch):
    tables = shared_tables() | {_literal(local)}

    def edit(name, *edits):
        previous = tables[name]
        fields = list(previous.fields.values())
        for start, end, *columns in edits:
            fields[start:end] = table(*columns).fields.values()
        tables[name] = TableSpec(fields, tuple(previous.virtual_fields.values()))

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


def _field(table: str, name: str, column: SimpleNamespace) -> tuple:
    if column.type == "array":
        field_type = "ref|list|byte"
    else:
        field_type = ("ref|list|" if column.array else "") + _TYPE_MAP[column.type]
    options: dict[str, object] = {}
    if column.references and column.type != "enumrow":
        options["key"] = f"{column.references.table}.dat"
        if key := getattr(column.references, "column", None):
            options["key_id"] = key
    if column.unique:
        options["unique"] = True
    if enum := _ENUMS.get((table, name)):
        options["enum"] = enum
    if column.file or column.files:
        options["file_path"] = True
        options["file_ext"] = column.file or ", ".join(column.files)
    if column.description:
        options["description"] = column.description
    return name, field_type, options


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
            for mapped in _common_aliases(name):
                if mapped in source and mapped not in virtual:
                    virtual[name] = Alias(name, mapped)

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
