"""Content-addressed, read-only client data for Scribunto.

Each record belongs to a table, never to an article title. A single manifest
selects a release after all referenced data pages have been verified.
"""

import math
import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from hashlib import sha256
from pathlib import Path
from types import MappingProxyType
from typing import TypeGuard

from PyPoE.game.formats.dat import Table
from PyPoE.game.schemas.fields import TableSpec
from PyPoE.game.source.builds import PatchVersion
from PyPoE.wiki.wikitext import content_digest

CATALOG = "Module:PyPoE/catalog"
DATA_ROOT = "Module:PyPoE/data/"
FORMAT = 1
PAGE_BYTES = 192 * 1024
_ESCAPE = {n: f"\\{n:03}" for n in range(32)} | {34: '\\"', 92: "\\\\", 127: "\\127"}


def _is_sequence(value: object) -> TypeGuard[list[object] | tuple[object, ...]]:
    return isinstance(value, (list, tuple))


def _is_mapping(value: object) -> TypeGuard[Mapping[object, object]]:
    return isinstance(value, Mapping)


def _scalar_literal(value: object) -> str | None:
    if value is None:
        return "nil"
    if isinstance(value, str):
        return '"' + value.translate(_ESCAPE) + '"'
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        # Lua 5.1 numbers are doubles. Preserve large identifiers exactly.
        return str(int(value)) if abs(value) < 2**53 else literal(str(int(value)))
    if isinstance(value, float) and math.isfinite(value):
        return repr(value)
    return None


def _encode_rows(
    records: Sequence[Sequence[object]], fields: list[str], col: int | None
) -> tuple[list[str], dict[str, int], dict[str, list[int]]]:
    rows: list[str] = []
    ids: dict[str, int] = {}
    unindexed: dict[str, list[int]] = {}
    for number, row in enumerate(records, 1):
        values = list(row)
        if len(values) != len(fields):
            msg = f"Unexpected field count in row {number - 1}"
            raise ValueError(msg)
        rows.append(literal(values))
        if col is None:
            continue
        key_value = values[col]
        if not isinstance(key_value, (str, int)) or not key_value:
            unindexed.setdefault("", []).append(number - 1)
            continue
        value = str(key_value)
        if value in ids:
            # Zero suppresses an ambiguous Lua lookup. Report every zero-based DAT row.
            unindexed.setdefault(value, [ids[value] - 1]).append(number - 1)
            ids[value] = 0
        else:
            ids[value] = number
    return rows, ids, unindexed


def literal(value: object) -> str:
    """
    Emit only Lua literals. Escape every string, including keys and line breaks.

    Returns:
        The computed value.

    Raises:
        ValueError: If the input is invalid.
    """
    if (scalar := _scalar_literal(value)) is not None:
        return scalar
    if _is_sequence(value):
        return "{" + ",".join(map(literal, value)) + "}"
    if _is_mapping(value):
        return "{" + ",".join(f"[{literal(k)}]={literal(v)}" for k, v in value.items()) + "}"
    msg = f"Unrepresentable field value: {value!r}"
    raise ValueError(msg)


@dataclass(frozen=True, slots=True)
class Dataset:
    name: str
    digest: str
    count: int
    key: str
    build: str

    def __post_init__(self) -> None:
        version = PatchVersion(self.build)
        if not version.value:
            msg = "Missing catalog build"
            raise ValueError(msg)
        if not re.fullmatch(r"[a-zA-Z0-9_]+", self.name) or not re.fullmatch(r"\w*", self.key):
            msg = f"Invalid catalog table or key: {self.name!r}, {self.key!r}"
            raise ValueError(msg)
        if type(self.count) is not int or self.count < 0:
            msg = f"Invalid row count for {self.name}"
            raise ValueError(msg)
        if not re.fullmatch(r"[a-f0-9]{64}", self.digest):
            msg = f"Invalid table digest for {self.name}"
            raise ValueError(msg)


class TableIssue(StrEnum):
    ABSENT = "absent"
    UNKNOWN = "unknown"
    ERROR = "error"


