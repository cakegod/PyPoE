"""Content-addressed, read-only client data for Scribunto.

Each record belongs to a table, never to an article title. A single manifest
selects a release after all referenced data pages have been verified.
"""

import math
import re
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from hashlib import sha256
from itertools import batched
from types import MappingProxyType
from typing import TypeGuard
lazy from pathlib import Path

from pypoe.game.source.builds import PatchVersion
from pypoe.wiki.wikitext import content_digest
lazy from pypoe.game.formats.dat import Table
lazy from pypoe.game.schemas.fields import TableSpec

CATALOG = "Module:PyPoE/catalog"
DATA_ROOT = "Module:PyPoE/data/"
FORMAT = 1
PAGE_BYTES = 192 * 1024
_BLOCK_ROWS = 2048
_RETURN = b"return "
_ESCAPE = {n: f"\\{n:03}" for n in range(32)} | {34: '\\"', 92: "\\\\", 127: "\\127"}


def _is_sequence(value: object) -> TypeGuard[list[object] | tuple[object, ...]]:
    return isinstance(value, (list, tuple))


def _is_mapping(value: object) -> TypeGuard[Mapping[object, object]]:
    return isinstance(value, Mapping)


def _index_id(
    ids: dict[str, int], unindexed: dict[str, list[int]], raw: object, number: int
) -> None:
    if type(raw) is not int and not (isinstance(raw, str) and raw):
        unindexed.setdefault("", []).append(number - 1)
        return
    key = str(raw)
    if key in ids:
        # Zero suppresses an ambiguous Lua lookup. Report every zero-based DAT row.
        unindexed.setdefault(key, [ids[key] - 1]).append(number - 1)
        ids[key] = 0
    else:
        ids[key] = number


def literal(value: object) -> str:
    """
    Emit only Lua literals. Escape every string, including keys and line breaks.

    Returns:
        The computed value.

    Raises:
        ValueError: If the input is invalid.
    """
    if value is None:
        return "nil"
    if isinstance(value, int):
        if isinstance(value, bool):
            return "true" if value else "false"
        # Lua 5.1 numbers are doubles. Preserve large identifiers exactly.
        number = str(int(value))
        return number if abs(value) < 2**53 else f'"{number}"'
    if isinstance(value, str):
        return '"' + value.translate(_ESCAPE) + '"'
    if isinstance(value, float) and math.isfinite(value):
        return repr(value)
    if _is_sequence(value):
        items = map(literal, value)
    elif _is_mapping(value):
        items = (f"[{literal(k)}]={literal(v)}" for k, v in value.items())
    else:
        raise ValueError(f"Unrepresentable field value: {value!r}")
    return "{" + ",".join(items) + "}"


