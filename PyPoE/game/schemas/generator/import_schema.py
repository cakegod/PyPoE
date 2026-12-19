"""Generate a PyPoE schema module from poe-tool-dev/dat-schema JSON."""

import re
import string
import sys
import urllib.request
from argparse import ArgumentParser, Namespace
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from difflib import SequenceMatcher
from itertools import groupby
from operator import itemgetter
from pathlib import Path
from textwrap import indent
from typing import Annotated, Literal, Protocol, Self, TypeAlias, cast
from urllib.parse import urlsplit

import msgspec

from PyPoE.support.arguments import register_argument
from PyPoE.game import schemas
from PyPoE.game.constants import VERSION
from PyPoE.game.schemas.fields import Alias, Field, Game, Specification, TableSpec, VirtualField
from PyPoE.game.schemas.generator.virtual_fields import VIRTUAL_FIELDS
from PyPoE.support.atomic import atomic_output
from PyPoE.support.strict_json import loads as _loads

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
    register_argument(
        source, "--upstream", action="store_true", help="Download the latest upstream schema"
    )
    register_argument(
        source,
        "source",
        nargs="?",
        metavar="SOURCE",
        help="Local JSON file or HTTP(S) URL",
    )
    register_argument(
        parser,
        "-o",
        "--output",
        metavar="FILE",
        default="-",
        help="Write one new Python module (default: stdout; - also means stdout)",
    )


def _game_option(args: Namespace) -> Game:
    values: dict[str, object] = vars(args)
    raw = values.get("game")
    if type(raw) is not int or raw not in {1, 2}:
        msg = f"Unknown schema game: {raw!r}"
        raise ValueError(msg)
    return 1 if raw == 1 else 2


def generate(args: Namespace) -> None:
    values: dict[str, object] = vars(args)
    raw_output = values.get("output")
    if not isinstance(raw_output, (str, Path)):
        msg = "Expected an output file path"
        raise TypeError(msg)
    raw_source = values.get("source")
    if raw_source is not None and not isinstance(raw_source, str):
        msg = "Expected a schema source path or URL"
        raise TypeError(msg)
    target = Path(raw_output).expanduser()
    if target != Path("-") and target.is_dir():
        msg = f"Expected an output file, found a directory: {target}"
        raise ValueError(msg)
    origin = raw_source or SCHEMA_URL
    game = _game_option(args)
    if (
        "://" not in origin
        and target != Path("-")
        and Path(origin).expanduser().resolve() == target.resolve()
    ):
        msg = "Choose an output file separate from the schema source."
        raise ValueError(msg)
    if "://" in origin and target != Path("-") and (target.exists() or target.is_symlink()):
        msg = f"{target} already exists. Choose a new file before downloading."
        raise ValueError(msg)
    data = _read_schema(origin)
    text = _module(f"specification = Specification({game}, {_literal(_tables(data, game))})")
    if target == Path("-"):
        written = sys.stdout.write(text)
        if written is not None and written != len(text):
            msg = "Short write to standard output"
            raise OSError(msg)
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    with atomic_output(target, overwrite=False) as temporary:
        if temporary.write_text(text, encoding="utf-8") != len(text):
            msg = f"Short write for {target}"
            raise OSError(msg)


_Name = Annotated[str, msgspec.Meta(min_length=1)]


class _Table(msgspec.Struct, frozen=True):
    name: _Name
    valid_for: Literal[1, 2, 3] = msgspec.field(name="validFor")
    columns: tuple[object, ...]


class _Schema(msgspec.Struct, frozen=True):
    tables: tuple[_Table, ...]


class _Response(Protocol):
    def __enter__(self) -> Self: ...

    def __exit__(self, *args: object) -> None: ...

    def read(self) -> bytes: ...


def _read_schema(source: str) -> tuple[_Table, ...]:
    if "://" not in source:
        text = Path(source).expanduser().read_text(encoding="utf-8")
    else:
        if urlsplit(source).scheme not in {"http", "https"}:
            msg = "Schema URL must use HTTP or HTTPS; pass local paths directly"
            raise ValueError(msg)
        response = cast("_Response", urllib.request.urlopen(source, timeout=60))  # ruff: ignore[suspicious-url-open-usage] - Scheme validated above.
        with response:
            text = response.read().decode()
    return msgspec.convert(_loads(text), type=_Schema).tables


def _expand(name: str, *, interval: bool) -> tuple[str, ...]:
    if interval:
        base = name.removesuffix("Value")
        return f"{base}Min", f"{base}Max"
    return (name,)


class _Reference(msgspec.Struct, frozen=True):
    table: _Name
    column: _Name | None = None