@dataclass(frozen=True, slots=True)
class Catalog:
    directory: Path
    build: str
    page_bytes: int = PAGE_BYTES
    expected: frozenset[str] = frozenset()
    layout_digest: str | None = None
    shards: dict[str, Path] = field(default_factory=dict, init=False)
    unindexed: dict[str, dict[str, list[int]]] = field(default_factory=dict, init=False)
    _outcomes: dict[str, Dataset | TableIssue] = field(default_factory=dict, init=False)

    def record(self, name: str, outcome: object) -> None:
        if name in self._outcomes:
            msg = f"Duplicate table outcome: {name}"
            raise ValueError(msg)
        if isinstance(outcome, Dataset):
            if (
                outcome.name != name
                or outcome.build != self.build
                or outcome.digest not in self.shards
            ):
                msg = f"Dataset does not belong to this catalog: {name}"
                raise ValueError(msg)
        elif not isinstance(outcome, TableIssue):
            msg = f"Invalid table outcome: {name}"
            raise TypeError(msg)
        self._outcomes[name] = outcome

    @property
    def outcomes(self) -> Mapping[str, Dataset | TableIssue]:
        return MappingProxyType(self._outcomes)

    @property
    def tables(self) -> Mapping[str, Dataset]:
        return MappingProxyType({k: v for k, v in self._outcomes.items() if isinstance(v, Dataset)})

    @property
    def failures(self) -> set[str]:
        return {k for k, v in self._outcomes.items() if v in {TableIssue.ERROR, TableIssue.UNKNOWN}}

    def store(self, body: str) -> str:
        text = "return " + body
        data = text.encode()
        if len(data) > self.page_bytes:
            msg = "A single row or table directory exceeds the module size budget"
            raise ValueError(msg)
        digest = content_digest(text)
        if digest not in self.shards:
            self.directory.mkdir(exist_ok=True, parents=True)
            path = self.directory / f"{digest}.lua"
            written = path.write_bytes(data)
            if written != len(data):
                msg = f"Incomplete catalog shard write: {path}"
                raise OSError(msg)
            self.shards[digest] = path
        return digest

    def _parts(
        self, entries: Sequence[str], ends: Sequence[str | int]
    ) -> Iterator[tuple[str | int, str]]:
        """
        Split fixed row ranges so one changed cell cannot move every later shard.

        Yields:
            The computed values.
        """

        def emit(start: int, end: int) -> Iterator[tuple[str | int, str]]:
            body = "{" + ",\n".join(entries[start:end]) + "}"
            if len(body.encode()) + 7 > self.page_bytes and end - start > 1:
                mid = (start + end) // 2
                yield from emit(start, mid)
                yield from emit(mid, end)
            else:
                yield ends[end - 1], self.store(body)

        for start in range(0, len(entries), 2048):
            yield from emit(start, min(start + 2048, len(entries)))

    def add(self, name: str, table: Table) -> Dataset:
        """
        Publish all physical columns in client order, including zero and false.

        Returns:
            The computed value.

        Raises:
            ValueError: If the input is invalid.
        """
        if table.table_rows and table.cast_size != table.table_record_length:
            msg = (
                f"Row layout mismatch: schema {table.cast_size}, client {table.table_record_length}"
            )
            raise ValueError(msg)
        if table.table_rows != len(table.table_data):
            msg = f"{name}: decoded row count differs from the DAT header"
            raise ValueError(msg)
        return self.add_rows(name, table.specification, table.table_data)

    def add_rows(self, name: str, spec: TableSpec, records: Sequence[Sequence[object]]) -> Dataset:
        fields: list[str] = list(spec.fields)
        key = "Id" if "Id" in fields else next(iter(spec.columns_unique), "")
        directory: dict[str, object] = {
            "fields": fields,
            "types": [f.type for f in spec.fields.values()],
            "key": key,
            "count": len(records),
            "links": {
                k: [f.key.removesuffix(".dat"), f.key_offset, f.key_id or ""]
                for k, f in spec.fields.items()
                if f.key
            },
        }
        col = fields.index(key) if key else None
        rows, ids, unindexed = _encode_rows(records, fields, col)
        # Keep singular lookup fail-closed, but expose every ambiguous row to
        # callers that explicitly request matches (including the blank group).
        if unindexed:
            directory["unindexed"] = unindexed
        inline = ""
        if sum(map(len, rows)) < self.page_bytes:
            header = literal(directory)[:-1]
            inline = header + ',["rows"]={' + ",\n".join(rows) + '},["ids"]=' + literal(ids) + "}"
        if inline and len(inline.encode()) + 7 <= self.page_bytes:
            digest = self.store(inline)
        else:
            directory["parts"] = list(self._parts(rows, range(1, len(rows) + 1)))
            keys = sorted(ids)
            directory["keyParts"] = list(
                self._parts([f"[{literal(k)}]={ids[k]}" for k in keys], keys)
            )
            digest = self.store(literal(directory))
        dataset = Dataset(name, digest, len(records), key, self.build)
        self.record(name, dataset)
        if unindexed:
            self.unindexed[name] = unindexed
        return dataset

    def manifest(self, previous: Mapping[str, Dataset] | None = None) -> str:
        # Keep the last readable version of a failed table, labelled with its own build.
        tables = self.retained(previous or {})
        tables.update(self.tables)
        rows = [f"return {{format={FORMAT},build={literal(self.build)},tables={{"]
        for name, dataset in sorted(tables.items()):
            rows.append(
                f"[{literal(name)}]={literal([dataset.digest, dataset.count, dataset.key, dataset.build])},"
            )
        rows.append("}}")
        body = "\n".join(rows)
        return "-- PyPoE " + content_digest(body) + "\n" + body

    def retained(self, previous: Mapping[str, Dataset]) -> dict[str, Dataset]:
        """
        Unknown tables come from the case-folded bundle index, without schema casing.

        Returns:
            The computed value.
        """
        unavailable = {k.casefold() for k, v in self._outcomes.items() if isinstance(v, TableIssue)}
        return {name: data for name, data in previous.items() if name.casefold() in unavailable}