def _inline_table(directory: dict[str, object], rows: list[bytes], ids: dict[str, int]) -> bytes:
    header = (literal(directory)[:-1] + ',["rows"]={').encode()
    footer = ('},["ids"]=' + literal(ids) + "}").encode()
    return header + b",\n".join(rows) + footer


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
            raise ValueError("Missing catalog build")
        if not re.fullmatch(r"[a-zA-Z0-9_]+", self.name) or not re.fullmatch(r"\w*", self.key):
            raise ValueError(f"Invalid catalog table or key: {self.name!r}, {self.key!r}")
        if type(self.count) is not int or self.count < 0:
            raise ValueError(f"Invalid row count for {self.name}")
        if not re.fullmatch(r"[a-f0-9]{64}", self.digest):
            raise ValueError(f"Invalid table digest for {self.name}")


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
    _tables: dict[str, Dataset] = field(default_factory=dict, init=False)
    _failures: set[str] = field(default_factory=set, init=False)
    _unavailable: set[str] = field(default_factory=set, init=False)

    def record(self, name: str, outcome: object) -> None:
        if name in self._outcomes:
            raise ValueError(f"Duplicate table outcome: {name}")
        if isinstance(outcome, Dataset):
            if (
                outcome.name != name
                or outcome.build != self.build
                or outcome.digest not in self.shards
            ):
                raise ValueError(f"Dataset does not belong to this catalog: {name}")
        elif not isinstance(outcome, TableIssue):
            raise TypeError(f"Invalid table outcome: {name}")
        self._outcomes[name] = outcome
        if isinstance(outcome, Dataset):
            self._tables[name] = outcome
        else:
            self._unavailable.add(name.casefold())
            if outcome is not TableIssue.ABSENT:
                self._failures.add(name)

    @property
    def outcomes(self) -> Mapping[str, Dataset | TableIssue]:
        return MappingProxyType(self._outcomes)

    @property
    def tables(self) -> Mapping[str, Dataset]:
        return MappingProxyType(self._tables)

    @property
    def failures(self) -> frozenset[str]:
        return frozenset(self._failures)

    def store(self, body: str) -> str:
        return self._store(body.encode())

    def _store(self, body: bytes) -> str:
        data = _RETURN + body
        if len(data) > self.page_bytes:
            raise ValueError("A single row or table directory exceeds the module size budget")
        digest = sha256(data).hexdigest()
        if digest not in self.shards:
            self.directory.mkdir(exist_ok=True, parents=True)
            path = self.directory / f"{digest}.lua"
            if path.write_bytes(data) != len(data):
                raise OSError(f"Incomplete catalog shard write: {path}")
            self.shards[digest] = path
        return digest

    def _parts(self, entries: Iterable[tuple[str | int, bytes]]) -> Iterator[tuple[str | int, str]]:
        """Split fixed row ranges so one changed cell cannot move every later shard.

        Yields:
            Each shard's inclusive upper bound and content digest.
        """
        for block in batched(entries, _BLOCK_ROWS, strict=False):
            end, _ = block[-1]
            # The two braces replace the final comma and newline.
            size = len(_RETURN) + sum(len(line) + 2 for _, line in block)
            if size > self.page_bytes and len(block) > 1:
                mid = len(block) // 2
                yield from self._parts(block[:mid])
                yield from self._parts(block[mid:])
            else:
                body = b"{" + b",\n".join(line for _, line in block) + b"}"
                yield end, self._store(body)

    def add(self, name: str, table: Table) -> Dataset:
        """
        Publish all physical columns in client order, including zero and false.

        Returns:
            The computed value.

        Raises:
            ValueError: If the input is invalid.
        """
        if table.table_rows and table.cast_size != table.table_record_length:
            raise ValueError(
                f"Row layout mismatch: schema {table.cast_size}, client {table.table_record_length}"
            )
        return self.add_rows(
            name, table.specification, table.iter_values(), expected=table.table_rows
        )

    def add_rows(
        self,
        name: str,
        spec: TableSpec,
        records: Iterable[Sequence[object]],
        *,
        expected: int | None = None,
    ) -> Dataset:
        fields: list[str] = list(spec.fields)
        key = "Id" if "Id" in fields else next(iter(spec.columns_unique), "")
        ids: dict[str, int] = {}
        unindexed: dict[str, list[int]] = {}
        parts: list[tuple[str | int, str]] = []
        rows: list[bytes] = []
        size = count = 0

        def flush(end: int) -> None:
            parts.extend(self._parts(enumerate(rows, end - len(rows) + 1)))
            rows.clear()

        # Keep small tables inline. Once that is impossible, flush complete
        # blocks at the same boundaries regardless of the encoded cell sizes.
        column = fields.index(key) if key else None
        for count, values in enumerate(records, 1):
            if len(values) != len(fields):
                raise ValueError(f"Unexpected field count in row {count - 1}")
            if column is not None:
                _index_id(ids, unindexed, values[column], count)
            line = ("{" + ",".join(map(literal, values)) + "}").encode()
            rows.append(line)
            size += len(line) + 2
            if count % _BLOCK_ROWS == 0 and size >= self.page_bytes:
                flush(count)
        if expected is not None and count != expected:
            raise ValueError(f"{name}: decoded row count differs from the DAT header")
        directory: dict[str, object] = {
            "fields": fields,
            "types": [f.type for f in spec.fields.values()],
            "key": key,
            "count": count,
            "links": {
                k: [f.key.removesuffix(".dat"), f.key_offset, f.key_id or ""]
                for k, f in spec.fields.items()
                if f.key
            },
        }
        # Keep singular lookup fail-closed, but expose every ambiguous row to
        # callers that explicitly request matches (including the blank group).
        if unindexed:
            directory["unindexed"] = unindexed
        inline = _inline_table(directory, rows, ids) if size < self.page_bytes else b""
        if inline and len(_RETURN) + len(inline) <= self.page_bytes:
            digest = self._store(inline)
        else:
            flush(count)
            directory["parts"] = parts
            directory["keyParts"] = list(
                self._parts((k, f"[{literal(k)}]={ids[k]}".encode()) for k in sorted(ids))
            )
            digest = self.store(literal(directory))
        dataset = Dataset(name, digest, count, key, self.build)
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
        return {
            name: data for name, data in previous.items() if name.casefold() in self._unavailable
        }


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


def _check_release_identity(draft: Catalog, build: str, index_digest: str) -> None:
    if build != draft.build:
        raise ValueError("Catalog and release builds differ")
    if not re.fullmatch(r"[a-f0-9]{64}", index_digest):
        raise ValueError("Missing or invalid bundle index digest")


def _check_release_accounting(draft: Catalog, previous: Mapping[str, Dataset]) -> None:
    outcomes = draft.outcomes
    if not draft.expected or draft.expected != frozenset(outcomes):
        raise ValueError("Catalog does not account for every discovered table")
    if len({name.casefold() for name in outcomes}) != len(outcomes):
        raise ValueError("Duplicate table names in catalog")
    covered = {name.casefold() for name in draft.retained(previous)}
    missing = sorted(name for name in draft.failures if name.casefold() not in covered)
    if missing:
        raise ValueError("Unreadable tables without a prior version: " + ", ".join(missing))
    if not draft.tables or any(table.digest not in draft.shards for table in draft.tables.values()):
        raise ValueError("Missing catalog table directories")