class _Column(msgspec.Struct, frozen=True):
    type: str
    interval: bool
    array: bool
    unique: bool
    name: str | None = None
    references: _Reference | None = None
    file: str | None = None
    files: tuple[str, ...] | None = None
    description: str | None = None

    def __post_init__(self) -> None:
        if self.type != "array" and self.type not in _TYPE_MAP:
            msg = f"unknown column type {self.type!r}"
            raise ValueError(msg)

    @property
    def prefix(self) -> str:
        if self.type == "bool":
            return "Flag"
        if self.type == "foreignrow":
            return "Keys" if self.array else "Key"
        return "Data" if self.array else "Unknown"

    def field(self, table: str, name: str) -> Field:
        if self.type == "array":
            kind = "ref|list|byte"
        else:
            kind = ("ref|list|" if self.array else "") + _TYPE_MAP[self.type]
        ref = None if self.type == "enumrow" else self.references
        extension = self.file or ", ".join(self.files or ()) or None
        return Field(
            kind,
            name=name,
            enum=_ENUMS.get((table, name)),
            key=f"{ref.table}.dat" if ref else None,
            key_id=ref.column if ref else None,
            unique=self.unique,
            file_path=extension is not None,
            file_ext=extension,
            description=self.description or None,
        )


_Physical: TypeAlias = tuple[str, str, dict[str, object]]
_Layout: TypeAlias = tuple[list[_Physical], tuple[str, ...]]
_POE2_GAME = 2
_MIN_NUMBERED_NAMES = 4


def _column_owners(table: str, columns: list[_Column]) -> dict[str, int]:
    owners: dict[str, int] = {}
    for index, col in enumerate(columns, 1):
        if not col.name:
            continue
        for field in _expand(col.name, interval=col.interval):
            if field in owners:
                msg = f"{table}: columns {owners[field]} and {index} both define {field!r}."
                raise ValueError(msg)
            owners[field] = index
    return owners


def _physical(table: str, raw: tuple[object, ...]) -> list[Field]:
    columns: list[_Column] = []
    for i, item in enumerate(raw, 1):
        try:
            columns.append(msgspec.convert(item, type=_Column))
        except msgspec.ValidationError as exc:
            msg = f"{table} column {i}: {exc}"
            raise ValueError(msg) from exc
    # Reserve interval endpoints too, even when authored names occur later.
    owners = _column_owners(table, columns)
    counts: Counter[str] = Counter()
    physical: list[Field] = []
    for col in columns:
        if col.name:
            names = _expand(col.name, interval=col.interval)
        else:
            while True:
                names = _expand(f"{col.prefix}{counts[col.prefix]}", interval=col.interval)
                counts[col.prefix] += 1
                if owners.keys().isdisjoint(names):
                    break
        physical.extend(col.field(table, name) for name in names)
    return physical


def _tables(data: tuple[_Table, ...], game: Game) -> dict[str, _Layout]:
    version = VERSION.POE2 if game == _POE2_GAME else VERSION.GENERATED
    schema = schemas.load(version=version)
    candidate = Specification(game)
    for table in data:
        if not table.valid_for & game:
            continue
        stem = table.name
        name = f"{stem}.dat"
        if name in candidate:
            msg = f"{name}: duplicate table definition for game {game}."
            raise ValueError(msg)
        columns = _physical(name, table.columns)
        virtual = _virtual_fields(stem, {c.name for c in columns if c.name}, schema)
        candidate[name] = TableSpec(columns, tuple(virtual.values()))
    candidate.validate()
    return dict(sorted(_installed(candidate).items()))


def _numbered_group(kind: str, names: list[str]) -> str | None:
    if (
        len(names) < _MIN_NUMBERED_NAMES
        or (match := re.fullmatch(r"(.*?)([0-9]+)", names[0])) is None
    ):
        return None
    prefix, start = match[1], int(match[2])
    if names != [f"{prefix}{i}" for i in range(start, start + len(names))]:
        return None
    offset = f", start={start}" if start else ""
    return f"numbered({kind!r}, {prefix!r}, {len(names)}{offset})"


def _special_group(kind: str, names: list[str], options: dict[str, object]) -> str | None:
    if kind == "ref|string":
        if names == ["Id"] and options == {"unique": True}:
            return "UNIQUE_ID"
        if not options and names in (["Id"], ["Name"]):
            return names[0].upper()
    key = options.get("key")
    if kind in {"ref|out", "ref|list|ref|out"} and isinstance(key, str) and key.endswith(".dat"):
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
    return None if options else _numbered_group(kind, names)


def _group(kind: str, names: list[str], options: dict[str, object]) -> str:
    special = _special_group(kind, names, options)
    if special is not None:
        return special
    return repr((kind, *names, options) if options else (kind, *names))