@dataclass(frozen=True, slots=True)
class CatalogCoverage:
    tables: int
    absent: int
    rows: int
    shards: int
    unindexed_tables: int
    unindexed_rows: int


# Pin the complete catalog, including reference columns and build-specific map pins.
_AUDITED = {
    "1.0.0.4.3": (
        "5d467c0d5931f7c1703657437953725f7f6ec0f40a424e2b371f60562202c7a4",
        "55b061030c262a27cb9f810198b6ede05e515ae45fe2905e025f2b0b6d72130a",
        CatalogCoverage(
            tables=1107,
            absent=302,
            rows=1_019_943,
            shards=2130,
            unindexed_tables=18,
            unindexed_rows=5402,
        ),
    ),
    "1.0.0.5.2": (
        "9602bed98e9179312edc077a0920d33fc4bb345caf34ca7cfb77f8a6d275f983",
        "6d1d5dbdc186ffdd393a39839fb0631960a761241ced62d9ab407c6d27096bd0",
        CatalogCoverage(
            tables=1107,
            absent=302,
            rows=1_020_386,
            shards=2131,
            unindexed_tables=18,
            unindexed_rows=5402,
        ),
    ),
}


def _check_release(
    draft: Catalog, previous: Mapping[str, Dataset], build: str, index_digest: str
) -> None:
    if build != draft.build:
        msg = "Catalog and release builds differ"
        raise ValueError(msg)
    if not re.fullmatch(r"[a-f0-9]{64}", index_digest):
        msg = "Missing or invalid bundle index digest"
        raise ValueError(msg)
    outcomes = draft.outcomes
    if not draft.expected or draft.expected != frozenset(outcomes):
        msg = "Catalog does not account for every discovered table"
        raise ValueError(msg)
    if len({n.casefold() for n in outcomes}) != len(outcomes):
        msg = "Duplicate table names in catalog"
        raise ValueError(msg)
    covered = {name.casefold() for name in draft.retained(previous)}
    missing = sorted(name for name in draft.failures if name.casefold() not in covered)
    if missing:
        raise ValueError("Unreadable tables without a prior version: " + ", ".join(missing))
    tables = draft.tables
    if not tables or any(t.digest not in draft.shards for t in tables.values()):
        msg = "Missing catalog table directories"
        raise ValueError(msg)
    if audit := _AUDITED.get(build):
        digest, layout, expected = audit
        if index_digest != digest:
            msg = f"Bundle index differs from the audited {build} client"
            raise ValueError(msg)
        if draft.layout_digest != layout:
            msg = f"Physical schema differs from the reviewed {build} layout"
            raise ValueError(msg)
        actual = CatalogCoverage(
            tables=len(tables),
            absent=sum(v is TableIssue.ABSENT for v in outcomes.values()),
            rows=sum(t.count for t in tables.values()),
            shards=len(draft.shards),
            unindexed_tables=len(draft.unindexed),
            unindexed_rows=sum(
                len(rows) for groups in draft.unindexed.values() for rows in groups.values()
            ),
        )
        if actual != expected:
            msg = f"Incomplete catalog for {build}: expected {expected}, found {actual}"
            raise ValueError(msg)


def _verified_shards(draft: Catalog, tables: Mapping[str, Dataset]) -> dict[str, Path]:
    shards = draft.shards.copy()
    roots = {table.digest: table.count for table in tables.values()}
    required = set(roots)
    for digest, path in shards.items():
        try:
            payload = path.read_bytes()
        except OSError as exc:
            msg = f"Unreadable catalog shard {digest}"
            raise ValueError(msg) from exc
        if sha256(payload).hexdigest() != digest:
            msg = f"Corrupt catalog shard {digest}"
            raise ValueError(msg)
        if digest in roots:
            required.update(referenced_shards(payload.decode("utf-8"), roots[digest]))
    if required != shards.keys():
        msg = f"Missing or unreferenced catalog shards: {sorted(required ^ shards.keys())}"
        raise ValueError(msg)
    return shards


