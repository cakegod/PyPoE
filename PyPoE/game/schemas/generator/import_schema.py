"""Generate a PyPoE schema module from poe-tool-dev/dat-schema JSON."""

import json
import urllib.request
from argparse import ArgumentParser, Namespace
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit

from PyPoE.game import schemas
from PyPoE.game.constants import VERSION
from PyPoE.game.schemas.fields import Alias, Specification, VirtualField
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
    tables = sorted((t for t in data.tables if t.validFor & args.game), key=lambda t: t.name)
    version = VERSION.POE2 if args.game == 2 else VERSION.GENERATED
    schema = schemas.load(version=version)
    lines = [
        '"""Generated from poe-tool-dev/dat-schema with pypoe schema generate."""',
        "",
        "from PyPoE.game.schemas.fields import Field, Specification, TableSpec, VirtualField",
        "",
        '__all__ = ["specification"]',
        "",
        "specification = Specification(",
        f"    {args.game},",
        "    {",
    ]
    seen_tables = set()
    for table in tables:
        name = f"{table.name}.dat"
        if name in seen_tables:
            raise ValueError(f"{name}: duplicate table definition for game {args.game}.")
        seen_tables.add(name)
        lines.extend([f"        {name!r}: TableSpec(", "            fields=("])
        counts: Counter[str] = Counter()
        source = _declared_names(table)
        for column in table.columns:
            for field in _column_names(column, counts, source):
                source.add(field)
                lines.append(f"                {_field(name, field, column)},")
        lines.append("            ),")
        virtual = _virtual_fields(table.name, source, schema)
        if virtual:
            lines.append("            virtual_fields=(")
            for alias in virtual.values():
                lines.append(f"                {_call('VirtualField', alias.as_dict())},")
            lines.append("            ),")
        lines.append("        ),")
    lines.extend(["    },", ")", ""])
    text = "\n".join(lines)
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


def _call(kind: str, options: dict[str, object]) -> str:
    """Quote every upstream value as a Python literal. False flags are defaults."""
    args = ", ".join(f"{key}={value!r}" for key, value in options.items() if value is not False)
    return f"{kind}({args})"


def _field(table: str, name: str, column: SimpleNamespace) -> str:
    if column.type == "array":
        field_type = "ref|list|byte"
    else:
        field_type = ("ref|list|" if column.array else "") + _TYPE_MAP[column.type]
    options: dict[str, object] = {"name": name, "type": field_type}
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
    return _call("Field", options)


def _common_aliases(name: str) -> Iterator[str]:
    base = name.rstrip("0123456789")
    number = name[len(base) :]
    for suffix in ("Key", "Keys", "sKey", "sKeys", "esKey", "esKeys", "s"):
        if base.endswith(suffix):
            yield base.removesuffix(suffix) + number


def _virtual_fields(table: str, source: set[str], schema: Specification) -> dict[str, VirtualField]:
    """Carry the selected game's aliases forward when their columns still exist."""
    virtual = {field.name: field for field in VIRTUAL_FIELDS[schema.sequel].get(table, ())}
    if spec := schema.get(f"{table}.dat"):
        for name in spec.fields:
            if name in source or name in virtual:
                continue
            for mapped in _common_aliases(name):
                if mapped in source and mapped not in virtual:
                    virtual[name] = Alias(name, mapped)
        for name, field in spec.virtual_fields.items():
            if name not in source:
                virtual.setdefault(name, field)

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