_GROUP_KEY = cast("Callable[[_Physical], tuple[str, dict[str, object]]]", itemgetter(1, 2))


def _groups(columns: list[_Physical]) -> Iterator[str]:
    for (kind, options), group in groupby(columns, key=_GROUP_KEY):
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
    """Normalize bundled definitions exactly like upstream columns, including field order.

    Returns:
        The computed value.
    """
    defaults: dict[str, dict[str, object]] = {}
    layouts: dict[str, _Layout] = {}
    for key, spec in schema.items():
        columns: list[_Physical] = []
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
    """Reverse physical edits from right to left so later offsets cannot shift.

    Yields:
        The computed value.
    """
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
        for op, raw_start, raw_end, raw_a, raw_b in reversed(changes.get_opcodes()):
            if op == "equal":
                continue
            start, end, a, b = raw_start, raw_end, raw_a, raw_b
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
    prior: dict[str, _Layout],
) -> str:
    local = {n: t for n, t in current.items() if n not in shared}
    additions = sorted((initial.keys() | prior.keys() | current.keys()) - legacy.keys())

    early = list(_changes(current, initial))
    early.extend(f"del tables[{n!r}]" for n in current if n not in initial)
    previous = list(_changes(current, prior))
    previous.extend(f"del tables[{n!r}]" for n in current if n not in prior)

    def edits(lines: Iterable[str]) -> str:
        return indent("\n".join(lines) or "pass", "        ")

    return _module(f"""from functools import cache
from PyPoE.game.schemas.shared import shared_tables

@cache
def for_patch(patch: tuple[int, ...] | None) -> Specification:
    if patch is not None:
        if patch >= (1, 0, 0, 5, 2):
            patch = (1, 0, 0, 5, 2)
        elif patch >= (1, 0, 0, 2, 6):
            patch = (1, 0, 0, 2, 6)
        elif patch >= (1, 0, 0, 1):
            patch = (1, 0, 0, 1)
        else:
            patch = None
    tables = shared_tables() | {_literal(local)}

    def edit(name: str, start: int, expected: tuple[ColumnLayout, ...], replacement: tuple[ColumnLayout, ...] = ()) -> None:
        tables[name] = tables[name].replace_groups(start, expected, replacement)

    if patch is None:
{edits(_changes(current, legacy))}
    elif patch == (1, 0, 0, 1):
{edits(early)}
    elif patch == (1, 0, 0, 2, 6):
{edits(previous)}

    # Original tables precede 1.0 additions, including restored and shared tables.
    schema = Specification(2, sorted(tables.items()))
    for name in {tuple(additions)!r}:
        if name in schema:
            added = schema.pop(name)
            if patch is not None:
                schema[name] = added
    schema.poe2_patch = patch
    return schema

specification = for_patch((1, 0, 0, 5, 2))""")


def bundled_modules(source: str | None = None) -> dict[str, str]:
    """Regenerate current layouts and derive historical deltas from verified builds.

    Returns:
        The computed value.
    """
    legacy = _installed(schemas.load_for_poe2_patch("0.5.5.10"))
    initial = _installed(schemas.load_for_poe2_patch("1.0.0.1"))
    prior = _installed(schemas.load_for_poe2_patch("1.0.0.2.6"))
    if source is None:
        first = _installed(schemas.load())
        second = _installed(schemas.load_for_poe2_patch("1.0.0.5.2"))
    else:
        data = _read_schema(source)
        first, second = _tables(data, 1), _tables(data, 2)
    common = {k: v for k, v in first.items() if second.get(k) == v}
    first_only = {k: v for k, v in first.items() if k not in common}
    return {
        "shared.py": _module(f"def shared_tables():\n    return {_literal(common)}"),
        "poe1.py": _module(
            f"from PyPoE.game.schemas.shared import shared_tables\n\n_tables = shared_tables() | {_literal(first_only)}\nspecification = Specification(1, sorted(_tables.items()))"
        ),
        "poe2.py": _poe2(second, common, legacy, initial, prior),
    }


def _common_aliases(name: str) -> Iterator[str]:
    base = name.rstrip(string.digits)
    number = name[len(base) :]
    for suffix in ("Key", "Keys", "sKey", "sKeys", "esKey", "esKeys", "s"):
        if base.endswith(suffix):
            yield base.removesuffix(suffix) + number


def _virtual_fields(table: str, source: set[str], schema: Specification) -> dict[str, VirtualField]:
    """Carry the selected game's aliases forward when their columns still exist.

    Returns:
        The computed value.
    """
    spec = schema.get(f"{table}.dat")
    # Keep existing column order when replacing a definition or adding a new slot.
    virtual = dict(spec.virtual_fields) if spec else {}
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