@dataclass(frozen=True, slots=True, init=False)
class CatalogRelease:
    """A complete decision for every discovered table, bound to one build."""

    text: str
    retained: Mapping[str, Dataset]
    shards: Mapping[str, Path]

    def __init__(
        self, draft: Catalog, previous: Mapping[str, Dataset], build: str, index_digest: str
    ) -> None:
        _check_release(draft, previous, build, index_digest)
        retained = draft.retained(previous)
        tables = draft.tables
        shards = _verified_shards(draft, tables)
        text = draft.manifest(previous)
        if read_manifest(text) != {**retained, **tables}:
            msg = "Catalog manifest failed its round trip"
            raise ValueError(msg)
        object.__setattr__(self, "text", text)
        object.__setattr__(self, "retained", MappingProxyType(retained))
        object.__setattr__(self, "shards", MappingProxyType(shards))


_VERSION = r"[0-9]+(?:\.[0-9]+)+"
_HEADER = re.compile(rf'return \{{format={FORMAT},build="{_VERSION}",tables=\{{')
_ENTRY = re.compile(
    r'\["([a-zA-Z0-9_]+)"\]=\{"([a-f0-9]{64})",([0-9]+),"(\w*)","(' + _VERSION + r')"\},'
)


def read_manifest(text: str) -> dict[str, Dataset]:
    """
    Accept only our own complete manifest, without executing any wiki code.

    Returns:
        The computed value.

    Raises:
        ValueError: If the input is invalid.
    """
    marker, _, body = text.partition("\n")
    lines = body.splitlines()
    if (
        marker != "-- PyPoE " + content_digest(body)
        or not lines
        or not _HEADER.fullmatch(lines[0])
        or lines[-1] != "}}"
    ):
        msg = "Existing catalog is edited or uses a different reader format"
        raise ValueError(msg)
    result: dict[str, Dataset] = {}
    seen: set[str] = set()
    for line in lines[1:-1]:
        match = _ENTRY.fullmatch(line)
        if not match:
            msg = "Unrecognized table entry in existing catalog"
            raise ValueError(msg)
        name, digest, count, key, build = match.groups()
        if name.casefold() in seen:
            msg = f"Duplicate table entry in existing catalog: {name}"
            raise ValueError(msg)
        seen.add(name.casefold())
        result[name] = Dataset(name, digest, int(count), key, build)
    return result


# Directory modules are generated by Catalog.add; payloads are never executed.
# A quoted key can contain commas, braces and escaped double quotes.
_PART = re.compile(r'\{(?:([1-9][0-9]*)|"(?:[^"\\]|\\.)*"),"([0-9a-f]{64})"\}')


def _shard_entries(entries: str, *, is_row: bool, result: set[str], end: int) -> int:
    cursor = 0
    while cursor < len(entries):
        match = _PART.match(entries, cursor)
        if not match or bool(match[1]) != is_row:
            msg = "Malformed retained shard reference"
            raise ValueError(msg)
        if is_row:
            number = int(match[1])
            if number <= end:
                msg = "Out-of-order retained row shards"
                raise ValueError(msg)
            end = number
        result.add(match[2])
        cursor = match.end()
        if cursor < len(entries):
            if entries[cursor] != "," or cursor + 1 == len(entries):
                msg = "Malformed retained shard separator"
                raise ValueError(msg)
            cursor += 1
    return end


def referenced_shards(text: str, count: int) -> set[str]:
    """
    Read both row and key directories of a verified content-addressed module.

    Returns:
        The computed value.

    Raises:
        ValueError: If the input is invalid.
    """
    prefix, split, tail = text.rpartition('["parts"]={')
    if '},["rows"]={' in tail and '},["ids"]={' in tail:
        return set()
    if not split:
        if '["keyParts"]=' in text or '["parts"]=' in text:
            msg = "Malformed retained table directory"
            raise ValueError(msg)
        return set()  # Inline data is entirely covered by the module hash.
    rows, split, keys = tail.partition('},["keyParts"]={')
    if not split or not keys.endswith("}}") or not prefix.startswith("return {"):
        msg = "Malformed retained table directory"
        raise ValueError(msg)
    result: set[str] = set()
    end = 0
    for is_row, entries in ((True, rows), (False, keys[:-2])):
        end = _shard_entries(entries, is_row=is_row, result=result, end=end)
    if end != count:
        msg = "Retained row shards disagree with the catalog"
        raise ValueError(msg)
    return result