def _check_release_audit(draft: Catalog, build: str, index_digest: str) -> None:
    audit = _AUDITED.get(build)
    if audit is None:
        return
    digest, layout, expected = audit
    if index_digest != digest:
        raise ValueError(f"Bundle index differs from the audited {build} client")
    if draft.layout_digest != layout:
        raise ValueError(f"Physical schema differs from the reviewed {build} layout")
    tables = draft.tables
    actual = CatalogCoverage(
        tables=len(tables),
        absent=sum(value is TableIssue.ABSENT for value in draft.outcomes.values()),
        rows=sum(table.count for table in tables.values()),
        shards=len(draft.shards),
        unindexed_tables=len(draft.unindexed),
        unindexed_rows=sum(
            len(rows) for groups in draft.unindexed.values() for rows in groups.values()
        ),
    )
    if actual != expected:
        raise ValueError(f"Incomplete catalog for {build}: expected {expected}, found {actual}")


def _check_release(
    draft: Catalog, previous: Mapping[str, Dataset], build: str, index_digest: str
) -> None:
    _check_release_identity(draft, build, index_digest)
    _check_release_accounting(draft, previous)
    _check_release_audit(draft, build, index_digest)


def _verified_shards(draft: Catalog, tables: Mapping[str, Dataset]) -> dict[str, Path]:
    shards = draft.shards.copy()
    roots = {table.digest: table.count for table in tables.values()}
    required = set(roots)
    for digest, path in shards.items():
        try:
            payload = path.read_bytes()
        except OSError as exc:
            raise ValueError(f"Unreadable catalog shard {digest}") from exc
        if sha256(payload).hexdigest() != digest:
            raise ValueError(f"Corrupt catalog shard {digest}")
        if digest in roots:
            required.update(referenced_shards(payload.decode("utf-8"), roots[digest]))
    if required != shards.keys():
        raise ValueError(
            f"Missing or unreferenced catalog shards: {sorted(required ^ shards.keys())}"
        )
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
            raise ValueError("Catalog manifest failed its round trip")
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
        raise ValueError("Existing catalog is edited or uses a different reader format")
    result: dict[str, Dataset] = {}
    seen: set[str] = set()
    for line in lines[1:-1]:
        match = _ENTRY.fullmatch(line)
        if not match:
            raise ValueError("Unrecognized table entry in existing catalog")
        name, digest, count, key, build = match.groups()
        if name.casefold() in seen:
            raise ValueError(f"Duplicate table entry in existing catalog: {name}")
        seen.add(name.casefold())
        result[name] = Dataset(name, digest, int(count), key, build)
    return result


# Directory modules are generated by Catalog.add; payloads are never executed.
# A quoted key can contain commas, braces and escaped double quotes.
_PART = re.compile(r'\{([1-9][0-9]*|"(?:[^"\\]|\\.)*"),"([0-9a-f]{64})"\}(?:\Z|,(?=\{))')
_UNESCAPE = {escaped: chr(code) for code, escaped in _ESCAPE.items()}


def _shard_entries(entries: str, *, count: int | None = None) -> set[str]:
    cursor = last_row = 0
    last_key = ""
    result: set[str] = set()
    while cursor < len(entries):
        match = _PART.match(entries, cursor)
        if not match:
            raise ValueError("Malformed retained shard reference")
        bound, digest = match.groups()
        if count is not None:
            if not bound.isdecimal() or (number := int(bound)) <= last_row:
                raise ValueError("Invalid or out-of-order retained row shards")
            last_row = number
        else:
            key = re.sub(r"\\(?:[0-9]{3}|.)", lambda m: _UNESCAPE.get(m[0], m[0]), bound[1:-1])
            if key <= last_key or literal(key) != bound:
                raise ValueError("Invalid or out-of-order retained key shards")
            last_key = key
        result.add(digest)
        cursor = match.end()
    if count is not None and last_row != count:
        raise ValueError("Retained row shards disagree with the catalog")
    return result


def referenced_shards(text: str, count: int) -> set[str]:
    """
    Read both row and key directories of a verified content-addressed module.

    Returns:
        The computed value.

    Raises:
        ValueError: If the input is invalid.
    """
    if '["parts"]=' not in text and '["keyParts"]=' not in text:
        return set()
    prefix, _, tail = text.rpartition('["parts"]={')
    if '},["rows"]={' in tail and '},["ids"]={' in tail:
        return set()  # Inline IDs can themselves be named "parts" or "keyParts".
    rows, split, keys = tail.partition('},["keyParts"]={')
    if not split or not keys.endswith("}}") or not prefix.startswith("return {"):
        raise ValueError("Malformed retained table directory")
    return _shard_entries(rows, count=count) | _shard_entries(keys[:-2])
